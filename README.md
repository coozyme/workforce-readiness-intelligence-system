# WRIS — Workforce Readiness Intelligence System (PoC)

An **on-premise, offline-capable, privacy-preserving readiness decision-support system** built around **Architecture D** from the [Solution Architecture Blueprint](./AI-Powered%20Workforce%20Readiness%20Intelligence%20System.md).

WRIS combines a standardized **Psychomotor Vigilance Test (PVT)**, **quality-gated computer vision** (OpenCV + MediaPipe Face Landmarker), **contextual fatigue-risk inputs**, **robust individualized baselines**, **governed rules**, and **human-supervised decisions**.

> **Scope & Governance Notice:** WRIS is a workplace fatigue-risk **decision-support system**. It does **not** diagnose medical conditions, sleep disorders, or alcohol/drug intoxication, and it never converts a single automated metric into an employment penalty. Final operational decisions remain with a trained supervisor.

---

## Key Capabilities

### 1. Employee Pre-Shift Kiosk (5-Step Workflow)
- **Step 1 — Identity & Consent:** Pseudonymous employee selection/enrollment with explicit notice aligned with **Indonesia Law No. 27/2022 (UU PDP)**, plus toggles for *Practice* (excluded from baseline) and *Post-Incident* sessions.
- **Step 2 — Fatigue-Risk Context:** Captures shift type (`DAY` / `SWING` / `NIGHT`), hours awake, self-reported sleep duration & quality, consecutive shifts, break history, and task risk class (`LOW` to `SAFETY_CRITICAL`). Context adjusts risk priority (`LOW` / `ELEVATED` / `HIGH`) without auto-failing.
- **Step 3 — Camera Quality Gate:** Optional complementary vision check using a persistent local webcam stream (plus simulation presets for testing without hardware).
- **Step 4 — PVT Assessment:** Millisecond-accurate (`performance.now()`) browser PVT supporting **180s Standard PVT-B**, **35s PoC Quick-Run**, randomized interstimulus intervals, browser focus-loss detection, lapse tracking ($\ge 500\text{ ms}$), false starts ($< 100\text{ ms}$), and synthetic test presets.
- **Step 5 — Explainable Readiness Decision:** Displays the fused state (`READY`, `READY_WITH_LIMITATION`, `REASSESSMENT_REQUIRED`, `HUMAN_REVIEW`, or `ASSESSMENT_UNRELIABLE`), 6-dimension signal quality breakdown, and rule evaluation trace.

### 2. Quality-First Computer Vision (CPU-Only, RAM-Only)
- Powered locally by **OpenCV + MediaPipe Face Landmarker** (`backend/models/face_landmarker.task`) over WebSocket `/ws/vision` at ~12 FPS.
- **Persistent Stream Lifecycle:** Activates in Step 3, continues streaming quietly in the background during Step 4 PVT, and automatically stops (`track.stop()`) upon entering Step 5 or resetting the session.
- **Zero Raw Video Storage:** Frames are decoded in memory (`cv2.imdecode`), summarized into numerical telemetry over a **20-second sliding window in RAM**, and immediately discarded.
- **Quality Gating:**
  - **Illumination Score (`0.00–1.00`):** Evaluates HSV Value channel with automatic CLAHE contrast boost for dim indoor lighting (`0.08–0.96`); extreme dark/glare gates out as `UNCERTAIN`.
  - **Face Detection Ratio & Stability:** Tracks face presence ($\ge 65\%$) and nose-tip landmark stability across 478 landmarks.
  - **Occlusion Masking:** Checks eye/nose/mouth landmark bounds & visibility; pauses PERCLOS accumulation when occluded.
  - **6s Natural EAR Calibration & PERCLOS:** Calibrates personal open-eye EAR baseline in the first 6 seconds, then tracks $\ge 80\%$ eye closure.
  - **Blink Rate & 3D Head-Pose Nods:** Uses `cv2.solvePnP` pitch estimation to detect microsleep head nods.

### 3. Individual Baseline & Governed Rule Engine
- **Non-Parametric Statistics:** Uses **Median RT**, **MAD** (Median Absolute Deviation), **IQR**, **P05/P95**, and **95% Wilson Confidence Intervals** for lapse and false-start rates.
- **Baseline Lifecycle:** `PRACTICE` $\rightarrow$ `BASELINE_PENDING` $\rightarrow$ `BASELINE_PROVISIONAL` $\rightarrow$ `BASELINE_VALIDATED` $\rightarrow$ `ACTIVE`. Practice, invalid, abnormal, and post-incident sessions never contaminate baselines.
- **Versioned Rules:** Universal (`U-001`, `U-002`), Individual (`I-001`–`I-004`), Contextual (`C-001`), Vision (`V-001`), and Multimodal Fusion (`F-001`, `F-002`) with a **max-2-reassessments-per-shift** safeguard.

