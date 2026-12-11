# Quartermaster

**AI-powered equipment management, identification, verification and labeling.**

Current documented release: **v0.6.3.4** (formerly Equipment Manager).

## Quick setup

### Prerequisites

- Docker Engine and Docker Compose v2.
- Sufficient RAM and GPU memory for Qwen3-VL 8B; NVIDIA GPU acceleration requires compatible drivers and NVIDIA Container Toolkit on Linux.
- Internet access for initial model download and online equipment research.

### Installation

Extract the release into its own directory, with persistent `data` and `projects` directories one level above it. From the release directory, copy `.env.example` to `.env` if provided and no existing configuration is present. Review the model, host and port settings.

```bash
docker compose -p equipment-manager -f compose.yaml -f compose.https.yaml config --quiet
docker compose -p equipment-manager -f compose.yaml -f compose.https.yaml up -d --build
docker compose -p equipment-manager exec ollama ollama pull qwen3-vl:8b-instruct
```

The commands assume the documented bundled Ollama and HTTPS Compose configuration. For HTTP-only deployment omit `-f compose.https.yaml`; for external Ollama configure `OLLAMA_URL` and install the model on that server instead.

- Desktop: `http://localhost:9000` or `http://SERVER_IP:9000`.
- Mobile camera: `https://SERVER_IP:9444` using a trusted HTTPS certificate. Configure the Caddy hostname and certificate trust for your deployment.
- Select or create a project and begin scanning equipment.

## Project overview

Quartermaster combines the Equipment Scanner and CSV Label Generator into a single application for audiovisual installation, commissioning and inventory documentation. Manually transcribing equipment labels, serial numbers and MAC addresses is repetitive and prone to errors. Quartermaster uses locally hosted multimodal AI to extract identifiers from photographs, independently checks machine-readable codes, and presents results for human review. It also builds a reusable equipment catalog through AI-assisted product research.

The project was chosen to address a practical AV integration workflow: identifying installed equipment, tracking missing records and producing consistent physical labels without maintaining separate tools.

### Annotated Vision Scan

![Annotated Vision Scan](./images/annotated%20vision%20scan.jpg)

### Completed Scans

![Completed Scans](./images/completed%20scans.png)

### Equipment Inventory

![Equipment Inventory](./images/equipment%20inventory.png)

### Equipment Database

![Equipment Database](./images/equipment%20database.png)

### Equipment Database Page

![Equipment Database Page](./images/equipment%20database%20page.png)

## Features

- **Automatic label recognition:** extract room, device ID, manufacturer, model, serial number and named MAC addresses from equipment photographs.
- **Barcode verification:** independently decode linear barcodes, QR codes and Data Matrix codes; reconcile candidate values and suggest corrections.
- **Human-in-the-loop review:** inspect original photographs, accept corrections, edit fields, retry or discard scans before saving.
- **Mobile scanning:** camera capture and queued processing with a mobile-oriented interface.
- **Project inventory:** project and room organization, status tracking, sorting, filtering, manual additions, corrections and CSV export.
- **Automatic equipment database:** research product descriptions, categories, images, manufacturer links and expected identifiers; share definitions across projects and retry incomplete research.
- **Label generation:** editable previews, sequential numbering, CSV import, layout templates, ODT export and browser printing of 1-inch square labels.

## Technologies used

| Technology                    | Role                                                                |
| ----------------------------- | ------------------------------------------------------------------- |
| Qwen3-VL 8B Instruct          | Multimodal label extraction and AI-assisted equipment research      |
| Ollama                        | Local model hosting and inference API                               |
| ZXing                         | Independent barcode and QR/Data Matrix decoding                     |
| Levenshtein distance          | Character-level similarity for correction suggestions               |
| Python, Flask, Gunicorn       | Backend and web application stack                                   |
| Pillow, OpenCV                | Image handling and recognition preprocessing in the scanner lineage |
| SQLite                        | Persistent inventory and application records                        |
| HTML, CSS, JavaScript         | Browser interface and mobile camera workflow                        |
| SearXNG                       | Search infrastructure for equipment research                        |
| Docker, Docker Compose, Caddy | Container deployment and HTTPS                                      |

Earlier scanner releases also used Tesseract and offered experimental PaddleOCR support. These are historical technologies; their inclusion in the current build has not been verified against its dependency manifest.

## Architecture and AI workflow

```mermaid
flowchart TD
    A[Capture or upload equipment photo] --> B[Review queue]
    B --> C[Qwen3-VL vision extraction]
    B --> D[ZXing barcode decoding]
    C --> E[Normalize and reconcile identifiers]
    D --> E
    E --> F[Human review and approval]
    F --> G[Project equipment inventory]
    G --> H[Shared equipment database]
    I[Search and AI-assisted research] --> H
    H --> G
    G --> J[CSV export and label workflow]
```

