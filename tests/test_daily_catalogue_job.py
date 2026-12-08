"""Website orchestration only, exact existing receiver/inspection boundaries."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_delivery_candidate import fixture

from tools.daily_catalogue_job import exclusive, run_once


class CatalogueJobTests(unittest.TestCase):
    def test_version_replay_and_failed_build_preserve_previous(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            current = [
                {
                    "payload_sha256": "a" * 64,
                    "export_id": "exp_1",
                    "source_run": "completed-import-1",
                    "evaluated_at": "2026-12-06T05:15:00+00:00",
                    "delivery_revision": 1,
                    "revision": 3,
                }
            ]
            calls = []

            catalogue = root / "verified-catalogue.json"
            catalogue.write_text(
                json.dumps(
                    {
                        "locales": {
                            "nb": {
                                "products": [
                                    {
                                        "identity": {
                                            "namespace": "fixture",
                                            "local_slug": slug,
                                        }
                                    }
                                    for slug in ("old", "new")
                                ]
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )

            def receive(*a, **k):
                return catalogue, current[0]

            def receiver(path, out):
                calls.append("build")
                out.mkdir()
                fixture(out)
                (out / "p/fixture").mkdir()
                for slug in ("old", "new"):
                    (out / "p" / slug).rename(out / "p/fixture" / slug)
                for file in out.rglob("*"):
                    if file.is_file() and file.suffix in (".html", ".json"):
                        text = file.read_text(encoding="utf-8")
                        for slug in ("old", "new"):
                            text = text.replace(
                                "/p/" + slug + "/", "/p/fixture/" + slug + "/"
                            )
                        file.write_text(text, encoding="utf-8")

            args = {
                "root": root / "job",
                "receiver": receiver,
                "receive_catalogue": receive,
            }
            first = run_once(**args)
            self.assertFalse(first["published"])
            self.assertEqual(run_once(**args)["status"], "unchanged")
            self.assertEqual(calls.count("build"), 1)
            before = (root / "job/candidate.json").read_bytes()
            current[0] = current[0] | {
                "payload_sha256": "b" * 64,
                "export_id": "exp_2",
                "delivery_revision": 2,
            }

            def failed(*args):
                raise ValueError("synthetic receiver failure")

            with self.assertRaises(ValueError):
                run_once(**(args | {"receiver": failed}))
            self.assertEqual((root / "job/candidate.json").read_bytes(), before)
            final = run_once(**args)
            self.assertEqual(final["payload_sha256"], "b" * 64)
            self.assertTrue((root / "job" / first["site"]).is_dir())

    def test_overlap_is_refused(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            exclusive(Path(tmp)),
            self.assertRaises(ValueError),
            exclusive(Path(tmp)),
        ):
            pass

    def test_wrong_product_routes_do_not_finish_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalogue = root / "catalogue.json"
            catalogue.write_text(
                json.dumps(
                    {
                        "locales": {
                            "nb": {
                                "products": [
                                    {
                                        "identity": {
                                            "namespace": "fixture",
                                            "local_slug": "not-in-output",
                                        }
                                    }
                                ]
                            }
                        }
                    }
                )
            )
            metadata = {
                "payload_sha256": "a" * 64,
                "export_id": "exp_fixture",
                "source_run": "fixture",
                "evaluated_at": "2026-12-07T05:15:00+00:00",
                "delivery_revision": 1,
                "revision": 3,
            }

            def receiver(path, out):
                out.mkdir()
                fixture(out)

            with self.assertRaisesRegex(ValueError, "product_routes_changed"):
                run_once(
                    root=root / "job",
                    receiver=receiver,
                    receive_catalogue=lambda: (catalogue, metadata),
                )
            self.assertFalse((root / "job/candidate.json").exists())

    def test_fresh_cloud_root_reuses_public_receipt_without_renderer(self):
        from tools.daily_catalogue_job import publication_receipt

        with tempfile.TemporaryDirectory() as tmp:
            meta = {
                "export_id": "exp_fixture",
                "revision": 1,
                "delivery_revision": 2,
                "source_run": "completed-source",
                "payload_sha256": "a" * 64,
                "evaluated_at": "2026-12-07T05:15:00+00:00",
            }

            def never(*args):
                raise AssertionError("must not rebuild published version")

            result = run_once(
                root=Path(tmp) / "fresh-runner",
                receiver=never,
                receive_catalogue=lambda: (Path(tmp) / "verified.json", meta),
                published_receipt=lambda: publication_receipt(meta),
            )
            self.assertEqual(result["status"], "already_published")
            self.assertTrue(result["existing_publication_verified"])
            self.assertFalse(result["published"])

    def test_older_catalogue_does_not_replace_newer_publication(self):
        from tools.daily_catalogue_job import publication_receipt

        with tempfile.TemporaryDirectory() as tmp:
            meta = {
                "export_id": "exp_fixture",
                "revision": 1,
                "delivery_revision": 2,
                "source_run": "completed-source",
                "payload_sha256": "a" * 64,
                "evaluated_at": "2026-12-07T05:15:00+00:00",
            }
            newer = publication_receipt(meta | {"delivery_revision": 3})
            with self.assertRaisesRegex(ValueError, "older_than_publication"):
                run_once(
                    root=Path(tmp),
                    receiver=lambda *a: None,
                    receive_catalogue=lambda: (Path(tmp) / "verified.json", meta),
                    published_receipt=lambda: newer,
                )

    def test_served_receipt_is_bounded_and_get_only(self):
        import io

        from tools.daily_catalogue_job import publication_receipt, read_served_receipt

        meta = {
            "export_id": "exp_fixture",
            "revision": 1,
            "delivery_revision": 2,
            "source_run": "completed-source",
            "payload_sha256": "a" * 64,
            "evaluated_at": "2026-12-07T05:15:00+00:00",
        }
        expected = publication_receipt(meta)

        class Opener:
            def open(self, request, timeout):
                self_request = request
                assert (
                    self_request.full_url
                    == "https://sjekkpris.no/catalogue-version.json"
                )
                assert not self_request.has_header("Authorization") and timeout == 30
                assert self_request.get_method() == "GET"
                assert self_request.get_header("User-agent") == (
                    "SjekkPris-Catalogue-Receipt/1.0 (+https://sjekkpris.no/)"
                )
                assert self_request.get_header("Cache-control") == "no-cache"
                response = io.BytesIO(json.dumps(expected).encode())
                response.status = 200
                return response

        self.assertEqual(read_served_receipt(opener=Opener()), expected)

    def test_source_change_during_build_is_not_committed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            meta = {
                "export_id": "exp_fixture",
                "revision": 1,
                "delivery_revision": 2,
                "source_run": "completed-source",
                "payload_sha256": "a" * 64,
                "evaluated_at": "2026-12-07T05:15:00+00:00",
            }
            readings = iter(
                [meta, meta | {"source_run": "new-import", "export_id": "exp_next"}]
            )

            def receiver(path, out):
                out.mkdir()
                fixture(out)

            with self.assertRaisesRegex(ValueError, "source_changed_during_build"):
                run_once(
                    root=root / "job",
                    receiver=receiver,
                    receive_catalogue=lambda: (root / "input.json", next(readings)),
                )
            self.assertFalse((root / "job/candidate.json").exists())
            self.assertFalse((root / "job/site-exp_fixture").exists())

    def test_served_receipt_404_is_initial_but_denials_are_not_retried(self):
        from urllib.error import HTTPError

        from tools.daily_catalogue_job import read_served_receipt

        class Opener:
            calls = 0

            def open(self, request, timeout):
                self.calls += 1
                raise HTTPError(request.full_url, self.status, "synthetic", {}, None)

        opener = Opener()
        opener.status = 404
        self.assertIsNone(read_served_receipt(opener=opener))
        self.assertEqual(opener.calls, 1)
        for status in (302, 403):
            with self.subTest(status=status):
                opener = Opener()
                opener.status = status
                with self.assertRaisesRegex(ValueError, "receipt_unavailable"):
                    read_served_receipt(opener=opener)
                self.assertEqual(opener.calls, 1)