### 4. Supervisor & Safety Governance Console
- **Review Queue:** Inspect full rationale and record human-authority decisions (`CLEARED_FOR_DUTY`, `MANUAL_FALLBACK_READY`, `REASSIGN_LOW_RISK`, `REST_AND_RECOVER`, `OCCUPATIONAL_HEALTH_REFERRAL`).
- **Baseline Lifecycle Manager:** Approve `ACTIVE` baselines, suspend, or trigger recalibration.
- **Governed Rule Registry:** Enable/disable rules and adjust thresholds with automatic patch-version increments.
- **Analytics, FRMS Hazards & Audit Trail:** Fleet KPIs, FRMS hazard logging, and an append-only **SHA-256 hash-chained audit log**.
- **In-App Documentation:** Accessible directly from the **Documentation** button in the top navigation bar.

---

## Repository Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── db.py               # SQLite schema, auto-init & seed data
│   │   ├── engine.py           # PVT stats, 6-dim quality gate, rules & fusion
│   │   ├── main.py             # FastAPI REST API + /ws/vision WebSocket
│   │   ├── models.py           # Pydantic request/response schemas
│   │   └── vision_service.py   # OpenCV + MediaPipe Face Landmarker processor
│   ├── models/
│   │   └── face_landmarker.task
│   ├── tests/
│   │   └── test_engine.py      # Backend unit & WebSocket tests
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── CameraQualityGate.tsx
│   │   │   ├── DocumentationPage.tsx
│   │   │   ├── KioskWorkflow.tsx
│   │   │   ├── PvtRunner.tsx
│   │   │   ├── StatusBadge.tsx
│   │   │   └── SupervisorDashboard.tsx
│   │   ├── hooks/
│   │   │   └── usePersistentVision.ts
│   │   ├── api.ts
│   │   ├── App.tsx
│   │   └── types.ts
│   └── package.json
├── run.sh                      # Starts both FastAPI (:8000) and Vite (:5173)
├── WRIS_Workforce_Readiness_PoC.pptx
└── AI-Powered Workforce Readiness Intelligence System.md
```

---

## Quick Start

### Prerequisites
- **Python 3.11+** with [`uv`](https://docs.astral.sh/uv/)
- **Node.js 20+** & `npm`

### 1. Run Locally (One Command)
```bash
./run.sh
```
- **Frontend UI:** `http://127.0.0.1:5173`
- **Backend API:** `http://127.0.0.1:8000` (Swagger docs at `/docs`)

> **Automatic Database Setup:** On startup, `backend/app/db.py` automatically creates `backend/wris.db` (if missing) and seeds sample employees, baselines, governed rules, assessments, FRMS hazards, and audit logs. To reset the database to its initial seeded state, delete `backend/wris.db` and restart `./run.sh`.

### 2. Run with Docker Compose
```bash
docker compose up --build
```
- **Frontend UI (Nginx):** `http://localhost:5173` (proxies `/api/*` and `/ws/*` to `backend:8000`)
- **Backend API:** `http://localhost:8000`
- **Persistent Database Volume:** `wris_data` mounted at `/app/data/wris.db` (via `WRIS_DB_PATH`).

---

## Verification & Testing

### Backend Tests
```bash
cd backend
uv run python -m pytest -v
```

### Frontend Typecheck & Production Build
```bash
cd frontend
npm run build
```

---

## API & WebSocket Reference

| Endpoint | Method | Description |
| :-- | :-- | :-- |
| `/api/health` | `GET` | Local API health and architecture mode |
| `/api/vision/health` | `GET` | OpenCV / MediaPipe Landmarker availability & RAM-only status |
| `/ws/vision` | `WebSocket` | Streams JPEG frames in RAM; returns real-time vision telemetry JSON |
| `/api/employees` | `GET`, `POST` | List or enroll pseudonymous employees |
| `/api/employees/{id}/baseline` | `GET` | Retrieve baseline statistics, history, and recent sessions |
| `/api/employees/{id}/baseline/transition` | `POST` | Transition baseline lifecycle status (`ACTIVE`, `SUSPENDED`, `RECALIBRATION_REQUIRED`) |
| `/api/assessments/submit` | `POST` | Submit PVT trials, context, and derived vision metrics |
| `/api/assessments` | `GET` | List assessments (supports `?state=` filter) |
| `/api/assessments/{id}/supervisor-decision` | `POST` | Record supervisor human-authority decision & audit entry |
| `/api/rules` | `GET`, `PATCH /api/rules/{id}` | Inspect or update governed rule thresholds and enablement |
| `/api/analytics` | `GET` | Fleet readiness KPIs and FRMS hazard summary |
| `/api/hazards` | `POST` | Log an FRMS fatigue hazard |
| `/api/audit-logs` | `GET` | View immutable SHA-256 hash-chained audit trail |

---

## Security & Git Hygiene

- Runtime databases (`*.db`, `wris.db*`, `*.sqlite*`), virtual environments (`.venv/`), `node_modules/`, build outputs (`dist/`), and secret/credential files (`.env*`, `*.pem`, `*.key`, `secrets/`) are excluded via `.gitignore` at root, `backend/`, and `frontend/`.
- Only code-defined seed initialization (`backend/app/db.py`) is tracked in Git—never live operational or personal assessment databases.
