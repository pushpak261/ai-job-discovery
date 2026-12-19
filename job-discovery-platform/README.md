# ApplyOS — full application source (sanitized public edition)

This directory contains the original résumé project's application source: React/TypeScript dashboard, FastAPI API, modular services, data models and migrations, Naukri and LinkedIn agent modules, optional Gemini integration, reliability helpers, and test suites. It preserves the architecture, while neutralizing personal fixtures, account-specific defaults and deployment URLs. The source is a snapshot, not connected to the author's live workspace.

## Local development

Use Python 3.12 and Node.js 22. Start from this directory. Set up your own virtual environment and install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-dev.txt
python -m playwright install chromium
cp .env.example .env
```

For Windows, the included `start-local.cmd` / PowerShell launcher provides a local setup option; review its commands before running. For manual dashboard development, use separate terminals:

```bash
python -m uvicorn api.main:app --host 127.0.0.1 --port 8005
```

```bash
cd frontend
npm ci
npm run dev
```

Use the local dashboard for configuration and research. No credentials or applicant data are supplied. A new workspace starts empty. The public offline demo at the repository root is the easiest credential-free way to exercise the matching logic with synthetic data. Do not run live agents unless you have an authorized account, have reviewed configuration, and are complying with platform policies. Dry-run mode is the default; no live application automation is configured by this publication.

## Semantic discovery

The new Semantic discovery page uses the separate authenticated ranking service at port 8010. See the [operations walkthrough](../ops/discovery/README.md) for starting the API, Redis, Qdrant and worker. Configure VITE_DISCOVERY_URL when building the React app. Sign into the workspace and enter a locally configured ranking service key; the key is held in component memory only. The page accepts fictional listing JSON and returns ranked results with exact source citations; it never starts live provider agents.

## Layout

| Directory | Contents |
| --- | --- |
| `frontend/` | React dashboard, routes, API client, components and frontend tests |
| `api/` | FastAPI routes, gateway-facing APIs, authentication and application operations |
| `src/` | Agent and browser abstractions, provider integration, data access and matching |
| `libs/common/` | Shared screening, matching, reliability and workspace components |
| `services/` | Domain-specific microservice entry points and API gateway |
| `migrations/` | Database migration configuration |
| `tests/` | Original automated tests with sanitized fixtures |
| `scripts/` | Developer utilities and local startup tools |

Dockerfile and compose definitions are kept for architecture review; generate your own strong secrets and review network settings before deploying. Compose published ports have been bound to localhost for this edition. No deployment is performed here.

## Validation and limitations

The original project has extensive tests; the public edition's added checks compile Python source and verify JSON plus the frontend build where possible. Test suites remain available for further local validation, but passing the offline demo or a syntax check does not establish full end-to-end production readiness. The private original includes operational configuration, encrypted state, workflow automation and runtime records which are deliberately excluded. This public snapshot has no live credentials, real résumé, logs, or prior private Git history.

The matching and risk scores are review aids, not hiring probabilities or proof of fraud. This is an independent portfolio project, not affiliated with the platforms it references.
