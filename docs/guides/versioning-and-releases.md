# Versioning and releases

## Current development

The planned version is `2026.12.30`. Use `YYYY.MM.DD[.N]` for later snapshots.
Keep the version in `pyproject.toml`, the lockfile, `intelligence_content.__version__`,
`CITATION.cff`, CodeMeta, the manuscript configuration and the first planned
changelog heading aligned. The lockfile normalizes leading zeroes. The manuscript
date identifies the snapshot. Leave the development citation undated and cite
the commit used. Reserve DOIs and release dates for published records.

Changing the package or book metadata invalidates the build stamp. Follow the
[strict rebuild](../../README.md#strict-manuscript-rebuild), rerender the reader
and refresh the [publication evidence](../publication_readiness.md). Do not
edit the stamp or reuse a previous render receipt.

## Published Edition 0.1

On June 17, 2026, [v0.1.0](https://github.com/docxology/AGEINT/tree/b8db5a63193a5bbb617e99d19b6ab8f6e3cf0499)
paired package version `0.1.0` with [book edition 0.1](../releases/v0.1.0/tagged-config.yaml).
Use the [version DOI](https://doi.org/10.5281/zenodo.20732275) for that edition.
The [concept DOI](https://doi.org/10.5281/zenodo.20732274) resolves to the
latest deposit.

The tag had no root citation or CodeMeta. The [later checkout](https://github.com/docxology/AGEINT/tree/70cce94fcbd71e1a68f269f38a124c29d3b800d1)
described the June publication in its [citation](../releases/v0.1.0/CITATION.cff),
[CodeMeta](../releases/v0.1.0/codemeta.json) and [manuscript configuration](../releases/v0.1.0/pre-calver-config.yaml).
The [December notes](../releases/v0.1.0.md) concern the repository standard.
Verify the preserved records with `uv run --locked pytest tests/test_development_version.py`.

## Release process

Before an authorized release, regenerate the derived documentation, run the
tests, add release notes under `docs/releases/`, and record the actual release
date in the changelog and citation. Tag only with maintainer authorization.
Never move or delete tags or minted DOIs.
