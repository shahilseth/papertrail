"""Phase 5 evaluation harness: PaperTrail (planner/graph/hybrid) vs a
vanilla-RAG baseline (vector-only), over the labeled query set in
evals/query_set.py.

Metrics per query:
  - recall: |retrieved_paper_ids ∩ expected_paper_ids| / |expected_paper_ids|
    Retrieved set = ALL chunks returned by that system for that query (5 for
    the baseline; up to 25 for PaperTrail's graph-only routes).
  - correctness: LLM-as-judge score in [0, 1] -- LLM-JUDGED, NOT GROUND TRUTH.
    The judge compares the generated answer against `expected_answer_summary`.

Run with: python -m evals.run_eval
"""

import json
import os
import sys
import time
from pathlib import Path

import groq
from dotenv import load_dotenv

from backend import db
from backend.answer import generate_answer
from backend.planner import assemble_context
from evals.baseline import baseline_context
from evals.query_set import QUERY_SET

JUDGE_MODEL = "llama-3.3-70b-versatile"
RESULTS_PATH = Path(__file__).parent / "results.json"

JUDGE_SYSTEM_PROMPT = """You are grading an AI-generated answer about a research-paper \
corpus. You are given the question, a REFERENCE description of what a correct \
answer should cover, and the ANSWER to grade.

Score the answer's correctness from 0.0 to 1.0:
- 1.0: answer is factually correct and covers the key points in the reference
- 0.5: partially correct -- some key points covered, or minor inaccuracies
- 0.0: incorrect, refuses without justification, or doesn't address the question

Respond with JSON only: {"score": <float 0.0-1.0>, "reasoning": "<1 sentence>"}
"""


def _with_retry(fn, *args, **kwargs):
    """Retry on Groq TPM rate-limit errors. TPM windows are per-minute, so a
    sub-second suggested wait is rarely enough -- back off in ~15s steps."""
    for attempt in range(10):
        try:
            return fn(*args, **kwargs)
        except groq.RateLimitError as e:
            wait = 15.0 * (attempt + 1)
            wait = min(wait, 65.0)
            print(f"    [rate limit, retry {attempt + 1}/10, sleeping {wait:.0f}s]")
            time.sleep(wait)
    raise RuntimeError("Exceeded retries on Groq rate limit")


def recall(retrieved_ids, expected_ids):
    if not expected_ids:
        return None
    hit = len(set(retrieved_ids) & set(expected_ids))
    return hit / len(expected_ids)