### Recognition and verification

The vision model distinguishes installer labels from manufacturer labels and returns structured equipment fields. Barcode decoding provides independent evidence. The scanner lineage uses region-guided decoding, cached code results, normalized serial/MAC comparisons, exact-match reservation and fuzzy matching ranked by similarity and proximity. Ambiguous results require review. A decoded MAC value alone does not prove its physical interface assignment. Missing codes do not prevent visual recognition.

### Equipment research

Manufacturer and model identify reusable catalog entries. Research can populate product descriptions, categories, manufacturer URLs, images and expectations for serial, MAC and IP information. Partial results can be reviewed and retried. Verify research against manufacturer documentation before relying on it.

## Application usage

1. Select the active project and organize equipment by room.
2. Upload equipment photographs or capture them using the mobile camera.
3. Review queued results and compare identifiers against the source image and decoded evidence.
4. Accept valid suggestions, correct errors and save the equipment record.
5. Use inventory filters to track completed and missing equipment; export CSV as needed.
6. Review the shared equipment database and retry missing research fields.
7. Generate and print labels using the appropriate template. Use actual size (100%), 1-inch square stock, no margins or browser headers/footers; verify a test print.

## Configuration

Documented settings for v0.6.3.4:

| Setting                 |             Scanning |   Equipment research |
| ----------------------- | -------------------: | -------------------: |
| Model                   | qwen3-vl:8b-instruct | qwen3-vl:8b-instruct |
| Context window          |                 8192 |                16384 |
| Standard output limit   |                 2048 |                 2048 |
| Selective rescan output |                  512 |                    — |
| Request timeout         |          900 seconds |          900 seconds |

The configured context window is not the model's maximum supported context. Larger windows consume additional memory. Check the release's `.env.example` for exact variable names. For bundled Ollama the documented URL is `http://ollama:11434`.

| Service                            | Documented port  |
| ---------------------------------- | ---------------- |
| Quartermaster HTTP                 | 9000             |
| Caddy HTTPS                        | 9444             |
| Ollama                             | 11434 (internal) |
| Portainer, if installed separately | 9443             |

## Data persistence and upgrades

Documented deployment layout:

```text
equipment-manager/
├── data/
├── projects/
└── equipment-manager-v0.6.3.4/
    ├── compose.yaml
    ├── compose.https.yaml
    └── .env
```

The documented bind mounts are `../data:/data` and `../projects:/projects`. Preserve these directories, `.env`, the Compose project name and Ollama model volumes during upgrades. Stop application writes or use a consistent SQLite backup procedure before copying database files. Never use `docker compose down -v` as a routine upgrade step.

For an existing compatible deployment, copy the previous `.env` into the new release directory, review configuration changes, then rebuild the application service:

```bash
docker compose -p equipment-manager -f compose.yaml -f compose.https.yaml up -d --build --force-recreate scanner
```

The v0.6.3.4 application-only update does not require rebuilding Ollama, Caddy or SearXNG when their configuration is unchanged.

## Troubleshooting

```bash
docker compose -p equipment-manager ps
docker compose -p equipment-manager logs --tail=100 scanner ollama
docker compose -p equipment-manager exec ollama ollama list
docker compose -p equipment-manager exec ollama ollama ps
```

- Ollama 404: confirm the configured model tag is installed and the API URL is reachable.
- Invalid or truncated JSON: inspect application logs, model output limits and context allocation; retry the scan.
- Camera unavailable: use trusted HTTPS, grant camera permission and check browser support.
- Caddy SNI errors: confirm the requested hostname matches the configured site and certificate; recreate Caddy after configuration changes if necessary.
- Slow inference: check GPU access, active model placement and context size.

## Limitations and future improvements

AI can misread identifiers and generate inaccurate research. Barcode decoding depends on image quality and does not establish device identity by itself. Human review remains necessary. No controlled accuracy or time-saving benchmark is claimed. Keep the application on a trusted network unless appropriate authentication and access controls are configured. Review logs and images for sensitive equipment information before sharing.

Future improvements include measured recognition accuracy, better automatic capture, improved field-level localization, more robust research validation and authenticated multi-user access.

## Version history

### Quartermaster / Equipment Manager

The following is a recovered milestone history, not a complete patch-level changelog. The original current Equipment Manager README was unavailable when this consolidated document was prepared.

