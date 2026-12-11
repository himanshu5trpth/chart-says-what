# Worked Examples — Chart Says What? (`/charttruth`)

## Example 1: Primary synthetic workflow (`contradictory_chart.json`)

```bash
python skills/charttruth/scripts/charttruth.py scan --fixture fixtures/contradictory_chart.json --verbose
```

- Verifies tenant isolation and SHA-256 source record provenance.
- Builds typed KG nodes and role-labelled `QualifiedRelation` hyperedges.
- Returns explicit gate status (`draft` or `review`) with owner accountability.

## Example 2: JSON-LD dry-run export

```bash
python skills/charttruth/scripts/charttruth.py export --fixture fixtures/temporal_evolution.json --format jsonld --dry-run
```

- Emits local-context JSON-LD 1.1 (`@context` + `@graph`) validated against `ontology/shapes.ttl`.
