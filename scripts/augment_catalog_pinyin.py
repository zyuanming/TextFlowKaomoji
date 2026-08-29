#!/usr/bin/env python3
"""Add full-spelling and initial-letter pinyin to a compiled catalog."""

import argparse
import base64
import hashlib
import json
import sqlite3
from pathlib import Path

from pypinyin import Style, lazy_pinyin

import build_kaomoji_pack


PINYIN_INDEX_VERSION = "pypinyin-0.55.0"


def romanizations(values: list[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        syllables = lazy_pinyin(
            value,
            style=Style.NORMAL,
            neutral_tone_with_five=False,
            errors=lambda _: [],
        )
        if not syllables:
            continue
        full = "".join(syllables).lower()
        initials = "".join(item[0] for item in syllables if item).lower()
        for candidate in (full, initials):
            if candidate and candidate not in result:
                result.append(candidate)
    return result


def augment(database_path: Path) -> int:
    database = sqlite3.connect(database_path)
    updated = 0
    try:
        rows = database.execute("SELECT id, text, search_terms FROM items").fetchall()
        for item_id, text, raw_terms in rows:
            terms = json.loads(raw_terms)
            pinyin = romanizations(terms)
            if not pinyin:
                continue
            merged = list(dict.fromkeys([*terms, *pinyin]))
            database.execute(
                "UPDATE items SET search_terms = ?, search_blob = ? WHERE id = ?",
                (
                    json.dumps(merged, ensure_ascii=False, separators=(",", ":")),
                    build_kaomoji_pack.search_blob(text, merged),
                    item_id,
                ),
            )
            updated += 1
        database.execute(
            "INSERT OR REPLACE INTO metadata(key, value) VALUES('pinyinIndexVersion', ?)",
            (PINYIN_INDEX_VERSION,),
        )
        database.commit()
        database.execute("VACUUM")
        database.execute("PRAGMA optimize")
    finally:
        database.close()
    return updated


def finalize(
    database_path: Path,
    compressed_path: Path,
    manifest_path: Path,
    private_key: Path,
) -> None:
    build_kaomoji_pack.deterministic_gzip(database_path, compressed_path)
    contents = compressed_path.read_bytes()
    manifest = json.loads(manifest_path.read_text("utf-8"))
    manifest["compressedSHA256"] = hashlib.sha256(contents).hexdigest()
    manifest["signature"] = base64.b64encode(
        build_kaomoji_pack.sign_file(compressed_path, private_key)
    ).decode("ascii")
    manifest_path.write_bytes(build_kaomoji_pack.stable_json(manifest))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--compressed", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--private-key", type=Path)
    args = parser.parse_args()
    finalized = [args.compressed, args.manifest, args.private_key]
    if any(finalized) and not all(finalized):
        parser.error("--compressed, --manifest and --private-key must be provided together")
    updated = augment(args.database)
    if all(finalized):
        finalize(args.database, args.compressed, args.manifest, args.private_key)
    print(json.dumps({"updatedItems": updated}, ensure_ascii=False))


if __name__ == "__main__":
    main()
