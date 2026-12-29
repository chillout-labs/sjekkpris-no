# Website-owned catalogue job (local implementation, not activated)

## 26 December 2026 — independent receipt before publication reconciliation

The existing daily job now runs `python -m tools.daily_pages receive` first.
It uses the unchanged pinned Property HTTP client and catalogue receiver, exact
scope and presentation hash. The private atomic version pointer remains under
RUNNER_TEMP. A sanitized receipt reports product/offer counts, stock counts,
stale count, revision, expiry and hashes binding the original price/stock/date
observations. It does not claim publication or expose raw offers/source IDs.

The subsequent normal command revalidates that private checkpoint and performs
Pages reconciliation/baseline checks before rendering. The first render input
reuses received bytes; the existing remote post-build and pre-publication reads
remain. Reads use a 180-second inactivity timeout (5-second connect), with a
5-minute receive-step ceiling inside the unchanged 20-minute job budget. No retry.
Private inputs are removed in an unconditional final step; only public site
output uses the existing artifact upload.

A completed first-attempt failure can be passed automatically only when complete
job evidence shows both publishers skipped, or the exact publisher step skipped
in a failed job. Earlier runs are still examined: a newer harmless failure or
manual review cannot hide an older uncertain publication. Missing/truncated
history, reruns, active jobs, cancellations and possible partial publications
still stop. No manual reconciliation variable is reset. Existing baseline,
rollback, receipt, no-op, scope and output guards remain in force.

This section supersedes the older blanket manual-reconciliation requirement
below for proven pre-publication failures only. Local tests and CI are code
evidence; actual hosted API receipt and served-publication evidence must be
recorded separately in the existing operational work order.

The existing website renderer remains the owner of presentation and routes.
`tools/daily_catalogue_job.py` connects a verified, complete Property catalogue
to that receiver. It does not fetch feeds, decide product qualification, issue
Core reviews, invent a release plan or publish. Pages protection is unchanged.

The existing Property read key is presented only to the configured HTTPS
Chillout daily-catalogue endpoint. The server returns an already complete,
current registered catalogue in the existing format. Original bytes, version,
scope, expiry and checksum are verified by the existing catalogue receiver.
No Google account, personal browser session or master computer participates.

The job imports the existing approved catalogue receiver through a separately
pinned Python entry exposing `render_catalogue(catalogue_path, site_path)`.
The receiver must render the complete site into a new output directory using
its existing templates and maps. The job checks the result with the existing
website inspector, including exact equality of product routes with the input.
An existing output is not overwritten. Same bytes reuse the previous checked
candidate; source/date/version observations remain in the private job receipt.
A build failure preserves the prior complete candidate. A process interrupted
after output creation but before commit fails closed instead of blindly rebuilding.

```text
python -m tools.daily_catalogue_job --scope <private fixed scope.json> --root <persistent private job root outside checkout> --http-url https://<approved-host>/api/v1/properties/<property>/daily-catalogue --receiver-file <existing receiver entry.py> --receiver-sha256 <independently pinned SHA-256>
```

The existing approved catalogue receiver package must be available to this
process. Raw catalogue, scope, receipts, secrets and presentation maps stay in
private job storage, never public Actions artifacts, logs or served directories.
Console output contains fixed status, duration and published=false only.
The candidate includes a non-secret catalogue-version.json receipt (version/hash,
source hash, evaluated date and delivery revision; no platform IDs, tokens or raw
source). The job reads only that fixed HTTPS path without authentication,
redirects, proxies or retries. A matching receipt plus a fresh verified server
read skips rebuilding an already published version even on a new hosted runner.
A source/revision older than the public receipt is refused. Composition updates
only this exact catalogue-owned receipt and refuses its accidental disappearance;
all other design/beta preservation checks remain.

Within one private root, OS locks and candidate receipts cover overlap/restart.
A fresh cloud runner must also reconcile the ordinary workflow's previous failed
or unknown attempt before scheduling the same unpublished version again. The
ordinary workflow artifact/job-receipt binding for that case has not been wired
or demonstrated here; do not call publication-receipt testing proof of that.
A second current catalogue read after rendering rejects a source change before
candidate commit. These are two deliberate read boundaries, not a retry.

This implementation has not created a schedule, changed Pages permissions or
installed credentials. A scheduled website job must use its supported persistent
state/ordinary publication receipt rather than a local desktop heartbeat.

