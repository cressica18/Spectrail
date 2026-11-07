# LLM_NOTES.md — Multi-Provider LLM Architecture (Gemini + Groq)

*Last updated: 2026-11-07*

---

## 1. Multi-Provider Architecture

SpecTrail uses task-separated LLM providers for optimal accuracy, cost-efficiency, and throughput:

| Task | Provider | Default Model | Base URL |
|---|---|---|---|
| **Requirements Extraction** | Google Gemini API | `gemini-3.5-flash` | `https://generativelanguage.googleapis.com/v1beta/openai/` |
| **Requirement Interpretation** | Google Gemini API | `gemini-3.5-flash` | `https://generativelanguage.googleapis.com/v1beta/openai/` |
| **Agentic Evidence Investigation** | Groq API | `openai/gpt-oss-120b` | `https://api.groq.com/openai/v1/` |
| **Test Failure Analysis** | Groq API | `openai/gpt-oss-120b` | `https://api.groq.com/openai/v1/` |

Both providers are interfaced via the standard OpenAI SDK client protocol with structured JSON output modes (`response_format={"type": "json_object"}`).

---

## 2. Environment Configuration

```bash
# Provider selection
LLM_EXTRACTION_PROVIDER=gemini
LLM_INVESTIGATION_PROVIDER=groq

# Google Gemini API
GEMINI_API_KEY=your-gemini-api-key-here
GEMINI_MODEL=gemini-3.5-flash
GEMINI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/

# Groq API
GROQ_API_KEY=your-groq-api-key-here
GROQ_MODEL=openai/gpt-oss-120b
GROQ_BASE_URL=https://api.groq.com/openai/v1/
```

Model IDs and endpoints are fully configurable via environment variables without requiring code changes.

---

## 3. Data Handling and Privacy

- **Requirements extraction**: Natural-language specification text and prompt templates are sent to the Google Gemini API.
- **Agentic evidence investigation**: Unresolved condition descriptions, relevant AST symbols, and bounded file/code snippets are sent to the Groq API.
- **Secrets and keys**: API keys are loaded strictly from the environment and are never logged, printed, sent to clients, or included in traces or reports.
- **Privacy notice**: Standard / free-tier usage should not be assumed to have zero-retention privacy guarantees; appropriate commercial agreements or enterprise API tiers should be configured for sensitive source code.
- **Offline / deterministic mode**: When `GEMINI_API_KEY` and `GROQ_API_KEY` are unset, SpecTrail functions completely in deterministic AST and heuristic mode.

---

## 4. Cost and Budget Observability

SpecTrail enforces strict bounded execution:
- Bounded retries: maximum 2 retries on 429/5xx with exponential back-off and `Retry-After` header respect.
- Bounded investigation rounds: maximum 2 iterations with 5 requests per iteration.
- SHA-256 disk cache: identical prompts are served from cache without consuming live tokens.
- Per-job budget tracker: tracks `tokens_in`, `tokens_out`, `live_calls`, and `cache_hits`.
- Daily token cap: global persistent cap (`SPECTRAIL_DAILY_TOKENS_CAP`) prevents unbounded daily spending.

---

## 5. Architectural Guardrails

**The LLM is an assistant, never the authority:**
- The LLM proposes candidate requirements and evidence requests.
- All acceptance condition `source_phrase`s must match verbatim in the original document.
- All code evidence links are verified against real AST statements in the repository index.
- Final verdicts (`Verified`, `Failed`, `Unverified`) are calculated solely by the deterministic status engine based on verified evidence and real test results.
- The LLM can never independently mark a requirement as Verified.
