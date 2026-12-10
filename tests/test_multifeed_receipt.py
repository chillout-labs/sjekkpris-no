"""Synthetic source provenance tests; no live catalogue or network access."""
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from tools.daily_catalogue_job import (
    publication_receipt, read_served_receipt, run_once, source_metadata, version_key,
)
from test_delivery_candidate import fixture


def metadata():
    return dict(version="chillout.catalogue-files.v2", export_id="exp_fixture",
                revision=3, delivery_revision=2, payload_sha256="a" * 64,
                evaluated_at="2026-12-10T05:00:00+00:00",
                source_runs={"feed-a": "run-1", "feed-b": "run-2"})


class MultifeedReceiptTests(unittest.TestCase):
    def test_legacy_key_and_receipt_unchanged(self):
        old = metadata()
        del old["source_runs"]
        old.update(version="chillout.catalogue-files.v1", source_run="run-legacy")
        key_fields = {k: old[k] for k in ("export_id", "revision", "delivery_revision",
                                         "source_run", "payload_sha256")}
        expected = hashlib.sha256(json.dumps(key_fields, sort_keys=True,
                                             separators=(",", ":")).encode()).hexdigest()
        self.assertEqual(version_key(old), expected)
        self.assertEqual(publication_receipt(old), {
            "version": "sjekkpris.catalogue-publication.v1",
            "catalogue_version_sha256": expected,
            "payload_sha256": "a" * 64,
            "source_sha256": hashlib.sha256(b"run-legacy").hexdigest(),
            "evaluated_at": old["evaluated_at"], "delivery_revision": 2,
        })

    def test_full_map_binds_version_order_independently_without_public_ids(self):
        meta = metadata()
        reversed_map = dict(reversed(list(meta["source_runs"].items())))
        self.assertEqual(version_key(meta), version_key(meta | {"source_runs": reversed_map}))
        self.assertEqual(source_metadata(meta | {"source_runs": {"feed-a": "run-1"}}),
                         {"source_runs": {"feed-a": "run-1"}})
        expected_source = hashlib.sha256(b'{"feed-a":"run-1","feed-b":"run-2"}').hexdigest()
        receipt = publication_receipt(meta)
        self.assertEqual(receipt["source_sha256"], expected_source)
        self.assertEqual(receipt["version"], "sjekkpris.catalogue-publication.v2")
        for changed in ({"feed-a": "run-3", "feed-b": "run-2"},
                        {"feed-c": "run-1", "feed-b": "run-2"}):
            self.assertNotEqual(version_key(meta), version_key(meta | {"source_runs": changed}))
        for private_value in ("source_runs", "feed-a", "run-1", "exp_fixture"):
            self.assertNotIn(private_value, json.dumps(receipt))

    def test_ambiguous_missing_and_invalid_source_contracts_fail(self):
        meta = metadata()
        invalid = [meta | {"source_run": "fake"}, meta | {"version": "future"},
                   meta | {"version": "chillout.catalogue-files.v1"}]
        invalid += [meta | {"source_runs": value} for value in
                    (None, [], {}, {"a": "one", "b": ""},
                     {"a": "one", 2: "two"}, {"a": "one", "b": 2})]
        for value in invalid:
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "source_metadata_invalid"):
                source_metadata(value)

    def test_reader_accepts_both_receipts_but_rejects_unknown_or_leaking_fields(self):
        for version in ("sjekkpris.catalogue-publication.v1", "sjekkpris.catalogue-publication.v2",
                        "sjekkpris.catalogue-publication.v3"):
            receipt = publication_receipt(metadata()) | {"version": version}
            response = io.BytesIO(json.dumps(receipt).encode())
            response.status = 200
            opener = Mock()
            opener.open.return_value = response
            if version.endswith("v3"):
                with self.assertRaisesRegex(ValueError, "receipt_invalid"):
                    read_served_receipt(opener=opener)
            else:
                self.assertEqual(read_served_receipt(opener=opener), receipt)
            opener.open.assert_called_once()
        response = io.BytesIO(json.dumps(publication_receipt(metadata()) | {"source_runs": {}}).encode())
        response.status = 200
        opener = Mock()
        opener.open.return_value = response
        with self.assertRaisesRegex(ValueError, "receipt_invalid"):
            read_served_receipt(opener=opener)

    def test_build_transition_replay_noop_and_changed_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            catalogue = root / "catalogue.json"
            catalogue.write_text('{"locales":{"nb":{"products":[]}}}')
            meta = metadata()
            current = [meta]
            calls = []

            def render(path, out):
                calls.append("build")
                out.mkdir()
                fixture(out)

            old = dict(meta)
            del old["source_runs"]
            old.update(version="chillout.catalogue-files.v1", source_run="old", delivery_revision=1)
            args = dict(root=root / "job", receiver=render,
                        receive_catalogue=lambda: (catalogue, current[0]),
                        expected_product_routes=lambda payload: {"/p/old/", "/p/new/"},
                        published_receipt=lambda: publication_receipt(old))
            built = run_once(**args)
            self.assertEqual(built["source_runs"], meta["source_runs"])
            self.assertNotIn("source_run", built)
            self.assertEqual(run_once(**args)["status"], "unchanged")
            self.assertEqual(len(calls), 1)
            receipt = json.loads((root / "job" / built["site"] / "catalogue-version.json").read_text())
            self.assertEqual(receipt, publication_receipt(meta))
            noop = run_once(**(args | {"root": root / "fresh", "published_receipt": lambda: receipt}))
            self.assertEqual(noop["status"], "already_published")
            self.assertEqual(noop["source_runs"], meta["source_runs"])
            self.assertEqual(len(calls), 1)
            readings = iter([meta, meta | {"source_runs": {"feed-a": "new-run", "feed-b": "run-2"}}])
            with self.assertRaisesRegex(ValueError, "source_changed_during_build"):
                run_once(**(args | {"root": root / "changed",
                                    "receive_catalogue": lambda: (catalogue, next(readings))}))
            self.assertFalse((root / "changed/candidate.json").exists())
            self.assertTrue((root / "job" / built["site"]).is_dir())
            with self.assertRaisesRegex(ValueError, "older_than_publication"):
                run_once(**(args | {"root": root / "older",
                                    "published_receipt": lambda: receipt | {"delivery_revision": 3}}))
