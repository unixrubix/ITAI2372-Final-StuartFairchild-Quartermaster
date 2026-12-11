# Equipment Scanner v1.2 — Stability update

## Upgrade
Back up your existing data directory and .env. Extract these files into the existing Compose project directory, preserving data, .env and the project name. Do not run docker compose down -v. Existing Ollama models and SQLite inventory are retained when the project and mounts remain unchanged.

Run `docker compose up -d --build --force-recreate scanner`. To apply changes to Ollama debugging or GPU settings, also run `docker compose up -d ollama`.

Open http://localhost:9000. For a fresh installation run `docker compose up -d --build` and `docker compose exec ollama ollama pull qwen3-vl:8b`.

## Configuration
See .env.example; merge desired settings into your existing .env (do not overwrite existing model or URL overrides). Defaults: context 8192, output 2048, read timeout 900 seconds, Gunicorn timeout 1200 seconds, two workers, thinking disabled. Keep Gunicorn timeout longer than the read timeout. After changing scanner settings run `docker compose up -d --force-recreate scanner`. After changing OLLAMA_DEBUG recreate ollama as well. Debug logs may contain sensitive information.

GPU: Windows Docker Desktop with WSL2 and NVIDIA drivers. GTX 1660 Ti 6 GB may require CPU offload with 8B; optionally pull qwen3-vl:4b and set OLLAMA_MODEL accordingly. Increasing context consumes memory. Original 2400px image limit is retained for label legibility.

## Diagnostics
- `docker compose logs -f --tail=50 scanner ollama`
- `docker compose exec ollama ollama ps`
- `docker compose exec ollama nvidia-smi`
- `docker compose exec scanner printenv GUNICORN_CMD_ARGS`
- `docker compose exec scanner gunicorn --print-config app:app`

## Version history
- 1.0: vision extraction, manual review, SQLite inventory, CSV export.
- 1.1: NVIDIA GPU reservation, Qwen3-VL, disabled thinking, detailed Ollama errors, 900-second read timeout.
- 1.2: configurable context/output/read/worker timeouts, 8192 context default, two workers, access logs, scan duration logs, JSON Flask errors and non-JSON frontend handling, optional Ollama debug logs.

The application is intended for trusted private networks; no authentication. Verify extracted identifiers before saving. Runtime CUDA and Docker integration require testing on the target machine.

## v1.3 — White label detection
Default mode detects bright, low-saturation regions with OpenCV, crops candidates and sends one compact contact sheet to Ollama. Preview detected labels before inference. Lower brightness for dim labels; increase color tolerance for tinted labels. Up to LABEL_MAX_CROPS (default 8) largest candidates are selected. Full photograph mode remains available. No automatic full-image fallback. Detection is heuristic: reflections and white components may be selected, and small, rotated or shadowed labels may be missed. The contact sheet may reduce small text resolution. Verify the preview and all results; manually crop missed labels if needed. GPU settings and inventory schema are unchanged. Upgrade by replacing application files and rebuilding scanner; retain data, .env and Compose project name.

## v1.4 — Hybrid recognition
Default OCR + Barcode uses CPU Tesseract and ZXing, no Ollama request. Hybrid AI sends OCR evidence as text; Vision AI sends images. AI failure leaves local results available. Individual crops are previewed and can be excluded before scanning. OCR runs four rotations with contrast enhancement. Raw OCR and decoded barcodes appear in Recognition evidence. Named MACs are stored in the existing text column as MAC0=AA:BB:CC:DD:EE:FF; legacy plain addresses remain supported. Conflicts require manual review. No automatic correction of identifiers. Tesseract was selected instead of PaddleOCR for smaller installation and simpler CPU deployment. No freehand crop editor or live server-side progress in this release.

Upgrade: back up data, retain .env and project name, extract files over existing installation, then `docker compose up -d --build --force-recreate scanner`. Open http://localhost:9000. Existing Ollama model and database are retained. Start with OCR + Barcode. Use Hybrid AI for interpretation of installer labels. Unlabeled barcode values remain evidence only. Review all fields before saving. Python syntax and reference-text parsing tested; Docker build, ZXing runtime and actual photograph accuracy not tested here.

## v1.5 — recognition accuracy

Upgrade by replacing application files, preserving `.env`, `data/` and the Compose project name. Run `docker compose up -d --build --force-recreate scanner`. Port 9000 and existing database schema are unchanged.

- Confidence-filtered Tesseract lines; best rotation and preprocessing variant selected instead of concatenating all rotations.
- Grayscale, CLAHE/sharpening and adaptive threshold; conservative perspective correction for convex quadrilateral labels.
- Barcode decoding across original/enhanced images and overlapping horizontal strips. Nearby explicit MAC labels may be associated spatially; unmatched decoded MACs use generic MAC= and must be named manually. Never infer interface from address order.
- Manual crop: drag on first photo, click Use crop, scan in full mode. To clear crop reselect the original file.
- Hybrid AI runs only when fields are missing or warnings exist; AI MAC suggestions are not automatically merged in hybrid mode.
- Per-label progress in `docker compose logs -f scanner`; browser still shows a waiting status, not live per-label progress.
- Optional experimental PaddleOCR 3 CPU backend: set INSTALL_PADDLE=1 and ENABLE_PADDLE=1 in .env, rebuild. First use may download models; optional dependency/runtime not tested. Default remains Tesseract + ZXing.

