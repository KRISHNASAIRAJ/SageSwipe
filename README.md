# SageSwipe — Card Reward OS

A card-reward operating system that reads your own credit-card statements and
T&C PDFs, then plans, optimizes and proves which card to use for every purchase.

## Live demo
- Frontend: <Streamlit URL>
- Backend: <Render/HF URL> (`/healthz`, `/metrics`)

## Architecture
`PDF upload → pdfplumber → clause chunks → bge-m3 + BM25 → Pinecone (hybrid)
→ RRF top-50 → bge-reranker top-8 → Groq cited answer` and
`LangGraph supervisor → deterministic Python engines (reward, CP-SAT, split, prove)`.

**Core invariant:** the LLM never computes money. Every rupee is integer paise
in a golden-tested Python function.

## Features shipped (MVP)
- C1 PDF ingestion (PII redacted, raw PDF deleted after parsing)
- C2 Cited T&C Q&A (citation contract: ungrounded sentences are dropped)
- C3 UPI QR checkout → MCC → ranked cards with reasons
- F1 CP-SAT monthly allocation with caps, milestones, exclusions
- F2 Split purchase solver with minimum slice + honest gain comparison
- F3 Historical counterfactual replay with seeded 95% bootstrap CI
- Prometheus metrics + Grafana dashboard

## Evaluation
| Area | Result |
|---|---|
| Reward engine golden tests | 9/9 pass |
| Planner vs brute force | optimal match |
| Citation accuracy | <measure on 20 questions> |
| recall@5 | <measure on 20 labeled questions> |
| Counterfactual gain | ₹<your number> |

## Run locally
```bash
python -m venv .venv
pip install -r requirements.txt
cp .env.example .env   # fill Groq, Supabase, Pinecone keys
$env:PYTHONPATH = "backend"
uvicorn app.main:app --reload --port 8000
streamlit run frontend/Home.py
pytest backend/tests -q
```

## Known limits
- Statement layouts vary by issuer; low-confidence rows are flagged for review.
- Free-tier backend sleeps after inactivity.
- Hybrid sparse fallback to dense-only if the Pinecone index lacks sparse support.
- Phases 7–9 (Learn, Net-cost, Deal-stack) are documented in PROJECT_1.MD as next steps.

## Privacy
Raw PDFs are parsed in memory and never stored; PII is redacted before any LLM call;
Postgres RLS enforces per-user isolation on every table; only last-4 digits are stored.