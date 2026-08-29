#!/usr/bin/env python3
"""Verify a signed manifest and its compressed SQLite catalog."""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import json
import os
import sqlite3
import subprocess
import tempfile
import urllib.request
from pathlib import Path
from typing import Any


OPENSSL = os.environ.get("OPENSSL", "openssl")


def read_location(location: str) -> bytes:
    if location.startswith(("https://", "http://")):
        request = urllib.request.Request(
            location,
            headers={"User-Agent": "TextFlowKaomojiVerifier/1.0"},
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            return response.read()
    return Path(location).read_bytes()


def verify_signature(contents: bytes, signature: bytes, public_key: Path) -> None:
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        payload = root / "payload.gz"
        signature_file = root / "signature.bin"
        payload.write_bytes(contents)
        signature_file.write_bytes(signature)
        subprocess.run(
            [
                OPENSSL, "pkeyutl", "-verify", "-pubin", "-rawin",
                "-inkey", str(public_key), "-in", str(payload),
                "-sigfile", str(signature_file),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )


def inspect_database(compressed: bytes, expected_items: int) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "kaomoji-pack.sqlite3"
        path.write_bytes(gzip.decompress(compressed))
        database = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            integrity = database.execute("PRAGMA quick_check").fetchone()[0]
            if integrity != "ok":
                raise ValueError(f"SQLite quick_check failed: {integrity}")
            tables = {
                row[0]
                for row in database.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            if not {"metadata", "categories", "items"}.issubset(tables):
                raise ValueError("required catalog tables are missing")
            if "item_ngrams" in tables:
                raise ValueError("schema v2 must not contain item_ngrams")
            columns = {
                row[1] for row in database.execute("PRAGMA table_info(items)")
            }
            if "search_blob" not in columns:
                raise ValueError("items.search_blob is missing")
            item_count = database.execute("SELECT count(*) FROM items").fetchone()[0]
            if item_count != expected_items:
                raise ValueError(
                    f"item count mismatch: manifest={expected_items}, database={item_count}"
                )
            schema_version = database.execute(
                "SELECT value FROM metadata WHERE key='schemaVersion'"
            ).fetchone()[0]
            return {
                "schemaVersion": int(schema_version),
                "itemCount": item_count,
                "databaseBytes": path.stat().st_size,
            }
        finally:
            database.close()


def verify(
    manifest_location: str,
    public_key: Path,
    database_location: str | None = None,
) -> dict[str, Any]:
    manifest = json.loads(read_location(manifest_location))
    required = {
        "schemaVersion", "version", "databaseURL", "compressedSHA256",
        "signature", "itemCount", "attribution",
    }
    missing = required.difference(manifest)
    if missing:
        raise ValueError(f"manifest fields missing: {', '.join(sorted(missing))}")
    compressed = read_location(database_location or manifest["databaseURL"])
    digest = hashlib.sha256(compressed).hexdigest()
    if digest != manifest["compressedSHA256"]:
        raise ValueError("compressed SHA-256 does not match manifest")
    signature = base64.b64decode(manifest["signature"], validate=True)
    if len(signature) != 64:
        raise ValueError("manifest does not contain a 64-byte Ed25519 signature")
    verify_signature(compressed, signature, public_key)
    report = inspect_database(compressed, int(manifest["itemCount"]))
    if report["schemaVersion"] != int(manifest["schemaVersion"]):
        raise ValueError("schema version differs between manifest and database")
    return {
        "version": manifest["version"],
        "compressedBytes": len(compressed),
        "sha256": digest,
        **report,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--public-key", type=Path, required=True)
    parser.add_argument(
        "--database",
        help="optional local/remote database override for pre-release verification",
    )
    args = parser.parse_args()
    print(
        json.dumps(
            verify(args.manifest, args.public_key, args.database),
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
