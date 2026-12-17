#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Host Machine Prerequisite Checker & Installer
# Supports: Ubuntu 22.04, 24.04, 26.04
# GPUs:     NVIDIA RTX 3060 (Ampere), RTX 4060 (Ada), RTX 5080 (Blackwell)
# ==============================================================================

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
NC='\033[0m'

log_info()  { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok()    { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_err()   { echo -e "${RED}[ERROR]${NC} $1"; }

if [[ "${EUID}" -eq 0 ]]; then
  SUDO=""
else
  SUDO="sudo"
fi

echo "============================================================"
echo "  Real-Time Multi-AI Platform — Host Setup (Ubuntu 22-26)"
echo "============================================================"

# 1. Check OS & Version
if [[ -f /etc/os-release ]]; then
  . /etc/os-release
  log_info "Detected OS: ${PRETTY_NAME:-$ID $VERSION_ID}"
  if [[ "$ID" != "ubuntu" ]]; then
    log_warn "This script is tuned for Ubuntu 22.04 / 24.04 / 26.04. Proceeding with apt-based checks..."
  fi
else
  log_err "/etc/os-release not found. Unsupported Linux distribution."
  exit 1
fi

# 2. Update apt & install base tools
log_info "Checking base utilities (curl, ca-certificates, gnupg, lsb-release)..."
$SUDO apt-get update -qq
$SUDO apt-get install -y -qq curl ca-certificates gnupg lsb-release pciutils

# 3. Check NVIDIA GPU & Driver
log_info "Checking NVIDIA GPU hardware..."
GPU_INFO=$(lspci | grep -iE 'vga|3d|nvidia' || true)
echo "$GPU_INFO"

if ! command -v nvidia-smi &>/dev/null; then
  log_warn "nvidia-smi not found. Installing recommended NVIDIA driver via ubuntu-drivers..."
  $SUDO apt-get install -y -qq ubuntu-drivers-common
  if echo "$GPU_INFO" | grep -qiE "5080|5090|5070|Blackwell"; then
    log_info "RTX 50-series (Blackwell) detected — installing open kernel driver (570+ recommended)..."
    $SUDO ubuntu-drivers install --gpgpu nvidia:570-open || $SUDO ubuntu-drivers autoinstall
  else
    $SUDO ubuntu-drivers autoinstall
  fi
  log_warn "NVIDIA driver installed. A REBOOT is required before Docker GPU passthrough will work!"
  NEED_REBOOT=1
else
  DRIVER_VER=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -n1 | tr -d ' ')
  GPU_NAME=$(nvidia-smi --query-gpu=name --format=csv,noheader | head -n1)
  DRIVER_MAJOR=${DRIVER_VER%%.*}
  log_ok "GPU detected: ${GPU_NAME} | Driver: ${DRIVER_VER}"

  if echo "$GPU_NAME" | grep -qiE "5080|5090|5070" && [[ "${DRIVER_MAJOR:-0}" -lt 570 ]]; then
    log_warn "RTX 50-series GPU detected with driver ${DRIVER_VER}. Driver 570+ is recommended for Blackwell."
  elif [[ "${DRIVER_MAJOR:-0}" -lt 525 ]]; then
    log_warn "Driver ${DRIVER_VER} is older than 525. Consider upgrading for CUDA 12.x compatibility."
  fi
fi

# 4. Install Docker Engine & Docker Compose v2 if missing
if ! command -v docker &>/dev/null; then
  log_info "Installing Docker Engine + Docker Compose plugin..."
  $SUDO install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | $SUDO gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg
  $SUDO chmod a+r /etc/apt/keyrings/docker.gpg

  CODENAME=$(. /etc/os-release && echo "${VERSION_CODENAME:-noble}")
  # Fallback for brand-new Ubuntu 26.04 codename if Docker repo isn't published yet
  if ! curl -fsSL "https://download.docker.com/linux/ubuntu/dists/${CODENAME}/Release" &>/dev/null; then
    log_warn "Docker repo for '${CODENAME}' not found yet, falling back to 'noble' (24.04) repository."
    CODENAME="noble"
  fi

  echo \
    "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
    ${CODENAME} stable" | $SUDO tee /etc/apt/sources.list.d/docker.list >/dev/null

  $SUDO apt-get update -qq
  $SUDO apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
  $SUDO systemctl enable --now docker
  log_ok "Docker Engine & Compose v2 installed."
else
  log_ok "Docker already installed: $(docker --version)"
fi

if ! docker compose version &>/dev/null; then
  log_info "Installing docker-compose-plugin..."
  $SUDO apt-get install -y docker-compose-plugin
fi
log_ok "Docker Compose: $(docker compose version)"

# Add current user to docker group if not root
if [[ "${EUID}" -ne 0 ]] && ! groups "$USER" | grep -q '\bdocker\b'; then
  log_info "Adding user '$USER' to 'docker' group..."
  $SUDO usermod -aG docker "$USER"
  log_warn "Log out and back in (or run 'newgrp docker') to use Docker without sudo."
fi

# 5. Install & Configure NVIDIA Container Toolkit
if ! command -v nvidia-ctk &>/dev/null; then
  log_info "Installing NVIDIA Container Toolkit..."
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | $SUDO gpg --dearmor --yes -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
  curl -s -L https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
    sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
    $SUDO tee /etc/apt/sources.list.d/nvidia-container-toolkit.list >/dev/null

  $SUDO apt-get update -qq
  $SUDO apt-get install -y nvidia-container-toolkit
  log_ok "NVIDIA Container Toolkit installed."
else
  log_ok "NVIDIA Container Toolkit already installed."
fi

log_info "Configuring Docker runtime for NVIDIA GPU passthrough..."
$SUDO nvidia-ctk runtime configure --runtime=docker
$SUDO systemctl restart docker

# 6. Auto-detect Host CUDA Version & configure .env for matching Docker image + PyTorch
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "${SCRIPT_DIR}/data/captures" "${SCRIPT_DIR}/data/face_gallery" "${SCRIPT_DIR}/data/models"
if [[ -f "${SCRIPT_DIR}/.env.example" && ! -f "${SCRIPT_DIR}/.env" ]]; then
  cp "${SCRIPT_DIR}/.env.example" "${SCRIPT_DIR}/.env"
  log_ok "Created .env from .env.example"
fi

CUDA_BASE_IMAGE="nvidia/cuda:12.4.1-cudnn-runtime-ubuntu22.04"
TORCH_INDEX_URL="https://download.pytorch.org/whl/cu124"

if command -v nvidia-smi &>/dev/null; then
  HOST_CUDA=$(nvidia-smi | grep -oE 'CUDA Version:[[:space:]]*[0-9]+\.[0-9]+' | head -n1 | awk '{print $3}' || true)
  if [[ -n "$HOST_CUDA" ]]; then
    CUDA_MAJOR=${HOST_CUDA%%.*}
    CUDA_MINOR=${HOST_CUDA##*.}
    CUDA_NUM=$((CUDA_MAJOR * 100 + CUDA_MINOR))
    log_info "Host driver supports up to CUDA ${HOST_CUDA}"

    if [[ $CUDA_NUM -ge 1208 ]]; then
      CUDA_BASE_IMAGE="nvidia/cuda:12.8.0-cudnn-runtime-ubuntu24.04"
      TORCH_INDEX_URL="https://download.pytorch.org/whl/cu128"
    elif [[ $CUDA_NUM -ge 1206 ]]; then
      CUDA_BASE_IMAGE="nvidia/cuda:12.6.3-cudnn-runtime-ubuntu24.04"
      TORCH_INDEX_URL="https://download.pytorch.org/whl/cu126"
    elif [[ $CUDA_NUM -ge 1204 ]]; then
      CUDA_BASE_IMAGE="nvidia/cuda:12.4.1-cudnn-runtime-ubuntu22.04"
      TORCH_INDEX_URL="https://download.pytorch.org/whl/cu124"
    elif [[ $CUDA_NUM -ge 1201 ]]; then
      CUDA_BASE_IMAGE="nvidia/cuda:12.1.1-cudnn8-runtime-ubuntu22.04"
      TORCH_INDEX_URL="https://download.pytorch.org/whl/cu121"
    else
      CUDA_BASE_IMAGE="nvidia/cuda:11.8.0-cudnn8-runtime-ubuntu22.04"
      TORCH_INDEX_URL="https://download.pytorch.org/whl/cu118"
    fi
  fi
fi

log_ok "Selected CUDA Base Image: ${CUDA_BASE_IMAGE}"
log_ok "Selected PyTorch Wheel:   ${TORCH_INDEX_URL}"

touch "${SCRIPT_DIR}/.env"
grep -vE '^(CUDA_BASE_IMAGE|TORCH_INDEX_URL)=' "${SCRIPT_DIR}/.env" > "${SCRIPT_DIR}/.env.tmp" || true
{
  cat "${SCRIPT_DIR}/.env.tmp"
  echo "CUDA_BASE_IMAGE=${CUDA_BASE_IMAGE}"
  echo "TORCH_INDEX_URL=${TORCH_INDEX_URL}"
} > "${SCRIPT_DIR}/.env"
rm -f "${SCRIPT_DIR}/.env.tmp"

# 7. Verify GPU inside Docker (if reboot not pending)
if [[ "${NEED_REBOOT:-0}" -eq 0 ]]; then
  log_info "Verifying GPU visibility inside Docker with ${CUDA_BASE_IMAGE}..."
  if $SUDO docker run --rm --gpus all "${CUDA_BASE_IMAGE}" nvidia-smi &>/dev/null; then
    log_ok "Docker GPU passthrough verified!"
  else
    log_warn "Docker GPU test failed. You may need to reboot or check NVIDIA driver status."
  fi
fi

echo ""
echo "============================================================"
if [[ "${NEED_REBOOT:-0}" -eq 1 ]]; then
  echo -e "${YELLOW}Setup complete! Please REBOOT your machine, then run:${NC}"
else
  echo -e "${GREEN}Host setup complete! Now you can start everything with:${NC}"
fi
echo "  docker compose up -d --build"
echo "============================================================"
