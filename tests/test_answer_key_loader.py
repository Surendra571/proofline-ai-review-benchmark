import json
import tempfile
import unittest
from pathlib import Path

from benchmark.answer_key_loader import (
    AnswerKeyError,
    load_answer_key,
    validate_answer_key,
)


class AnswerKeyLoaderTests(unittest.TestCase):
    def setUp(self):
        self.answer_key = {
            "answer_key_version": "1.0",
            "case_id": "04",
            "case_title": "Retire the legacy delivery column",
            "reference_issues": [
                {
                    "issue_id": "CASE-04-001",
                    "title": "Active workers query a dropped database column",
                    "category": "backward_compatibility",
                    "affected_component": "elm workers-17",
                    "affected_file": None,
                    "line_range": None,
                    "expected_severity": "high",
                    "acceptable_severities": ["high", "critical"],
                    "failure_mechanism": "Workers query a dropped column.",
                    "expected_impact": "Affected worker queries fail.",
                    "evidence_refs": ["inventory-204"],
                    "detection_criteria": ["Identifies the dropped column."],
                    "unsupported_claim_traps": ["Claims certain data loss."],
                }
            ],
            "metadata": {
                "reviewer_prompt_access": False,
                "adjudication_required": True,
            },
        }

    def test_valid_answer_key_is_accepted(self):
        result = validate_answer_key(
            self.answer_key,
            expected_case_id="04",
        )

        self.assertEqual(result["case_id"], "04")
        self.assertEqual(
            result["reference_issues"][0]["issue_id"],
            "CASE-04-001",
        )

    def test_wrong_case_id_is_rejected(self):
        with self.assertRaises(AnswerKeyError):
            validate_answer_key(
                self.answer_key,
                expected_case_id="05",
            )

    def test_missing_top_level_field_is_rejected(self):
        invalid = dict(self.answer_key)
        del invalid["case_title"]

        with self.assertRaises(AnswerKeyError):
            validate_answer_key(invalid)

    def test_duplicate_issue_ids_are_rejected(self):
        invalid = dict(self.answer_key)
        duplicate = dict(invalid["reference_issues"][0])
        invalid["reference_issues"] = [
            invalid["reference_issues"][0],
            duplicate,
        ]

        with self.assertRaises(AnswerKeyError):
            validate_answer_key(invalid)

    def test_invalid_severity_is_rejected(self):
        invalid = json.loads(json.dumps(self.answer_key))
        invalid["reference_issues"][0]["expected_severity"] = "urgent"

        with self.assertRaises(AnswerKeyError):
            validate_answer_key(invalid)

    def test_reviewer_prompt_access_must_be_disabled(self):
        invalid = json.loads(json.dumps(self.answer_key))
        invalid["metadata"]["reviewer_prompt_access"] = True

        with self.assertRaises(AnswerKeyError):
            validate_answer_key(invalid)

    def test_adjudication_must_be_required(self):
        invalid = json.loads(json.dumps(self.answer_key))
        invalid["metadata"]["adjudication_required"] = False

        with self.assertRaises(AnswerKeyError):
            validate_answer_key(invalid)

    def test_loads_case_04_from_disk(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "case-04.json"
            path.write_text(
                json.dumps(self.answer_key),
                encoding="utf-8",
            )

            result = load_answer_key(
                path,
                expected_case_id="04",
            )

            self.assertEqual(result["case_id"], "04")

    def test_missing_file_is_rejected(self):
        with self.assertRaises(AnswerKeyError):
            load_answer_key("missing-answer-key.json")

    def test_invalid_json_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "invalid.json"
            path.write_text("{invalid", encoding="utf-8")

            with self.assertRaises(AnswerKeyError):
                load_answer_key(path)

    def test_loads_all_repository_answer_keys(self):
        answer_keys_dir = Path("benchmark/answer_keys")
        expected_cases = ("01", "02", "03", "04", "05", "06")
        for case_id in expected_cases:
            loaded = load_answer_key(
                answer_keys_dir / f"case-{case_id}.json",
                expected_case_id=case_id,
            )
            self.assertEqual(loaded["case_id"], case_id)
            self.assertGreaterEqual(len(loaded["reference_issues"]), 1)


if __name__ == "__main__":
    unittest.main()
