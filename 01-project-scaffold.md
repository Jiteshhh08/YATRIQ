# Prompt 01 — Scaffold the Project

Read `AGENTS.md`, `README.md`, `docs/ARCHITECTURE.md`, and `docs/ROADMAP.md`.

Create the minimum clean monorepo scaffold for:
- `frontend/`: React + JavaScript.
- `backend/`: Node.js + Express.
- `ml-service/`: Python + FastAPI.
- `database/`: migrations and seed structure.
- `data/raw/` and `data/processed/`: keep data out of Git except placeholders and documentation.

Requirements:
1. Use JavaScript, not TypeScript.
2. Use npm unless the repository already uses another package manager consistently.
3. Add minimal health endpoints for Express and FastAPI.
4. Add `.env.example` entries and safe `.gitignore` rules.
5. Add basic README instructions with exact commands that work.
6. Do not implement fake delay predictions, fake train locations, or fake operational data.
7. Do not add authentication, complex UI, charts, or ML models in this scaffold task.
8. Keep dependencies minimal.

Before editing, provide a short plan. After editing, run the available build/test/lint checks and report the exact commands and results. Do not claim services work unless you ran them.
