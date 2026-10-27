# SpecTrail — Production Deployment Guide (Phase 11)

This guide documents deploying SpecTrail on a single Linux virtual machine (Ubuntu 22.04 LTS / Debian 12) with Docker, systemd, and Caddy reverse proxy with automatic HTTPS.

---

## 1. Architecture Overview

```
                      HTTPS (Port 443)
Internet  ──────────────────────────────────────────►  Caddy Reverse Proxy
                                                            │
                                                            │ HTTP (127.0.0.1:8000)
                                                            ▼
                                                   FastAPI (Single Process)
                                                  ┌────────────────────────┐
                                                  │ - Serves /api routes   │
                                                  │ - Serves frontend/dist │
                                                  │ - LangGraph Pipeline   │
                                                  └───────────┬────────────┘
                                                              │
                                            Docker API        │
                                   ┌──────────────────────────┴───────────────┐
                                   ▼                                          ▼
                         Isolated Sandbox Runner                     Nebius Token Factory
                       (docker/runner:spectrail-runner)                 (NVIDIA Nemotron)
                       - Read-only root                              - Structured extraction
                       - --network none                              - Investigation requests
                       - --cap-drop ALL
```

---

## 2. Server Provisioning Checklist

### Prerequisites
- 1 Linux VM: 2 vCPU, 2–4 GB RAM, 20 GB disk.
- Pinned OS: Ubuntu 22.04 LTS or Debian 12.
- A public DNS record (A record) pointing to the VM IP (or Cloudflare Tunnel).
- Inbound firewall: Ports 80 and 443 open. Port 22 for SSH.

### Step 1: Install System Packages & Docker
```bash
sudo apt update && sudo apt install -y curl git ufw python3-venv python3-pip

# Install Docker Engine
curl -fsSL https://get.docker.com | sudo sh
sudo systemctl enable --now docker
```

### Step 2: Install Caddy
```bash
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt install -y caddy
```

### Step 3: Create Dedicated Service User
```bash
sudo useradd -r -s /bin/false -d /opt/spectrail spectrail
sudo usermod -aG docker spectrail
```

### Step 4: Clone Repository & Setup Application
```bash
sudo mkdir -p /opt/spectrail /etc/spectrail /var/log/caddy
sudo git clone https://github.com/cressica18/Spectrail.git /opt/spectrail
cd /opt/spectrail

# Build frontend production bundle
cd /opt/spectrail/frontend
npm ci
npm run build
cd /opt/spectrail

# Python environment setup
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r backend/requirements.txt  # or installed dependencies
```

### Step 5: Build Docker Runner Image
```bash
# Build natively on ARM64 (Oracle Cloud Ampere A1 / Apple Silicon):
sudo docker build --platform linux/arm64 -t spectrail-runner:py312 docker/runner/

# Or cross-build from amd64 host (requires docker buildx):
# sudo docker buildx build --platform linux/arm64 -t spectrail-runner:py312 docker/runner/

# Verify the image arch:
sudo docker inspect spectrail-runner:py312 | grep Architecture
# Expected output should include "arm64" on ARM VMs

# Verify sandbox container runs with --network none:
sudo docker run --rm --network none -v "$(pwd)/examples/orders_api:/src:ro" -v "$(pwd)/.docker_out:/out:rw" spectrail-runner:py312
```

### Step 6: Configure Environment Secrets
```bash
sudo cp deploy/env.production.example /etc/spectrail/spectrail.env
sudo chmod 600 /etc/spectrail/spectrail.env
sudo chown spectrail:spectrail /etc/spectrail/spectrail.env

# Edit with your real Nebius API key and configure security settings:
# - NEBIUS_API_KEY (required)
# - SPECTRAIL_UPLOAD_CODE (recommended for public demos)
# - SPECTRAIL_ADMIN_SECRET (recommended for production)
# - SPECTRAIL_DAILY_TOKENS_CAP (optional daily token budget)
# - SPECTRAIL_MAX_CONCURRENT_JOBS (optional, default 10)
# - SPECTRAIL_JOB_TTL_SECONDS (optional, default 86400)
# - SPECTRAIL_CLEANUP_INTERVAL_SECONDS (optional, default 3600)
sudo nano /etc/spectrail/spectrail.env
```

