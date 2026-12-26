# Financial Intelligence & Audit Platform

Bilingual (Arabic and English) platform that turns accounting data into validated, traceable figures.
**Phase 1 is built**: database, sign-in and roles, Excel/CSV import, chart of accounts and trial balance validation.
Odoo, account mapping, financial statements, ratios, audit tests and the AI analyst come in later phases.

## Run it

Needs Docker.

```sh
cp .env.example .env      # set POSTGRES_PASSWORD; for a local trial over http also set FIN_COOKIE_SECURE=false
docker compose up -d --build
docker compose exec api python -m app.cli create-admin --email you@example.com --name "Your name"
```

Open http://localhost:8080. Then: **Administration** → add a company → add users and give each a role.
One person working alone needs the *Financial manager* role and the company setting
"Someone other than the preparer must approve imports" turned off.

The compose file serves plain HTTP on this machine only. Put an HTTPS proxy in front before others use it, and
take database backups (`docker compose exec db pg_dump -U fin -Fc fin > backup.dump`).

## How a trial balance gets in

1. **Upload** xlsx, xlsm or csv. The file is stored byte for byte with its SHA-256.
2. **Map columns.** The header is detected and columns are suggested; the user confirms them.
3. **Review.** The engine reports errors (which block) and warnings (which inform). Corrections and exclusions need a
   reason and never touch the source cell.
4. **Approve.** A financial manager posts it. Posted figures cannot be edited; replacing a period needs explicit
   authorization and keeps the earlier version.

Every posted amount links back to its file, sheet, row and cell.

| Role | Can |
| --- | --- |
| Accountant | import, correct, submit, maintain the chart of accounts |
| Financial manager | the above, plus approve, manage periods, read the audit log |
| Internal auditor | read everything, change nothing |
| Executive | read posted trial balances and the chart of accounts |
| System administrator | manage companies and users; no access to the books without a company role |

## Layout

```
backend/app/engine/      pure calculation and validation, exact decimals, no database and no AI
backend/app/importing/   file reading, column suggestions, import workflow
backend/app/routers/     HTTP API (docs at /api/docs)
backend/alembic/         schema and the triggers that make history append-only
frontend/src/            React, TypeScript, Tailwind; all wording in messages.ts
docs/                    test report
```

## Develop

```sh
cd backend && python -m venv .venv && .venv/bin/pip install -e '.[dev]'
export FIN_DATABASE_URL=postgresql+psycopg://user:pass@localhost/fin FIN_COOKIE_SECURE=false
.venv/bin/alembic upgrade head && .venv/bin/uvicorn app.main:app --reload
FIN_TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost/fin_test .venv/bin/pytest   # erases that database

cd frontend && npm ci && npm run dev
```
