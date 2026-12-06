<img src="./docs/assets/readme-banner.webp" width="100%" alt="Two mint speech waveforms with an amber alignment marker">

# outcomes.ai Speech Annotator

A review workspace for speech datasets. Import automatic speech recognition (ASR) outputs, compare candidate transcripts against the audio, and export corrected data for downstream use.

[Quick start](#quick-start) · [Review workflow](#review-workflow) · [Development](#development) · [Testing](#testing)

## Quick start

Install Docker with Compose, then run the following from the repository root.

```bash
cp .env.example .env
docker compose up --build
```

Open the [review workspace](http://localhost:3000), [API docs](http://localhost:8000/docs), or [Nginx proxy](http://localhost:8080). In a second terminal, seed local review accounts.

```bash
docker compose exec backend python scripts/seed.py
```

The [seed script](apps/backend/scripts/seed.py) lists the local accounts for the admin, annotator, and reviewer roles. Import a workbook from the review workspace to create annotation tasks.

## Review workflow

| Step | What happens |
| --- | --- |
| **Import** | Preview rows in an Excel workbook, map columns, and validate the import. |
| **Annotate** | Play the waveform, compare ASR variants, and edit the final transcript, notes, metadata, and PII tags. |
| **Review** | Assign and review tasks, resolve concurrent changes, and approve or reject annotations. Word alignment links transcript tokens to audio and supports masking tagged spans. |
| **Export** | Download corrected records as CSV or XLSX. Audit history records edits and status changes. |

## Development

The stack uses Next.js, FastAPI, PostgreSQL, Redis/RQ, and shared TypeScript API contracts. See [the backend](apps/backend), [the frontend](apps/frontend), [the shared contracts](packages/shared-types), and [the proxy config](infra/docker).

For development outside the app containers, use Python 3.11 or newer and Node.js 22. Configure PostgreSQL and Redis using [the environment template](.env.example), then start the API and frontend in separate terminals.

```bash
cd apps/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

```bash
cd apps/frontend
npm ci
npm run dev
```

The standard image installs and preloads Wav2Vec2 for word alignment. For local backend development, install [the alignment dependencies](apps/backend/requirements-alignment.txt) in the virtual environment. To build smaller backend and worker images for workflows that skip alignment and masking, set `INSTALL_ALIGNMENT_DEPS=false` when building.

### Environment

| Setting | Purpose |
| --- | --- |
| `DATABASE_URL` and `REDIS_URL` | PostgreSQL connection and Redis job queue. |
| `JWT_SECRET_KEY` and `JWT_REFRESH_SECRET_KEY` | Access and refresh token signing. |
| `AUDIO_SIGNING_SECRET` | Signed audio URLs. |
| `NEXT_PUBLIC_API_URL` and `CORS_ORIGINS` | Browser API address and allowed origins. |
| `UPLOAD_DIR` | Storage for uploads and generated exports. |
| `JOBS_INLINE` | Optional inline processing for development. |

Use unique signing secrets when deploying. The API rejects default secrets in production. Manage database schema changes with Alembic.

## Testing

After installing local dependencies, run `make backend-test`, `make frontend-test`, and `make frontend-build` from the root. With the Docker stack running and test accounts seeded, install the browser and run the smoke suite.

```bash
npm ci
npx playwright install chromium
npm run test:e2e
```

The [CI workflow](.github/workflows/ci.yml) shows the complete automated test sequence.
