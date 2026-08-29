#!/usr/bin/env python3
"""Fetch kaomojis.jp and compile a deterministic offline SQLite catalog."""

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
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Iterable


API_URL = "https://kaomojis.jp/api/v1/kaomojis"
PROJECT_URL = "https://github.com/zyuanming/TextFlowKaomoji"
OPENSSL = os.environ.get("OPENSSL", "openssl")
SCHEMA_VERSION = 2
CATEGORIES = [
    ("kaomoji.recent", "常用", "star"),
    ("kaomoji.cute", "卖萌", "face.smiling"),
    ("kaomoji.happy", "开心", "sun.max"),
    ("kaomoji.angry", "生气", "flame"),
    ("kaomoji.sad", "伤心", "cloud.rain"),
    ("kaomoji.love", "喜欢", "heart"),
    ("kaomoji.surprised", "惊讶", "exclamationmark"),
    ("kaomoji.more", "更多", "ellipsis"),
]
CATEGORY_PRIORITIES = [
    ("kaomoji.cute", {"cute", "shy", "embarrassed", "cat", "bear"}),
    ("kaomoji.happy", {"happy", "excited", "inspiring", "laughing", "proud"}),
    ("kaomoji.angry", {"angry", "annoyed", "frustrated", "disapproving"}),
    ("kaomoji.sad", {"sad", "crying", "regretful", "disappointed", "grief-and-loss"}),
    ("kaomoji.love", {"love", "kissing", "hugging", "loving"}),
    ("kaomoji.surprised", {"surprised", "confused", "shocked", "scared"}),
]


def stable_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def normalized(value: str) -> str:
    return "".join(unicodedata.normalize("NFC", value).lower().split())


def search_blob(text: str, terms: Iterable[str]) -> str:
    """Build a compact substring-search document without joining terms."""
    values = [normalized(value) for value in (text, *terms)]
    return "\n".join(dict.fromkeys(value for value in values if value))


def primary_category(raw_categories: Iterable[str]) -> str:
    values = {item.lower() for item in raw_categories}
    for category_id, aliases in CATEGORY_PRIORITIES:
        if values.intersection(aliases):
            return category_id
    return "kaomoji.more"


