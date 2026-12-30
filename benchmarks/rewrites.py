"""Offline comparison on synthetic short edits. Scores are mechanical checks only."""

import argparse
import json
import re
import statistics
import time
from dataclasses import dataclass
from pathlib import Path

import psutil

from ghostwrite.inference.llm_service import LLMService
from ghostwrite.models.model_manager import is_model_downloaded
from ghostwrite.models.model_registry import MODELS


@dataclass(frozen=True)
class Case:
    command: str
    text: str
    facts: tuple[str, ...]
    required: str = ""
    forbidden: str = ""
    previous: str = ""


CASES = [
    Case("/fix", "She dont know where the keys are.", ("she", "keys"), r"does(n't| not) know"),
    Case("/formal", "hey sam, can you send the revised quote by 3 pm on Thursday?",
         ("Sam", "quote", "3 pm", "Thursday"), forbidden=r"\bhey\b"),
    Case("/shorter", "I am writing to let you know that our meeting will take place on Friday at 10 am.",
         ("our", "meeting", "Friday", "10 am")),
    Case("/fix", "can Maya sends the invoice before noon?", ("Maya", "invoice", "before noon"),
         r"\?$", r"\bsends\b"),
    Case("/formal", "yo Priya, pls upload the draft to Atlas by Monday.", ("Priya", "draft", "Atlas", "Monday"),
         forbidden=r"\b(yo|pls)\b"),
    Case("/shorter", "Just a quick reminder that Nina must not share the link before April 9.",
         ("Nina", "not", "share", "link", "before April 9")),
    Case("/fix", "The 12 boxes costs $48 each.", ("12", "boxes", "$48", "each"), r"\bcost\b"),
    Case("/clarity", "On Tuesday, when you get a chance, send the PDF to Omar.",
         ("Tuesday", "PDF", "Omar"), forbidden="when you get a chance"),
    Case("/friendly", "Send Leo the slides by 4 pm.", ("Leo", "slides", "4 pm"),
         r"\b(please|thanks|thank|could|would|hey|hi)\b"),
    Case("/fix", "I didnt approve PO-718 for $240.", ("I", "PO-718", "$240"), r"did(n't| not) approve"),
    Case("/shorter", "Due to the fact that it is raining, the Berlin tour starts at 9:30 instead of 9:00.",
         ("Berlin", "tour", "9:30", "9:00", "rain")),
    Case("/formal", "hey, don't cancel the 2 pm call with Jo.", ("Jo", "call", "2 pm", "not", "cancel"),
         forbidden=r"\bhey\b"),
    Case("/bullet", "Ava owns design. Ben owns testing. Kim owns release.",
         ("Ava", "design", "Ben", "testing", "Kim", "release"),
         r"^[-*•] .*Ava.*design.*\n+[-*•] .*Ben.*testing.*\n+[-*•] .*Kim.*release.*$"),
    Case("/numbered", "Open Delta. Select Export. Save the CSV.",
         ("Delta", "Export", "CSV"), r"(?m)^1[.)] .+\n+2[.)] .+\n+3[.)] "),
    Case("/subject", "Please review the June budget for Lisbon before Friday.",
         ("June", "budget", "Lisbon", "Friday"), forbidden=r"\n"),
    Case("/fix", "Did Ana recieved the email from ops@example.org?", ("Ana", "ops@example.org"), r"receive\b.*\?$"),
    Case("/shorter", "I wanted to give you an update that build v2.4 passed 18 of 20 tests.",
         ("v2.4", "18", "20", "tests")),
    Case("Make this a polite question.", "Send Noor the report by Wednesday.",
         ("Noor", "report", "Wednesday"), r"\?$"),
    Case("/fix", "José and Zoë was in Zürich on May 8.", ("José", "Zoë", "Zürich", "May 8"), r"\bwere\b"),
    Case("/shorter", "We are planning to open the Oslo office in July.", ("Oslo", "office", "July"),
         previous="We plan to open the Oslo office in June."),
]


