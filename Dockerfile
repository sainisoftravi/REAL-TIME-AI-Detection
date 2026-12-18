# Dynamically matched to host driver CUDA version via setup_host.sh
ARG CUDA_BASE_IMAGE=nvidia/cuda:12.4.1-cudnn-runtime-ubuntu22.04
FROM ${CUDA_BASE_IMAGE}

ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cu124

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data \
    PORT=8090 \
    PATH="/opt/venv/bin:$PATH"

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    python3-venv \
    python3-dev \
    build-essential \
    ca-certificates \
    git \
    nodejs \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir --upgrade pip

WORKDIR /app

# Install PyTorch matching host CUDA version
RUN pip install --no-cache-dir torch torchvision --index-url ${TORCH_INDEX_URL}

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && \
    pip uninstall -y onnxruntime || true && \
    pip install --no-cache-dir --force-reinstall "onnxruntime-gpu>=1.19.0,<1.23.0" && \
    pip install --no-cache-dir -U yt-dlp

COPY backend/ ./backend/
COPY frontend/ ./frontend/

RUN mkdir -p /app/data/captures /app/data/face_gallery /app/data/models

EXPOSE 8090

CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8090"]
