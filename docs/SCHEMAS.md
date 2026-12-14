# Versioned JSON schemas

ACV publishes JSON Schema Draft 2020-12 schemas for contract, evidence and JSON report v1. Export them using `acv schema contract|evidence|report` (choose one name). Schemas ship in the wheel without runtime dependencies. CI validates them using the independent jsonschema library and real verifier output.

Structural validity is not authorization: runtime enforces unique requirement IDs, exact integer versions, duplicate JSON key rejection, safe paths, ancestor relation, object sizes, approved check IDs, exact commit/contract identity and trusted evidence digest. The schema cannot establish these contextual invariants. Reports are unsigned; JSON validity alone does not imply success.

Changes to the wire format require a versioned schema and migration documentation. SARIF and HTML remain separate output formats.
