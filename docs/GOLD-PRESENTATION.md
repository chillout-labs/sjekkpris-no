# Gold: optional sourced product presentation (local first increment)

Observed 2026-12-17 against main c5522eee: `product_body` already accepts rich
presentation, but the ordinary `build` caller never supplied it. This change
connects a deliberately narrow optional input to that existing build function.
It is not an operational activation or a new platform API.

## Caller boundary

`build.build(client, out, base='/', noindex=True, presentations=mapping)` accepts
a mapping keyed by existing `(namespace, local_slug)`. Omit it for the unchanged
ordinary path. Products outside the actual catalogue fail before output is
replaced. The receiver, workflow, cron, scope, URL maps and public receipt do not
consume this input and are unchanged.

Each entry has an `identity_sha256` from
`gold_presentation.identity_hash(comparison['identity'])`, a `sources` list, and
optional `summary`, `about`, `attributes`, `specs`. The hash binds the exact
received identity, including its categories/image where present. It is not a
signature, authorisation, approval, or proof of source freshness. An already
approved upstream producer must supply the content and provenance; the website
does not infer approval or make new product decisions.

Sources have exactly `id`, `label`, public HTTPS `url`, and ISO `checked_on`.
No query strings, credentials, literal IPs, local/internal hostnames, clickout
paths or known private key/product-ID prefixes are accepted. There is no source
network fetch. Checked-on means the producer's source-check date, not the
current build date, offer confirmation, or a new independent website check.

Narrative facts have `text` and nonempty `source_ids`. Attribute/specification
facts have `label`, `value`, and `source_ids`; include the approved unit in the
value. All references must resolve uniquely; unused sources and duplicate
attribute labels fail. Every displayed fact receives numbered citations; the
same page renders an escaped ordered source list. Unknown fields fail closed.
Missing enrichment keeps the existing page. Invalid supplied enrichment fails
the local build; it is never silently displayed as trusted content.

No prices, offers, route changes, images, variants, history, alternative-product
decisions or arbitrary HTML are allowed through this input. The current
presentation APIs used by the historical design preview remain intact.

## Verification

Run from the repository root, with existing Python dependencies:

```sh
PYTHONPATH=tests:. python -m unittest test_gold_presentation test_product_ui test_presentation -v
```

The new synthetic tests exercise the real file-producing build with stubbed
catalogue/offer reads. They check source rendering, no-offer behavior, unchanged
price hero/merchant table, other pages, scope and identity mismatch before
output replacement, key-prefix rejection, malformed provenance and no input
mutation. No private product IDs, GTINs or evidence are used.

## Remaining / review boundary

This is an implemented local view-data connection, not end-to-end Gold data
delivery. A separate producer/receiver contract must bind approved enrichment
to the existing payload and current Property before any daily activation.
No manual per-product entry is proposed as the permanent integration.
Real history needs dated observations and time-axis handling. PR37 variant
semantics and permanent route decisions remain separate; this increment does
not merge that old branch or alter its behavior.

Review the synthetic rendering and focused regression evidence before merging.
No merge, dispatch or publication is authorised by this document. Rollback of
this increment is a normal code revert; no data migration, runtime setting or
new secret exists. Existing daily builds supply no enrichment.
