# PaperTrail — Deployment Tracker

## Status

| Service | Platform | Status | URL |
|---------|----------|--------|-----|
| Backend (FastAPI) | Railway | ⏳ pending deploy | — |
| Frontend (Next.js) | Vercel | ⏳ pending deploy | — |
| Graph (Neo4j Aura) | Aura Free | ✅ live | set in Railway env |

---

## Phase 8 Checklist

### 1. Backend → Railway
- [x] `requirements.txt` created at repo root
- [x] `Procfile` created (`uvicorn backend.api:app --host 0.0.0.0 --port ${PORT:-8000}`)
- [x] CORS updated to read `ALLOWED_ORIGIN` env var (+ localhost kept for dev)
- [x] Neo4j keep-alive loop added (asyncio background task, pings every 47 h)
- [ ] Railway project created and linked to repo
- [ ] Railway env vars set (see list below)
- [ ] Backend deployed and `/health` returns `{"status":"ok"}`

### 2. Frontend → Vercel
- [ ] Vercel project created and linked to `frontend/` dir
- [ ] `NEXT_PUBLIC_API_URL` set to Railway backend URL
- [ ] Frontend deployed and loads without errors

### 3. Wire + Verify
- [ ] `ALLOWED_ORIGIN` on Railway set to the Vercel frontend URL
- [ ] Redeploy backend so new CORS takes effect
- [ ] End-to-end query tested on live URLs
- [ ] No CORS errors in browser console

### 4. Hardening
- [x] Both-Groq-keys-down case shows friendly message (already in code)
- [x] Provider fallback (primary → secondary Groq) confirmed in code
- [x] Neo4j keep-alive implemented (asyncio loop, every 47 h)
- [ ] Smoke test: graceful error message visible on live site

---

## Railway — Backend Env Vars to Set

Set these in **Railway → your project → Variables** tab. Never put real values in code.

| Variable | What it is |
|----------|------------|
| `GROQ_API_KEY` | Your primary Groq key (from console.groq.com/keys) |
| `GROQ_API_KEY_2` | Your fallback Groq key (second Groq org) |
| `NEO4J_URI` | Your Aura connection URI (starts with `neo4j+s://`) |
| `NEO4J_USER` | Usually `neo4j` |
| `NEO4J_PASSWORD` | Aura instance password |
| `OPENALEX_MAILTO` | Your email — lets OpenAlex give you a higher rate limit |
| `EMBEDDING_MODEL` | `BAAI/bge-small-en-v1.5` |
| `ALLOWED_ORIGIN` | *(set AFTER Vercel deploy)* Your Vercel frontend URL, e.g. `https://papertrail.vercel.app` |

## Vercel — Frontend Env Vars to Set

Set these in **Vercel → your project → Settings → Environment Variables**.

| Variable | What it is |
|----------|------------|
| `NEXT_PUBLIC_API_URL` | Your Railway backend URL, e.g. `https://papertrail-backend.up.railway.app` |
