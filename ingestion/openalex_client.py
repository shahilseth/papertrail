"""Minimal OpenAlex REST client: mailto param, disk cache, retry/backoff."""

import hashlib
import json
import time
from pathlib import Path

import requests

BASE_URL = "https://api.openalex.org"
CACHE_DIR = Path(__file__).parent / "cache" / "openalex"


class OpenAlexClient:
    def __init__(self, mailto, cache_dir=CACHE_DIR, max_retries=5, delay=0.1):
        self.mailto = mailto
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_retries = max_retries
        self.delay = delay

    def _cache_path(self, path, params):
        key = json.dumps({"path": path, "params": params}, sort_keys=True)
        digest = hashlib.sha256(key.encode()).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def _get(self, path, params=None):
        params = dict(params or {})
        params["mailto"] = self.mailto
        cache_path = self._cache_path(path, params)

        if cache_path.exists():
            with open(cache_path) as f:
                return json.load(f)

        last_exc = None
        for attempt in range(self.max_retries):
            try:
                resp = requests.get(f"{BASE_URL}{path}", params=params, timeout=30)
            except requests.RequestException as exc:
                last_exc = exc
                time.sleep(2 ** attempt)
                continue

            if resp.status_code == 200:
                data = resp.json()
                with open(cache_path, "w") as f:
                    json.dump(data, f)
                time.sleep(self.delay)
                return data

            if resp.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 ** attempt)
                continue

            resp.raise_for_status()

        if last_exc:
            raise last_exc
        resp.raise_for_status()

    def get_work(self, openalex_id):
        return self._get(f"/works/{openalex_id}")

    def get_works_by_ids(self, ids):
        """Batch-fetch works by OpenAlex ID, 50 per request."""
        results = []
        for i in range(0, len(ids), 50):
            batch = ids[i : i + 50]
            filter_str = "ids.openalex:" + "|".join(batch)
            data = self._get("/works", {"filter": filter_str, "per-page": 50})
            results.extend(data["results"])
        return results

    def search_works(self, query, per_page=5):
        """Search works by free-text title/abstract match, ranked by relevance."""
        data = self._get("/works", {"search": query, "per-page": per_page})
        return data.get("results", [])

    def iter_citers(self, seed_id, limit):
        """Yield up to `limit` works that cite seed_id, sorted by cited_by_count desc."""
        cursor = "*"
        fetched = 0
        while fetched < limit:
            per_page = min(200, limit - fetched)
            data = self._get(
                "/works",
                {
                    "filter": f"cites:{seed_id}",
                    "sort": "cited_by_count:desc",
                    "per-page": per_page,
                    "cursor": cursor,
                },
            )
            results = data.get("results", [])
            if not results:
                return
            for work in results:
                yield work
                fetched += 1
                if fetched >= limit:
                    return
            cursor = data.get("meta", {}).get("next_cursor")
            if not cursor:
                return
