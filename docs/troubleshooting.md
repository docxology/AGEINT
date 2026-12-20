# Troubleshooting - AGEINT build, render, validation, and routing failures

## Build import or Pillow errors: use the AGEINT environment

Run from the AGEINT root. Install Python 3.15.2 from `.python-version` with
`uv python install 3.15.2`, then `uv sync --locked --extra dev`. The manuscript
uses local token substitution when the template injector is not importable.
Set `AGEINT_TEMPLATE_REPO` only if you want to locate a non-discoverable
template checkout for template-backed integration.

## Preflight failures: check manuscript config and both routing packs

Run `uv run python scripts/validate_declarative_yaml.py` from the AGEINT root.
Restore missing `docs/manuscript/config.yaml`, `data/agency_source_packs.yaml`,
and `data/research_source_packs.yaml` from source. For a new fork, start
`config.yaml` from [`config.yaml.example`](manuscript/config.yaml.example).
Fix malformed YAML, empty config mappings, or invalid pack entries before
rebuilding; don't edit `output/manuscript/config.yaml` to bypass the preflight.

## Missing manuscript or unresolved references: rebuild and validate

Run `uv run python scripts/build_curriculum.py` from the AGEINT root; it
already regenerates the manuscript, BibTeX, and figures. Fix cross-refs in
`src/manuscript_manifest/` or `src/markdown_refs.py`, not generated output.
For [external Markdown, prerender, and PDF validation](rendering_pipeline.md#pre-flight-validation-markdown-and-prerender-checks-before-pdf-work),
use the sibling template root. Install Poppler for PDF inspection, not rendering.

## Strict figure render failures: check Chrome, `mmdc`, and cache proof

Use the [strict tool setup](../README.md#strict-manuscript-rebuild): put `mmdc`
on `PATH`, install the pinned Chrome shell, or set `CHROME_EXECUTABLE_PATH`
to its executable. Strict reuse needs matching Mermaid source, render marker,
and PNG hash from the prior registry. If any proof is missing or mismatched,
the diagram must render again. Puppeteer uses a temporary config; don't
restore or edit `output/figures/mermaid/puppeteer-config.json`. Placeholder
plates are for smoke runs only.

## Freshness failures: distinguish stale output from a due source

Rebuild if generated output no longer matches source inputs. To check source
age today, run `(unset SOURCE_DATE_EPOCH; uv run python scripts/audit_source_refresh_due.py --format json)`.
A valid exit-`1` report identifies due, stale, or invalid source rows; a
pinned or committed snapshot only describes its recorded `as_of` date. Verify
sources before changing `checked_as_of` dates.

## Slow test run: shared output and isolated subprocesses

The session `built_output` fixture reads existing output without modifying it.
If the manuscript or figure registry is missing, run the
[strict build](../README.md#strict-manuscript-rebuild) before testing. Write-producing CLI and
audit tests use [scratch project fixtures](../tests/PATTERNS.md#script-smoke-tests-and-audit-write-isolation),
not the shared checkout.

## Evidence or artifact prompt parity failures: regenerate YAML parity fixtures

Regenerate the committed tables and parity fixture:

```bash
uv run python scripts/generate_topic_prompt_routes_yaml.py
uv run python scripts/generate_prompt_parity_fixture.py
uv run pytest tests/test_topic_frame_routing.py::test_evidence_and_artifact_prompts_match_curriculum_parity_fixture -v
uv run python scripts/build_curriculum.py
```

Risk-category parity follows the same pattern with `scripts/generate_risk_routes_yaml.py` and `tests/fixtures/risk_category_parity.json`.

## Rotation field parity failures: regenerate rotation fixtures

```bash
uv run python scripts/generate_topic_rotation_templates_yaml.py
uv run python scripts/generate_rotation_parity_fixture.py
uv run pytest tests/test_topic_frame_routing.py::test_rotation_fields_match_curriculum_parity_fixture -v
uv run python scripts/build_curriculum.py
```

## Shard import errors after intelligence-content edits: update package imports

Each `intelligence_content` part module must declare explicit imports (merge seeding is removed for that package only). Verify with:

```bash
uv run pytest tests/test_intelligence_content_imports.py -v
```

`manuscript_manifest/`, `figures/`, and `manuscript_variables/` also use explicit
cross-part imports (no merge loader). Verify with:

```bash
uv run pytest tests/test_package_imports.py -v
```

## Related documentation: quickstart, rendering, output, and tests

- [`faq.md`](faq.md)
- [`quickstart.md`](quickstart.md)
