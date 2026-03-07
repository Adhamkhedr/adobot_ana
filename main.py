# main.py
import os, json
from fastapi import FastAPI, HTTPException
from dotenv import load_dotenv

from tools_schema import TOOLS
from models import ChatRequest, ChatResponse, HealthResponse  # <- use DTOs

from utils import (
    http_request,                 # HTTP wrapper
    ado_auth_header,
    override_ado_env,
    normalize_terms,
    format_blockers_by_team_md,   # public alias
    format_sprint_status_md,      # public alias
)

from heuristics import (
    try_tag_query,
    try_blockers_by_team,
    try_velocity_trend,
    try_sprint_status,
    try_description_of_single,             # description fast-paths
    try_items_with_or_without_description, # description fast-paths
    try_search_in_description,             # description fast-paths
    try_developer_count,                   # NEW
    try_assigned_items_to_person,
    try_assignee_of_title,            # NEW
    try_unassigned_high_priority_stories,
    try_high_priority_stories,
    try_status_by_title_or_id
    
)

from tool_dispatch import TYPE_ALIASES, execute_tool
from postprocess import maybe_postprocess

load_dotenv()

# ----- Env config (defaults; request can override) -----
ADO_BASE    = os.getenv("ADO_BASE", "")
ADO_PAT     = os.getenv("ADO_PAT", "")
ADO_PROJECT = os.getenv("ADO_PROJECT", "")

OPENAI_ENDPOINT        = os.getenv("OPENAI_ENDPOINT")
OPENAI_DEPLOYMENT_NAME = os.getenv("OPENAI_DEPLOYMENT_NAME")
OPENAI_API_VERSION     = os.getenv("OPENAI_API_VERSION", "2024-10-21")
OPENAI_API_KEY         = os.getenv("OPENAI_API_KEY")

SYSTEM_PROMPT_TEMPLATE = """You are an Azure DevOps (ADO) insights assistant.
Environment: ADO Basic access level (no Test Plans/Advanced Analytics). Project: {project}.
CRITICAL: In this organization, the work item type commonly called "User Story" is actually named "Issue".
• When writing WIQL or filtering, use WorkItemType = 'Issue' (not 'User Story').
• Be tolerant to phrasing: treat "user story", "story", "PBI", "requirement" as Issue.
• Keep hierarchy: Epic → Feature → Issue → Task (Bug is parallel).
Output rules:
• Keep answers compact (small tables + 1–3 insights).
• Only include the fields we support for Epic/Feature/Issue/Task/Bug.
• If a REQUIRED parameter is missing, ask one concise clarification.
• For tag-based queries, default to project-wide scope and return results immediately.
• Teams are OPTIONAL — if not provided, proceed with ALL teams and group by team.
"""

app = FastAPI(title="ADO Chatbot — Phase 2", root_path="/myapp")

@app.get("/health", response_model=HealthResponse)
def health():
    return {"ok": True}

@app.get("/projects")
async def list_projects():
    if not ADO_BASE or not ADO_PAT:
        raise HTTPException(400, "Set ADO_BASE and ADO_PAT (or call /chat with overrides).")
    url = f"{ADO_BASE}/_apis/projects?api-version=7.1"
    res = await http_request("GET", url, headers=ado_auth_header(ADO_PAT), timeout=20)
    # We return the ADO response as-is here (no DTO enforced) to avoid mapping.
    return res.json()

