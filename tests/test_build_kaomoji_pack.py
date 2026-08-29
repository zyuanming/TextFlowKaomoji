import importlib.util
import io
import json
import sqlite3
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).parents[1] / "scripts" / "build_kaomoji_pack.py"
SPEC = importlib.util.spec_from_file_location("build_kaomoji_pack", SCRIPT)
assert SPEC and SPEC.loader
pack = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pack)


class KaomojiPackTests(unittest.TestCase):
    def test_clean_deduplicates_and_assigns_visible_category(self):
        items = pack.clean_items([
            {
                "id": 1,
                "text": "(T_T)",
                "categories": ["sad"],
                "keywords": ["伤心"],
                "score": 2,
            },
            {
                "id": 2,
                "text": "(T_T)",
                "categories": ["crying"],
                "keywords": ["大哭"],
                "score": 4,
            },
        ])
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["category_id"], "kaomoji.sad")
        self.assertEqual(items[0]["keywords"], ["伤心", "大哭"])
        self.assertEqual(items[0]["score"], 4)

    def test_database_stores_compact_normalized_search_blob(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pack.sqlite3"
            pack.build_database([
                {
                    "source_id": "1",
                    "text": "(^_^)",
                    "category_id": "kaomoji.happy",
                    "keywords": ["好开心"],
                    "score": 1,
                }
            ], path)
            database = sqlite3.connect(path)
            schema_version = database.execute(
                "SELECT value FROM metadata WHERE key='schemaVersion'"
            ).fetchone()[0]
            search_blob = database.execute(
                "SELECT search_blob FROM items WHERE id='kaomojis.jp:1'"
            ).fetchone()[0]
            tables = {
                row[0]
                for row in database.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            database.close()
        self.assertEqual(schema_version, "2")
        self.assertEqual(search_blob, "(^_^)\n好开心\n开心")
        self.assertNotIn("item_ngrams", tables)

    def test_search_blob_keeps_terms_separate(self):
        self.assertEqual(
            pack.search_blob("(^_^)", ["kaix", "ixin"]),
            "(^_^)\nkaix\nixin",
        )
        self.assertNotIn("kaixin", pack.search_blob("(^_^)", ["kaix", "ixin"]))

    def test_deterministic_gzip_is_byte_reproducible(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source"
            first = root / "first.gz"
            second = root / "second.gz"
            source.write_bytes(b"same catalog bytes" * 100)
            pack.deterministic_gzip(source, first)
            pack.deterministic_gzip(source, second)
            self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_fetch_page_honors_retry_after_when_rate_limited(self):
        rate_limit = urllib.error.HTTPError(
            pack.API_URL,
            429,
            "Too Many Requests",
            {"Retry-After": "2"},
            None,
        )
        response = mock.MagicMock()
        response.__enter__.return_value = io.BytesIO(
            json.dumps({"data": [], "pagination": {"total_pages": 1}}).encode()
        )
        with mock.patch.object(
            pack.urllib.request,
            "urlopen",
            side_effect=[rate_limit, response],
        ), mock.patch.object(pack.time, "sleep") as sleep:
            document = pack.fetch_page(1, 100, "zh")

        self.assertEqual(document["data"], [])
        sleep.assert_called_once_with(2.0)


if __name__ == "__main__":
    unittest.main()