def judge_answer(judge_client, query, expected_summary, answer_text):
    user_prompt = (
        f"QUESTION: {query}\n\n"
        f"REFERENCE (what a correct answer should cover):\n{expected_summary}\n\n"
        f"ANSWER TO GRADE:\n{answer_text}\n"
    )
    response = judge_client.chat.completions.create(
        model=JUDGE_MODEL,
        messages=[
            {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    )
    result = json.loads(response.choices[0].message.content)
    return float(result.get("score", 0.0)), result.get("reasoning", "")


def run_query(driver, judge_client, item):
    query = item["query"]
    expected_ids = item["expected_paper_ids"]
    expected_summary = item["expected_answer_summary"]

    # PaperTrail (full planner)
    pt_context = assemble_context(driver, query)
    pt_result = _with_retry(generate_answer, driver, query, pt_context)
    pt_retrieved = [c["openalex_id"] for c in pt_context["chunks"]]
    pt_recall = recall(pt_retrieved, expected_ids)
    pt_score, pt_reasoning = _with_retry(
        judge_answer, judge_client, query, expected_summary, pt_result["answer"]
    )

    # Vanilla-RAG baseline
    bl_context = baseline_context(driver, query)
    bl_result = _with_retry(generate_answer, driver, query, bl_context)
    bl_retrieved = [c["openalex_id"] for c in bl_context["chunks"]]
    bl_recall = recall(bl_retrieved, expected_ids)
    bl_score, bl_reasoning = _with_retry(
        judge_answer, judge_client, query, expected_summary, bl_result["answer"]
    )

    return {
        "id": item["id"],
        "bucket": item["bucket"],
        "query": query,
        "expected_paper_ids": expected_ids,
        "papertrail": {
            "route_taken": pt_context["route_taken"],
            "retrieved_paper_ids": pt_retrieved,
            "recall": pt_recall,
            "answer": pt_result["answer"],
            "refused": pt_result["refused"],
            "correctness": pt_score,
            "correctness_reasoning": pt_reasoning,
        },
        "baseline": {
            "route_taken": bl_context["route_taken"],
            "retrieved_paper_ids": bl_retrieved,
            "recall": bl_recall,
            "answer": bl_result["answer"],
            "refused": bl_result["refused"],
            "correctness": bl_score,
            "correctness_reasoning": bl_reasoning,
        },
    }


def _avg(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def aggregate(results):
    buckets = {}
    for r in results:
        b = buckets.setdefault(r["bucket"], {"pt_recall": [], "bl_recall": [], "pt_corr": [], "bl_corr": []})
        b["pt_recall"].append(r["papertrail"]["recall"])
        b["bl_recall"].append(r["baseline"]["recall"])
        b["pt_corr"].append(r["papertrail"]["correctness"])
        b["bl_corr"].append(r["baseline"]["correctness"])

    summary = {}
    for bucket, vals in buckets.items():
        summary[bucket] = {
            "papertrail": {
                "avg_recall": _avg(vals["pt_recall"]),
                "avg_correctness": _avg(vals["pt_corr"]),
            },
            "baseline": {
                "avg_recall": _avg(vals["bl_recall"]),
                "avg_correctness": _avg(vals["bl_corr"]),
            },
        }
    return summary


def _fmt(v):
    return "n/a" if v is None else f"{v:.2f}"


def print_table(results, summary):
    for bucket in ("single-hop", "multi-hop"):
        print(f"\n{'='*100}")
        print(f"{bucket.upper()} -- per-query results")
        print("=" * 100)
        print(f"{'id':<10} {'PT recall':>10} {'BL recall':>10} {'PT corr':>8} {'BL corr':>8}  query")
        for r in results:
            if r["bucket"] != bucket:
                continue
            print(
                f"{r['id']:<10} {_fmt(r['papertrail']['recall']):>10} "
                f"{_fmt(r['baseline']['recall']):>10} "
                f"{_fmt(r['papertrail']['correctness']):>8} "
                f"{_fmt(r['baseline']['correctness']):>8}  {r['query']}"
            )

        s = summary[bucket]
        print("-" * 100)
        print(
            f"{'AVG':<10} "
            f"{_fmt(s['papertrail']['avg_recall']):>10} "
            f"{_fmt(s['baseline']['avg_recall']):>10} "
            f"{_fmt(s['papertrail']['avg_correctness']):>8} "
            f"{_fmt(s['baseline']['avg_correctness']):>8}"
        )


def main():
    load_dotenv()
    driver = db.get_driver()
    judge_client = groq.Groq(api_key=os.environ["GROQ_API_KEY"])

    # Checkpoint after every query so a Groq rate-limit interruption doesn't
    # lose completed work -- reruns resume from results.json.
    done = {}
    if RESULTS_PATH.exists():
        with open(RESULTS_PATH) as f:
            for r in json.load(f).get("results", []):
                done[r["id"]] = r

    results = []
    for i, item in enumerate(QUERY_SET, start=1):
        if item["id"] in done:
            print(f"[{i}/{len(QUERY_SET)}] {item['bucket']}: {item['query']}  (cached)")
            results.append(done[item["id"]])
            continue
        print(f"[{i}/{len(QUERY_SET)}] {item['bucket']}: {item['query']}")
        result = run_query(driver, judge_client, item)
        results.append(result)
        with open(RESULTS_PATH, "w") as f:
            json.dump({"summary": aggregate(results), "results": results}, f, indent=2)
        time.sleep(65)

    summary = aggregate(results)
    print_table(results, summary)

    output = {"summary": summary, "results": results}
    with open(RESULTS_PATH, "w") as f:
        json.dump(output, f, indent=2)
    print(f"\nWrote {RESULTS_PATH}")

    driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
