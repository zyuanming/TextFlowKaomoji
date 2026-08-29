import base64
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

PACK_SPEC = importlib.util.spec_from_file_location(
    "build_kaomoji_pack", SCRIPTS / "build_kaomoji_pack.py"
)
assert PACK_SPEC and PACK_SPEC.loader
pack = importlib.util.module_from_spec(PACK_SPEC)
PACK_SPEC.loader.exec_module(pack)

VERIFY_SPEC = importlib.util.spec_from_file_location(
    "verify_pack", SCRIPTS / "verify_pack.py"
)
assert VERIFY_SPEC and VERIFY_SPEC.loader
verifier = importlib.util.module_from_spec(VERIFY_SPEC)
VERIFY_SPEC.loader.exec_module(verifier)


class PackVerifierTests(unittest.TestCase):
    def test_verifies_hash_signature_schema_and_count(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "pack.sqlite3"
            compressed = root / "pack.sqlite3.gz"
            private_key = root / "private.pem"
            public_key = root / "public.pem"
            manifest = root / "manifest.json"
            pack.build_database([
                {
                    "source_id": "1",
                    "text": "(^_^)",
                    "category_id": "kaomoji.happy",
                    "keywords": ["开心"],
                    "score": 1,
                }
            ], database)
            pack.deterministic_gzip(database, compressed)
            subprocess.run(
                [pack.OPENSSL, "genpkey", "-algorithm", "ED25519", "-out", private_key],
                check=True,
            )
            subprocess.run(
                [pack.OPENSSL, "pkey", "-in", private_key, "-pubout", "-out", public_key],
                check=True,
            )
            contents = compressed.read_bytes()
            manifest.write_bytes(pack.stable_json({
                "schemaVersion": 2,
                "version": "test",
                "databaseURL": str(compressed),
                "compressedSHA256": hashlib.sha256(contents).hexdigest(),
                "signature": base64.b64encode(
                    pack.sign_file(compressed, private_key)
                ).decode("ascii"),
                "itemCount": 1,
                "attribution": "Powered by kaomojis.jp",
            }))

            report = verifier.verify(str(manifest), public_key)

            self.assertEqual(report["schemaVersion"], 2)
            self.assertEqual(report["itemCount"], 1)

    def test_rejects_tampered_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "manifest.json"
            database = root / "pack.gz"
            key = root / "public.pem"
            database.write_bytes(b"tampered")
            key.write_text("not needed because hash fails first")
            manifest.write_text(json.dumps({
                "schemaVersion": 2,
                "version": "test",
                "databaseURL": str(database),
                "compressedSHA256": "0" * 64,
                "signature": base64.b64encode(b"0" * 64).decode(),
                "itemCount": 1,
                "attribution": "Powered by kaomojis.jp",
            }))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                verifier.verify(str(manifest), key)


if __name__ == "__main__":
    unittest.main()
