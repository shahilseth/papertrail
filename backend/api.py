"""FastAPI server exposing PaperTrail's planner pipeline to the frontend.

Endpoints:
  POST /query   — classify → resolve → retrieve → answer, returns full payload
  GET  /evals   — serves evals/results.json verbatim
  GET  /health  — liveness check

Error policy
------------
Raw provider errors (Groq org IDs, Gemini quota strings, stack traces) must
NEVER reach the frontend.  All exceptions from the pipeline are caught here
and replaced with a clean user-facing message.  The "both-providers-failed"
case surfaces as a refused=True response (same shape as a normal answer) so
the frontend doesn't need a special code path.
"""

import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

from backend import db
from backend.answer import generate_answer
from backend.planner import assemble_context

logger = logging.getLogger(__name__)

EVALS_PATH = Path(__file__).parent.parent / "evals" / "results.json"

_BOTH_DOWN_MSG = (
    "The demo's language model is temporarily unavailable. "
    "Please try again in a moment."
)

_driver = None


def get_driver():
    global _driver
    if _driver is None:
        _driver = db.get_driver()
    return _driver


def _ping_neo4j():
    """Trivial Cypher query — keeps Neo4j Aura Free awake (pauses after ~3 days idle)."""
    driver = get_driver()
    with driver.session() as s:
        s.run("RETURN 1 AS ping").consume()


async def _keepalive_loop():
    """Ping Neo4j every 47 h in the background. Fires in the server process itself."""
    while True:
        await asyncio.sleep(47 * 3600)
        try:
            await asyncio.to_thread(_ping_neo4j)
            logger.info("[keepalive] Neo4j ping OK")
        except Exception as exc:
            logger.warning("[keepalive] Neo4j ping failed: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    asyncio.create_task(_keepalive_loop())
    yield


app = FastAPI(title="PaperTrail API", lifespan=lifespan)

_allowed_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
_frontend_origin = os.environ.get("ALLOWED_ORIGIN", "").strip()
if _frontend_origin:
    _allowed_origins.append(_frontend_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    query: str


@app.post("/query")
def run_query(req: QueryRequest):
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="query must not be empty")

    driver = get_driver()

    # Retrieval is independent of LLM — assemble context first
    try:
        context = assemble_context(driver, req.query)
    except Exception:
        logger.exception("assemble_context failed")
        raise HTTPException(status_code=500, detail="Internal error — please try again")

    # Answer generation — catches both-providers-failed and surfaces it cleanly
    try:
        result = generate_answer(driver, req.query, context)
    except RuntimeError as exc:
        if str(exc).startswith("both-providers-failed"):
            logger.warning("Both LLM providers failed: %s", str(exc))
            return {
                "answer": _BOTH_DOWN_MSG,
                "citations": [],
                "dropped_citations": [],
                "route_taken": context["route_taken"],
                "refused": True,
                "refusal_reason": "llm_unavailable",
                "provider": "none",
                "provider_model": "",
                "subgraph": context["subgraph"],
                "classification": context["classification"],
                "entities": context["entities"],
            }
        logger.exception("generate_answer raised RuntimeError")
        raise HTTPException(status_code=500, detail="Internal error — please try again")
    except Exception:
        logger.exception("generate_answer failed")
        raise HTTPException(status_code=500, detail="Internal error — please try again")

    return {
        "answer": result["answer"],
        "citations": result["citations"],
        "dropped_citations": result["dropped_citations"],
        "route_taken": result["route_taken"],
        "refused": result["refused"],
        "refusal_reason": result.get("refusal_reason"),
        "provider": result.get("provider", "unknown"),
        "provider_model": result.get("provider_model", ""),
        "subgraph": context["subgraph"],
        "classification": context["classification"],
        "entities": context["entities"],
    }


@app.get("/evals")
def get_evals():
    if not EVALS_PATH.exists():
        raise HTTPException(status_code=404, detail="evals/results.json not found")
    with open(EVALS_PATH) as f:
        return json.load(f)


@app.get("/health")
def health():
    return {"status": "ok"}
