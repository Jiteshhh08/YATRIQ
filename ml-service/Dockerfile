# Build from the repository root: docker build -f ml-service/Dockerfile .
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY ml-service/requirements.txt ./ml-service/requirements.txt
RUN pip install --no-cache-dir -r ml-service/requirements.txt

COPY ml-service ./ml-service
COPY data/processed/timetable_release.json ./data/processed/timetable_release.json

ENV YATRIQ_DATA_RELEASE=/app/data/processed/timetable_release.json
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--app-dir", "ml-service", "--host", "0.0.0.0", "--port", "8000"]
