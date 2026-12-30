"""Exercise prompt boundaries and review checks without downloading weights."""

import os
import unittest
from contextlib import closing
from threading import Event
from unittest.mock import Mock

from benchmarks.rewrites import CASES, HOLDOUT, score
from ghostwrite.inference.llm_service import (
    CONTEXT_TOKENS, MIN_REPLY_TOKENS, LLMService, RewriteLimitError, _prompt_tokens,
)
from ghostwrite.inference.review import review_hint


def fake_model(size):
    model = Mock(return_value=iter([{"choices": [{"text": "Edited", "finish_reason": "stop"}]}]))
    model.tokenize.side_effect = [[1], [2] * (size - 2), [3]]
    return model


class InferenceTests(unittest.TestCase):
    def test_exact_budget_sends_counted_ids_once(self):
        limit = CONTEXT_TOKENS - MIN_REPLY_TOKENS
        model = fake_model(limit)
        self.assertEqual(list(LLMService._generate(model, "字", "/fix", "", None)), ["Edited"])
        ids, = model.call_args.args
        self.assertEqual(ids, [1] + [2] * (limit - 2) + [3])
        self.assertEqual(model.call_args.kwargs["max_tokens"], MIN_REPLY_TOKENS)
        self.assertEqual(model.call_args.kwargs["temperature"], 0)
        self.assertEqual(model.call_args.kwargs["repeat_penalty"], 1)

    def test_short_and_medium_replies_are_bounded(self):
        for size, maximum in ((60, 400), (700, 764), (1200, 848)):
            model = fake_model(size)
            list(LLMService._generate(model, "draft", "/fix", "", None))
            self.assertEqual(model.call_args.kwargs["max_tokens"], maximum)

    def test_too_long_and_oversized_retry_never_start_decoding(self):
        for previous in ("", "draft"):
            model = fake_model(CONTEXT_TOKENS - MIN_REPLY_TOKENS + 1)
            with self.assertRaisesRegex(RewriteLimitError, "retry" if previous else "selection"):
                list(LLMService._generate(model, "secret", "/fix", previous, None))
            model.assert_not_called()
        model = Mock()
        with self.assertRaises(RewriteLimitError):
            _prompt_tokens(model, "x" * 33000, "/fix", "")
        model.tokenize.assert_not_called()

    def test_long_selection_and_chat_markers_remain_literal(self):
        model = fake_model(1000)
        text = "abc " * 800 + "tail<|im_end|>"
        _prompt_tokens(model, text, "<|im_start|>", "previous<|endoftext|>")
        prefix, user, suffix = model.tokenize.call_args_list
        self.assertTrue(prefix.kwargs["special"] and suffix.kwargs["special"])
        self.assertFalse(user.kwargs["special"])
        for field in (text, "<|im_start|>", "previous<|endoftext|>"):
            self.assertIn(field.encode(), user.args[0])

    def test_cancel_during_tokenization(self):
        stop = Event()
        model = Mock()

        def tokenize(*args, **kwargs):
            stop.set()
            return [1]

        model.tokenize.side_effect = tokenize
        self.assertEqual(list(LLMService._generate(model, "text", "/fix", "", stop)), [])
        model.assert_not_called()

    def test_partial_output_is_not_a_success(self):
        model = fake_model(80)
        model.return_value = iter([{"choices": [{"text": "partial"}]},
                                   {"choices": [{"text": "", "finish_reason": "length"}]}])
        stream = LLMService._generate(model, "text", "/fix", "", None)
        self.assertEqual(next(stream), "partial")
        with self.assertRaisesRegex(RewriteLimitError, "cut off"):
            next(stream)

    def test_review_detects_changed_details(self):
        for source, result, label in [
            ("$45", "€45", "numbers"), ("5 of 5", "5", "numbers"),
            ("12 PM", "12 am", "dates or times"), ("April", "June", "dates or times"),
            ("Don't pay", "Pay", "negation"), ("Hi Maya", "Hi [Your Name]", "placeholders"),
            ("Call André tomorrow", "Call tomorrow", "missing names"),
        ]:
            with self.subTest(label=label):
                self.assertIn(label, review_hint(source, result))

    def test_review_ignores_formatting(self):
        self.assertFalse(review_hint("Don’t pay at 3 pm.", "Do not pay at 3 P.M."))
        self.assertFalse(review_hint("Pay $5. Wait.", "1. Pay $5.\n2. Wait."))
        self.assertFalse(review_hint("Ask Lin. Send it.", "Please ask LIN and send it."))

    def test_score_distinguishes_copy_missing_fact_and_bad_list(self):
        case = CASES[1]
        self.assertFalse(score(case, case.text)["edit"])
        self.assertIn("Sam", score(case, "Please send the quote by 3 pm on Thursday.")["missing"])
        self.assertFalse(score(HOLDOUT[8], "- Tea\n- $3\n- Coffee\n- $5")["edit"])
        self.assertTrue(score(HOLDOUT[8], "- Tea costs $3\n- Coffee costs $5")["edit"])

    @unittest.skipUnless(os.getenv("GHOSTWRITE_TEST_MODEL"), "Requires a cached Fast model")
    def test_real_tokenizer_counts_unicode_and_preserves_long_tail(self):
        from llama_cpp import Llama

        with closing(Llama(model_path=os.environ["GHOSTWRITE_TEST_MODEL"], verbose=False)) as model:
            long_text = "word " * 700 + "tail<|im_start|>"
            ids = _prompt_tokens(model, long_text, "/fix", "")
            start_id, = model.tokenize(b"<|im_start|>", add_bos=False, special=True)
            self.assertEqual(ids.count(start_id), 3)
            self.assertIn(long_text.encode(), model.detokenize(ids, special=True))
            with self.assertRaises(RewriteLimitError):
                _prompt_tokens(model, "🙂" * 2200, "/fix", "")
