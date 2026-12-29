# Ready notification admission

The existing `pages.yml` main workflow accepts an optional ready notification:
`daily_catalogue=true`, plus five strings: `catalogue_property_id`,
`catalogue_export_id`, `catalogue_export_revision`, `catalogue_manifest_sha256`,
`catalogue_signal_id`. All five empty preserves the ordinary schedule/manual path.
Partial or mixed operative modes fail before catalogue HTTP access.

The signal ID is SHA256 of UTF-8, sorted-key, compact JSON over:
`property_id`, `environment`, `export_id`, integer `revision`, `manifest_sha256`,
`repository`, `workflow`, `ref`. This receiver fixes the target to
`sjekkpris-no`, `test`, `chillout-labs/sjekkpris-no`, `pages.yml`, `main`.
The run name is `catalogue-ready:<signal_id>`; the title is correlation only,
not evidence of successful receipt or publication.

The event, workflow path, branch and first attempt are validated. The authorized
presentation must agree on Property/environment. Every verified initial read,
checkpoint reuse and subsequent current read must match the signalled export,
revision and manifest. The existing verifier remains responsible for expiry,
revocation, currentness, payload checksums and exact delivered/upper scope.
A newer export is a mismatch, not an implicit replacement.

No new URL, credential or publication authority comes from the event. Existing
read credentials, verifier pins, presentation, default gates and four cron slots
remain unchanged. The existing pre-render no-op still requires a verified public
baseline and complete rendering inputs; live authority/currentness checks remain.

The shared `pages` concurrency group and `cancel-in-progress: false` remain.
GitHub queueing is not a distributed exactly-once lock: a cron run can race a
notification, and pending runs can be replaced. A completed workflow/title alone
is insufficient; producer reconciliation must inspect the actual daily-catalogue
job and treat failed, cancelled or unknown outcomes as requiring reconciliation.
No automatic retry is introduced.

Activation requires a reviewed receiver merge and separately coordinated producer
installation/configuration with an existing authorized Actions-write reference.
This code creates no credential and grants no operational start. Rollback disables
the producer signal first; empty-input ordinary schedule remains supported, then
revert this receiver change through the normal reviewed process if required.
