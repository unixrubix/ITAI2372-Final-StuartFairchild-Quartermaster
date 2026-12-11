# v0.6.3.4 — Compact recognition and repetition recovery

Scanner schema omits generated notes; missing serial/MAC feedback is local. Selective retries request only unprotected fields; optional regions retain annotation support. Streaming detects repeated suffixes and closes the response early; server-side cancellation timing depends on Ollama. Recovery retains complete fields and narrows subsequent requests. Scan budgets default to 2048/512 tokens (full/selective), repeat penalty 1.1, retry temperatures 0/0.15/0.3. Catalog retains nonstreaming recovery. No schema migration. Host configuration unchanged. Live inference and Docker deployment not tested.

# v0.6.3.3 — AI JSON recovery

Shared scanner/catalog JSON validation, safe trailing-comma and fence cleanup, up to two retries, adaptive output/context limits, conservative partial recovery with review feedback, and separate AI attempt count. Optional raw response diagnostics in /data/manager/ai_debug (disabled by default; up to 100 files; may contain equipment identifiers). Existing scan limits and host settings retained. No database migration required. Mocked response tests and Python compilation passed; live Ollama and Docker not tested.

# v0.6.3.2 — Review retries and timestamps

Retry is available on every review row and preserves nonblank edited fields, including N/A. Clear fields before retrying to refresh them. Scanned time records completion of the latest attempt; review rows sort newest scanned first. Legacy scan times are unknown; legacy review counts start at one. HTTPS defaults to 10.1.10.21:9444. Qwen3-VL remains the default.

## v0.6.3.1 — Database migration and image search fixes

- Serialize catalog column migrations using SQLite BEGIN IMMEDIATE.
- Separate web and image engine settings and diagnostics; default Bing and Bing Images, disable Brave in bundled configuration.
- Rank exact model image results, try direct images then thumbnails, validate each redirect destination, log rejected candidates.
- Exponential process-local engine cooldown. Existing research data retained; legacy settings without image engines drop Brave web selection.
- Existing saved query and job delays are retained; recommended query delay 10 seconds.
- Validation: Python compilation and isolated six-process SQLite migration test. Full Docker and live image downloads not tested.

## v0.6.3 — Research stability and images

Research uses configurable 16K context, 2048 output tokens and 900-second timeout. Context errors reduce source text and retry. Model options are hidden and excluded from completion; legacy column retained. Image-only research uses manufacturer metadata, decoded Brave thumbnails and image search when supported. Manual URL and upload protect images. Search requests include internal IP headers, process-local cache and cooldown. Existing settings are retained. Alternative providers remain untested.

# v0.5.1 — Room dropdown styling

Room options now use a compact Filter-style popup with blue selection highlights, click-to-toggle multiselect, and outside-click/Escape dismissal. No database changes.

# v0.5
- Uniform inventory dropdowns; persistent project-specific browser sorting.
- MAC N/A and optional IP address, including CSV export and manual/review editing.

# v0.4.1 — Label synchronization fix

Draft fields containing braces are excluded from inventory. Edits save after leaving the field. Label-managed obsolete rows without serial, MAC or image evidence are removed; existing unmatched manual or scanned records are preserved. Legacy malformed rows without evidence are cleaned on upgrade. Existing exact matches are adopted. Review other legacy orphan rows manually.

# v0.3.2 printing hotfix

Print labels opens a separate visible print-only window. Click Print after the font loads. Allow pop-ups for the HTTPS site. No database or Caddy changes.

# v0.3.1 browser printing hotfix

Print stylesheet isolates the label container from application navigation and keeps prepared pages available after print. Browser print waits two animation frames. ODT export unchanged. Physical printer testing pending.

## v0.2.1
- Fix Dockerfile omission of identity.py, causing review jobs to fail.

## v0.2
- Instruct model default; associated label verification default.
- Per-job timestamps and cancellation; settings layout and inventory toolbar updates.
- Project-scoped recognition hints and conservative identity reconciliation.

# v0.1
- Integrate Scanner v2.6 and Label Generator v2.5 source.
- Add SQLite project scope, project dashboard, shared sidebar, inventory filters, mobile camera shortcut, label-to-inventory synchronization and exact-match review merge.
- Preserve original OCR/AI pipeline, label templates, print and ODT functions, supplied Caddyfile.
- No generated QR codes. See README for pending scope and validation limits.

## 0.3
- Reset mobile capture count per camera start.
- Latest accepted annotated scan per inventory row, project-scoped picture link, automatic deletion with record.
- Preserve AI field/label associations where available; separate unlocated values.
- Add evidence tables automatically; retain prior inventory and settings.

## v0.3.3 — Printing rollback
- Restore v0.3 browser printing and navigation styles exactly. Revert v0.3.1 and v0.3.2 printing changes. No database changes.

## v0.4
- Label toolbar reorganization and natural ascending field sort.
- Debounced label autosave and project rename/duplicate in Manage projects.
- Inventory column sorting in both directions.

## v0.6 testing preview
Shared catalog, automatic definitions, SearXNG/Ollama research, editable requirements and resources. Research starts on first request; search failures are retained for retry. Existing inventory is preserved.

## v0.6.1
- Fix Flask startup endpoint collision between batch image and catalog image routes. Catalog URL unchanged.

## v0.6.2
Targeted catalog research, exact model filtering, partial snippet and thumbnail retention, manufacturer domains, PDF extraction, queue controls, retry backoff, activity and provider diagnostics. Optional API providers are untested. Scan priority defers new research while batch scans are queued; active research is not interrupted.
