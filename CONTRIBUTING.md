# Contributing

Thank you for improving the catalog pipeline.

1. Create a focused branch and explain the data or runtime problem being solved.
2. Add a minimal synthetic fixture; do not commit a full generated database.
3. Add or update unit tests.
4. Run `python -m unittest discover -s tests -v`.
5. Include before/after item counts, database size, and query timing when a
   schema or indexing change affects performance.

Never include signing keys, API credentials, private application code, or
generated release databases in a pull request.