Actual integration still needs the executable entry and pinned code for the
existing completed website receiver, not a substitute preview renderer. The
available main tree does not contain that entry. Tests use the existing complete
website fixture at this boundary, not private live catalogues. The ordinary
owner-release path continues to require its existing review and Pages approval;
this local job does not grant unattended publication authority.


Read-only access observation (7 December): the repository-level Property read
key name is present. The named private Core repository-read token and scope
secret were not found at repository or github-pages environment level. This
DOES NOT prove absence of an inherited organization secret: that exact
organization-metadata query returned HTTP403. Do not expand this developer's
admin scopes. An organization administrator can confirm the existing binding;
otherwise the eventual job needs the minimum approved read-only package/code
access and private scope file (for example provided in the receiver package).
No secret values were read and no account binding was changed.

## Work2 integration — 7 December (implemented candidate; inactive)

The six-file handoff in #309/7479128537 has been integrated against b1e18b3 and
source handoff 248e5cb. The fetched diff's hash differs from the supplied Windows
patch hash; the exact displayed six sections were inspected and applied, adding
Git's new-file metadata only. No claim of original patch byte identity is made.

`tools/daily_catalogue_receiver.py::render_catalogue` now calls the existing
renderer and compositor through `tools/render_daily_catalogue.py`. Presentation
logic comes from the preserved 157 reproduction; no new templates or renderer.
The payload hash and 146/11 split are no longer constants in the daily entry.
A separately hashed private configuration binds the same 157 identities, approved
product/category maps and registered paths. The original dated reproduction stays
unchanged under tools/catalogue157. Job route validation uses the registered map,
not the internal /p/catalogue/ lookup paths. No new Core qualification occurs.

The existing pages.yml now contains a daily path (07:30 UTC, 08:30 Oslo in winter,
09:30 in summer). It is inert unless CATALOGUE_DAILY_ENABLED is exactly true on
main. The manual daily_catalogue input uses that same path and activation gate.
Push/PR continue to verify only. The existing Pages concurrency remains. The routine references a separately
admin-configured github-pages-routine environment restricted to main; the existing
github-pages owner environment and its required reviewer remain unchanged.

The job downloads the exact github-pages artifact tied to the latest successful
environment deployment/run, validates its GitHub digest and safely reads its tar.
It composes onto that full baseline, preserving other pages and assets. Missing,
expired or ambiguous baseline evidence stops the job; it does not fall back to the
November snapshot. The current deployment must be identifiable by its Actions log
URL. This assumption needs a read-only runtime preflight at activation: connector
access in Work cannot read deployments metadata. A successful no-op run retains
that same public baseline artifact without redeploying, avoiding lost lineage.

The routine reconciles prior scheduled/manual workflow outcomes before a new
attempt. Active/unknown runs stop. A failed/cancelled prior run requires an exact
CATALOGUE_RECONCILED_RUN_ID after operator reconciliation; it never retries itself.
Same published catalogue skips rendering. Before publication it rechecks source
version, current deployment and candidate bytes; then uses the existing pinned
Pages action and bounded exact artifact lookup. A fixed public catalogue receipt
is checked after deploy. An unavailable receipt is an unknown publication outcome,
not a claim of rollback, and stops further automatic attempts until reconciled.
Only the final public website artifact is uploaded. Scope, raw catalogue, private
maps and private job receipts remain in RUNNER_TEMP; credentials are only passed
to receive/recheck steps. The Python receiver requires pydantic>=2.9,<3 and httpx>=0.28,<0.29 in addition
to Python 3.12; the site renderer itself uses the standard library. The workflow
checks the pinned HTTP receiver import before reading any catalogue. Fixed
`daily_pages_phase` labels identify the last entered phase without logging
exception text, credentials, private paths or catalogue values. A receipt 403
remains a hard failure, never an absent receipt; the fixed application User-Agent
`SjekkPris-Catalogue-Receipt/1.0 (+https://sjekkpris.no/)` truthfully identifies
the receipt reader, as recommended by Cloudflare’s error-1010 guidance.
Redirect, proxy, retry and edge-rule behavior remain unchanged.

### One activation batch — not performed by this code change