### Step 7: Configure Systemd Service
```bash
sudo cp deploy/systemd/spectrail.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now spectrail.service
sudo systemctl status spectrail.service
```

### Step 8: Configure Caddy & Domain
```bash
sudo cp deploy/Caddyfile /etc/caddy/Caddyfile
# Set domain environment variable or edit /etc/caddy/Caddyfile
sudo systemctl reload caddy
```

---

## 3. Post-Deployment Verification Checklist

Run these tests directly against the hosted production URL (`https://yourdomain.com`):

1. **Liveness & Config Check**:
   ```bash
   curl -i https://yourdomain.com/api/health
   # Expected: HTTP 200 {"status": "healthy"}

   curl -i https://yourdomain.com/api/config
   # Expected: HTTP 200 with exec_mode, version, limits
   ```

2. **Frontend Delivery**:
   ```bash
   curl -i https://yourdomain.com/
   # Expected: HTTP 200 with <!doctype html> and title "SpecTrail — Requirements Verification"
   ```

3. **Bundled Example Run**:
   ```bash
   curl -i -X POST https://yourdomain.com/api/jobs/example
   # Expected: HTTP 201 with job_id and stage: completed
   ```

4. **Security Bounds Verification**:
    - Oversized payload (> 10MB) is rejected with `HTTP 413`.
    - Path traversal ZIP is rejected with `HTTP 400 Bad Request`.
    - Sandbox runner container executes with `--network none`, `--cap-drop ALL`, and `--read-only`.
    - Admin endpoints require `X-Admin-Secret` header if `SPECTRAIL_ADMIN_SECRET` is configured.
    - Upload endpoints require `X-Upload-Code` header if `SPECTRAIL_UPLOAD_CODE` is configured.
    - Daily token budget enforced if `SPECTRAIL_DAILY_TOKENS_CAP` is set.
    - Concurrent job limit enforced via `SPECTRAIL_MAX_CONCURRENT_JOBS`.
    - Job TTL cleanup via `SPECTRAIL_JOB_TTL_SECONDS` and `SPECTRAIL_CLEANUP_INTERVAL_SECONDS`.

---

---

## 4. Operational Invariants & Safeguards

- **Key Hygiene**: `NEBIUS_API_KEY` exists exclusively in `/etc/spectrail/spectrail.env` (`chmod 600`). It is never logged, printed, returned in responses, or placed in git.
- **Single Process**: FastAPI serves the built frontend (`dist/`) directly, eliminating CORS configuration and reducing resource consumption.
- **Sandbox Fail-Closed**: If `SPECTRAIL_EXEC_MODE=docker` is set but Docker is unavailable (binary missing or daemon unreachable), tests are not executed. The API reports `exec_mode: "docker"` with a clear diagnostic, and test-dependent requirements are marked `Unverified` (`UNV_EXECUTION_UNAVAILABLE`). There is no silent fallback to host execution. Ensure Docker is installed and the `spectrail-runner:py312` image is built before deploying in Docker mode.
- **Admin Access Control**: `/admin/status` and `/admin/cleanup` require `SPECTRAIL_ADMIN_SECRET` (via `X-Admin-Secret` header). Never reuse `SPECTRAIL_UPLOAD_CODE` for admin access.
- **Upload Access Control**: `/api/jobs` and `/api/jobs/example` require `SPECTRAIL_UPLOAD_CODE` (via `X-Upload-Code` header) when configured.
- **Daily Token Budget**: Global daily token cap (`SPECTRAIL_DAILY_TOKENS_CAP`) is enforced atomically across concurrent jobs via file locking. Persisted to disk to survive restarts.
- **Concurrency Limit**: `SPECTRAIL_MAX_CONCURRENT_JOBS` enforced atomically with a lock; check-and-reserve is a single operation.
- **Request Size Limit**: 10 MB enforced at both Caddy (10MB) and FastAPI middleware (handles chunked encoding).
- **Job TTL Cleanup**: Expired job directories cleaned up by background thread (`SPECTRAIL_CLEANUP_INTERVAL_SECONDS`), never deletes active jobs, integrated with FastAPI lifespan.
