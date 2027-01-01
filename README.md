# InternProof

**Evidence-Driven Cohort-Based Software Project Evaluation Platform**

InternProof helps internship providers collect project submissions, inspect public GitHub repositories without executing submitted code, map deterministic indicators to evaluation criteria, optionally obtain evidence-grounded AI interpretation, and keep evaluator decisions auditable.

> This is a development MVP. It is not a validated automated grading system. AI and static-analysis outputs are decision support; evaluators must verify findings before making decisions.

## Features

- Organisation workspace with first-admin bootstrap registration and JWT authentication.
- Admin-issued, one-time evaluator invitation tokens (email delivery is not configured).
- Cohort creation, deadline enforcement and shareable public submission links.
- Submission of project details, public GitHub URL, technology list and contribution declaration.
- Bounded GitHub repository inspection with file/size limits and ignored generated/dependency directories.
- Python AST indicators and cross-language repository inventory checks.
- Criterion-level findings with source paths, method, confidence and explicit limitations.
- Optional LLM interpretation that receives bounded code excerpts and is instructed not to infer authorship or runtime correctness.
- PDF/DOCX text extraction for evaluator-uploaded documentation.
- Human review of evidence and approval of suggested technical questions.
- PDF reports, dashboard counts and audit events.
- Light, minimal React + TypeScript interface.

## Repository layout

```text
InternProof/
  frontend/       React + TypeScript + Vite
  backend/        FastAPI + MongoDB Motor
  render.yaml     Render backend blueprint
```

## Requirements

- Python 3.10+ (3.11 recommended)
- Node.js 20+
- MongoDB Atlas or local MongoDB
- Optional GitHub personal access token (higher API limits/private repository support is not enabled)
- Optional OpenAI-compatible API key for the configured OpenAI Chat Completions endpoint

## Configure environment variables

Create `backend/.env` from `backend/.env.example`:

```env
MONGODB_URL=
MONGODB_DB=internproof
JWT_SECRET=
JWT_EXPIRE_MINUTES=1440
CORS_ORIGINS=http://localhost:5173
GITHUB_TOKEN=
GITHUB_MAX_FILES=250
GITHUB_MAX_FILE_BYTES=250000
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini
MAX_UPLOAD_MB=10
```

Create `frontend/.env` from `frontend/.env.example`:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000/api
```

Use a long, random `JWT_SECRET` (at least 32 random characters). Never commit `.env` files. The backend intentionally refuses initial registration while the default placeholder JWT secret is present. Keep MongoDB network access restricted and use a database user with only the required privileges.

## Run locally (Windows PowerShell)

Terminal 1:

```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Terminal 2:

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. API docs: `http://127.0.0.1:8000/docs`.

The first registered account becomes the organisation administrator. Public self-registration is then closed. The admin can create evaluator invitation tokens through `POST /api/team/invitations`; share the token securely and accept it through `POST /api/team/accept?token=...`. Invitation email delivery is intentionally not represented as implemented.

## Main workflow

1. Admin registers and signs in.
2. Admin creates an internship cohort and sets a deadline.
3. Admin shares the cohort submission URL with interns.
4. Intern submits project details, public GitHub repository, technologies and claimed responsibilities.
5. Evaluator opens the submission and runs repository analysis.
6. The backend fetches bounded text files and performs static inspection only. It does **not** clone and execute code, install dependencies, run tests, or launch containers.
7. If `OPENAI_API_KEY` is configured, a bounded set of code excerpts and deterministic findings are sent to the model for cautious interpretation. If not configured or unavailable, deterministic analysis still works.
8. Evaluator uploads a PDF/DOCX report if supplied, reviews criterion findings and approves/edits suggested questions.
9. Evaluator generates a PDF report. Findings remain advisory and require human judgement.

## Important API endpoints

- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- `POST /api/team/invitations`, `POST /api/team/accept?token=...`
- `POST /api/cohorts`, `GET /api/cohorts`, `GET /api/public/cohorts/{token}`
- `POST /api/submissions`, `GET /api/submissions`, `GET /api/submissions/{id}`
- `POST /api/submissions/{id}/documents` (multipart PDF/DOCX upload; evaluator only)
- `POST /api/submissions/{id}/analyse`
- `PATCH /api/submissions/{id}/review`, `PATCH /api/submissions/{id}/questions`
- `GET /api/submissions/{id}/report`, `GET /api/dashboard`, `GET /api/audit`

## Tests

```powershell
cd backend
pytest -q
```

## Deployment

- Frontend: deploy `frontend/` to Vercel; set `VITE_API_BASE_URL` to the deployed backend API base URL.
- Backend: deploy `backend/` to Render using `render.yaml`; set all secrets in Render environment settings. Set `CORS_ORIGINS` to the exact Vercel origin(s), without wildcards when credentials are enabled.
- Database: use MongoDB Atlas; configure its network allowlist and database credentials appropriately.

Do not put MongoDB credentials, GitHub tokens, JWT secrets or LLM keys in frontend variables. Frontend variables are public at build time.

## Known limitations / next engineering steps

- GitHub ingestion currently supports public repositories only; private repository OAuth/app installation is not implemented.
- Repository checks are heuristic and do not prove code quality, runtime behavior, authorship or contribution.
- Python AST metrics are language-specific; other languages currently receive repository inventory and pattern checks rather than equivalent AST analysis.
- Documentation extraction handles text-based PDFs and DOCX; scanned PDF OCR is not included.
- The written competency answer collection and rubric scoring workflow is not yet a complete end-to-end module. Suggested questions are reviewable, but this release does not claim to verify individual competence automatically.
- Invitation tokens are returned by the API; email delivery, invitation management UI and token revocation UI need implementation.
- Rate limiting, password reset, email verification, production observability, formal threat modelling and independent penetration testing are required before real organisational deployment.
- AI provider calls incur cost and may send submitted code/document excerpts to the configured provider. Obtain appropriate consent and avoid uploading secrets or personal data.

## Security principles

- Never execute untrusted repository code.
- Treat repository text and documentation as untrusted data, not instructions.
- Keep secrets server-side and configure a non-default JWT secret.
- Enforce organisation scoping on authenticated data access.
- Bound repository files, file sizes, upload sizes and PDF page counts.
- Use HTTPS in production and restrict CORS to known frontend origins.
- Human evaluator approval remains the final decision point.