| Release       | Changes                                                                                                                                                                                                                        |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| v0.1          | Integrated Equipment Scanner and Label Generator; project selector, room-aware dashboard and inventory, combined review queue, mobile live scan and unified label workflow. QR-code generation for labels excluded from scope. |
| v0.2          | Recognition and interface improvements.                                                                                                                                                                                        |
| v0.2.1        | Docker startup fix.                                                                                                                                                                                                            |
| v0.3          | Image-related improvements.                                                                                                                                                                                                    |
| v0.3.1–v0.3.3 | Printing improvements.                                                                                                                                                                                                         |
| v0.4          | Label and sorting improvements.                                                                                                                                                                                                |
| v0.6          | Shared equipment database and AI-assisted product research, including images, definitions and research retry controls (demonstrated in application screenshots).                                                               |
| v0.6.3.4      | Removed AI notes from recognition output; streaming/repetition recovery and selective rescans to address truncated or repetitive responses.                                                                                    |

Intermediate releases and exact patch details not recovered are intentionally omitted.

### Equipment Scanner

| Release | Changes                                                                                                                                                                                                           |
| ------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| v1.0    | Initial local vision extraction, manual review, SQLite inventory and CSV export; Qwen2.5-VL 7B.                                                                                                                   |
| v1.1    | NVIDIA GPU reservation, Qwen3-VL, disabled thinking, detailed Ollama errors and 900-second read timeout.                                                                                                          |
| v1.2    | Configurable context/output/timeouts, 8192-token default context, two workers, access and duration logs, JSON error handling and optional Ollama debugging.                                                       |
| v1.3    | OpenCV white-label detection, candidate crops, contact sheet and full-photo mode.                                                                                                                                 |
| v1.4    | Tesseract and ZXing hybrid recognition, OCR rotations, selectable crops, named MACs and recognition evidence.                                                                                                     |
| v1.5    | Confidence-filtered OCR, contrast and perspective preprocessing, barcode strips, manual crop, optional experimental PaddleOCR and conditional AI interpretation.                                                  |
| v1.6    | Light/dark region detection, multiple manual crops, independent OCR/barcode controls and native-resolution local OCR.                                                                                             |
| v1.7    | ROI-guided vision verification, approximate bounding boxes, padded crop checks, explicit correction acceptance.                                                                                                   |
| v1.7.1  | Included missing verification module in Docker image.                                                                                                                                                             |
| v1.8    | Shared spatial barcode cache, exact matches before fuzzy matches, serial prefix alternatives, edit distance and proximity ranking.                                                                                |
| v1.9    | Vision-first workflow, simplified settings, inline suggestions, editable inventory and bulk deletion.                                                                                                             |
| v2.0    | Persistent batch queue, pause/cancel, prioritized rescans, Fix workflow and single-worker coordination.                                                                                                           |
| v2.1    | Shared settings, editable regex templates, normalized MAC comparisons, serial prefix handling and batch save endpoint fix.                                                                                        |
| v2.2    | Individual review discard, bulk inventory editing/deletion, expandable image viewer with zoom and pan.                                                                                                            |
| v2.2.1  | JavaScript initialization-order fix.                                                                                                                                                                              |
| v2.3    | Stable polling, preserved image scroll position and deduplicated acceptance buttons.                                                                                                                              |
| v2.4    | Navigation cleanup, settings help and inventory controls moved out of manual scanning.                                                                                                                            |
| v2.4.1  | Stable inventory toolbar, Batch landing page and legacy Fix redirects.                                                                                                                                            |
| v2.4.2  | Separate bulk-delete toolbar and dedicated selection column.                                                                                                                                                      |
| v2.5    | Live mobile scanning, HTTPS via Caddy, continuous/grouped capture, upload retry and camera controls. Automatic capture used brightness, edge and stability heuristics.                                            |
| v2.6    | Mobile live-scan redesign and per-row retry for AI failures requested; continuous capture default, overlay camera controls, vertical zoom and capture counter. Exact shipped details not independently recovered. |

### CSV Label Generator

The original release notes use v2.0–v2.5 for the successive web application updates.

| Release | Changes                                                                                                                                        |
| ------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| v1      | CSV-to-ODT generator for 1-inch square labels, six text lines, zero margins and 10 pt Liberation Serif; top/bottom grouping.                   |
| v2.0    | Browser editor, live previews, CSV import, sequential generation using `{n}` and padded `{n:02}`, Docker hosting and persistent JSON projects. |
| v2.1    | Duplicate projects, including current editor contents, without modifying the original saved project.                                           |
| v2.2    | Bulk label selection/deletion and undo with Ctrl+Z/Cmd+Z; up to 50 in-memory changes.                                                          |
| v2.3    | Original Top & Bottom and Centered templates; project-level layout persistence and CLI template option.                                        |
| v2.4    | Bulk project deletion, host port 9000, container port 8080 and parent-directory project mount `../projects:/projects`.                         |
| v2.5    | Browser printing for all or selected labels, using active template and current edits; ODT export retained.                                     |

## Documentation provenance

Scanner history through v2.5 and Label Generator history through v2.5 are based on recovered original README files. Quartermaster configuration and milestone history are reconstructed from prior project release discussions and supplied application screenshots.