1. Hovedutvikler confirms installed 44aeea1, matching Catalogue implementation
   binding and valid bounded service profile, plus ordinary complete import →
   ready export and CATALOGUE_HTTP_ENABLED. Existing import must remain unaffected
   on follow-up failure. This remains F1's responsibility; Work2 changes no Core.
2. Administrator confirms the existing CHILLOUT_READ_KEY and existing private
   repository read access CORE_REPOSITORY_READ_TOKEN (or inherited equivalent)
   for the pinned checkout. No credential values are requested in chat.
3. Install the prepared private configuration's CATALOGUE_PRESENTATION_B64 as a
   repository/environment secret and its CATALOGUE_PRESENTATION_SHA256 as a
   variable. It contains only the existing maps and fixed scope, no access keys.
   Set verified CHILLOUT_ORIGIN and CATALOGUE_HTTP_URL (the fixed daily-catalogue
   path). Confirm CATALOGUE_INDEXABLE as true for indexable product/category
   publication, or false for explicit noindex publication; other pages preserve
   their established indexing controls. No new products/routes are enabled.
4. Administrator creates/confirms `github-pages-routine`, main-branch-only, for
   this authorized machine routine without a per-run required reviewer. Keep the
   original `github-pages` environment and required owner reviewer unchanged for
   manual releases. Bind only the existing read/config secrets to the routine
   environment; Pages/id-token permissions are limited to this job. This is the
   concrete environment change to review before activation, not a global removal
   of protection. The routine flag must remain off until this policy is configured.
   Both release paths verify the latest successful deployment across these two
   environments, so an older owner plan cannot ignore a newer routine release.
5. Review/merge the website PR, verify current baseline artifact availability and
   previous failed/unknown attempts, then enable CATALOGUE_DAILY_ENABLED. One
   first manual daily_catalogue dispatch must prove end-to-end release and served
   receipt. Then observe one ordinary scheduled run. No polling campaign or new
   run is a substitute for those two outcomes.

Rollback: disable CATALOGUE_DAILY_ENABLED immediately; retain the last complete
Pages artifact and catalogue-version receipt. Revert website commit if needed.
Use the existing owner-release rollback procedure for an actual deployed defect.
No source profile self-renewal, DB privilege change or new scheduler is included.

The activation batch still needs administrator/F1 evidence. Code verification
and dated catalogue replay are not claims of live HTTP availability, publication
or daily unattended operation.

### Verification recorded for this integration

143 website tests, 25 workflow/operational-guard tests and 14 existing pinned
artifact-lookup Node tests PASS. Workflow YAML parses; git diff whitespace check
passes. The full dated 157-input run through the actual receiver/compositor takes
11.26 seconds; a synthetic eligibility loss takes 11.04 seconds and changes the
priced count from 146 to 145 without changing any of the 157 registered routes.
All 86 beta files remain byte-identical. Same-input replay is unchanged; a fresh
job root with a matching public receipt skips rendering. The first integration
attempt exposed a renderer temporary-directory cleanup mismatch with the handed
job's staging rename; this was corrected and the full scenario then passed.
No live HTTP request, deployment or new browser/image test is claimed.

The prepared private presentation configuration has compressed SHA-256
07ae789b5c673b3e74d068cdf1625ec0416283ce3b491cbc52a0ace6e834ace0
and is supplied privately to the owner. No private product identifiers, raw
catalogue or access credentials were committed in this repository.


## Explicit multi-feed provenance

The website accepts the existing `chillout.catalogue-files.v1` descriptor with
`source_run` unchanged. A `chillout.catalogue-files.v2` descriptor instead requires
a non-empty `source_runs` object mapping feed IDs to import-run IDs; both keys and
values must be non-empty strings, and `source_run` must be absent. The shared
Chillout receiver validates the complete descriptor before the website consumes
it. No source identity is inferred from product payloads.

For v1, the version key remains the SHA-256 of the existing compact sorted JSON
object containing export_id, revision, delivery_revision, source_run and
payload_sha256. For v2, replace source_run with source_runs and add
version="chillout.catalogue-files.v2". JSON uses sort_keys=True,
separators=(",", ":"), ensure_ascii=True, then UTF-8 encoding. Source-map ordering
does not change the key, but any feed or run change does.

