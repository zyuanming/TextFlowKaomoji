import importlib.util
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path


SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

PACK_SPEC = importlib.util.spec_from_file_location(
    "build_kaomoji_pack",
    SCRIPTS / "build_kaomoji_pack.py",
)
assert PACK_SPEC and PACK_SPEC.loader
pack = importlib.util.module_from_spec(PACK_SPEC)
PACK_SPEC.loader.exec_module(pack)
sys.modules["build_kaomoji_pack"] = pack

AUGMENT_SPEC = importlib.util.spec_from_file_location(
    "augment_catalog_pinyin",
    SCRIPTS / "augment_catalog_pinyin.py",
)
assert AUGMENT_SPEC and AUGMENT_SPEC.loader
augment = importlib.util.module_from_spec(AUGMENT_SPEC)
AUGMENT_SPEC.loader.exec_module(augment)


class CatalogPinyinTests(unittest.TestCase):
    def test_augment_adds_full_pinyin_and_initials_to_search_blob(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pack.sqlite3"
            pack.build_database([
                {
                    "source_id": "1",
                    "text": "(^_^)",
                    "category_id": "kaomoji.happy",
                    "keywords": ["开心"],
                    "score": 1,
                }
            ], path)

            self.assertEqual(augment.augment(path), 1)

            database = sqlite3.connect(path)
            terms = json.loads(database.execute(
                "SELECT search_terms FROM items WHERE id='kaomojis.jp:1'"
            ).fetchone()[0])
            search_blob = database.execute(
                "SELECT search_blob FROM items WHERE id='kaomojis.jp:1'"
            ).fetchone()[0]
            index_version = database.execute(
                "SELECT value FROM metadata WHERE key='pinyinIndexVersion'"
            ).fetchone()[0]
            database.close()

        self.assertIn("kaixin", terms)
        self.assertIn("kx", terms)
        self.assertIn("kaixin", search_blob.splitlines())
        self.assertIn("kx", search_blob.splitlines())
        self.assertEqual(index_version, augment.PINYIN_INDEX_VERSION)


if __name__ == "__main__":
    unittest.main()
