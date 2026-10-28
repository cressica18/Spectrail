# SpecTrail — Deployment & Operations Guide

This guide provides step-by-step instructions for deploying SpecTrail in production.

---

## 1. Cloud PaaS Deployment: Render (Recommended for Hackathon Demo)

Render provides containerized web hosting with zero local infrastructure maintenance. SpecTrail includes a pre-configured `render.yaml` blueprint.

### Provider Specifications & Cost Comparison (Verified Current)
- **Render Free Tier ($0/month)**:
  - 512 MB RAM, 0.1 vCPU.
  - Spins down after 15 minutes of inactivity (~50s cold start on wake).
  - 750 free instance hours per month.
  - Ephemeral disk; no Docker daemon access.
  - *Risk*: Hackathon judges may experience a cold-start delay on first visit.
- **Render Starter Tier ($7/month on Hobby Workspace)**:
  - 512 MB RAM, 0.5 vCPU.
  - **Always-on** (zero cold starts, no idle spin-down).
  - Fixed pricing with no accidental autoscaling surges.
  - *Recommendation*: Highly recommended for the 3–5 day hackathon evaluation window.

---

### Step-by-Step Manual Deployment on Render

#### Step 1: Connect Repository to Render
1. Navigate to the [Render Dashboard](https://dashboard.render.com/).
2. Click **New +** → **Blueprint**.
3. Select and connect your repository: `https://github.com/cressica18/Spectrail`.
4. Render will detect `render.yaml` and configure the `spectrail-demo` web service.
   *(Alternatively, click **New +** → **Web Service**, select **Docker** runtime, and point to root Dockerfile).*

#### Step 2: Set Environment Variables in Render Dashboard
Under the service **Environment** tab, set the following required secrets (never commit these to Git):

| Environment Variable | Recommended Value | Description |
|---|---|---|
| `SPECTRAIL_PRODUCTION` | `1` | Enforces production security, disabling dev shortcuts. |
| `SPECTRAIL_DEPLOYMENT_PROFILE` | `hosted_demo` | Enforces analysis-only for user uploads. |
| `SPECTRAIL_EXEC_MODE` | `trusted_only` | Restricts test execution strictly to bundled examples. |
| `NEBIUS_API_KEY` | *(your secret key)* | Nebius Token Factory API key. |
| `NEBIUS_MODEL_ID` | `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B` | NVIDIA Nemotron model ID. |
| `NEBIUS_BASE_URL` | `https://api.tokenfactory.nebius.com/v1/` | Base URL for Token Factory. |
| `SPECTRAIL_EXAMPLE_PUBLIC` | `true` | Allows judges to run the bundled example without an access code. |
| `SPECTRAIL_UPLOAD_CODE` | *(generate with `openssl rand -hex 16`)* | Access code required for custom repository uploads. |
| `SPECTRAIL_ADMIN_SECRET` | *(generate with `openssl rand -hex 24`)* | Secret required for admin endpoints (`/api/admin/*`). |
| `SPECTRAIL_HMAC_SECRET` | *(generate with `openssl rand -hex 32`)* | Key used for constant-time job ownership HMAC signatures. |
| `SPECTRAIL_DAILY_TOKENS_CAP` | `500000` | Hard daily token spend ceiling (~$0.05–$0.10/day). |
| `SPECTRAIL_MAX_CONCURRENT_JOBS` | `2` | Concurrency throttle sized for 0.5 vCPU / 512 MB. |
| `SPECTRAIL_TRUSTED_PROXY_COUNT` | `1` | Correct IP extraction behind Render's reverse proxy. |
| `SPECTRAIL_MAX_INVESTIGATIONS` | `2` | Bounded LangGraph agentic loop iterations. |
| `SPECTRAIL_JOB_TTL_SECONDS` | `3600` | Cleans up job state after 1 hour. |
| `SPECTRAIL_CLEANUP_INTERVAL_SECONDS` | `600` | Background cleanup sweep runs every 10 minutes. |

#### Step 3: Trigger Build & Deployment
1. Click **Apply** or **Manual Deploy** → **Deploy latest commit**.
2. Monitor deployment logs in Render. The multi-stage `Dockerfile` will:
   - Build frontend assets using Node 20 (`npm run build`).
   - Install Python dependencies in a slim Debian container.
   - Start Uvicorn bound to `$PORT`.
3. Render automatically verifies `/api/health` before routing traffic.

---

## 2. Post-Deployment Verification Checklist

Once deployed to `https://spectrail-demo.onrender.com` (or your custom domain), run these checks:

```bash
# 1. Health check (must return HTTP 200 {"status": "healthy"})
curl -i https://spectrail-demo.onrender.com/api/health

# 2. Config check (must return execution policy and features)
curl -i https://spectrail-demo.onrender.com/api/config
# Verify: "analysis_only": true, "example_executes_tests": true, "upload_code_required": true

# 3. Frontend static bundle delivery
curl -i https://spectrail-demo.onrender.com/
# Verify: HTTP 200 with <!doctype html>

# 4. Trigger bundled orders_api example (public execution without code)
curl -i -X POST https://spectrail-demo.onrender.com/api/jobs/example
# Verify: HTTP 201 with job_id and stage: running

# 5. Verify upload gating (must return 401 Unauthorized without X-Upload-Code)
curl -i -X POST https://spectrail-demo.onrender.com/api/jobs \
  -F "repo_zip=@empty.zip" \
  -F "spec_file=@empty.md"
# Verify: HTTP 401 Unauthorized

# 6. Verify admin endpoint gating (must return 403 Forbidden without X-Admin-Secret)
curl -i https://spectrail-demo.onrender.com/api/admin/status
# Verify: HTTP 403 Forbidden
```

---

## 3. Self-Hosted Virtual Machine Deployment (Option C / Dedicated Server)

For private enterprise deployments requiring isolated Docker container execution of untrusted user tests, deploy on a Linux VM (Ubuntu 22.04 LTS) using systemd and Caddy.

### Architecture
```
Internet (HTTPS :443) ──► Caddy Reverse Proxy ──► FastAPI (127.0.0.1:8000)
                                                       │
                                      Docker Engine ───┴───► spectrail-runner (gVisor/runsc)
```

### Steps
1. **Provision VM**: 2 vCPU, 4 GB RAM, Ubuntu 22.04 LTS. Open ports 80, 443, and 22.
2. **Install Docker & Caddy**:
   ```bash
   curl -fsSL https://get.docker.com | sudo sh
   sudo apt install -y caddy
   ```
3. **Build Sandbox Runner**:
   ```bash
   cd /opt/spectrail
   sudo docker build -t spectrail-runner:py312 docker/runner/
   ```
4. **Configure Systemd & Environment**:
   ```bash
   sudo cp deploy/env.production.example /etc/spectrail/spectrail.env
   sudo cp deploy/systemd/spectrail.service /etc/systemd/system/
   sudo systemctl daemon-reload && sudo systemctl enable --now spectrail
   ```
5. **Configure Caddy Reverse Proxy**:
   ```bash
   sudo cp deploy/Caddyfile /etc/caddy/Caddyfile
   sudo systemctl reload caddy
   ```
6. Detailed Option C worker isolation architecture is documented in [docs/FUTURE_EXECUTION_ARCHITECTURE.md](../docs/FUTURE_EXECUTION_ARCHITECTURE.md).
