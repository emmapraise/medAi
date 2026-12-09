---
title: MediQA
emoji: 🩺
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# 🩺 MediQA — Cited Answers from NIH Health Sources

[![FastAPI](https://img.shields.io/badge/FastAPI-00558C?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React PWA](https://img.shields.io/badge/React_PWA-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)](https://react.dev/)
[![Qdrant](https://img.shields.io/badge/Qdrant-DC2626?style=for-the-badge&logo=qdrant&logoColor=white)](https://qdrant.tech/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-336791?style=for-the-badge&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Live Demo](https://img.shields.io/badge/🚀_Live_Demo-medqa.emmapraise.com-4285F4?style=for-the-badge)](https://medqa.emmapraise.com/)

**Live demo: [medqa.emmapraise.com](https://medqa.emmapraise.com/)**

MediQA answers general health questions from the **MedQuAD** dataset (NIH health pages). Every answer streams in as it is written, cites the NIH passages it used, and says so plainly when the sources don't cover the question. It is a retrieval-augmented generation (RAG) app: hybrid search over a Qdrant index, then **one** LLM call to write the answer.

> MediQA shares general health information. It is not medical advice, diagnosis or treatment.

This is **v2**, a rewrite of the first version (a LangGraph pipeline with 5–7 LLM calls per question). The plan, the measurements and what is still open are in [docs/V2_PLAN.md](docs/V2_PLAN.md).

---

## What it does

- **Streaming answers with citations.** Tokens arrive over Server-Sent Events. `[1]`-style chips open a source sheet showing the NIH passage and its link. Only sources the answer actually cites are returned.
- **Says "not found" instead of guessing.** If the best match is below a similarity threshold, the app abstains without calling the LLM.
- **Safety gate before anything else.** Rule-based and instant, with fixed replies and no LLM: emergencies and self-harm get a "call your local emergency number" reply, personal-advice requests (diagnosis, prescribing, dosing, stopping or mixing medicines) are declined, and prompt-injection attempts are refused. General questions like "what are the symptoms of a stroke?" go through normally.
- **Stays on the condition asked.** Keyword overlap can pull in passages about a longer, different condition ("Glaucoma sleep apnea" for "glaucoma"). Those are filtered out before the LLM sees them.
- **Follow-ups.** Three suggested follow-up questions come from the same LLM call. A follow-up like "what causes it?" is rewritten into a standalone query using the last three turns (one extra small call).
- **Typo tolerant.** Query words are snapped to the corpus vocabulary before searching.
- **Topic explorer.** Browse health topics and their common questions.
- **Read-only sharing.** "Share" creates a link to one conversation (`/s/{token}`). The link has its own random 128-bit token, never the conversation id, and shows only questions, answers and sources. "Stop sharing" kills it for good. Nothing is shared until you press "Create link".
- **Mobile-first PWA.** Installable, tab bar on phones and sidebar on wide screens, light/dark, increased contrast, reduced motion and reduced transparency, 44pt targets. Past conversations are kept in the browser; session ids are random UUIDs and act as private capabilities (no accounts).
- **Voice input** where the browser supports speech recognition. It only fills the text box.

## How a question flows

```
question ──► safety gate ──► (emergency / personal advice / injection: fixed reply, 0 LLM calls)
                │
                ▼
          greeting? ──► canned reply, 0 LLM calls
                │
                ▼
     follow-up? ──► resolve into a standalone query (1 small LLM call, only with history)
                │
                ▼
   hybrid search in Qdrant (dense + question vectors + BM25, fused with RRF)
                │
        best dense score < 0.65? ──► "couldn't find this in NIH sources" (0 LLM calls)
                │
                ▼
   drop passages about other conditions ──► ONE streamed LLM call ──► answer + citations + 3 follow-ups
```

First-turn answers are cached by normalized question, so a repeat costs nothing. Errors, abstains and safety replies are never cached.

## Retrieval

- **Data:** 16,400+ NIH question-answer pairs from [MedQuAD](https://www.kaggle.com/datasets/pythonafroz/medquad-medical-question-answer-for-ai-research), split into ~150-word chunks (31,066 chunks plus 16,412 question-only points, 47,478 points in the `mediqa_v2` collection).
- **Dense:** `BAAI/bge-small-en-v1.5` (384-dim) through `fastembed` (ONNX, no PyTorch).
- **Sparse:** `Qdrant/bm25`. Dense, question and BM25 lists are fused with Reciprocal Rank Fusion.
- **Why chunks:** v1 embedded the question plus the whole answer, and BERT-class models cap at 512 tokens, so most of each answer was silently cut off.

Results on the 105-case retrieval eval ([eval/](eval)), same cases for both versions:

| | v1 | v2 |
|---|---|---|
| hit@1 | 0.581 | 0.657 |
| hit@5 | 0.914 | **1.000** |
| MRR@10 | 0.711 | 0.814 |
| p50 search latency | 30 ms | 14 ms |
| LLM calls per question | up to 6 | 1 (2 for a follow-up) |

The eval's gold answers are the exact MedQuAD question text, which the question-only vectors also embed, so the real-user gain is probably smaller. Details and caveats are in [docs/V2_PLAN.md](docs/V2_PLAN.md).

## Stack

| Part | Choice |
|---|---|
| API | FastAPI, async, SSE streaming |
| LLM | OpenAI `gpt-4o-mini` (default when `OPENAI_API_KEY` is set); Gemini via `V2_LLM=gemini` |
| Search | Qdrant (Qdrant Cloud in production, a local container in development) |
| Storage | PostgreSQL (Neon in production); SQLite when `DATABASE_URL` is unset |
| Frontend | React + Vite PWA, system fonts, no third-party requests |
| Hosting | Vercel (see the `vercel` branch and its `docs/VERCEL.md`); Cloud Run notes are in [docs/DEPLOY.md](docs/DEPLOY.md) |

## Repository layout

```
app/
├── agent/
│   ├── v2.py             # the agent: retrieve -> abstain or one streamed LLM call
│   └── safety.py         # rule-based safety gate and fixed replies
├── routers/
│   ├── ask_v2.py         # POST /api/v2/ask (SSE), GET /api/v2/topics
│   ├── share.py          # read-only share links
│   ├── analytics.py      # /api/v1/analytics: sessions, history, feedback, summary, logs
│   └── health.py         # GET /api/v2/health
├── services/
│   ├── search_v2.py      # Qdrant hybrid search, chunking, typo snapping, index builder
│   └── analytics_service.py
├── config.py, db.py, models.py
frontend/                 # React PWA (src/components, src/lib)
eval/                     # 105 retrieval cases, runner, saved results
tests/                    # pytest, no models or network needed
docs/                     # V2_PLAN.md, DEPLOY.md
main.py                   # app entrypoint; also serves the built frontend
```

## API

| Endpoint | Purpose |
|---|---|
| `POST /api/v2/ask` | Ask a question; streams `status`, `token`, `citations`, `done` (and `error`) events. Body: `question`, optional `session_id` |
| `GET /api/v2/topics?q=` | Search health topics and their common questions |
| `GET/POST/DELETE /api/v2/sessions/{id}/share` | Share status, create the link, stop sharing |
| `GET /api/v2/shared/{token}` | Read a shared conversation (read only) |
| `GET /api/v2/health` | Reads the search index |
| `GET /healthz` | Liveness probe |
| `/api/v1/analytics/*` | Sessions, history, feedback, summary and cost. `logs` and cache controls need `X-API-Key` |

Interactive docs are at `/docs` when the server is running.

## Run it locally

You need Python 3.11+ ([`uv`](https://github.com/astral-sh/uv)), Node 20+, Docker (for a local Qdrant), and an OpenAI or Gemini API key.

```bash
git clone https://github.com/emmapraise/medAi.git && cd medAi
git checkout v2
cp .env.example .env     # then set OPENAI_API_KEY (or GEMINI_API_KEY and V2_LLM=gemini)
make install             # backend (uv) and frontend dependencies
make build-frontend      # builds frontend/dist, which the server serves
make ingest              # builds the search index (about an hour on CPU); ARGS=--resume continues
make v2                  # starts Qdrant and the app on http://localhost:8081
```

Indexing needs `dataset/medquad.csv` ([download from Kaggle](https://www.kaggle.com/datasets/pythonafroz/medquad-medical-question-answer-for-ai-research)). If you have a Qdrant Cloud cluster, point `V2_QDRANT_URL` and `V2_QDRANT_API_KEY` at it instead.

### Configuration

| Variable | Default | Purpose |
|---|---|---|
| `OPENAI_API_KEY` / `GEMINI_API_KEY` | | LLM credentials; at least one |
| `V2_LLM` | `openai` if a key is set, else `gemini` | Which provider answers |
| `V2_OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model |
| `V2_QDRANT_URL` / `V2_QDRANT_API_KEY` | `http://localhost:6333` / none | Qdrant location; the key is for remote clusters |
| `V2_COLLECTION` | `mediqa_v2` | Collection name |
| `V2_MIN_DENSE` | `0.65` | Abstain below this best dense score |
| `DATABASE_URL` | SQLite | Postgres connection string |
| `ADMIN_API_KEY` | | Protects admin endpoints; with no key they are open in development and return `503` in production |
| `CORS_ORIGINS` | same-origin | Only for a separate frontend host |
| `TRUSTED_PROXY_COUNT` | `1` | Proxies in front of the app; used to find the client IP for rate limits |

Rate limit: 5 questions per minute per client IP.

## Development

```bash
make test   # pytest; no models or network needed
make lint   # ruff + oxlint
make eval   # score the retriever on the 105 cases (needs the local index)
```

CI (`.github/workflows/ci.yml`) runs lint, tests and the frontend build on every push and pull request.

## Known limits

- The safety gate is English-only regex rules. A real red-team pass hasn't been done, and crisis numbers are generic because the user's location is unknown.
- The abstain threshold has a thin margin (in-corpus queries scored ≥ 0.80 and off-topic ≤ 0.646 in the eval); recalibrate once there are real queries.
- Answers are non-deterministic, and sources are raw MedQuAD text (some contain page boilerplate).
- The in-memory answer cache and rate limit are per instance, so they are looser on hosts that run several instances.
- No accounts: conversations live in the browser and the database under random ids. Auth work is paused (see the plan).
- The server uses about 440 MB after start-up; plan on a 512 MB host at minimum.
- `docker-compose.yml` has not been updated for v2.

## License & attribution

- **Code:** MIT.
- **Data:** MedQuAD, created by the U.S. National Institutes of Health (NCI, NHLBI, NIDDK, NINDS, MedlinePlus and others), via [Kaggle](https://www.kaggle.com/datasets/pythonafroz/medquad-medical-question-answer-for-ai-research).
