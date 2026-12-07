# Existing 157-product renderer handoff

This is the actual source used for the complete private candidate, not a new
renderer and not an activated daily publishing job. Base site/renderer commit:
`b1e18b31e1c75401c3e8479bb948d6f85a7d9f38` in this repository.
See `source-manifest.json` for SHA-256 provenance. `finish_candidate.py` and
`presentation_helpers.py` are byte-identical to the candidate. The sole change
to `probe.py` is reading CHILLOUT_ORIGIN from the job environment instead of
embedding the private integration origin. No private catalogue or map is committed.

## Dependencies and execution

Python 3.12+; the renderer/compositor path uses the standard library. Repository
verification additionally uses Pillow==11.3.0. Node is used by existing workflow
checks, not by the Python rendering path.

In an isolated work directory, arrange the existing inputs as follows:

- `finish_candidate.py`, `presentation_helpers.py`: these sources
- `site/`: this repository at the renderer commit above (including assets/tools)
- `input/receiver/probe.py`: this source
- `input/receiver/input/catalogue.json`: the approved dated catalogue bytes
- `handoff/products.json`, `handoff/categories.json`, `handoff/pages-site.tar`:
  the previously delivered, checksum-bound maps and baseline archive
- `handoff/baseline/`: the previously verified baseline files

With CHILLOUT_ORIGIN set through the existing configuration (never commit a key):

```sh
python finish_candidate.py
```

Input checks bind the original catalogue and maps by hash. Output is
`complete/preview/` plus `complete/report.json`. Rendering is offline. It reuses
`build.build`, `category_catalog`, `tools/compose_catalogue.py`,
`tools/delivery_candidate.py`, `tools/beta_navigation.py`, existing UI modules,
registered product/category routes and navigation aliases. It preserves baseline
files, generates canonical/sitemap/Product data, retains noindex and projects
Chillout's decisions without recomputing rankings.

The preserved source intentionally asserts the dated 157/146/11 sample. It MUST
NOT be installed unchanged as a daily-price job. Daily integration must substitute
the validated receiver input/hash and measured availability counts, preserve the
157 identity/route scope, remove private-preview messaging only for the approved
public mode, and use the current published baseline. Never remove input guards
just to accept a new catalogue. Existing browser and full image/link QA are reused;
this source handoff does not claim new live testing or publication.

## Integration ownership and remaining activation points (7 December 2026)

Work2 owns website integration; Hovedutvikler alone owns Chillout/F1. Coordination
is in chillout-platform #309 comments 7478896696 and 7479042348. The existing local
receiver/job draft and its 34 tests must be transferred before editing that same
integration; it is not present in this repository's main tree.

Chillout HTTP source 44aeea158b79bfa7b8e4d9bbb124bab8edac15ce is implemented/tested,
not confirmed installed. Hovedutvikler must provide its active endpoint and bind
ordinary daily import/export completion to ready catalogue availability. Reading
HTTP must never create an export. Reconcile pending/failed/unknown runs first.

The existing pages.yml contains no schedule and requires an owner_release_plan
and github-pages owner approval for each publication. Automatic scoped publication
requires a reviewed ordinary-job change and an administrator-confirmed environment
policy for routine machine publication; do not bypass current protection. Keep
failed builds from replacing the complete site and publish a catalogue version
receipt. No environment, secret or protection was changed by this handoff.

Confirm existing CHILLOUT_READ_KEY binding, CHILLOUT_ORIGIN and existing private
code checkout access (CORE_REPOSITORY_READ_TOKEN or inherited equivalent), without
reading their values. A metadata 403 does not prove missing access. Daily scope,
input freshness and an initial verified baseline must be bound before activation.
Completion requires one actual end-to-end release followed by one ordinary daily
run without an active chat/PC. This handoff is not that operational evidence.
