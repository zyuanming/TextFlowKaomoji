# Security policy

Please report signature-verification, release-integrity, or secret-exposure
issues privately through GitHub's security advisory interface. Do not open a
public issue containing credentials or exploit details.

Official catalog consumers must verify both the manifest SHA-256 and its
Ed25519 signature before opening the database. A checksum alone is not an
authenticity guarantee.
