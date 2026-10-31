# LLM_NOTES.md — LLM API Configuration and Integration Notes

*Last verified: 2026-10-23*

---

## 1. API Configuration

SpecTrail uses any **OpenAI-compatible** chat completions API. The default configuration targets the **Nebius Token Factory** running **NVIDIA Nemotron**.

| Parameter | Default value |
|---|---|
| API Protocol | OpenAI-compatible Chat Completions (`/v1/chat/completions`, `/v1/models`) |
| Base URL | `https://api.tokenfactory.nebius.com/v1/` |
| Model ID | `nvidia/NVIDIA-Nemotron-3-Nano-30B-A3B` |
| Daily token cap | 200,000 tokens (configurable via `SPECTRAIL_DAILY_TOKENS_CAP`) |

### Changing the model

Any OpenAI-compatible endpoint can be used by setting the following environment variables:

```bash
NEBIUS_BASE_URL=https://api.openai.com/v1/
NEBIUS_API_KEY=sk-...
NEBIUS_MODEL_ID=gpt-4o-mini
```

---

## 2. Cost Model (Nebius Token Factory)

As sourced from Nebius Token Factory documentation:

- **Input tokens**: $0.06 per 1,000,000 tokens
- **Output tokens**: $0.24 per 1,000,000 tokens

### Per-run cost estimate

| Stage | Input tokens | Output tokens | Cost (approx.) |
|---|---|---|---|
| `extract_requirements` | 1,500–2,500 | 400–600 | ~$0.00024 |
| `investigate` (per iteration) | 1,500–2,500 | 300–500 | ~$0.00020 |
| **Total per run** | — | — | **< $0.001** |

The daily budget cap (`SPECTRAIL_DAILY_TOKENS_CAP=200000`) caps maximum daily spend at approximately **$0.06–$0.12/day**.

---

## 3. Smoke Test

Run the bounded smoke test to verify API connectivity:

```bash
python scripts/check_nebius.py
```

This lists available models and performs a minimal token completion — no pipeline is executed and token use is minimal (< 100 tokens).

---

## 4. Live End-to-End Test

```bash
python scripts/smoke_live.py --confirm-live
```

Runs the full bundled `orders_api` pipeline against the live Nebius API and reports:

- AI call count and token usage
- Whether fallback mode was triggered
- Final requirement verdicts

The `--confirm-live` flag is required to prevent accidental API use.

---

## 5. LLM Call Sites

SpecTrail calls the LLM in exactly two places:

1. **`extract_requirements`** — Converts a natural language requirements document into structured `Requirement` / `Condition` objects. Skipped for the bundled `orders_api` example (pre-extracted requirements are used).

2. **`investigate`** — Bounded investigation loop. When conditions remain unresolved after initial BM25 retrieval, the LLM proposes structured retrieval requests (BM25 searches, symbol expansions, file listings). Max 2 iterations, 5 requests per iteration. All requests are backend-validated.

**The LLM never:**
- Sets or overrides a `Verified`, `Failed`, or `Unverified` status.
- Proposes arbitrary shell commands.
- References filesystem paths outside the indexed repository.
- Bypasses the deterministic evidence validator.

---

## 6. Fallback Behaviour

If the LLM API is unavailable, credentials are unset, or the daily budget is exhausted:

- `extract_requirements` falls back to deterministic Markdown/text regex parsing (no LLM call).
- `investigate` is skipped entirely.
- Requirements that cannot be resolved without the investigation loop are honestly marked `Unverified`.
- The API response `ai_usage` field reports `fallback_used: true` and the reason.
- **No mock responses are substituted in production.** If inference fails, it fails openly.
