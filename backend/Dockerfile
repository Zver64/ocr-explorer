FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PATH=/opt/venv/bin:$PATH \
    DOCLING_ARTIFACTS_PATH=/opt/docling-models \
    HF_HOME=/home/appuser/.cache/huggingface \
    XDG_CACHE_HOME=/home/appuser/.cache \
    TESSDATA_PREFIX=/usr/share/tesseract-ocr/5/tessdata

WORKDIR /app

COPY pyproject.toml ./

# Docling depends on PyTorch. For Linux CPU-only containers, Docling's docs
# recommend the PyTorch CPU wheel index to avoid pulling CUDA wheels.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        libgl1 \
        libglib2.0-0 \
        libmagic1 \
        libleptonica-dev \
        libtesseract-dev \
        gosu \
        pkg-config \
        tesseract-ocr \
        tesseract-ocr-eng \
        tesseract-ocr-rus \
    && python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install . --extra-index-url https://download.pytorch.org/whl/cpu \
    && docling-tools models download layout --output-dir /opt/docling-models \
    && apt-get purge -y --auto-remove \
        build-essential \
        libleptonica-dev \
        libtesseract-dev \
        pkg-config \
    && rm -rf /var/lib/apt/lists/*

COPY app ./app
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/data /home/appuser/.cache \
    && chown -R appuser:appuser /app /home/appuser/.cache \
    && chmod +x /usr/local/bin/docker-entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
