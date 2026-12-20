# Study with the curriculum atlas

Open [atlas/index.html](../atlas/index.html) from a local checkout. A browser with
JavaScript is enough. GitHub's source viewer displays the HTML source, so open
the file on disk. Keep the atlas directory next to `output/` and `AGEINT.pdf`.

## Try a short seminar

1. Open **Modules**. Search for `uncertainty`, or use **/** to focus the search.
   Terms are combined. Search looks across learning outcomes, module titles and
   numbers, vocabulary, practice lenses and guide keys such as `ageint238`.
   Press **Escape** in the field to clear the query.
2. Pick a module from the list. Each column of the course map represents a
   part, with one bar per module. Choose a column to filter the list, or use
   **All parts** for the same choices by name. The current chapter stays open
   while you browse matches. **Unfinished** hides completed modules from the list.
3. Choose **Open chapter** for the chapter in context. Each link in **Reading
   path** opens a shorter reader page. Check off a phase when you finish it.
   Modules 32 and 33 have multiple practice pages. Read all of them before
   checking that phase. Course numbers and reader section numbers can differ.
4. Open a **Linked figure**. Read its caption and interpretation limit. Use
   **Full size** to zoom or **Figure in reader** to return to the surrounding
   argument. Try writing a synthetic claim that the diagram supports and one
   that it cannot establish. Consult **Guide references** for source context.
5. Add two modules to **My plan**, use the arrows to set the teaching order,
   then **Print worksheet**. The worksheet carries the authored learning
   outcomes and the five review criteria. Ask a peer to identify the evidence
   and human review needed for the proposed conclusion. Checkmarks represent
   reading activity. They cannot award credit or establish mastery.

**Figures** searches the complete visual collection, including figures outside
module overviews. **Resources** offers instructor, accessibility and assessment
material plus a searchable directory in manuscript order. Page numbers in
that directory denote the order of web sections, not PDF page numbers.

## Privacy and portability

The atlas itself makes no network requests. It works from `file://` without
a server. The original web reader may request MathJax for typesetting, and
links to external sources need connectivity. The [PDF](../AGEINT.pdf) includes
the typeset content for offline use.

The browser stores a local plan and reading activity under the reader manifest
fingerprint. Persistence for local files varies across browsers. Moving the
folder, disabling storage or closing a private session can make a saved plan
unavailable. Use **Export progress** before closing or moving a copy.

The export contains the reader fingerprint, a format version, ordered module
numbers and checked phase IDs. Even these can reveal reading interests.
Keep the file private. **Import** validates it against this reader and asks
before replacing local activity. **Reset all** clears both the plan and reading
progress in the current browser after confirmation. It leaves exported files
untouched. No account, analytics service, free-text learner record or server
is involved.

## Rebuild or verify the catalog

Use the [checkout setup](../README.md#run-a-checkout). On an unchanged checkout
the following commands are read-only.

```sh
uv run --no-sync python scripts/build_atlas.py --check
node --test atlas/tests/state.test.cjs
```

The [reader binding](rendering_pipeline.md) must pass first. The generator in
[reader_atlas](../src/reader_atlas/) derives the reading order from manuscript
composition, checks web filenames and anchors, and validates the course and
figure links. It projects selected teaching fields and preserves the safety
filters. It does not copy full lesson bodies or raw source notes into search.

After a verified reader change run `uv run --no-sync python scripts/build_atlas.py`,
inspect the generated `atlas/catalog.js` diff and repeat the checks. The atlas
sits outside the template's render surfaces. Regenerating its catalog cannot
repair stale reader inputs. Resolve those through the normal build and render
workflow before indexing again.

For browser integration tests, make `playwright-core@1.66.1` available to Node and
set `SHELL_BROWSER` to a local Chromium executable. Run
`node --test atlas/tests/browser.cjs`. These tests open the local files offline
and exercise navigation, search, print, progress transfer and storage fallback.
See [publication readiness](publication_readiness.md) for the separate preflight.
The atlas does not authorize a release.

The committed-output CI job requires the atlas to match the reader, including
the bytes of both PDF copies. The separate PDF quality and publication
preflight diagnostics remain informational in standalone CI. The manuscript
workflow exercises the offline browser before rebuilding any reader inputs.
