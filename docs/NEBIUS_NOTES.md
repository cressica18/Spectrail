# NEBIUS_NOTES.md — Smoke Test Results

*Last run: 2026-10-19T04:49:35+00:00 UTC*

## Configuration (no secret values)

| Key | Value |
|---|---|
| NEBIUS_BASE_URL | `https://api.tokenfactory.nebius.com/v1/` |
| NEBIUS_MODEL_ID | `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B` |
| API key | set (236 chars) |

## Results

```json
{
  "models": {
    "ok": true,
    "count": 28,
    "latency_s": 0.838,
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
    "latency_s": 0.745,
    "tokens_in": 19,
    "tokens_out": 44,
    "reply_excerpt": "hello"
  }
}
```

## Notes

- **Date of Test:** 2026-10-19 (04:49:35 UTC)
- **Model ID:** `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B`
- **Base URL:** `https://api.tokenfactory.nebius.com/v1/`
- **Authentication & Inference Status:** **SUCCEEDED**
  - Authentication: Successful with configured API key (Bearer token).
  - Model Discovery (`GET /models`): Successful (28 models listed in 0.84s; `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B` confirmed present).
  - Basic Inference (`POST /chat/completions`): Successful (latency 0.745s, 19 prompt tokens, 44 completion tokens, response: `'hello'`).
- **Verified Capabilities:**
  - Token-based authentication against Nebius Token Factory.
  - Model catalog query endpoint (`/models`).
  - Standard OpenAI-compatible chat completion inference.
- **Unverified Capabilities / Observed Limitations:**
  - `response_format={"type": "json_object"}` (JSON mode): Untested in this baseline smoke run.
  - Native tool calling: Untested in this baseline smoke run (SpecTrail relies on JSON-based evidence collection protocol).
  - Embeddings (`/embeddings`): Untested.
- **Configuration & Error Log:**
  - No errors encountered during authentication or inference.
  - Secrets excluded per security policy.