Limitations: no original circuit board photo available; no measured accuracy improvement. Dictionary-based model correction, targeted character whitelisting and live browser progress deferred. Review all identifiers manually, including spatial associations. PaddleOCR may require additional dependency adjustments. No Docker/GPU runtime test performed.

## v1.6 — general-purpose recognition

All detected regions are selectable and selected by default. The legacy LABEL_MAX_CROPS setting is ignored. Select all, clear and invert are available. Automatic mode combines light and dark region detection; full photograph mode remains available for text without distinct label boundaries. Native resolution is retained for local OCR, subject to the existing upload and image safety limits. Preview and vision images are resized separately. Multiple manual rectangles can be added on the first photograph; reselect files to clear them.

Tesseract, PaddleOCR and barcode decoding have independent checkboxes. Tesseract is enabled by default; PaddleOCR is optional (INSTALL_PADDLE=1 in .env, rebuild, then check PaddleOCR). OCR does not require barcodes. Unassigned barcode identifiers remain evidence for manual review. AI suggestions are not restricted to decoded barcodes. Sparse text OCR and inverted contrast variants are added. No live browser progress or cancellation, dictionary, targeted character whitelisting, or full spatial evidence interface in this release. Per-label progress remains in Docker logs. Automatic light/dark detection is heuristic, not a dedicated text detector. Paddle runtime and Docker build not verified.

Upgrade by backing up data and .env, extracting the ZIP over the existing app files, and running `docker compose up -d --build --force-recreate scanner`. Existing SQLite schema is unchanged. Host port 9000 is retained.

## v1.7 — ROI-guided Vision AI verification

Default brightness 150; brightness and color tolerance persist in browser local storage. Vision mode optionally requests normalized 0–1000 text and barcode bounding boxes from Qwen. A labeled contact sheet maps predicted regions to native-resolution rectified label crops (full-image mode maps to original photos). Verification tries exact region, padded regions and associated label; full-image fallback is off by default. Blue and green overlays show model hints, not independently confirmed positions. OCR and barcode checks are independently selectable. Barcode checking is limited to serial and MAC identifiers. Similar-character suggestions require explicit acceptance; original evidence remains visible. No barcode is required. Missing/invalid hints can leave a field unverified. No database schema changes.

Upgrade: back up data and .env, extract over existing application, run `docker compose up -d --build --force-recreate scanner`. Keep existing Compose project name. For Vision AI only, choose verification mode None. For targeted verification enable Tesseract and/or PaddleOCR and the desired verification checkboxes. If model output is truncated, consider increasing OLLAMA_NUM_PREDICT and OLLAMA_NUM_CTX within available memory. Live model localization, real barcode accuracy, PaddleOCR and Docker deployment are not validated here. The UI shows contact-sheet overlays, not original-photo overlays for detected labels. Individual field rescan and automatic calibration are deferred.

## v1.7.1 - Docker startup hotfix
Include verification.py in the Docker image. No recognition or database changes. Docker runtime not tested.

## v1.8 — shared spatial code verification
Vision prompts explicitly include QR, Data Matrix and linear codes. Code decoding caches each native crop rectangle and shares results across fields, including fields with missing AI coordinates. Exact values are reserved before fuzzy matching; serial prefix alternatives and edit distance support review suggestions. Compatible candidates are ranked by similarity and proximity, with ambiguous matches left for review. Orange markers show decoded code centers on mapped contact sheets. Exact MAC value matches do not prove interface assignment. No automatic correction or database change. Full-image fallback remains opt-in. OCR remains independent and optional codes are not required. Dockerfile retains the v1.7.1 module copy fix. Tests: Python compilation and synthetic candidate matching (including supplied serial and four MAC values); live ZXing, Qwen, PaddleOCR and Docker not tested. Upgrade as above. Full polygon overlays and automatic correction deferred.

## v1.9 — Streamlined workflow and editable inventory

- Vision AI is the initial recognition engine; settings persist per browser.
- Collapsed scanner settings include manual cropping and debug visibility toggles.
- First (largest) detected label is selected by default; expand Other detected labels to select more. Full photograph and manual crop modes process all supplied images.
- Verification suggestions appear below the corresponding record field; debug evidence and overlays are optional.
- Inventory rows can be edited, individually deleted, or selected for bulk deletion. Deletion is permanent after confirmation; CSV export reflects saved changes. No database migration required.
- Back up data and .env, extract over existing application, then run `docker compose up -d --build --force-recreate scanner`.
- Python and JavaScript syntax checked; Flask inventory integration test blocked by missing Werkzeug. Live browser, Docker and model inference not tested.

