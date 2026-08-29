# Catalog format

## Manifest

`kaomoji-pack-manifest.json` is UTF-8 JSON with stable key ordering and these
fields:

| Field | Meaning |
| --- | --- |
| `schemaVersion` | SQLite schema contract version |
| `version` | Immutable release identifier |
| `databaseURL` | HTTPS URL of the compressed database |
| `compressedSHA256` | Lowercase SHA-256 of the exact gzip bytes |
| `signature` | Base64 Ed25519 signature of the exact gzip bytes |
| `itemCount` | Number of rows in `items` |
| `attribution` | Upstream source attribution |

## SQLite schema v2

The database contains `metadata`, `categories`, and `items`. Each item stores
its visible text, category, JSON search terms, normalized newline-separated
`search_blob`, ordering score, and variants. The schema intentionally has no
n-gram posting table.

`search_blob` values are normalized individually and joined with newlines.
Terms are never concatenated across boundaries. This makes substring search
compact and prevents false positives assembled from adjacent keywords.

## Reproducibility

Rows are deterministically ordered after cleaning and deduplication. JSON uses
stable ordering, and gzip output fixes `mtime=0` and omits the source filename.
Given an identical upstream response and dependency versions, the compressed
bytes are reproducible.
