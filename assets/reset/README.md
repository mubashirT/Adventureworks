# Original AdventureWorks reset baseline

Keep this directory in the deployed application. Resets use these fixed files, never the other backend's live database and never a snapshot taken after user edits.

- `original-sqlite.zip`: the six original schema databases and export manifest, read from the committed SQLite snapshot and checked against that snapshot's recorded SHA-256 hashes.
- `original-postgres.zip`: the original prepared installer, CSV files, manifest, and verification SQL from `data/`.
- `manifest.json`: hashes of both archives and the expected 69 source table counts (759,240 rows).

The archives are about 31 MB and 19 MB. They are required runtime assets so PostgreSQL resets also work on a deployed app without Docker, Git, `psql`, or the ignored local `data/` folder. The PostgreSQL role still needs permission to recreate source schemas/domains and install the original extensions when absent.

To deliberately rebuild the baseline locally after preparing the original import files:

```sh
uv run python scripts/build_reset_assets.py --prepared data --sqlite-ref HEAD
```

`--sqlite-ref` must name a commit whose SQLite snapshot is the pristine original, not an export containing test data. The builder checks original SQLite file hashes and requires identical PostgreSQL/SQLite table row counts. Keep both archives and the new manifest together. The original importer/provenance is described in `vendor/PROVENANCE.md`.