HOLDOUT = [
    Case("/formal", "hi Mei, could u check order #872 before noon?", ("Mei", "872", "noon"),
         forbidden=r"\bu\b"),
    Case("/fix", "where is the two tickets for Cairo?", ("two", "tickets", "Cairo"), r"^Where are .+\?$"),
    Case("/shorter", "For your information, our warehouse will remain closed until August 12.",
         ("warehouse", "closed", "August 12")),
    Case("/clarity", "The key, which is blue, is in drawer 7 in room B.", ("blue", "key", "drawer", "7", "room B")),
    Case("/fix", "Ravi have not paid €75 for the monitor.", ("Ravi", "not", "€75", "monitor"), r"\bhas\b"),
    Case("/friendly", "Remind Diego to bring his ID tomorrow.", ("Diego", "ID", "tomorrow"),
         r"\b(please|thanks|thank|could|would|hey|hi)\b"),
    Case("/shorter", "We would like to inform you that Route 16 now runs from Kent to Dover.",
         ("Route 16", "Kent", "Dover")),
    Case("/formal", "yo Lin, send me the Q3 notes when you're free.", ("Lin", "Q3", "notes"),
         forbidden=r"\byo\b"),
    Case("/bullet", "Tea costs $3. Coffee costs $5.", ("Tea", "$3", "Coffee", "$5"),
         r"^[-*•] .*Tea.*\$3.*\n+[-*•] .*Coffee.*\$5.*$"),
    Case("Turn this into a question.", "Zara will attend the Paris summit on Sunday.",
         ("Zara", "Paris", "summit", "Sunday"), r"\?$"),
]


def normalize(text):
    text = text.casefold().replace("’", "'").replace("n't", " not")
    text = re.sub(r"\braining\b", "rain", text)
    return re.sub(r"(\d)\s*([ap])\.?m\b\.?", r"\1 \2m", " ".join(text.split()))


def score(case, output):
    normalized = normalize(output)
    missing = [fact for fact in case.facts
               if not re.search(r"(?<!\w)" + re.escape(normalize(fact)) + r"(?!\w)", normalized)]
    edit = bool(output and output != case.text
                and re.search(case.required, output.replace("’", "'"), re.I)
                and not (case.forbidden and re.search(case.forbidden, output, re.I))
                and not re.search(r"\[[^\]]+\]|^(here(?:'s| is)|rewritten:)", output, re.I)
                and (case.command != "/shorter" or len(output.split()) < len(case.text.split())))
    return {"missing": missing, "edit": edit}


def run(service, case, index):
    start = time.perf_counter()
    stream = service.stream(case.text, case.command, case.previous)
    first = next(stream, "")
    first_at = time.perf_counter()
    output = (first + "".join(stream)).strip()
    end = time.perf_counter()
    return dict(case=index, output=output, **score(case, output),
                first_ms=round((first_at - start) * 1000, 1), total_ms=round((end - start) * 1000, 1))


def evaluate(tier, repeats, cases):
    if not is_model_downloaded(tier):
        raise SystemExit(f"Missing or invalid cached {tier} model. No download attempted.")
    service = LLMService()
    marks = []
    try:
        service.load(lambda _: marks.append(time.perf_counter()), tier=tier)
        ready = time.perf_counter()
        rows = [run(service, case, i) for _ in range(repeats) for i, case in enumerate(cases, 1)]
        peak = psutil.Process().memory_info().peak_wset
    finally:
        service.unload()
    return dict(model=MODELS[tier].filename, repeats=repeats, count=len(rows),
                facts_pass=sum(not r["missing"] for r in rows),
                edit_pass=sum(r["edit"] for r in rows),
                both_pass=sum(r["edit"] and not r["missing"] for r in rows),
                load_ms=round((marks[1] - marks[0]) * 1000, 1),
                warmup_ms=round((ready - marks[1]) * 1000, 1),
                first_ms=round(statistics.median(r["first_ms"] for r in rows), 1),
                total_ms=round(statistics.median(r["total_ms"] for r in rows), 1),
                peak_mib=round(peak / 1024**2, 1), runs=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tier", choices=MODELS, default="fast")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--holdout", action="store_true", help="Use the separate ten-case check")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("Use at least one repeat")
    report = evaluate(args.tier, args.repeats, HOLDOUT if args.holdout else CASES)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print({k: v for k, v in report.items() if k != "runs"})
