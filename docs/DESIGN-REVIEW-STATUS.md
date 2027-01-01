# Product design review — 15 October 2026

Historical checkpoint from 15 October 2026. This is not current deployment status.
Subsequent approvals, merges and publication are recorded in `DESIGN_STATUS.md`.
See `docs/DESIGN-JOURNEY.md` for the current beta scope.

## Reference

The approved `SjekkPris-designpakke-v1.zip` (12 October), its HTML prototype and desktop/mobile reference PNGs were recovered and inspected. The existing three-column desktop hero, mobile name-before-image order, mint price panel, search header and responsive offers remain the design basis.

The later agreed price decision takes precedence over the prototype: item price by default, synchronized “Inkluder frakt” toggle. Unknown shipping is never zero shipping.

## Changes

- Integrated the catalogue-delivery changes from main without replacing the design renderer.
- Product hero and shared cards use validated public images and supplied responsive variants.
- Catalogue and offer requests ask for Norwegian metadata (`locale=nb`).
- Brand and translated categories render from real data; full category path is expandable.
- Removed duplicate category text in specifications and duplicate mobile item price.
- Added repeatable real-product screenshot capture to the no-deploy product-preview workflow.

## Evidence

Initial integration commit: `003408656c3772d32bf2300025aaed922e8b6644`.
- Local: 79 Python tests and 3 Node tests passed.
- GitHub real-data build and output guard passed: run 38791273280.
- Real images decoded and no horizontal overflow at 390/1280px for Alligator and Baby Brezza Bottle Washer Pro (white and black).
- Twelve full-page screenshots cover the three products, two widths and shipping on/off. Screenshots were inspected, not just generated. The visual review found duplicate category text and mobile item-price repetition, addressed in the follow-up.
- Separate demo journey run 38791273171 passed, including the no-image/no-offer state. No real no-image product was present in the selected catalogue.

## Remaining boundaries

This is not a pixel-identical reproduction of the populated TV reference. Current products have one supplied image; no verified gallery, variant links, descriptions, technical specifications or price history are available in the renderer. These are not invented. Header category navigation from the reference is still absent. Product image sharpness depends on source and delivered image sizes.

The current real examples have unknown shipping, so their shipping-on screenshots show the explicit unknown-total state. Known-total winner changes remain covered by fixture/interaction tests, not by these real-product screenshots.

At this historical checkpoint, visual acceptance and merge approval were pending.
Do not use this sentence as a present-day release gate; consult the latest status log.

## 2026-12-30 — Adaptive Wide Desktop §35 (local candidate)

- Existing main renderer and routes retained; frontend CSS only. Shared shell expands to 3400 CSS px; product detail stays bounded at 1760 px. Home and filtered listing grids adapt to available space, including two mobile columns.
- Repeatable private QA: `tools/capture_adaptive_wide.py` builds 240 synthetic products and blocks external requests. Nine widths, five page types, 45 page checks, zero horizontal overflow and zero uncaught JS errors. Home/category/search at 3440 px: 9/9/9 columns (before 5/3/3). At 1366 px: 5/4/4.
- 53 targeted Python tests and 3 Node price-switch tests passed. Full Python suite (226) has identical Windows-only failure events (5) and error (1) on unchanged main and candidate; Linux CI still required.
- The fixture images and prices are demonstration data, not production proof. Private before/after images are not committed. No workflow, scope, delivery, index or deployment changes.

## 2026-12-30 — Gold+ product discovery (local candidate)

