"""Schema-level response contract from submission-format-spec.md §4.

These tests validate complete, ungraded submissions against the canonical schema. They do
not claim to check question-type or option-ID relationships against a bundle (§8 check 4).
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


SCHEMA_PATH = Path(__file__).resolve().parents[3] / "schemas" / "submission.schema.json"


class TaggedResponseSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(cls.schema)
        cls.validator = Draft202012Validator(cls.schema)

    def submission(self, response: Any) -> dict[str, Any]:
        return {
            "format_version": self.schema["properties"]["format_version"]["const"],
            "assessment_id": "assessment",
            "submission_id": "student-20261208T120000Z",
            "submitter": {"name": "Student", "username": "student"},
            "attempt": 1,
            "submitted_at": "2026-12-08T12:00:00Z",
            "paper": {"commit": "uncommitted", "path": "assessment.json", "sha256": "a" * 64},
            "responses": [{"question_id": "q1", "response": response}],
        }

    def assert_response(self, response: Any, valid: bool) -> None:
        errors = list(self.validator.iter_errors(self.submission(response)))
        self.assertEqual(not errors, valid, [error.message for error in errors])

    def test_all_response_variants_and_unanswered_values(self) -> None:
        cases = [
            {"type": "single_choice", "selected_option_id": "A"},
            {"type": "single_choice", "selected_option_id": None},
            {"type": "multiple_select", "selected_option_ids": ["A", "B"]},
            {"type": "multiple_select", "selected_option_ids": []},
            {"type": "short_answer", "text": "Answer"},
            {"type": "short_answer", "text": "  "},
            {"type": "essay", "text": ""},
            {"type": "essay", "text": "Answer"},
            {"type": "alternative_set", "alternatives": []},
            {"type": "alternative_set", "alternatives": [
                {"question_id": "a", "response": {"type": "single_choice", "selected_option_id": None}},
                {"question_id": "b", "response": {"type": "multiple_select", "selected_option_ids": ["A"]}},
                {"question_id": "c", "response": {"type": "short_answer", "text": "Answer"}},
                {"question_id": "d", "response": {"type": "essay", "text": "Answer"}},
            ]},
        ]
        for response in cases:
            with self.subTest(response=response):
                self.assert_response(response, True)

    def test_omitted_response_is_valid_but_null_response_is_not(self) -> None:
        document = self.submission(None)
        del document["responses"][0]["response"]
        self.assertEqual(list(self.validator.iter_errors(document)), [])
        self.assert_response(None, False)

    def test_reserved_words_are_valid_alternative_ids(self) -> None:
        for name in ("type", "text", "alternatives", "selected_option_id", "selected_option_ids"):
            with self.subTest(alternative_id=name):
                self.assert_response({"type": "alternative_set", "alternatives": [
                    {"question_id": name, "response": {"type": "short_answer", "text": "Answer"}},
                ]}, True)

    def test_rejects_missing_wrong_or_unknown_tags(self) -> None:
        for response in (
            {},
            {"selected_option_id": "A"},
            {"type": "unknown", "text": "Answer"},
            {"type": None, "text": "Answer"},
            {"type": "single_choice", "selected_option_ids": ["A"]},
            {"type": "short_answer", "selected_option_id": "A"},
            {"type": "alternative_set"},
        ):
            with self.subTest(response=response):
                self.assert_response(response, False)

    def test_rejects_extra_fields_for_every_variant(self) -> None:
        for response in (
            {"type": "single_choice", "selected_option_id": "A", "extra": 1},
            {"type": "multiple_select", "selected_option_ids": [], "extra": 1},
            {"type": "short_answer", "text": "", "extra": 1},
            {"type": "essay", "text": "", "extra": 1},
            {"type": "alternative_set", "alternatives": [], "extra": 1},
        ):
            with self.subTest(response=response):
                self.assert_response(response, False)

    def test_rejects_invalid_value_types_and_duplicate_selections(self) -> None:
        for response in (
            {"type": "single_choice", "selected_option_id": ""},
            {"type": "single_choice", "selected_option_id": ["A"]},
            {"type": "multiple_select", "selected_option_ids": None},
            {"type": "multiple_select", "selected_option_ids": ["A", "A"]},
            {"type": "multiple_select", "selected_option_ids": [""]},
            {"type": "multiple_select", "selected_option_ids": [None]},
            {"type": "short_answer", "text": None},
            {"type": "essay", "text": []},
            {"type": "alternative_set", "alternatives": {}},
            {"type": "alternative_set", "alternatives": None},
        ):
            with self.subTest(response=response):
                self.assert_response(response, False)

    def test_rejects_nested_pool_and_malformed_nested_responses(self) -> None:
        for value in (
            None,
            [],
            "answer",
            {},
            {"type": "short_answer"},
            {"type": "unknown", "text": "Answer"},
            {"type": "essay", "text": "Answer", "extra": True},
            {"type": "single_choice", "selected_option_id": 1},
            {"type": "alternative_set", "alternatives": []},
        ):
            with self.subTest(value=value):
                self.assert_response({"type": "alternative_set", "alternatives": [
                    {"question_id": "alt", "response": value},
                ]}, False)

    def test_rejects_malformed_alternative_ids(self) -> None:
        for name in ("", "1alt", "bad id", "bad.id"):
            with self.subTest(alternative_id=name):
                self.assert_response({"type": "alternative_set", "alternatives": [
                    {"question_id": name, "response": {"type": "essay", "text": "Answer"}},
                ]}, False)

    def test_rejects_malformed_alternative_entries(self) -> None:
        leaf = {"type": "essay", "text": "Answer"}
        for entry in (
            None, "alt", [], {},
            {"question_id": "alt"},
            {"response": leaf},
            {"question_id": None, "response": leaf},
            {"question_id": "alt", "response": leaf, "extra": True},
        ):
            with self.subTest(entry=entry):
                self.assert_response({"type": "alternative_set", "alternatives": [entry]}, False)

    def test_duplicate_alternative_ids_are_a_semantic_check(self) -> None:
        self.assert_response({"type": "alternative_set", "alternatives": [
            {"question_id": "alt", "response": {"type": "essay", "text": "First"}},
            {"question_id": "alt", "response": {"type": "essay", "text": "Second"}},
        ]}, True)


if __name__ == "__main__":
    unittest.main()
