# SpecTrail — Production Deployment Checklist

This document contains essential pre-deployment requirements and configuration checks for the project owner and operations team before deploying SpecTrail to a public-facing or production environment.

---

## Pre-Deployment Verification Checklist

Before public deployment, the project owner MUST:

- [ ] **Privacy Policy & Contact Information**:
  - Replace all `[PLACEHOLDERS]` in the Contact and Data Controller sections of `frontend/src/pages/PrivacyPolicyPage.tsx` with verified organization details, contact email addresses, and postal address.
  - Review the complete Privacy Policy with legal counsel for your specific operating jurisdiction and regulatory requirements (GDPR, CCPA, etc.).
  - Confirm legal jurisdiction and appoint a Data Protection Officer (DPO) if required by applicable law.

- [ ] **Access Control & Production Secrets**:
  - Set `SPECTRAIL_PRODUCTION=1` to enforce strict production validation and security headers.
  - Set `SPECTRAIL_UPLOAD_CODE` (e.g. generated with `openssl rand -hex 16`) to restrict custom repository uploads to authorized users.
  - Set `SPECTRAIL_ADMIN_SECRET` (e.g. generated with `openssl rand -hex 24`) to protect administrative endpoints (`/api/admin/*`).
  - Set `SPECTRAIL_OWNERSHIP_HMAC_SECRET` (e.g. generated with `openssl rand -hex 32`) to secure HMAC-based job ownership tokens across restarts.

- [ ] **Data Retention & Lifecycle**:
  - Configure `SPECTRAIL_JOB_TTL_SECONDS` (default: 3600 seconds / 1 hour) to match your organizational data retention policy.
  - Configure `SPECTRAIL_CLEANUP_INTERVAL_SECONDS` (default: 300 seconds / 5 minutes) to ensure expired job artifacts and temporary directories are promptly purged from disk.

- [ ] **LLM Provider & Budget Safeguards**:
  - Configure and verify `GEMINI_API_KEY` (extraction) and `GROQ_API_KEY` (investigation).
  - Verify model selections (`GEMINI_MODEL=gemini-3.5-flash`, `GROQ_MODEL=openai/gpt-oss-120b`) and base URLs if customized.
  - Verify your Data Processing Agreement (DPA) and data privacy terms with your LLM providers (Google Gemini and Groq).
  - Set `SPECTRAIL_DAILY_TOKENS_CAP` (e.g. `500000` tokens) to enforce a hard daily spend ceiling and prevent runaway usage.

- [ ] **Sandbox & Execution Security**:
  - Set `SPECTRAIL_EXEC_MODE=trusted_only` or `SPECTRAIL_EXEC_MODE=docker` depending on whether Docker daemon access is available in the deployment environment.
  - Ensure untrusted user uploads are never executed on the host system.
  - Set `SPECTRAIL_CORS_ORIGINS` to the exact production frontend origins (never `*` in production).
  - Configure trusted proxy count (`SPECTRAIL_TRUSTED_PROXY_COUNT`) when deploying behind reverse proxies or CDNs like Caddy, Cloudflare, or Render.

