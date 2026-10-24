# NEBIUS_NOTES.md — Smoke Test Results

*Last run: 2026-10-23T08:21:23+00:00 UTC*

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

## Notes

- Completion: latency 3.93s, in=19 out=43 tokens