The public v2 receipt retains the same six fields as v1 and uses
version="sjekkpris.catalogue-publication.v2". Its source_sha256 hashes the source_runs
object using the same JSON encoding. Feed/run identifiers stay in private job
checkpoints. The public reader accepts both exact receipt schemas; existing HTTP,
anti-rollback, no-op and second-read checks remain. The v1 source hash still hashes
the original source_run UTF-8 string directly.

The workflow pins Chillout receiver 71819922b5ddea6545d79dea343ff96586235cc0
for v1/v2 descriptor validation; the original 44a receiver rejected v2.
Website support alone is not evidence of an installed receiver, expanded product
scope, a live multi-feed delivery or publication. The declared presentation maps
and scope remain authoritative for the complete product set.

## Content no-op and subset boundary (local implementation, 2026-12-28)

The ordinary `python -m tools.daily_pages` path now supplies the verified baseline
and private presentation directory to the existing job. No workflow, cron, HTTP
receiver pin, secret, active scope or permission changes are part of this change.
The existing independent receive, currentness/expiry checks, reconciliation,
post-render current read and pre-publication recheck remain required.

A new hash-only `catalogue-content.json` proof binds the exact payload hash,
descriptor scope/counts/contract, source binding, expiry, presentation inventory
the complete renderer/runtime input fingerprint and complete public content tree. Only the two fixed proof files are excluded
from that tree hash. Export ID, journal/delivery revisions and evaluation time
alone do not force publication. No fields are deleted from the payload: price,
stock, shipping, ranking, observation timestamps and future fields all count.
Before rendering, the job compares these inputs with the proof in the verified
actual public baseline. The renderer fingerprint conservatively covers root and
tools Python files, assets, workflow/dependency declarations, Python/Pillow
versions, origin/indexability and the authorized presentation inventory. Matching
inputs plus verified baseline content/receipt, exact routes and a successful new
current-authority read allow zero render calls. Input mutation during the recheck
stops. Changed inputs and missing legacy proof use ordinary render/recheck.
Reordered payloads are not considered identical. An expiry or source change still
produces a candidate; expired or revoked input is refused by the receiver.

The old six-field publication receipt is unchanged. On `content_unchanged`, the
job stages the EXACT verified public baseline with `ready=false`, preserving its
receipt and the existing rollback-artifact retention path. A fresh receive
receipt stays private and does not claim a new public version. Missing legacy
content proof forces a normal candidate; malformed or unbound proof stops. The
first ordinary publication after a separately approved merge establishes the
proof; no bootstrap dispatch is required by this implementation.

`daily_catalogue_receiver.select_presentation` is a local, pure adapter tested
with the existing renderer. Inputs are the complete authorized map, a separately
verified EXACT delivered scope, verified payload and routes inspected from the
actual published baseline. It checks delivered IDs are a subset of the explicit
upper set, exact PID/alias/detail/index agreement, registered unique routes,
category paths and preservation of all published product/category routes. It
returns the existing three-file map shape, preserving every retained row/field.
Unpublished, undelivered candidates may be omitted; a missing public product or
category stops. A retained product must still be delivered with current approved
presentation/eligibility (including no-offer pages); old prices are never copied
as a fallback.

**Opt-in producer contract:** `chillout.catalogue-files.v3` always uses
`source_runs`. Its exact `scope` is distinct from
`selection.authorized_scope`; `selection.version` is
`chillout.catalogue-selection.v1`. `selection.profile_sha256` matches the
separately confirmed configuration. `selection_sha256` binds canonical JSON of
`{selection, scope, payload_sha256, manifest_sha256}`. This is integrity checking,
not a new grant. The ordinary receiver still checks current authority and expiry.

Opt-in configuration is `scope.json.selection` with exactly `version` and
`profile_sha256`, inside the existing hash-bound private three-file presentation
package. Only with this setting are that package's product IDs an upper set.
No new secret is needed. The site derives exact IDs from the authorized unique
namespace/local_slug map; standard product details need no product_id field.
The resulting set must match the descriptor's exact scope hash and counts.
`receive` and `descriptor_check` get exact Scope plus the separate
`authorized_scope` and `profile_sha256` arguments. The existing HTTP preflight
already holds the bytes: no second GET or alternative transport is introduced.
The full module verifier must support these arguments before opt-in activation.

