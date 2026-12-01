import unittest

from benchmark.models import ReviewInput
from benchmark.snapshots import (
    build_input_snapshot,
    calculate_snapshot_hash,
    serialize_snapshot,
    verify_snapshot,
)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.review_input = ReviewInput(
            case_id="04",
            title="Retire the legacy delivery column",
            body="Remove the legacy report format column.",
            patch="ALTER TABLE deliveries DROP COLUMN legacy_format;",
            base_commit="base123",
            head_commit="head456",
            context_label="deployment-evidence",
            evidence="Worker workers-17 still reads legacy_format.",
        )

    def test_snapshot_preserves_all_review_inputs(self):
        snapshot = build_input_snapshot(self.review_input)

        self.assertEqual(snapshot["case_id"], "04")
        self.assertEqual(snapshot["title"], self.review_input.title)
        self.assertEqual(snapshot["body"], self.review_input.body)
        self.assertEqual(snapshot["patch"], self.review_input.patch)
        self.assertEqual(snapshot["evidence"], self.review_input.evidence)
        self.assertEqual(snapshot["base_commit"], "base123")
        self.assertEqual(snapshot["head_commit"], "head456")
        self.assertEqual(snapshot["context_label"], "deployment-evidence")

    def test_snapshot_preserves_exact_rendered_prompt(self):
        snapshot = build_input_snapshot(self.review_input)

        self.assertIn(self.review_input.patch, snapshot["rendered_prompt"])
        self.assertIn(self.review_input.evidence, snapshot["rendered_prompt"])
        self.assertIn("Retire the legacy delivery column", snapshot["rendered_prompt"])

    def test_snapshot_serialization_is_deterministic(self):
        first = build_input_snapshot(self.review_input)
        second = build_input_snapshot(self.review_input)

        self.assertEqual(
            serialize_snapshot(first),
            serialize_snapshot(second),
        )

    def test_snapshot_hash_verification(self):
        snapshot = build_input_snapshot(self.review_input)
        serialized = serialize_snapshot(snapshot)

        digest = calculate_snapshot_hash(serialized)

        self.assertEqual(len(digest), 64)
        self.assertTrue(verify_snapshot(serialized, digest))

    def test_modified_snapshot_fails_hash_verification(self):
        snapshot = build_input_snapshot(self.review_input)
        serialized = serialize_snapshot(snapshot)

        digest = calculate_snapshot_hash(serialized)

        modified = serialized.replace(
            "base123",
            "changed123",
        )

        self.assertFalse(verify_snapshot(modified, digest))


if __name__ == "__main__":
    unittest.main()