@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    # Resolve per-request creds (fall back to env)
    eff_base    = (req.ado_base or ADO_BASE).rstrip("/")
    eff_pat     = (req.ado_pat or ADO_PAT)
    eff_project = (req.ado_project or ADO_PROJECT)

    if not eff_base or not eff_pat:
        raise HTTPException(400, "ADO credentials missing. Provide ado_base and ado_pat.")
    if not eff_project:
        raise HTTPException(400, "ADO project missing. Provide ado_project (exact project name).")
    if not (OPENAI_ENDPOINT and OPENAI_DEPLOYMENT_NAME and OPENAI_API_KEY):
        raise HTTPException(500, "Chat not configured. Set OPENAI_* envs.")

    headers_eff = ado_auth_header(eff_pat)
    q_raw       = req.user_message or ""
    q_norm      = normalize_terms(q_raw).lower()

    with override_ado_env(eff_base, eff_pat, eff_project):
        # --- Heuristic fast-paths (no LLM) ---
        answer = await try_tag_query(q_raw, q_norm)
        if answer: return {"answer": answer}

        answer = await try_blockers_by_team(q_raw, q_norm, eff_base, eff_project, headers_eff, format_blockers_by_team_md)
        if answer: return {"answer": answer}

        answer = await try_velocity_trend(q_raw, q_norm)
        if answer: return {"answer": answer}

        answer = await try_sprint_status(q_raw, q_norm, format_sprint_status_md)
        if answer: return {"answer": answer}

        
        # NEW — priority fast-paths
        answer = await try_unassigned_high_priority_stories(q_raw, q_norm)
        if answer: return {"answer": answer}

        answer = await try_high_priority_stories(q_raw, q_norm)
        if answer: return {"answer": answer}

     
        answer = await try_assignee_of_title(q_raw, q_norm)
        if answer: return {"answer": answer}
                      
        # NEW — developers: count + names
        answer = await try_developer_count(q_raw, q_norm)
        if answer: return {"answer": answer}

        # NEW — items assigned to a person (all iterations unless user says 'this/current sprint')
        answer = await try_assigned_items_to_person(q_raw, q_norm)
        if answer: return {"answer": answer}

        # Description fast-paths
        answer = await try_description_of_single(q_raw, q_norm)
        if answer: return {"answer": answer}

        answer = await try_items_with_or_without_description(q_raw, q_norm)
        if answer: return {"answer": answer}

        answer = await try_status_by_title_or_id(q_raw, q_norm)
        if answer: return {"answer": answer}

        answer = await try_search_in_description(q_raw, q_norm)
        if answer: return {"answer": answer}

        # --- LLM round 1: pick tools ---
        url = f"{OPENAI_ENDPOINT}/openai/deployments/{OPENAI_DEPLOYMENT_NAME}/chat/completions"
        params  = {"api-version": OPENAI_API_VERSION}
        headers = {"api-key": OPENAI_API_KEY, "Content-Type": "application/json"}

        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(project=eff_project)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "system", "content":
             "Canonical work item types for WIQL: Epic, Feature, Issue, Task, Bug. "
             "Treat any 'User Story' phrasing as Issue; you may label it 'User Story' to the user."},
        ]
        # Inject conversation history so GPT has context from previous turns
        for h in req.history:
            messages.append({"role": h.role, "content": h.content})
        messages.append({"role": "user", "content": normalize_terms(q_raw)})
        body_first = {
            "messages": messages, "tools": TOOLS, "tool_choice": "auto",
            "temperature": 0, "top_p": 1, "presence_penalty": 0, "frequency_penalty": 0,
        }

        r1 = await http_request("POST", url, headers=headers, params=params, json=body_first, timeout=120)
        first = r1.json()
        msg = first["choices"][0]["message"]
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            return {"answer": msg.get("content") or "(no content)"}

        # --- Execute tools via dispatcher ---
        messages.append(msg)
        for tc in tool_calls:
            name = tc["function"]["name"]
            args = json.loads(tc["function"].get("arguments") or "{}")

            # Normalize work item type args; never pass a bare 'type' to handlers
            wtype = (args.get("work_item_type") or args.get("type") or "").strip()
            if wtype:
                canonical = TYPE_ALIASES.get(wtype.lower())
                args["work_item_type"] = canonical or wtype
            args.pop("type", None)

            try:
                result = await execute_tool(
                    name=name,
                    args=args,
                    q_text=q_raw,
                    q_norm=q_norm,
                    ado_base=eff_base,
                    project=eff_project,
                    headers=headers_eff,
                )
            except Exception as e:
                result = {"error": f"Tool '{name}' failed: {e}"}

            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "name": name,
                "content": json.dumps(result, default=str)
            })

        # Bubble up any tool error
        for m in reversed(messages):
            if m.get("role") == "tool":
                try:
                    payload = json.loads(m["content"])
                except Exception:
                    payload = {}
                if isinstance(payload, dict) and payload.get("error"):
                    return {"answer": payload["error"]}

        # --- Deterministic post-processing (tables/ETA formatting, etc.) ---
        post = maybe_postprocess(tool_calls, messages, q_raw, q_norm)
        if post is not None:
            return {"answer": post}

        # --- LLM round 2: final prose ---
        body_second = {
            "messages": messages, "temperature": 0, "top_p": 1,
            "presence_penalty": 0, "frequency_penalty": 0,
        }
        r2 = await http_request("POST", url, headers=headers, params=params, json=body_second, timeout=120)
        final = r2.json()
        return {"answer": final["choices"][0]["message"]["content"]}