## v2.0 — Batch queue
Open `/batch` or use Batch queue in Manual mode. Each uploaded image is one job; saved browser scanner settings are captured on upload. Review and save each record, or use Fix to load the original image and recognition evidence in Manual mode. Rescans are prioritized after the active job. Pause finishes active work; Cancel discards unsaved jobs and pauses the queue. Resume to process new uploads. Queue data and images are stored in SQLite under the existing data mount. Saved/cancelled job images are removed. A Linux file lock elects one batch worker across Gunicorn processes; interrupted processing is requeued when a worker starts on the next request. Existing inventory schema is unchanged. Normal independent manual scans are not serialized with the batch worker. Back up data before upgrade. Live Docker/Ollama and browser testing required.

## v2.1
- Shared navigation and settings page; scanner defaults remain browser-local.
- Ordered editable regex templates stored in SQLite; batch jobs snapshot rules at enqueue/rescan.
- MAC comparison ignores delimiters; final MACs retain colon formatting. Serial prefixes removed from recognition output. Existing saved rows are not rewritten.
- Wider auto-growing batch MAC textarea and Fix button.
- Unique batch save endpoint fixes v2.0 startup conflict.
- Regex rules are intended for trusted administrators; Python regex syntax supports capture groups. Default serial prefix rule may strip a legitimate SN prefix; disable or narrow it when needed.

## v2.2
- Discard individual review jobs, removing queued image data.
- Batch inventory edit toggle, individual and bulk deletion, CSV export beside toggle.
- Expand original image beneath review row; zoom with +/− and Fit, pan with scrollbars. Manual originals use the same viewer.
- No database schema changes.

## v2.2.1
Fix batch page JavaScript initialization order: DOM lookup helper and fields initialized before event handlers. No database or configuration changes.


## v2.3
- Right-aligned batch queue and inventory controls.
- Skip unchanged polling redraws; preserve open image viewport scroll on changed state.
- Deduplicate acceptance buttons per field and suppress values already present, including normalized MACs and serial prefixes, in both views.
- No database or dependency changes.

## v2.4 — Navigation and UI cleanup
- Shared full-width navigation: Batch, Manual, Settings; title and version in bar.
- Inventory edit button highlights when active; bulk delete above selection column.
- Settings help on hover, keyboard focus or click.
- Inventory management removed from Manual; manual saving and Fix remain.
- No database or recognition changes.

## v2.4.1 — Stable inventory toolbar and default Batch page

- Inventory toolbar is outside the horizontally scrolling table, keeping the title and buttons aligned when edit mode changes table width.
- `/` redirects to `/batch`; Manual is now `/manual`. Existing `/?fix=ID` links redirect to `/manual?fix=ID`.
- No database or dependency changes. Python and JavaScript syntax checked; live browser and Docker tests not performed.

## v2.4.2
- Separate bulk delete toolbar from table headers; dedicated selection column in edit mode, vertically centered headings.

## v2.5 — Live Scan
Live Scan is first in navigation; Batch remains the landing page. Use a phone on the same LAN. For trusted HTTPS, set `LIVE_HOST` in `.env` to the server LAN IP or DNS name (without port), then run `docker compose -f compose.yaml -f compose.https.yaml up -d --build`. Allow TCP 9443 through the host firewall for the local network. Export the Caddy CA using `docker compose -f compose.yaml -f compose.https.yaml cp caddy:/data/caddy/pki/authorities/local/root.crt ./scanner-root.crt` and install/trust it on your phone (iOS additionally requires enabling full trust in Certificate Trust Settings). Open `https://YOUR_HOST:9443/live`. Only trust a CA you control; do not distribute its private key. Alternatively use an existing trusted HTTPS proxy. HTTP port 9000 remains available. Do not expose this unauthenticated application to the internet.

Start camera, choose Continuous or Grouped. Continuous uses brightness, edge strength and frame stability heuristics, not a trained label detector. Manual capture bypasses those heuristics. Grouped captures up to four photos and submits them as one full-image job. Settings are browser/origin-local, so configure on the phone's HTTPS origin. Camera zoom/torch/vibration depend on browser and hardware. Uploads retry on reconnect or via Retry; pending images are in memory only and lost if the page closes. A lost response after a successful upload may cause duplicate jobs on retry. Image similarity is consecutive-frame only, not inventory identity matching. Review serial/MAC duplicates manually. The existing queue remains the source of truth. Keep the page open and phone unlocked. No live camera or Docker deployment test was performed.

## v2.6
- Mobile camera-first layout, responsive hamburger navigation, overlay start/stop, vertical zoom, torch, capture and session counter.
- Continuous default; grouped manual captures auto-submit at configured group size (1–4), or on explicit camera stop. Settings are browser-local.
- Failed-upload retry hidden by default; enable in Live Scan settings. Online retry remains active.
- AI failure review rows expose Retry, preserving original images and settings and prioritizing the job after the current scan. A paused queue stays paused.
- Keep your working Caddyfile and HTTPS certificate volumes when upgrading. No database migration.
- Python and JavaScript syntax checked; live camera, Docker and browser rendering not tested.
