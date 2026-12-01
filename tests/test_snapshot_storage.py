import json
import sqlite3
import unittest

from benchmark.models import (
    AttemptStatus,
    BenchmarkRun,
    ReviewAttempt,
)
from benchmark.storage import (
    connect,
    create_attempt,
    create_run,
    get_attempt,
    initialize_schema,
)


class SnapshotStorageTests(unittest.TestCase):
    def setUp(self):
        self.db = connect(":memory:")
        initialize_schema(self.db)

        self.run = BenchmarkRun(
            run_id="run-snapshot-test",
            name="Snapshot storage test",
            created_at="2026-11-30T08:00:00+00:00",
        )
        create_run(self.db, self.run)

        self.attempt = ReviewAttempt(
            attempt_id="attempt-snapshot-test",
            run_id=self.run.run_id,
            provider="groq",
            case_id="04",
            base_commit="base-v1",
            head_commit="head-v1",
            context_label="test-evidence",
            repeat_number=1,
            status=AttemptStatus.PENDING,
            settings={"temperature": 0},
        )

        self.snapshot = {
            "snapshot_version": "1.0",
            "case_id": "04",
            "title": "Retire legacy delivery column",
            "rendered_prompt": "Review this patch and evidence.",
        }
        self.snapshot_json = json.dumps(
            self.snapshot,
            sort_keys=True,
            separators=(",", ":"),
        )
        self.snapshot_hash = "a" * 64

    def tearDown(self):
        self.db.close()

    def test_snapshot_round_trip(self):
        create_attempt(
            self.db,
            self.attempt,
            self.snapshot_json,
            self.snapshot_hash,
        )

        stored = get_attempt(self.db, self.attempt.attempt_id)

        self.assertEqual(stored["input_snapshot"], self.snapshot)
        self.assertEqual(
            stored["input_snapshot_sha256"],
            self.snapshot_hash,
        )

    def test_attempt_without_snapshot_remains_supported(self):
        create_attempt(self.db, self.attempt)

        stored = get_attempt(self.db, self.attempt.attempt_id)

        self.assertIsNone(stored["input_snapshot"])
        self.assertIsNone(stored["input_snapshot_sha256"])

    def test_snapshot_cannot_be_modified(self):
        create_attempt(
            self.db,
            self.attempt,
            self.snapshot_json,
            self.snapshot_hash,
        )

        with self.assertRaisesRegex(
            sqlite3.IntegrityError,
            "input snapshot is immutable",
        ):
            self.db.execute(
                """
                UPDATE review_attempts
                SET input_snapshot_json = ?
                WHERE attempt_id = ?
                """,
                ('{"modified":true}', self.attempt.attempt_id),
            )

    def test_snapshot_hash_cannot_be_modified(self):
        create_attempt(
            self.db,
            self.attempt,
            self.snapshot_json,
            self.snapshot_hash,
        )

        with self.assertRaisesRegex(
            sqlite3.IntegrityError,
            "input snapshot is immutable",
        ):
            self.db.execute(
                """
                UPDATE review_attempts
                SET input_snapshot_sha256 = ?
                WHERE attempt_id = ?
                """,
                ("b" * 64, self.attempt.attempt_id),
            )

    def test_snapshot_fields_must_be_supplied_together(self):
        with self.assertRaisesRegex(ValueError, "must either both"):
            create_attempt(
                self.db,
                self.attempt,
                self.snapshot_json,
                None,
            )

    def test_existing_database_gets_snapshot_columns(self):
        legacy_db = sqlite3.connect(":memory:")
        legacy_db.row_factory = sqlite3.Row

        legacy_db.executescript(
            """
            CREATE TABLE benchmark_runs (
                run_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL,
                protocol_version TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE review_attempts (
                attempt_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                case_id TEXT NOT NULL,
                base_commit TEXT NOT NULL,
                head_commit TEXT NOT NULL,
                context_label TEXT NOT NULL,
                repeat_number INTEGER NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT,
                model TEXT,
                settings_json TEXT NOT NULL,
                raw_review_json TEXT,
                error_message TEXT
            );

            CREATE TABLE review_findings (
                finding_id TEXT PRIMARY KEY,
                attempt_id TEXT NOT NULL,
                file_path TEXT NOT NULL,
                line INTEGER,
                severity TEXT NOT NULL,
                message TEXT NOT NULL,
                confidence REAL,
                rule_id TEXT
            );
            """
        )

        initialize_schema(legacy_db)

        columns = {
            row["name"]
            for row in legacy_db.execute(
                "PRAGMA table_info(review_attempts)"
            ).fetchall()
        }

        self.assertIn("input_snapshot_json", columns)
        self.assertIn("input_snapshot_sha256", columns)

        legacy_db.close()


if __name__ == "__main__":
    unittest.main()