- Existing shared cards now have a bounded three-line title and compact price area. Full names remain in HTML and on the permanent product page. Homepage exposes real category counts before the product grid and increases the homepage sample to 18 without truncating search or mutating catalogue order.
- The existing search and autocomplete use the same deterministic name/brand match score (exact full name, exact model token/compact model and multiword match). No inferred product facts. All results and links remain server-rendered; the enhanced listing shows 50 matches initially and progressively reveals 50 more, with keyboard focus on the first new card.
- The ordinary build reuses each comparison already read for the product page. A presentation-only count includes eligible priced, non-stale/non-withdrawn/non-deselected offers; only exact eligible in_stock contributes to the stock filter. No new request, private identity, feed or data engine. Raw offer_count can include excluded rows and is not a distinct merchant count. Await Master confirmation of a canonical merchant identity or authoritative qualified-store aggregate before implementing the approved default store-count sort. Interim categories retain catalogue order; search defaults to relevance, price and name remain selectable.
- Evidence: actual local renderer with 240 synthetic products across supplied category paths, 54 responsive page checks at 9 widths, 9 interaction groups (more results, stock, exact/compact model, multiword, autocomplete keyboard and empty search), zero horizontal overflow and zero uncaught JS errors. At 390 px the first category card row is 336 px vs 469 px before (ordering changed, so this is not a controlled same-card result). The same long-name homepage card fixture-002 is 341 px after vs 505 px before, with its full name intact. The initial 180 category results are 50 visible while all 180 links remain HTML. Synthetic local navigation timings are not production performance evidence.
- Full suite (232 tests) repeats the same five Windows failure events and one error as unchanged main. 59 targeted Python tests and 3 Node tests passed, including a real-build regression test verifying one comparison per item, no mutation, and no public internal ID. Linux CI and real production evidence remain pending. Private screenshots are outside the repo; no workflow, scope, index, merge or deployment changes.

## 2026-12-30 - Gold+ taxonomy and contextual search (local candidate)

- Existing canonical category hierarchy supplies child and sibling links and counts; search can filter by a category including descendants and multi-category memberships. Category and brand option counts respond to the query and other active filters. No new routes, Core IDs, inferred attributes or catalogue scope.
- Existing autocomplete and search share explicit terminal Norwegian item-price clauses (`under`, `maks`, `over`, `minst`, with kr/NOK). Strict versus inclusive thresholds are preserved; missing prices and non-NOK amounts cannot match the NOK clause. Unsupported prose is still literal search. A removable criterion shows precisely what was understood; Escape closes suggestions without erasing the query.
- 61 targeted Python tests, 3 Node tests, 63 private responsive browser page checks over nine widths, 12 interaction groups, zero horizontal page overflow and zero uncaught JS errors. The actual local renderer used 240 synthetic products; price threshold boundary, category count, mobile filters, exact model, keyboard suggestions and empty state were exercised. Full Python suite (234 tests) with existing httpx dependency path reports the same five Windows failures and one error as unchanged main; Linux CI remains pending. Synthetic screenshots and timing are not production evidence.
- Store-count sorting and product-type-specific facets still require confirmed authoritative data from Master. Existing order/relevance, exact `in_stock` filter, item-price default and permanent links remain intact. No operational, workflow, index, scope or publication changes.

## 2026-12-31 - B2 navigation and private brand profile candidate

- VEDTATT: owner selected marine-blue navigation with white wordmark lettering; the original icon, proportions, favicon and original dark wordmark remain unchanged. IMPLEMENTERT: shared renderer derives the negative SVG from the exact approved original, replacing only its sole navy lettering fill. The same header applies across existing templates, with visible focus and restrained logo-derived accents.
- Brand discovery and `/merke/{slug}/` profiles are reusable server-rendered templates using existing cards and filtering. The explicit opt-in route map requires noindex, exact catalogue brand labels, safe unique slugs and nonempty scoped membership. The ordinary build does not enable it. No brand assets, canonical identities, editorial claims, history or new public routes are inferred. ADR-039 and the Web Profile require stable canonical identity before production use; resolve canonical brand ID, slug ownership, membership and licensed assets with Master in #309. The coordination read was unavailable (transport closed); do not treat this as contract confirmation.
- OBSERVERT: private actual-renderer fixture of 240 synthetic products, 72 page/width checks over all nine widths and three keyboard brand navigation/category-filter/menu checks, zero horizontal page overflow and zero uncaught browser errors. 68 targeted Python tests PASS. Full Windows suite ran 264 tests, with the same five failures and nine errors by test name as the earlier runtime log (missing Unix `resource`, POSIX mode semantics and unavailable `httpx`); Linux CI and production evidence remain pending. Synthetic screenshots are not real product data.
- Prevention: original asset hash tests and exact negative-variant byte comparison, explicit noindex rejection, route/membership and default-disabled brand tests; no new production API request or catalogue/URL/scope changes. Follow-up: verify Core brand identity contract, asset rights and index-quality gate, then integrate confirmed real profiles across discovery and product pages. No push, merge or deployment.
