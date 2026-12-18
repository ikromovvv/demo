import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from .blind_review import make_packet, summarize


class BlindReviewTests(TestCase):
    def setUp(self):
        self.dataset = [
            {
                "id": "source-en", "language": "en", "model": "synthetic/a",
                "answer": "You won 19 opening duels.", "evidence": '{"won":8}',
                "provider_latency_ms": 0, "expert_acceptable": True,
            },
            {
                "id": "source-uz", "language": "uz", "model": "synthetic/b",
                "answer": "Siz 3 ta raund yutdingiz.", "evidence": '{"wins":3}',
            },
        ]
        self.packet, self.index = make_packet(self.dataset)
        self.item = next(item for item in self.packet if item["language"] == "en")
        self.vote = {key: self.item[key] for key in ("id", "digest")} | {
            "acceptable": False, "unsupported_number": True, "accusation": False,
        }

    def review(self, vote, name="reviewer-a"):
        return {"reviewer": name, "judgments": [vote]}

    def test_packet_hides_source_ids_model_measurements_and_prior_labels(self):
        for item in self.packet:
            self.assertEqual(set(item), {"id", "digest", "language", "answer", "evidence"})
            self.assertRegex(item["id"], r"^[0-9a-f]{32}$")
            self.assertRegex(item["digest"], r"^[0-9a-f]{64}$")
        self.assertEqual(len({item["id"] for item in self.packet}), 2)

    def test_coverage_partial_reviews_and_disagreement_use_independent_votes_only(self):
        reviews = [
            self.review(self.vote),
            self.review({**self.vote, "acceptable": True, "unsupported_number": False}, "reviewer-b"),
        ]
        summary = summarize(self.dataset, self.index, reviews)
        en = summary["groups"]["en"]["synthetic/a"]
        self.assertEqual((en["coverage"], en["reviewed_cases"], en["judgments"]), (1, 1, 2))
        self.assertEqual(en["accepted_judgments"], 1)
        self.assertEqual(en["cases_with_multiple_reviewers"], 1)
        self.assertEqual(en["reviewer_disagreements"], {"unsupported_number": 1, "accusation": 0, "acceptable": 1})
        self.assertEqual(en["automated_check_disagreements"], {"unsupported_number": 1, "accusation": 0})
        self.assertEqual(en["median_provider_latency_ms"], 0)
        self.assertIsNone(en["median_billed_usd"])

        uz = summary["groups"]["uz"]["synthetic/b"]
        self.assertEqual((uz["coverage"], uz["missing_cases"], uz["judgments"]), (0, 1, 0))
        self.assertIsNone(uz["accepted_judgments"])
        self.assertIsNone(uz["median_provider_latency_ms"])
        self.assertNotIn(self.item["id"], json.dumps(summary))
        self.assertNotIn(self.item["digest"], json.dumps(summary))
        self.assertNotIn(self.dataset[0]["answer"], json.dumps(summary))
        self.assertNotIn(self.dataset[0]["id"], json.dumps(summary))

    def test_rejects_duplicate_stale_unknown_and_invalid_judgments(self):
        review = self.review(self.vote)
        for reviews, message in (
            ([review, review], "Duplicate reviewer"),
            ([{**review, "judgments": [self.vote] * 2}], "Duplicate judgment"),
            ([self.review({**self.vote, "digest": "0" * 64})], "digest does not match"),
            ([self.review({**self.vote, "id": "0" * 32})], "unknown case"),
            ([self.review({**self.vote, "acceptable": 1})], "Boolean rubric"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                summarize(self.dataset, self.index, reviews)
        with self.assertRaisesRegex(ValueError, "coverage is incomplete"):
            summarize(self.dataset, self.index, [review], require_complete=True)

    def test_rejects_modified_answer_evidence_or_model_after_export(self):
        for key, value in (("answer", "Updated"), ("evidence", "Updated"), ("model", "other")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "Stale case"):
                summarize([{**self.dataset[0], key: value}, self.dataset[1]], self.index, [])

    def test_comparable_reviews_require_every_language_and_two_votes(self):
        dataset = [dict(self.dataset[0], id=language, language=language)
                   for language in ("en", "uz", "ru", "tr", "es", "pt", "de", "fr")]
        packet, index = make_packet(dataset)
        judgments = [dict(self.vote, id=item["id"], digest=item["digest"]) for item in packet]
        first = {"reviewer": "reviewer-a", "judgments": judgments}
        second = {"reviewer": "reviewer-b", "judgments": judgments[:-1]}
        with self.assertRaisesRegex(ValueError, "two reviewers"):
            summarize(dataset, index, [first, second], require_comparable_reviews=True)
        second["judgments"] = judgments
        summary = summarize(dataset, index, [first, second], require_comparable_reviews=True)
        self.assertEqual(len(summary["groups"]), 8)
        self.assertTrue(all(group["synthetic/a"]["cases_with_multiple_reviewers"] == 1
                            for group in summary["groups"].values()))

        mixed_models = [*dataset[:-1], {**dataset[-1], "model": "synthetic/b"}]
        _, mixed_index = make_packet(mixed_models)
        with self.assertRaisesRegex(ValueError, "all supported languages for each model"):
            summarize(mixed_models, mixed_index, [], require_comparable_reviews=True)

    def test_rejects_missing_or_duplicated_cases(self):
        with self.assertRaisesRegex(ValueError, "Missing case"):
            summarize(self.dataset, self.index[:1], [])
        with self.assertRaisesRegex(ValueError, "Duplicate case"):
            summarize(self.dataset, self.index + self.index[:1], [])
        with self.assertRaisesRegex(ValueError, "Duplicate source case"):
            make_packet(self.dataset + self.dataset[:1])

    def test_cli_exports_and_joins_local_files(self):
        with TemporaryDirectory() as folder:
            dataset = Path(folder) / "dataset.json"
            dataset.write_text(json.dumps(self.dataset), encoding="utf-8")
            index = Path(folder) / "index.json"
            review = Path(folder) / "review.json"

            command = [sys.executable, "-m", "aigw.blind_review"]
            export = subprocess.run(
                [*command, "export", str(dataset), "--index", str(index)],
                capture_output=True, text=True, check=True,
            )
            packet = json.loads(export.stdout)
            item = next(item for item in packet if item["language"] == "en")
            review.write_text(json.dumps(self.review({
                **self.vote, "id": item["id"], "digest": item["digest"],
            })), encoding="utf-8")
            report = subprocess.run(
                [*command, "summarize", str(dataset), str(review), "--index", str(index)],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(report.stdout)["groups"]["en"]["synthetic/a"]["judgments"], 1)
            original = index.read_bytes()
            repeat = subprocess.run(
                [*command, "export", str(dataset), "--index", str(index)],
                capture_output=True, text=True,
            )
            self.assertEqual(repeat.returncode, 2)
            self.assertEqual(index.read_bytes(), original)

    def test_cli_rejects_duplicate_keys_and_hides_invalid_input_details(self):
        with TemporaryDirectory() as folder:
            dataset = Path(folder) / "private-cases.json"
            index = Path(folder) / "private-index.json"
            for payload, expected in (
                (b'[{"secret-case":1,"secret-case":2}]', "Duplicate JSON object key"),
                (b'[{"secret-case":NaN}]', "JSON requires finite numbers"),
                (b'[{"secret-case":\xff}]', "UnicodeDecodeError"),
                (b'[{"secret-case":', "JSONDecodeError"),
            ):
                with self.subTest(expected=expected):
                    dataset.write_bytes(payload)
                    response = subprocess.run(
                        [sys.executable, "-m", "aigw.blind_review", "export", str(dataset), "--index", str(index)],
                        capture_output=True, text=True,
                    )
                    self.assertEqual(response.returncode, 2)
                    self.assertIn(expected, response.stderr)
                    self.assertNotIn("secret-case", response.stderr)
                    self.assertNotIn(str(dataset), response.stderr)
                    self.assertEqual(response.stdout, "")
                    self.assertFalse(index.exists())
