import unittest

from benchmark.comparison import (
    compare_findings,
    normalize_message,
)


def finding(
    finding_id,
    file_path,
    message,
    severity="high",
    line=10,
):
    return {
        "finding_id": finding_id,
        "attempt_id": "attempt-" + finding_id,
        "file_path": file_path,
        "message": message,
        "severity": severity,
        "line": line,
        "confidence": 0.9,
        "rule_id": None,
    }


class ComparisonTests(unittest.TestCase):
    def test_normalizes_message(self):
        self.assertEqual(
            normalize_message("  Missing `await` in Async Call! "),
            "missing await in async call",
        )

    def test_identifies_shared_findings(self):
        openai = [finding("o1", "src/app.py", "Missing await in async call")]
        gemini = [finding("g1", "src/app.py", "Missing await in async call")]

        result = compare_findings(
            {
                "openai": openai,
                "gemini": gemini,
            }
        )

        self.assertEqual(result["summary"]["shared_count"], 1)
        self.assertEqual(result["summary"]["unique_counts"]["openai"], 0)
        self.assertEqual(result["summary"]["unique_counts"]["gemini"], 0)

    def test_identifies_provider_specific_findings(self):
        openai = [finding("o1", "src/app.py", "Missing await")]
        gemini = [finding("g1", "src/db.py", "Missing transaction rollback")]

        result = compare_findings(
            {
                "openai": openai,
                "gemini": gemini,
            }
        )

        self.assertEqual(result["summary"]["shared_count"], 0)
        self.assertEqual(result["summary"]["unique_counts"]["openai"], 1)
        self.assertEqual(result["summary"]["unique_counts"]["gemini"], 1)

    def test_preserves_original_finding_ids(self):
        result = compare_findings(
            {
                "openai": [finding("o1", "src/app.py", "Missing await")],
                "gemini": [finding("g1", "src/app.py", "Missing await")],
            }
        )

        shared = result["shared_findings"][0]

        self.assertEqual(
            shared["providers"]["openai"][0]["finding_id"],
            "o1",
        )
        self.assertEqual(
            shared["providers"]["gemini"][0]["finding_id"],
            "g1",
        )

    def test_requires_two_providers(self):
        with self.assertRaises(ValueError):
            compare_findings(
                {
                    "openai": [],
                }
            )


if __name__ == "__main__":
    unittest.main()