def fetch_page(page: int, limit: int, locale: str, retries: int = 8) -> dict[str, Any]:
    query = urllib.parse.urlencode({"page": page, "limit": limit, "locale": locale})
    request = urllib.request.Request(
        API_URL + "?" + query,
        headers={"User-Agent": f"TextFlowKaomoji/1.0 (+{PROJECT_URL})"},
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                document = json.load(response)
            if not isinstance(document, dict) or not isinstance(document.get("data"), list):
                raise ValueError("kaomojis.jp returned an invalid document")
            return document
        except urllib.error.HTTPError as error:
            if attempt + 1 == retries:
                raise
            if error.code == 429:
                raw_retry_after = error.headers.get("Retry-After")
                try:
                    retry_after = float(raw_retry_after) if raw_retry_after else 30.0
                except ValueError:
                    retry_after = 30.0
                wait = max(1.0, retry_after)
                print(
                    f"rate limited on page {page}; retrying in {wait:g}s",
                    flush=True,
                )
                time.sleep(wait)
            else:
                time.sleep(min(30, 2**attempt))
        except (urllib.error.URLError, TimeoutError, ValueError):
            if attempt + 1 == retries:
                raise
            time.sleep(min(30, 2**attempt))
    raise AssertionError("unreachable")


def fetch_all(
    *,
    limit: int,
    locale: str,
    max_pages: int | None,
    requests_per_minute: int,
) -> list[dict[str, Any]]:
    page = 1
    results: list[dict[str, Any]] = []
    delay = 60 / requests_per_minute
    while True:
        started = time.monotonic()
        document = fetch_page(page, limit, locale)
        results.extend(document["data"])
        pagination = document.get("pagination", {})
        total_pages = int(pagination.get("total_pages", page))
        print(f"fetched page {page}/{total_pages}; raw={len(results)}", flush=True)
        if page >= total_pages or (max_pages is not None and page >= max_pages):
            break
        page += 1
        remaining = delay - (time.monotonic() - started)
        if remaining > 0:
            time.sleep(remaining)
    return results


def clean_items(raw_items: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    by_text: dict[str, dict[str, Any]] = {}
    for raw in raw_items:
        text = unicodedata.normalize("NFC", str(raw.get("text", ""))).strip()
        if not text:
            continue
        keywords = [
            unicodedata.normalize("NFC", str(item)).strip()
            for item in raw.get("keywords", [])
            if str(item).strip()
        ]
        raw_categories = [str(item) for item in raw.get("categories", [])]
        candidate = {
            "source_id": str(raw.get("id", "")),
            "text": text,
            "category_id": primary_category(raw_categories),
            "keywords": sorted(set(keywords)),
            "score": float(raw.get("score", 0) or 0),
        }
        existing = by_text.get(text)
        if existing is None:
            by_text[text] = candidate
        else:
            existing["keywords"] = sorted(set(existing["keywords"] + candidate["keywords"]))
            existing["score"] = max(existing["score"], candidate["score"])
    return sorted(by_text.values(), key=lambda item: (-item["score"], item["text"]))


def build_database(items: list[dict[str, Any]], destination: Path) -> None:
    if destination.exists():
        destination.unlink()
    database = sqlite3.connect(destination)
    try:
        database.executescript("""
            PRAGMA page_size=4096;
            PRAGMA journal_mode=OFF;
            PRAGMA synchronous=OFF;
            CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
            CREATE TABLE categories(
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                icon TEXT NOT NULL,
                sort_order INTEGER NOT NULL
            ) WITHOUT ROWID;
            CREATE TABLE items(
                id TEXT PRIMARY KEY,
                text TEXT NOT NULL UNIQUE,
                kind TEXT NOT NULL,
                category_id TEXT NOT NULL,
                search_terms TEXT NOT NULL,
                search_blob TEXT NOT NULL,
                variants TEXT NOT NULL,
                sort_order INTEGER NOT NULL,
                score REAL NOT NULL
            ) WITHOUT ROWID;
            CREATE INDEX items_category_sort
                ON items(kind, category_id, score DESC, sort_order, id);
        """)
        database.executemany(
            "INSERT INTO metadata VALUES(?, ?)",
            [
                ("schemaVersion", str(SCHEMA_VERSION)),
                ("source", "https://kaomojis.jp"),
                ("locale", "zh"),
                ("attribution", "Powered by kaomojis.jp"),
                ("itemCount", str(len(items))),
            ],
        )
        database.executemany(
            "INSERT INTO categories VALUES(?, 'kaomoji', ?, ?, ?)",
            [
                (category_id, title, icon, index)
                for index, (category_id, title, icon) in enumerate(CATEGORIES)
            ],
        )
        category_titles = {category_id: title for category_id, title, _ in CATEGORIES}
        for order, item in enumerate(items):
            item_id = "kaomojis.jp:" + item["source_id"]
            search_terms = item["keywords"] + [category_titles[item["category_id"]]]
            database.execute(
                "INSERT INTO items VALUES(?, ?, 'kaomoji', ?, ?, ?, '[]', ?, ?)",
                (
                    item_id,
                    item["text"],
                    item["category_id"],
                    json.dumps(search_terms, ensure_ascii=False, separators=(",", ":")),
                    search_blob(item["text"], search_terms),
                    order,
                    item["score"],
                ),
            )
        database.commit()
        database.execute("VACUUM")
        database.execute("PRAGMA optimize")
    finally:
        database.close()


def deterministic_gzip(source: Path, destination: Path) -> None:
    with source.open("rb") as input_file, destination.open("wb") as output_file:
        with gzip.GzipFile(
            filename="",
            mode="wb",
            fileobj=output_file,
            mtime=0,
            compresslevel=9,
        ) as archive:
            while chunk := input_file.read(1024 * 1024):
                archive.write(chunk)


def sign_file(source: Path, private_key: Path) -> bytes:
    with tempfile.NamedTemporaryFile() as output:
        subprocess.run(
            [
                OPENSSL, "pkeyutl", "-sign", "-rawin",
                "-inkey", str(private_key), "-in", str(source), "-out", output.name,
            ],
            check=True,
        )
        return Path(output.name).read_bytes()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--private-key", type=Path)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--locale", default="zh")
    parser.add_argument("--max-pages", type=int)
    parser.add_argument("--requests-per-minute", type=int, default=60)
    args = parser.parse_args()
    if not 1 <= args.limit <= 100:
        parser.error("--limit must be between 1 and 100")
    if not 1 <= args.requests_per_minute <= 60:
        parser.error("--requests-per-minute must be between 1 and 60")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    raw = fetch_all(
        limit=args.limit,
        locale=args.locale,
        max_pages=args.max_pages,
        requests_per_minute=args.requests_per_minute,
    )
    items = clean_items(raw)
    database = args.output_dir / "kaomoji-pack.sqlite3"
    compressed = args.output_dir / "kaomoji-pack.sqlite3.gz"
    build_database(items, database)
    deterministic_gzip(database, compressed)
    contents = compressed.read_bytes()
    signature = sign_file(compressed, args.private_key) if args.private_key else b""
    manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "version": args.version,
        "databaseURL": args.database_url,
        "compressedSHA256": hashlib.sha256(contents).hexdigest(),
        "signature": base64.b64encode(signature).decode("ascii"),
        "itemCount": len(items),
        "attribution": "Powered by kaomojis.jp",
    }
    (args.output_dir / "kaomoji-pack-manifest.json").write_bytes(stable_json(manifest))
    print(json.dumps({"raw": len(raw), "items": len(items), "bytes": len(contents)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
