# YATRIQ — Coding Agent Instructions

These instructions apply to the entire repository. Read `README.md` and the relevant files in `docs/` before making architectural or product changes.

## Project truth
- YATRIQ is an AI-assisted railway delay intelligence and decision-support prototype for Mumbai suburban railways.
- It is not a timetable clone or a live train-tracking app.
- The first technical objective is to establish whether trustworthy actual-running observations exist for one corridor, then build and evaluate a delay-prediction baseline.
- Public timetables contain scheduled times. Do not treat scheduled times as actual observations.
- Do not claim live train positions, 15–30 second refreshes, verified delay predictions, full Mumbai network coverage, or operational optimisation unless the repository contains evidence that supports the claim.
- No integration with signalling, interlocking, train control, or railway infrastructure is permitted. Simulations are research-only.

## Technology decisions
- Frontend: React + JavaScript.
- Application backend: Node.js + Express.
- ML/data service: Python + FastAPI.
- Data/ML libraries: pandas and scikit-learn initially.
- Database: PostgreSQL + PostGIS.
- Containerisation: Docker / Docker Compose when useful.
- Do not introduce TypeScript unless the project owner explicitly changes this decision.
- Do not add a framework or dependency without a concrete reason.

## Before coding
1. Inspect the current repository and its package manifests. Do not assume files or scripts exist.
2. Read the relevant architecture, scope, dataset, ML, and API documents.
3. Identify dependencies, expected inputs/outputs, and acceptance criteria.
4. For changes spanning multiple services, propose a short implementation plan before editing.
5. Preserve existing working code. Do not overwrite or restructure unrelated files.

## Data and ML rules
- Every dataset needs a documented publisher/source, URL, access date, licence/terms, geography, time range, schema, and limitations.
- Do not silently scrape, download, redistribute, or commit data when permissions are unclear.
- Keep raw, processed, synthetic, scheduled, observed, and predicted data clearly separate.
- Never invent railway observations or fill missing actual times with scheduled times.
- Synthetic data may be used for testing or simulation only and must be labelled synthetic throughout the pipeline and UI.
- Do not train a real-world delay model without valid target labels derived from actual running observations.
- Avoid data leakage. Use only features available at the time the prediction would be made.
- Compare ML models with simple baselines using chronological or train-run-aware holdouts.
- Report MAE and RMSE in minutes, sample counts, coverage, and relevant limitations.
- If the data is insufficient, stop the prediction task and report the blocker rather than fabricating a workaround.

## Engineering standards
- Keep modules small and responsibilities separated.
- Validate all external inputs and handle missing data explicitly.
- Use stable IDs rather than station names as database keys.
- Store timestamps consistently; handle Asia/Kolkata display time and midnight crossings correctly.
- Keep secrets in environment variables. Never commit `.env`, credentials, API keys, or restricted datasets.
- Add or update tests for changed behaviour.
- Update API and schema documentation when contracts change.
- Include useful error handling and logs without exposing secrets.
- Do not add placeholder buttons or fake data to make a feature appear complete.
- Distinguish unavailable, stale, scheduled, observed, and predicted information in API responses and UI.

## Working with agents
- Work on one bounded task at a time.
- Do not ask multiple agents to edit the same files concurrently.
- Delegate research, data auditing, and read-only code review when useful; keep integration and architecture decisions with the primary agent.
- Before finishing, run the relevant available checks. If a check cannot run, state exactly why.
- Review `git diff` and summarise changed files, tests run, and known limitations.
- Do not claim a task is complete when it is only scaffolded or mocked.

## Definition of done
A task is complete only when:
- The requested behaviour is implemented, not merely described.
- Relevant tests or validation checks pass.
- Documentation is updated where necessary.
- No unsupported data/product claims were introduced.
- The final response lists files changed, commands/checks run, results, and remaining blockers.
