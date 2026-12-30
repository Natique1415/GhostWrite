"""Flag common changes in short edits for human review."""

import re
from collections import Counter

_NUMBERS = re.compile(r"[$€£¥]?\d+(?:[.,:/-]\d+)*%?")
_CALENDAR = re.compile(
    r"\b(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"january|february|march|april|may|june|july|august|september|october|november|december|"
    r"today|tomorrow|yesterday)\b|(?<=\d)\s*[ap]\.?m\b"
)
_NEGATION = re.compile(r"\b(?:not|never|no|cannot|without)\b|n['’]t\b")
_PLACEHOLDER = re.compile(r"\[(?:your|recipient|sender|insert|name|date|company)\b[^\]\n]*\]", re.I)


def _numbers(text):
    # Ignore ordered list markers such as "1. " and "2) ".
    return Counter(_NUMBERS.findall(re.sub(r"(?m)^[ \t]*\d+[.)][ \t]+", "", text)))


def _dates(text):
    return Counter(match.strip().replace(".", "") for match in _CALENDAR.findall(text))


def _missing_name(original, after):
    # Capitalized words inside sentences are possible names. Skip sentence
    # starts, calendar terms and single letters such as the pronoun "I".
    words = set(re.findall(r"\w+", after))
    for word in re.findall(r"(?<=\w)[ \t]+(\w+)", original):
        if len(word) > 1 and word[0].isupper() and word.casefold() not in words:
            if not _CALENDAR.fullmatch(word.casefold()):
                return True
    return False


def review_hint(original: str, result: str) -> str:
    before, after = original.casefold(), result.casefold()
    changes = []
    if _missing_name(original, after):
        changes.append("possible missing names")
    if _numbers(before) != _numbers(after):
        changes.append("numbers")
    if _dates(before) != _dates(after):
        changes.append("dates or times")
    if len(_NEGATION.findall(before)) != len(_NEGATION.findall(after)):
        changes.append("negation")
    if _PLACEHOLDER.search(after) and not _PLACEHOLDER.search(before):
        changes.append("placeholders")
    if changes:
        return "Check " + ", ".join(changes) + " against the original before copying."
    return ""
