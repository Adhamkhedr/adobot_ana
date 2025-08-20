import os, base64, asyncio, json, math
from typing import List, Dict, Any, Iterable, Optional, Tuple
import httpx
import random
import contextlib

class ADOClient:
    """
    Minimal Azure DevOps client with retries, chunking, and optional session reuse.

    Public API (unchanged):
      - wiql(project, query) -> List[int]
      - get_workitems(ids, fields) -> List[Dict[str, Any]]

    Notes:
      * Retries on 429, 502, 503, 504 and common network errors, with jittered backoff.
      * Batches workitems requests (default 200 ids) and preserves caller's id order.
      * You may reuse a single HTTP session via `async with ADOClient() as ado: ...`.
    """

    def __init__(
        self,
        *,
        base: Optional[str] = None,
        pat: Optional[str] = None,
        project: Optional[str] = None,
        timeout_s: float = 45.0,
        api_version: str = "7.1",      # a tad newer; works with 7.0 too if you prefer
        max_batch: int = 200,
        max_retries: int = 3,
        concurrency: int = 4,          # parallel chunk requests
    ):
        self.base = (base or os.environ["ADO_BASE"]).rstrip("/")
        pat = (pat or os.environ["ADO_PAT"]).strip()
        if not pat:
            raise RuntimeError("Invalid ADO_PAT. Set a valid token in .env.")
        self.project = project or os.environ.get("ADO_PROJECT")
        if not self.project:
            raise RuntimeError("Invalid ADO_PROJECT. Set it exactly as in ADO, e.g., 'Chatbot'.")

        token = ":" + pat  # empty user + PAT
        self.headers = {
            "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
            "Content-Type": "application/json",
        }

        self.timeout_s = timeout_s
        self.api_version = api_version
        self.max_batch = max(1, int(max_batch))
        self.max_retries = max(0, int(max_retries))
        self.concurrency = max(1, int(concurrency))

        self._http: Optional[httpx.AsyncClient] = None

    # --- optional shared client lifecycle ---------------------------------
    async def __aenter__(self):
        if self._http is None:
            self._http = httpx.AsyncClient(timeout=self.timeout_s, headers=self.headers)
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.aclose()

    async def aclose(self):
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    # --- internal request with retries ------------------------------------
    async def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        # prefer shared client when available
        client = self._http or httpx.AsyncClient(timeout=self.timeout_s, headers=self.headers)
        close_after = self._http is None

        try:
            attempt = 0
            while True:
                try:
                    res = await client.request(method, url, **kwargs)
                except (httpx.ConnectError, httpx.ReadTimeout, httpx.RemoteProtocolError) as e:
                    if attempt >= self.max_retries:
                        raise RuntimeError(f"ADO network error after {attempt} retries: {e}") from e
                    await asyncio.sleep(self._backoff(attempt))
                    attempt += 1
                    continue

                if res.status_code in (429, 502, 503, 504):
                    if attempt >= self.max_retries:
                        break
                    # honor Retry-After (seconds) if present, else jittered backoff
                    ra = res.headers.get("Retry-After")
                    delay = float(ra) if ra and ra.isdigit() else self._backoff(attempt)
                    await asyncio.sleep(delay)
                    attempt += 1
                    continue

                return res

            # exhausted retries or non-retriable error
            return res
        finally:
            if close_after:
                await client.aclose()

    def _backoff(self, attempt: int) -> float:
        # exponential backoff with jitter: 0.5, 1, 2, 4... +/- 30%
        base = 0.5 * (2 ** attempt)
        jitter = random.uniform(0.7, 1.3)
        return min(10.0, base * jitter)

    # --- public methods ----------------------------------------------------
    async def wiql(self, project: str, query: str) -> List[int]:
        url = f"{self.base}/{project}/_apis/wit/wiql?api-version={self.api_version}"
        res = await self._request("POST", url, json={"query": query})
        if res.is_error:
            raise RuntimeError(self._format_err("WIQL", res))
        payload = self._safe_json(res)
        return [int(it["id"]) for it in (payload.get("workItems") or []) if "id" in it]

    async def get_workitems(self, ids: List[int], fields: List[str]) -> List[Dict[str, Any]]:
        if not ids:
            return []

        # chunk + parallel fetch
        chunks = [ids[i:i + self.max_batch] for i in range(0, len(ids), self.max_batch)]
        sem = asyncio.Semaphore(self.concurrency)

        async def fetch_chunk(chunk: List[int]) -> Tuple[List[int], List[Dict[str, Any]]]:
            url = f"{self.base}/_apis/wit/workitemsbatch?api-version={self.api_version}"
            body = {"ids": chunk, "fields": fields, "errorPolicy": "Omit"}
            async with sem:
                res = await self._request("POST", url, json=body)
            if res.is_error:
                raise RuntimeError(self._format_err("batch", res))
            payload = self._safe_json(res)
            # Some orgs see 'value' missing when empty; normalize to list
            return chunk, list(payload.get("value") or [])

        results: List[Tuple[List[int], List[Dict[str, Any]]]] = await asyncio.gather(
            *(fetch_chunk(c) for c in chunks)
        )

        # Preserve original ordering of ids
        by_id: Dict[int, Dict[str, Any]] = {}
        for _, items in results:
            for it in items:
                fid = (it.get("fields") or {}).get("System.Id")
                if fid is not None:
                    by_id[int(fid)] = it

        ordered = [by_id[i] for i in ids if i in by_id]
        return ordered

    # --- helpers -----------------------------------------------------------
    def _safe_json(self, res: httpx.Response) -> Dict[str, Any]:
        try:
            return res.json()
        except json.JSONDecodeError:
            # ADO occasionally returns HTML for proxy errors; bubble up body safely
            text = (res.text or "").strip()
            raise RuntimeError(f"ADO returned non-JSON (status {res.status_code}): {text[:200]}")

    def _format_err(self, op: str, res: httpx.Response) -> str:
        rid = res.headers.get("X-TFS-Session") or res.headers.get("ActivityId") or "n/a"
        body = (res.text or "").strip()
        body_short = body[:600]  # keep useful context, avoid log spam
        return f"ADO {op} {res.status_code} (req {rid}): {body_short}"
