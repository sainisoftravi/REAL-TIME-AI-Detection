#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Host Setup Script for NON-GPU (CPU-Only) Machines
# Supports: Ubuntu 22.04, 24.04, 26.04 (No NVIDIA GPU / CUDA required)
# ==============================================================================

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

log_info() { echo -e "${CYAN}[INFO]${NC} $1"; }
log_ok()   { echo -e "${GREEN}[OK]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }

SUDO=""
[[ "${EUID}" -ne 0 ]] && SUDO="sudo"

echo "============================================================"
echo "  Real-Time Multi-AI (CPU Lightweight) — Host Setup"
echo "============================================================"

# 1. Check CPU & RAM
CORES=$(nproc || echo 4)
RAM_GB=$(awk '/MemTotal/ {printf "%.1f", $2/1024/1024}' /proc/meminfo || echo "8.0")
log_info "Detected CPU Cores: ${CORES} | RAM: ${RAM_GB} GB"
if (( ${RAM_GB%.*} < 8 )); then
  log_warn "Less than 8 GB RAM detected. Recommend running 1 camera with 1-2 AI modules at a time."
fi

# 2. Install base tools
$SUDO apt-get update -qq
$SUDO apt-get install -y -qq curl ca-certificates gnupg lsb-release

# 3. Install Docker Engine & Docker Compose v2 if missing
if ! command -v docker &>/dev/null; then
  log_info "Installing Docker Engine + Docker Compose v2..."
  $SUDO install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | $SUDO gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg
  $SUDO chmod a+r /etc/apt/keyrings/docker.gpg

  CODENAME=$(. /etc/os-release && echo "${VERSION_CODENAME:-noble}")
  if ! curl -fsSL "https://download.docker.com/linux/ubuntu/dists/${CODENAME}/Release" &>/dev/null; then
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
  $SUDO apt-get install -y docker-compose-plugin
fi
log_ok "Docker Compose: $(docker compose version)"

if [[ "${EUID}" -ne 0 ]] && ! groups "$USER" | grep -q '\bdocker\b'; then
  $SUDO usermod -aG docker "$USER"
  log_warn "Added '$USER' to 'docker' group. Re-login or run 'newgrp docker' if needed."
fi

# 4. Prepare data dirs & .env
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p "${SCRIPT_DIR}/data/captures" "${SCRIPT_DIR}/data/face_gallery" "${SCRIPT_DIR}/data/models" "${SCRIPT_DIR}/data/videos"
if [[ -f "${SCRIPT_DIR}/.env.example" && ! -f "${SCRIPT_DIR}/.env" ]]; then
  cp "${SCRIPT_DIR}/.env.example" "${SCRIPT_DIR}/.env"
  log_ok "Created NONGPU/.env from .env.example"
fi

echo ""
echo "============================================================"
echo -e "${GREEN}CPU Host setup complete! Start the app with:${NC}"
echo "  cd NONGPU && docker compose up -d --build"
echo "============================================================"
