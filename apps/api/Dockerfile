FROM python:3.11-bookworm

ENV PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-noto-core tesseract-ocr tesseract-ocr-sin tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml README.md alembic.ini ./
COPY apps/api/app apps/api/app
COPY apps/api/migrations apps/api/migrations
COPY sample_data sample_data
RUN --mount=type=secret,id=registry_ca --mount=type=cache,target=/root/.cache/pip \
    if [ -f /run/secrets/registry_ca ]; then export PIP_CERT=/run/secrets/registry_ca; fi; \
    python -m pip install . \
    && python -m sample_data.seed --render-only
USER 10001
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
