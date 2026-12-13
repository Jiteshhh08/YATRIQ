# Build from the repository root: docker build -f backend/Dockerfile .
FROM node:20-alpine

WORKDIR /app
ENV NODE_ENV=production

# Copy workspace manifests first so dependency installation is cached.
COPY package.json package-lock.json ./
COPY backend/package.json ./backend/package.json
COPY frontend/package.json ./frontend/package.json
RUN npm ci --workspace backend --include-workspace-root

COPY backend ./backend
COPY data/processed/timetable_release.json ./data/processed/timetable_release.json
COPY data/processed/scenario_report.json ./data/processed/scenario_report.json

ENV PORT=3001
EXPOSE 3001

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:3001/health').then((r) => process.exit(r.ok ? 0 : 1)).catch(() => process.exit(1))"

CMD ["node", "backend/src/server.js"]
