import tempfile
import unittest
from pathlib import Path

from benchmark.case_loader import (
    CaseLoadError,
    load_case,
    load_cases,
)


class CaseLoaderTests(unittest.TestCase):
    def test_loads_all_eight_starter_cases(self):
        cases = load_cases(Path("cases"))

        self.assertEqual(len(cases), 8)
        self.assertEqual(cases[0].case_id, "01")
        self.assertEqual(cases[-1].case_id, "08")

    def test_loads_case_with_deployment_evidence(self):
        case = load_case(Path("cases") / "04")

        self.assertIsNotNone(case.evidence)
        self.assertIn("inventory-204", case.evidence)

    def test_case_without_evidence_is_supported(self):
        case = load_case(Path("cases") / "01")

        self.assertIsNone(case.evidence)

    def test_missing_required_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            case_dir = Path(temp) / "01"
            case_dir.mkdir()

            (case_dir / "title.txt").write_text(
                "Test case",
                encoding="utf-8",
            )
            (case_dir / "body.md").write_text(
                "Test description",
                encoding="utf-8",
            )

            with self.assertRaises(CaseLoadError):
                load_case(case_dir)

    def test_review_input_preserves_case_evidence(self):
        case = load_case(Path("cases") / "04")

        review_input = case.to_review_input(
            base_commit="base-test",
            head_commit="head-test",
            context_label="deployment-snapshot",
        )

        self.assertEqual(review_input.case_id, "04")
        self.assertEqual(review_input.context_label, "deployment-snapshot")
        self.assertEqual(review_input.evidence, case.evidence)


if __name__ == "__main__":
    unittest.main()
