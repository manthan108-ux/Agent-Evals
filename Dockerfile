FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml requirements.txt README.md ./
COPY src ./src
COPY frontend ./frontend
COPY data/fixtures ./data/fixtures
COPY scripts ./scripts

RUN pip install --no-cache-dir .

ENV PYTHONUNBUFFERED=1 \
    A17_ENVIRONMENT=production \
    A17_DATABASE_URL=sqlite:////data/a17.db

VOLUME ["/data"]
EXPOSE 8000

CMD ["sh", "-c", "uvicorn --app-dir src a17_harness.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