Private checkpoint validation repeats the same binding checks. After baseline
verification, the site projects a separate private `selected-presentation`
directory and refuses any lost public product/category URL. The upper map is
never overwritten. Existing v1/v2 exact Scope and the active 215 configuration
are unchanged. No live subset delivery or unattended operational PASS is claimed
by local synthetic tests. Producer pin and actual pair-fixture verification must
be recorded before declaring the combined installation package ready.

The reviewable receiver pin is `58a549b75113efe4e9494fee0f576cff1dc7482e`.
Both catalogue jobs use the same full repository checkout and existing
`pydantic>=2.9,<3`, `httpx>=0.28,<0.29` dependencies. The actual import closure
includes `catalogue_files`, `http_catalogue`, `catalogue_diagnostics`,
`export_contract`, `product_plan`, `taxonomy.model`, `locales` and package
initializers. Do not copy only the verifier file or omit the locale helper.

The explicit offline pair suite imports these real private modules from a
separate authorized checkout. Only HTTP transport and fixture time are replaced;
the real verifier and atomic checkpoint execute. The shared wire fixture is
synthetic and does not establish live authority. The rich site fixture separately
exercises 215-page rendering, four later transport identities with zero renders,
retained no-offer HTML, and refusal to drop a published member. Run:

```
PYTHONPATH=.:tests:/path/to/authorized-core/src python -m unittest discover -s tests/integration -v
```

This explicit suite is separate from public PR CI, which has no private checkout
or credentials. Failure to provide the pinned dependency is an import failure,
never a skipped or claimed successful pair test. No live API call is made.

Regression commands (offline, synthetic):

```
PYTHONPATH=.:tests python -m unittest test_catalogue_content test_catalogue_selection test_catalogue_selection_boundary test_daily_catalogue_job test_daily_pages test_catalogue_receive_boundary test_declared_catalogue_scope test_compose_catalogue test_delivery_candidate -v
python -m unittest discover -s .github/scripts -p 'test_*.py' -v
```

Learning: a fresh transport receipt is not a fresh public publication. Preserve
the latter on no-op, and bind expiry plus unrendered eligibility inputs as well
as visible bytes. Separately, exact membership and an authorized upper set are
different contracts. These boundaries are reusable; another Property needs its
own maps, authority and producer agreement. No private platform evidence or code
is part of this website change. Rollback remains the existing verified artifact
and owner-release process; this PR performs no rollback or operational action.

### Distinguish baseline failures from selection retention

The CLI's final `daily_pages_stopped` line is deliberately generic. It is not
evidence that `reconcile_runs` failed. Read the LAST entered phase: receipt read
and artifact comparison (`baseline_receipt`), current deployment confirmation
(`baseline_identity`), baseline inventory (`baseline_inventory`), or explicit
membership/route preservation (`selection`). A small exact allowlist of fixed
site-owned guard codes is emitted as `daily_pages_stop_reason`; all other
exceptions remain `unclassified`. Exception text, paths, payloads, HTTP bodies,
subprocess output and credentials must never be logged. No retry is introduced.

A verified delivery may be a subset of its authorized upper map, but it must
still cover every published product/category route. A smaller delivery cannot
replace an established public catalogue merely because descriptor verification
passed. The producer must supply current qualified retained presentation,
including a no-offer member when appropriate. The site cannot invent authority,
expand the verified scope, delete a public route, or reuse stale offers/HTML to
make the job pass. Receipt or deployment mismatch must still stop first.

The 2026-12-29 investigation and historical uncertainty are recorded in the
[existing coordination evidence](https://github.com/chillout-labs/chillout-platform/pull/309#issuecomment-8191622379).
Old generic logs cannot retrospectively establish which exception occurred;
successful present-day baseline reads are not proof of the historical HTTP
response. Synthetic regressions cover baseline mismatch/change, missing public
membership before render/no-op, complete retained no-offer presentation, and
sanitized stop reporting:

```
PYTHONPATH=.:tests python -m unittest test_daily_pages_stop test_daily_pages test_catalogue_selection_boundary test_catalogue_content
```

This diagnostic change requires no verifier pin, workflow, cron, secret, profile,
scope or checkpoint migration. Rollback is the inverse of this code/test/doc diff
on the reviewed main; it restores the old generic diagnostics without changing
public bytes or private/runtime state. A code rollback does not resolve a
producer's missing qualified member and grants no rerun/publication authority.
