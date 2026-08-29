# TextFlow Kaomoji Catalog

[简体中文](README.zh-CN.md)

An open, reproducible pipeline that compiles the public
[kaomojis.jp](https://kaomojis.jp) API into a compact, searchable SQLite
catalog for offline keyboards and other local-first apps.

The repository contains the compiler, pinyin indexing, verification tooling,
tests, format documentation, and release automation. Generated databases are
published as GitHub Release assets rather than committed to Git.

## What it produces

Each release contains:

- `kaomoji-pack.sqlite3.gz` — deterministic gzip-compressed SQLite catalog;
- `kaomoji-pack-manifest.json` — version, schema, URL, item count, SHA-256,
  source attribution, and Ed25519 signature;
- `kaomoji-pack-public-key.pem` — public key for independent verification.

The stable consumer entry point is [`catalog/latest.json`](catalog/latest.json).
It points to an immutable GitHub Release asset.

## Build locally

Requirements: Python 3.11+, OpenSSL 3, and network access to kaomojis.jp.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# On macOS, if the system LibreSSL is first on PATH:
export OPENSSL=/opt/homebrew/bin/openssl

python scripts/build_kaomoji_pack.py \
  --output-dir build/2026.08.29 \
  --version 2026.08.29 \
  --database-url https://example.invalid/kaomoji-pack.sqlite3.gz

python scripts/augment_catalog_pinyin.py \
  --database build/2026.08.29/kaomoji-pack.sqlite3
```

Omitting a signing key deliberately creates an unsigned local development
manifest. Official releases are signed in GitHub Actions using an encrypted
repository secret. Private keys must never be committed.

## Verify a release

```bash
python scripts/verify_pack.py \
  --manifest catalog/latest.json \
  --public-key keys/kaomoji-pack-public-key.pem
```

The verifier downloads the declared asset, checks SHA-256 and Ed25519, inflates
the database, runs SQLite integrity and schema checks, and validates item counts.

## Release process

1. Run the test suite: `python -m unittest discover -s tests -v`.
2. Start the **Build and publish catalog** workflow with a `YYYY.MM.DD` version.
3. The workflow fetches within the documented 60 requests/minute fair-use
   limit, builds and verifies the catalog, creates an immutable GitHub Release,
   and updates `catalog/latest.json`.
4. Review the release provenance and verification summary.

See [the catalog format](docs/catalog-format.md) and
[the schema-v2 research note](docs/research/2026-08-schema-v2.md) for design
details.

## Data source and licensing

Compiler and verification code in this repository is MIT licensed. Catalog
records come from the kaomojis.jp public API and retain the attribution
`Powered by kaomojis.jp`. Data and third-party rights are described separately
in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Contributing

Bug reports, schema discussions, reproducible benchmarks, and improvements to
normalization or categorization are welcome. Please include a small fixture and
a regression test with compiler behavior changes.
