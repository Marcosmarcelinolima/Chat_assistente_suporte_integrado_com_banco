# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Flask-based RAG (Retrieval-Augmented Generation) app called **Central de IA** that answers natural-language questions about an ERP system. It searches a local PostgreSQL store of resolved support cases (CRM "casos") plus the ERP source tree, then asks an LLM (Claude Haiku 4.5, OpenAI `gpt-4o-mini` fallback) to produce a diagnosis. Responses are tailored by user profile: `suporte` (internal L2 support — full technical detail, CRM links, code refs) vs `cliente` (external customer — sanitized, no IDs, no URLs, no code).

UI is a single-page Flask template ([templates/index.html](templates/index.html), [static/style.css](static/style.css)). Backend is monolithic in [app.py](app.py).

## Common Commands

All Python scripts read `.env` via a hand-rolled `load_env()` (no `python-dotenv` needed). Copy `.env.example` to `.env` and fill in keys before running anything.

```bash
# Run the Flask server (port 5000, debug on)
python app.py

# One-time schema setup: creates public.tickets + public.ticket_chunks,
# tries to enable pgvector, falls back to DOUBLE PRECISION[] if unavailable
python setup_database.py

# Ingest pipeline: reads CasosComComentarios*.csv (CP1252, ";" sep),
# calls OpenAI to produce structured summaries + embeddings,
# upserts into Postgres AND writes a Markdown file per case to casos_md/.
# Has a checkpoint that reuses existing summaries unless they were "simulated".
# To pilot-test, set LIMITE_TESTE in popular_banco.py.
python popular_banco.py

# Quick sanity-check the /api/search endpoint (writes api_response.json)
python check_response.py
```

There is no test framework, linter, or build system configured. `test_output.txt` and `api_response.json` are ad-hoc artifacts, not a suite.

## Required Environment

