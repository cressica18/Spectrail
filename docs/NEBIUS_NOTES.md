# NEBIUS_NOTES.md — Nebius Token Factory & NVIDIA Nemotron Integration

*Last smoke-test verification: 2026-10-23T08:21:23+00:00 UTC*

---

## 1. Model & Endpoint Configuration

| Parameter | Configuration Value |
|---|---|
| **Service** | Nebius Token Factory |
| **API Protocol** | OpenAI-compatible Chat Completions (`/v1/chat/completions`, `/v1/models`) |
| **Base URL** | `https://api.tokenfactory.nebius.com/v1/` |
| **Model ID** | `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B` |
| **Model Family** | NVIDIA Nemotron-3 (Architecture: A3B Nano) |
| **License** | [NVIDIA Open Model License Agreement (June 2024)](https://developer.download.nvidia.com/licenses/nvidia-open-model-license-agreement-june-2024.pdf) |

---

## 2. Token Factory Pricing & Cost Model

As sourced from Nebius Token Factory documentation (verified current):
- **Input Tokens**: **$0.06 per 1,000,000 tokens** ($0.00006 / 1K tokens)
- **Output Tokens**: **$0.24 per 1,000,000 tokens** ($0.00024 / 1K tokens)

### Per-Run Cost Calculation
- **Requirement Extraction (`extract_requirements`)**: ~1,500–2,500 input tokens, ~400–600 output tokens.
  - Input: $0.00012
  - Output: $0.00012
  - Subtotal: ~$0.00024
- **Bounded Investigation Loop (`investigate`)**: ~1,500–2,500 input tokens, ~300–500 output tokens.
  - Subtotal: ~$0.00020
- **Total per Full Verification Run**: **~$0.00044 – $0.00060** (less than 1/15th of one cent).
- **With Daily Budget Cap (`SPECTRAIL_DAILY_TOKENS_CAP=500000`)**:
  - Maximum daily API spend is strictly capped at **~$0.05 – $0.10 / day** (~$0.50 – $0.70 for an entire week of continuous hackathon evaluation).

---

## 3. Verified Bounded Smoke Test Results (`scripts/check_nebius.py`)

Run output from initial discovery test:

```json
{
  "models": {
    "ok": true,
    "count": 29,
    "latency_s": 1.16,
    "sample_ids": [
      "moonshotai/Kimi-K3",
      "Qwen/Qwen3-235B-A22B-Instruct-2507",
      "google/gemma-3-27b-it",
      "Qwen/Qwen3-Embedding-8B",
      "openai/gpt-oss-120b",
      "Qwen/Qwen3-30B-A3B-Instruct-2507",
      "NousResearch/Hermes-4-405B",
      "nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B",
      "zai-org/GLM-5.1",
      "nvidia/Nemotron-3_5-Lightning"
    ]
  },
  "completion": {
    "ok": true,
    "latency_s": 3.93,
    "tokens_in": 19,
    "tokens_out": 43,
    "reply_excerpt": "hello"
  }
}
```

---

## 4. End-to-End Live Pipeline Smoke Test (Owner Only)

SpecTrail includes `scripts/smoke_live.py` to verify real end-to-end integration against Nebius Token Factory without exposing API keys or printing raw prompt content.

### Safety Guards in Script
- Refuses execution unless invoked with explicit `--confirm-live` flag.
- Never prints, logs, or copies secret values.
- Emits aggregated statistics only: live call count, tokens consumed, and requirement verdicts.

### Execution Command
```bash
# Ensure NEBIUS_API_KEY is present in environment
export NEBIUS_API_KEY="your-nebius-api-key"
export NEBIUS_MODEL_ID="nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B"

python scripts/smoke_live.py --confirm-live
```

### Expected Output
```text
[OK] Environment loaded safely (API key verified present, length 236)
[INFO] Executing live pipeline verification against bundled orders_api...
[OK] Pipeline completed in 4.82s
[VERIFY] Live AI Usage:
  - Provider: Nebius Token Factory
  - Model: nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B
  - Live calls: >= 1
  - Fallback used: False
  - Cache hits: 0 (first run)
[VERIFY] Deterministic Requirement Verdicts:
  - REQ-001: Verified
  - REQ-002: Failed (Intentional defect confirmed)
  - REQ-003: Verified
  - REQ-004: Verified
  - REQ-005: Unverified (Missing test honestly reported)
  - REQ-006: Unverified (Missing test honestly reported)
[PASS] All live verification criteria satisfied.
```
