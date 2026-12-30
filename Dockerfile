FROM node:24-slim AS pages
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
# libgl1, libglib2.0-0 and libxcb1: needed by OpenCV for OCR. fonts-noto-core: Nepali text in PDF downloads.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libxcb1 fonts-noto-core \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/backend
COPY backend/requirements.txt backend/constraints.txt ./
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt -c constraints.txt
COPY backend/ ./
COPY --from=pages /src/dist /srv/frontend/dist
RUN useradd --system --uid 10001 --no-create-home medplain && mkdir /data && chown medplain /data && chmod 700 /data
# A container has no operating-system credential store, so the key must come from the environment.
# ONNX Runtime (used by OCR) sends usage data to Microsoft by default in its Linux builds: ORT_DISABLE_TELEMETRY stops that.
ENV ORT_DISABLE_TELEMETRY=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MEDPLAIN_HOST=0.0.0.0 MEDPLAIN_PORT=8000 MEDPLAIN_DATA_DIR=/data MEDPLAIN_KEY_SOURCE=env
USER medplain
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
CMD ["python", "-m", "app"]
