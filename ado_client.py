import os, base64
import httpx
from typing import List, Dict, Any

class ADOClient:
    """
    Minimal Azure DevOps client:
      - wiql(project, query): returns list of work item IDs
      - get_workitems(ids, fields): returns items with only requested fields
    """
    def __init__(self):
        self.base = os.environ["ADO_BASE"].rstrip("/")
        pat = os.environ["ADO_PAT"]

        # ✅ Fail fast if PAT or project name is wrong
        if not pat or " " in pat:
            raise RuntimeError("Invalid ADO_PAT. Set a valid token in .env.")

        self.project = os.environ.get("ADO_PROJECT")
        if not self.project or "<" in self.project:
            raise RuntimeError("Invalid ADO_PROJECT. Set it exactly as in ADO, e.g., 'Chatbot'.")

        token = ":" + pat  # empty username + PAT as password
        self.headers = {
            "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
            "Content-Type": "application/json"
        }

    async def wiql(self, project: str, query: str) -> List[int]:
        url = f"{self.base}/{project}/_apis/wit/wiql?api-version=7.0"
        async with httpx.AsyncClient(timeout=45, headers=self.headers) as http:
            res = await http.post(url, json={"query": query})
        if res.is_error:  # ✅ Show actual ADO error
            raise RuntimeError(f"ADO WIQL {res.status_code}: {res.text}")
        data = res.json() or {}
        return [it["id"] for it in data.get("workItems", [])]

    async def get_workitems(self, ids: List[int], fields: List[str]) -> List[Dict[str, Any]]:
        if not ids:
            return []
        url = f"{self.base}/_apis/wit/workitemsbatch?api-version=7.0"
        body = {"ids": ids, "fields": fields, "errorPolicy": "Omit"}
        async with httpx.AsyncClient(timeout=60, headers=self.headers) as http:
            res = await http.post(url, json=body)
        if res.is_error:  # ✅ Show actual ADO error
            raise RuntimeError(f"ADO batch {res.status_code}: {res.text}")
        data = res.json() or {}
        return data.get("value", [])