`.env` keys (see [.env.example](.env.example)):
- `ANTHROPIC_API_KEY` — Claude (primary LLM)
- `OPENAI_API_KEY` or `CHAVE_OPEN_IA_RODRIGO` / `CHAVE_OPEN_IA` — OpenAI (fallback LLM + embeddings during ingest)
- `DB_HOST`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_PORT` — Postgres (defaults assume local on port **5433**, not 5432)
- `ERP_SOURCE_CODE_PATH` — local path to ERP source tree (e.g. `D:\Desenvolvimento\Loja`). Required for the source-code search to return anything for the `suporte` profile.

## Architecture

### Data flow
1. **Ingest** (`popular_banco.py`): CSV (exported via [SQL_Casos.sql](SQL_Casos.sql) from the Oracle CRM) → per-row HTML cleanup + comment splitting by `dd/mm/yyyy hh:mm -` headers → OpenAI `gpt-4o-mini` (JSON mode) extracts `{resumo_executivo, problema_relatado, solucao_aplicada, tags}` → upsert into `public.tickets`; one consolidated chunk per ticket is embedded (`text-embedding-3-small`, fallback `ada-002`, fallback random vector) and inserted into `public.ticket_chunks`. Same content is also written to `casos_md/<numero>.md`.
2. **Query** (`app.py` → `/api/search`): hybrid keyword search (NOT vector search yet — the embeddings exist but aren't used at query time), LLM synthesis, profile-based sanitization.

### Search strategy (`search_tickets` in [app.py](app.py))
Three-tier hybrid, in order — first non-empty result wins:
1. **ID match**: extract 4–8 digit runs from the query, also try dotted variants (`1011837` → `1.011.837`), match against `id` / `id_caso` (with and without dots).
2. **AND keyword match**: every word >2 chars must appear in at least one of `assunto / resumo_executivo / problema_relatado / solucao_aplicada / tags / historico_completo` (ILIKE).
3. **OR with scoring**: weighted score (assunto/tags = 2, others = 1), `ORDER BY score DESC LIMIT 5`.

`produto_filtro` from the dropdown is appended as `AND produto = %s` at every tier.

### Source-code search (`search_source_code` in [app.py](app.py))
Only runs for the `suporte` profile. Walks `ERP_SOURCE_CODE_PATH` recursively, restricted to top-level dirs `{Vendas, Entregas, Caixa, Consultas, IntegracaoLoja, Integração}` and extensions `{.cs, .py, .ts, .js, .json, .txt, .md}`. Skips `bin/obj/node_modules/dist/out/packages` and dotdirs. Scores by exact-phrase hits (×10) + keyword ratio (×5); returns top 3 with a ±10-line snippet around the matched line, with `->` marking the hit.

### Profile rules (enforced in `/api/search`)
- **suporte**: full payload (`casos`, `codigo_fonte` lists), technical system prompt, must classify response as one of `[CLASSIFICAÇÃO: CONFIGURAÇÃO|ATUALIZAÇÃO|SUPORTE NÍVEL 2]`, must hyperlink cases as `[Caso #<chamado_id>](https://useallcloud.com.br/crm/#casos/acompanhamento/<id_caso_crm>)`, **never** the word "ticket", **never** dotted case numbers.
- **cliente**: business-language only. `casos` and `codigo_fonte` are forced to `[]` in the response. System prompt forbids file paths, class names, table names, case numbers, CRM links. After LLM output, three regex passes strip leaked `useallcloud.com.br/crm/...` URLs, `caso/ticket/chamado #NNNN` mentions, and empty `[text]()` link shells.

### Database schema (`setup_database.py`)
- `public.tickets` (parent): keyed by `id` (the ERP case number, kept as `VARCHAR` with dots in DB but stripped for display). Holds `id_caso` (CRM ID), `produto`, `assunto`, `status`, `tipo`, `historico_completo`, plus the four AI-generated fields `resumo_executivo / problema_relatado / solucao_aplicada / tags`. Uses `ALTER TABLE ADD COLUMN IF NOT EXISTS` for forward migration.
- `public.ticket_chunks` (child, `ON DELETE CASCADE`): `embedding vector(1536)` if pgvector is available (also tries to build an HNSW index, falls back to IVFFlat), otherwise `DOUBLE PRECISION[]`.

### LLM dispatch
`anthropic_client` is tried first with `claude-haiku-4-5-20251001`. On any exception (or if the Anthropic key is missing) it falls through to OpenAI `gpt-4o-mini`. If both are unavailable, a stub `[CLASSIFICAÇÃO: CONFIGURAÇÃO]` message is returned so the UI still works.

## Important Conventions

- All user-facing strings are **Brazilian Portuguese**. The LLM system prompts are also in pt-BR and enforce specific terminology (no "ticket", no dotted case numbers in suporte responses) — do not "fix" these to English when editing.
- Case numbers (`id`) are stored with dots (`1.011.837`); the UI and LLM prompts strip them. When adding new query paths, account for both forms — see how `search_tickets` does it with `REPLACE(id, '.', '')`.
- The `.env` loader is intentionally dependency-free (no `python-dotenv`). Don't replace it without checking every script that calls `load_env()`.
- Default Postgres port is **5433** (not the usual 5432) — this is hard-coded as a fallback and shown in the UI status line.
- `popular_banco.py` is idempotent via checkpoint: it skips tickets that already have non-simulated AI summaries. If you need to force regeneration, the heuristic is the literal prefix `"Resumo simulado por IA"`.

## Reference Docs

- [PRD_RECONSTRUCAO_BANCO.md](PRD_RECONSTRUCAO_BANCO.md) — product requirements for the DB rebuild
- [docs/arquitetura_futura.md](docs/arquitetura_futura.md) — planned move from local source-code grep to a vector-indexed code base synced via Azure DevOps webhook
- [docs/walkthrough.md](docs/walkthrough.md) — narrative of the suporte/cliente profile split and source-code search
- [docs/implementation_plan.md](docs/implementation_plan.md), [docs/task.md](docs/task.md) — implementation notes
- [PROMPTS_DO_PROJETO.md](PROMPTS_DO_PROJETO.md) — canonical copies of the system prompts
- [SQL_Casos.sql](SQL_Casos.sql) — the Oracle query that produces `CasosComComentarios*.csv`
