# main.py
import os, base64, json, re
import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv
from contextlib import contextmanager

from tools_schema import TOOLS
from tool_handlers import (
    # Delivery & velocity
    get_sprint_velocity_by_team,
    velocity_by_team_for_iteration,
    velocity_trend_by_team,
    commit_vs_completed_for_iteration,
    velocity_items_for_iteration,
    carried_over_between_sprints,

    # Status / dependencies / ETA
    feature_or_epic_status,
    feature_or_epic_status_by_title,   # ← already imported
    top_blockers_in_iteration,
    epics_with_unresolved_dependencies,
    unresolved_dependencies,
    eta_for_feature,
    forecast_feature_completion,
    forecast_feature_completion_by_title,

    # Resources & hygiene
    stories_per_developer_in_iteration,
    stories_not_updated_since,
    items_in_qa_or_code_review,
    carried_over_items,
    stories_missing_acceptance_criteria,
    stories_without_estimates,
    unassigned_high_priority_stories,
    high_priority_stories,

    # Activity & search
    what_changed_since,
    find_work_items_by_title,
    find_items_by_tag,
    items_stuck_in_phase,
    recent_high_priority_bugs,

    assigned_work_items,
    assigned_stories,
)

load_dotenv()

# ===== ADO config =====
ADO_BASE    = os.getenv("ADO_BASE")
ADO_PAT     = os.getenv("ADO_PAT")
ADO_PROJECT = os.getenv("ADO_PROJECT")

# NOTE: We keep these as defaults for local dev; per-request overrides will take priority.
# Do not hard-fail here because the user can send ado_base/pat in the /chat request.


def ado_auth_header(pat: str | None = None):
    token = ":" + (pat or ADO_PAT or "")
    return {"Authorization": "Basic " + base64.b64encode(token.encode()).decode()}

@contextmanager
def override_ado_env(base: str | None, pat: str | None, project: str | None):
    keys = ["ADO_BASE", "ADO_PAT", "ADO_PROJECT"]
    old = {k: os.environ.get(k) for k in keys}
    try:
        if base is not None:    os.environ["ADO_BASE"] = base
        if pat is not None:     os.environ["ADO_PAT"] = pat
        if project is not None: os.environ["ADO_PROJECT"] = project
        yield
    finally:
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else:         os.environ[k] = v

def _format_feature_status_md(result: dict) -> str:
    parent_title = result.get("title") or ""
    parent_type  = result.get("type") or ""
    parent_state = result.get("state") or ""
    parent_iter  = result.get("iteration") or ""
    parent_area  = result.get("area") or ""
    comp = result.get("completion_pct", None)

    lines = []
    # header about the item itself
    lines.append(f"**{parent_title}**")
    lines.append(f"_Type_: {parent_type} · _State_: {parent_state} · _Iteration_: {parent_iter} · _Area_: {parent_area}")
    lines.append("")

    # parents (if included)
    parents = result.get("parents") or []
    if parents:
        lines.append("**Parent items**")
        lines.append("")
        lines.append("| ID | Title | Type | State | Iteration |")
        lines.append("|---:|-------|------|-------|-----------|")
        for r in parents:
            lines.append(
                f"| {r.get('id','')} | {r.get('title','')} | {r.get('type','')} | {r.get('state','')} | {r.get('iteration','') or '—'} |"
            )
        lines.append("")

    # children (if included)
    children = (result.get("children") or {}).get("items") or []
    if children:
        lines.append("**Children**")
        lines.append("")
        lines.append("| ID | Title | Type | State | Story Points | Assignee | Iteration |")
        lines.append("|---:|-------|------|-------|-------------:|----------|-----------|")
        for r in children:
            lines.append(
                f"| {r.get('id','')} | {r.get('title','')} | {r.get('type','')} | {r.get('state','')} | {r.get('story_points',0)} | {r.get('assignee','') or '—'} | {r.get('iteration','') or '—'} |"
            )
        lines.append("")

    # overall completion (only meaningful when children were included)
    if comp is not None:
        lines.append(f"**Overall completion:** {comp:.0f}%")

    return "\n".join(lines)


# ===== Azure OpenAI config =====
OPENAI_ENDPOINT        = os.getenv("OPENAI_ENDPOINT")
OPENAI_DEPLOYMENT_NAME = os.getenv("OPENAI_DEPLOYMENT_NAME")
OPENAI_API_VERSION     = os.getenv("OPENAI_API_VERSION", "2024-10-21")
OPENAI_API_KEY         = os.getenv("OPENAI_API_KEY")

# --- Type aliases (Basic process uses Issue instead of User Story) ---
TYPE_ALIASES = {
    "user story": "Issue", "user-story": "Issue", "story": "Issue", "stories": "Issues",
    "pbi": "Issue", "requirement": "Issue", "issue": "Issue", "issues": "Issues",
    "epic": "Epic", "feature": "Feature", "task": "Task", "bug": "Bug"
}

def normalize_terms(text: str) -> str:
    """Light normalization so the model doesn’t ask ADO for 'User Story' in Basic orgs."""
    if not text:
        return text
    replacements = [
        (r"user stories", "issues"),
        (r"user story", "issue"),
        (r"\bstory points\b", "story points"),  # keep label if present
        (r"\bstory\b", "issue"),                # avoid hitting 'history'
        (r"\bpbi\b", "issue"),
        (r"\brequirement\b", "issue"),
    ]
    out = text
    for pat, repl in replacements:
        out = re.sub(pat, repl, out, flags=re.IGNORECASE)
    return out

def _extract_iteration(text: str, default: str = "Sprint 1") -> str:
    """
    Normalize user text into a valid iteration label/path:
    - "sprint1"  -> "Sprint 1"
    - "Sprint 2" -> "Sprint 2"
    - "Release1\\Sprint2" or "Release 1\\Sprint 2" -> "Release 1\\Sprint 2"
    - "Chatbot\\Release1\\Sprint2" -> "Chatbot\\Release 1\\Sprint 2"
    """
    t = (text or "").strip()

    # Full/partial path: [prefix\]ReleaseX\SprintY   (spaces optional)
    m_path = re.search(
        r"(?:(?P<prefix>[A-Za-z0-9 _-]+)\\)?Release\s*(?P<rel>\d+)\\\s*Sprint\s*(?P<spr>\d+)",
        t, flags=re.I
    )
    if m_path:
        prefix = m_path.group("prefix")
        rel = m_path.group("rel")
        spr = m_path.group("spr")
        parts = []
        if prefix:
            parts.append(prefix.replace("/", "\\").strip())
        parts.append(f"Release {rel}")
        parts.append(f"Sprint {spr}")
        return "\\".join(parts)

    # Simple: sprintX  (space optional)
    m_sprint = re.search(r"sprint\s*(\d+)", t, flags=re.I)
    if m_sprint:
        num = m_sprint.group(1)
        return f"Sprint {num}"

    return default

# ---------- Simple renderers for tag results ----------
def _md_table(rows, headers):
    if not rows:
        return "_No matching items._"
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join(["---"] * len(headers)) + " |"]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(h, "-")) for h in headers) + " |")
    return "\n".join(lines)

def _format_velocity_items_md(rows: list[dict]) -> str:
    if not rows:
        return "No completed Issues/User Stories found in that sprint."
    hdr = "| ID | Title | Team | Story Points |\n|---:|-------|------|--------------:|"
    body = "\n".join(
        f"| {r.get('id','')} | {r.get('title','')} | {r.get('team','')} | {int(r.get('story_points') or 0)} |"
        for r in rows
    )
    total = int(sum((r.get("story_points") or 0) for r in rows))
    return f"Completed items\n\n{hdr}\n{body}\n\n**Total velocity**: {total}"

def _format_assigned_md(items: list[dict], who_label: str | None, scope_label: str | None, noun: str) -> str:
    items = items or []
    count = len(items)
    header = "| ID | Type | Title | State | Assignee | Iteration |\n|---:|------|-------|-------|---------|-----------|"
    body = "\n".join(
        f"| {r.get('id','')} | {r.get('type','')} | {r.get('title','')} | {r.get('state','')} | {r.get('assignee','') or '—'} | {r.get('iteration','')} |"
        for r in items
    )
    who = f" for **{who_label}**" if who_label else ""
    scope = f" in _{scope_label}_" if scope_label else ""
    title = f"{count} {noun}{'s' if count!=1 else ''}{who}{scope}"
    return f"{title}\n\n{header}\n{body}" if items else f"No {noun}s{who}{scope}."

def _format_blockers_by_team_md(iteration_label: str, rows: list[dict]) -> str:
    rows = rows or []
    if not rows:
        return f"No blockers found in **{iteration_label}**."

    # group by team (leaf of AreaPath)
    by_team = {}
    for r in rows:
        team_leaf = (r.get("team") or (r.get("area","").rsplit("\\",1)[-1])) or "Unknown"
        by_team.setdefault(team_leaf, []).append(r)

    sections = [f"**{iteration_label} – Current Blockers by Team**", ""]
    for team in sorted(by_team):
        sections.append(f"**{team}**")
        sections.append("")
        sections.append("| ID | Title | State | Assignee | Iteration |")
        sections.append("|---:|-------|-------|----------|-----------|")
        for it in by_team[team]:
            sections.append(
                f"| {it.get('id','')} | {it.get('title','')} | {it.get('state','')} | "
                f"{(it.get('assignee') or '—')} | {it.get('iteration','')} |"
            )
        sections.append("")

    return "\n".join(sections)

def _leaf(name: str) -> str:
    return (name or "").rsplit("\\", 1)[-1]

def _format_sprint_status_md(iteration_label: str, rows: list[dict]) -> str:
    rows = rows or []
    tot_committed = sum(r.get("committed_sp") or 0 for r in rows)
    tot_completed = sum(r.get("completed_sp") or 0 for r in rows)
    tot_pct = int(round((tot_completed / tot_committed * 100.0))) if tot_committed else 0

    header = "| Team | Planned SP | Completed SP | Completion % |\n|------|------------:|--------------:|--------------:|"

    body_lines = []
    for r in rows:
        team_leaf = _leaf(r.get("team", ""))
        body_lines.append(
            f"| {team_leaf} | {int(r.get('committed_sp') or 0)} | {int(r.get('completed_sp') or 0)} | {int(round(r.get('completion_pct') or 0))}% |"
        )
    body = "\n".join(body_lines)

    insights = []
    if rows:
        best = max(rows, key=lambda x: x.get('completion_pct') or 0)
        worst = min(rows, key=lambda x: x.get('completion_pct') or 0)
        best_leaf  = _leaf(best.get("team", ""))
        worst_leaf = _leaf(worst.get("team", ""))
        insights.append(f"- **Best:** {best_leaf} at {int(round(best.get('completion_pct') or 0))}%")
        insights.append(f"- **Needs attention:** {worst_leaf} at {int(round(worst.get('completion_pct') or 0))}%")

    overall = f"**Overall:** {int(tot_completed)}/{int(tot_committed)} SP · {tot_pct}% complete"
    return f"**{iteration_label} – Status by Team**\n\n{header}\n{body}\n\n{overall}\n\n" + ("**Insights:**\n" + "\n".join(insights) if insights else "")


def render_tag_items(payload, limit=20, tag_label="(tag)"):
    items = payload or []
    shown = items[:limit]
    headers = ["id", "type", "title", "state", "assignee", "area", "iteration"]
    body_rows = []
    for it in shown:
        body_rows.append({
            "id": it.get("id", "-"),
            "type": it.get("type", "-"),
            "title": it.get("title", "-"),
            "state": it.get("state", "-"),
            "assignee": it.get("assignee", "-"),
            "area": it.get("area", "-"),
            "iteration": it.get("iteration", "-"),
        })
    intro = f"**Items with tag `{tag_label}` (project-wide)** — showing {len(shown)}/{len(items)}:"
    hint = "\n\n_Add `in Sprint X` or `under Area\\Path` to refine._" if len(items) else ""
    return intro + "\n\n" + _md_table(body_rows, headers) + hint

def render_multi_tag_results(tag_to_rows: dict[str, list], iteration_hint: str | None) -> str:
    sections = []
    for tag, rows in tag_to_rows.items():
        sections.append(render_tag_items(rows, limit=20, tag_label=tag))
    if iteration_hint:
        sections.append(f"\n_Scope: {iteration_hint}_")
    return "\n\n".join(sections)

def _format_unresolved_deps_md(rows: list[dict]) -> str:
    rows = rows or []
    # Drop pairs missing either side (prevents “—” rows)
    rows = [r for r in rows if r.get("predecessor_id") and r.get("successor_id")]
    if not rows:
        return "There are no unresolved dependency pairs in scope."

    header = (
        "| Predecessor (ID · Title) | State | Iteration | Successor (ID · Title) | State | Iteration |\n"
        "|---|---|---|---|---|---|"
    )
    body = "\n".join(
        f"| {r['predecessor_id']} · {r.get('predecessor_title','')} | {r.get('predecessor_state','')} | "
        f"{r.get('predecessor_iteration','')} | "
        f"{r['successor_id']} · {r.get('successor_title','')} | {r.get('successor_state','')} | "
        f"{r.get('successor_iteration','')} |"
        for r in rows
    )
    return f"Unresolved Dependencies\n\n{header}\n{body}"

def _format_eta_forecast_md(payload: dict) -> str:
    if not isinstance(payload, dict) or not payload:
        return "No forecast available."

    feat = payload.get("feature") or {}
    fc   = payload.get("forecast") or {}
    kids = (payload.get("children") or {})
    deps = (payload.get("dependencies") or {})

    title = feat.get("title") or "(untitled)"
    wid   = feat.get("id") or "—"
    wtype = feat.get("type") or "Work Item"
    state = feat.get("state") or "—"
    iterp = feat.get("iteration") or "—"

    tgt_iter = fc.get("target_iteration_name") or (fc.get("target_iteration") or "—").split("\\")[-1]
    tgt_date = fc.get("target_end_date_utc") or "—"
    risk     = (fc.get("risk") or "unknown").title()
    reason   = fc.get("reason") or ""

    lines = [
        f"**{title}** (ID {wid})",
        f"_Type_: {wtype} · _State_: {state} · _Iteration_: {iterp}",
        "",
        f"**Forecast**: {tgt_iter} (ends **{tgt_date}**) — **{risk}**",
    ]
    if reason:
        lines.append(f"_Reason_: {reason}")

    items = (kids.get("items") or [])
    if items:
        lines += ["", "**Children**", "",
                  "| ID | Title | Type | State | SP/Effort | Iteration |",
                  "|---:|-------|------|-------|----------:|-----------|"]
        for r in sorted(items, key=lambda r: (r.get("type") or "", r.get("id") or 0)):
            sp = r.get("story_points") or 0
            lines.append(f"| {r.get('id','')} | {r.get('title','')} | {r.get('type','')} | {r.get('state','')} | {sp} | {r.get('iteration','') or '—'} |")

    if deps.get("blocked") and deps.get("open_predecessors"):
        lines += ["", "**Open predecessors (blocking)**", "",
                  "| ID | Title | State | Iteration |",
                  "|---:|-------|-------|-----------|"]
        for d in deps["open_predecessors"]:
            lines.append(f"| {d.get('id','')} | {d.get('title','')} | {d.get('state','')} | {d.get('iteration','') or '—'} |")

    return "\n".join(lines)

SYSTEM_PROMPT_TEMPLATE = """You are an Azure DevOps (ADO) insights assistant.
Environment: ADO Basic access level (no Test Plans/Advanced Analytics). Project: {project}.
CRITICAL: In this organization, the work item type commonly called "User Story" is actually named "Issue".
• When writing WIQL or filtering, use WorkItemType = 'Issue' (not 'User Story').
• Be tolerant to phrasing: treat "user story", "story", "PBI", "requirement" as Issue.
• Keep hierarchy: Epic → Feature → Issue → Task (Bug is parallel).
Output rules:
• Keep answers compact (small tables + 1–3 insights).
• Only include the fields we support for Epic/Feature/Issue/Task/Bug.
• If a REQUIRED parameter is missing (e.g., iteration for iteration-scoped queries), ask exactly one concise clarification.
• For tag-based queries (e.g., “Blocked”), do NOT ask a clarifying question first; default to project-wide scope and return results immediately. Offer optional filters afterward.
• Teams are OPTIONAL — if not provided, proceed with ALL teams and group by team.
"""


app = FastAPI(title="ADO Chatbot — Phase 2")
class ChatRequest(BaseModel):
    user_message: str
    
    # Optional per-request overrides (let the frontend pass them)
    ado_base: str | None = None
    ado_pat: str | None = None
    ado_project: str | None = None


    
# ---------- Health ----------
@app.get("/health")
def health():
    return {"ok": True}

@app.get("/debug/carryover")
async def debug_carryover(iteration_from: str, iteration_to: str, mode: str = "auto", team: str | None = None):
    return await carried_over_between_sprints(iteration_from, iteration_to, team=team, mode=mode)

# ---------- Phase 1 endpoint ----------
@app.get("/projects")
async def list_projects():
    url = f"{ADO_BASE}/_apis/projects?api-version=7.1"
    async with httpx.AsyncClient(timeout=20) as http:
        res = await http.get(url, headers=ado_auth_header())
    if res.status_code >= 400:
        raise HTTPException(res.status_code, res.text)
    return res.json()

# ---------- Phase 2: Chat with tools ----------
@app.post("/chat")
async def chat(req: ChatRequest):
    user_message = req.user_message
      # Pick creds from request first; fall back to .env defaults
    eff_base    = (req.ado_base or ADO_BASE or "").rstrip("/")
    eff_pat     = (req.ado_pat or ADO_PAT or "")
    eff_project = (req.ado_project or ADO_PROJECT or "")

    if not eff_base or not eff_pat:
        raise HTTPException(400, "ADO credentials missing. Provide ado_base and ado_pat (and optionally ado_project).")

    headers_eff = ado_auth_header(eff_pat)
    if not (OPENAI_ENDPOINT and OPENAI_DEPLOYMENT_NAME and OPENAI_API_KEY):
        raise HTTPException(500, "Chat not configured. Set OPENAI_ENDPOINT, OPENAI_DEPLOYMENT_NAME, OPENAI_API_KEY.")
    if not eff_project:
        raise HTTPException(400, "ADO project missing. Provide ado_project (exact project name).")
    
    with override_ado_env(eff_base, eff_pat, eff_project):
    # 0) Heuristic shortcut for tag queries — IMMEDIATE, ADO-backed results (no LLM fabrication)
        q_raw = (user_message or "")
        q_norm = normalize_terms(q_raw).lower()

    # --- extract tags (supports multiple) ---
        tags: list[str] = []

        # a) quoted: tag 'ui', tagged "backend"
        for m in re.finditer(r"(?:\btagged\s+as\b|\btagged\b|\btag\b)\s*(?:'([^']+)'|\"([^\"]+)\")", q_norm):
            t = m.group(1) or m.group(2)
            if t: tags.append(t.strip())

        # b) unquoted single word after 'tag' / 'tagged' / 'with tag'
        for m in re.finditer(r"(?:\bwith\s+tag\b|\btagged\s+as\b|\btagged\b|\btag\b)\s+([a-z0-9][\w\-]+)", q_norm):
            tags.append((m.group(1) or "").strip())

        # c) hashtags: #ui #backend
        for m in re.finditer(r"#([a-z0-9][\w\-]+)", q_norm):
            tags.append((m.group(1) or "").strip())

        # d) common aliases (simple words in the question)
        aliases = ["blocked", "backend", "frontend", "qa", "design", "security", "accessibility", "perf", "performance"]
        for a in aliases:
            if re.search(rf"\b{re.escape(a)}\b", q_norm):
                tags.append(a)

        # de-dupe, keep order
        seen = set()
        tags = [t for t in tags if not (t in seen or seen.add(t))]
        # cap to a small number to keep tables readable
        tags = tags[:3]

        # Optional iteration hint (e.g., "in sprint 1")
        iteration_hint = None
        m_in_sprint = re.search(r"\bin\s+(sprint\s*\d+|release\s*\d+\s*\\\s*sprint\s*\d+)", q_norm, re.I)
        if m_in_sprint:
            iteration_hint = _extract_iteration(q_raw, default=None)

        if tags:
            # fetch from ADO per tag; combine into a single markdown answer
            tag_to_rows = {}
            try:
                for t in tags:
                    # ADO CONTAINS is case-insensitive; keep user’s casing if quoted/hash was used
                    rows = await find_items_by_tag(tag=t, iteration=iteration_hint)
                    tag_to_rows[t] = rows or []
                answer_md = render_multi_tag_results(tag_to_rows, iteration_hint)
                return {"answer": answer_md}
            except Exception as e:
                return {"answer": f"Fetching items by tag failed: {e}"}

    # --- END NEW
    # --- Heuristic: "blockers by team" (requires a real iteration; never @current)
        if ("blocker" in q_norm or "blocked" in q_norm) and ("by team" in q_norm or "per team" in q_norm):
            try:
                it_hint = _extract_iteration(q_raw, default="Sprint 1")  # pick a sensible default
                rows = await top_blockers_in_iteration(
                    iteration=it_hint,
                    ado_base=eff_base, project=eff_project, headers=headers_eff
    )
                leaf = it_hint.split("\\")[-1] if "\\" in it_hint else it_hint.title()
                return {"answer": _format_blockers_by_team_md(leaf, rows)}
            except Exception as e:
                return {"answer": f"Fetching blockers failed: {e}"}

        # --- NEW: Heuristic shortcut for "velocity trend ... across sprints"
        if ("velocity" in q_norm and "trend" in q_norm) and (
            "across sprints" in q_norm or "across all sprints" in q_norm or "across sprint" in q_norm
        ):
            # Naive team token extraction (e.g., "for the payments team")
            team_tokens = []
            m_team = re.search(r"(?:for the|for)\s+([a-z0-9 _\\/-]+?)\s+(?:team|across|over|through)", q_norm)
            if m_team:
                team_tokens = [m_team.group(1).strip()]
            elif "payments" in q_norm:
                team_tokens = ["payments"]

            try:
                rows = await velocity_trend_by_team(iteration_prefix=None, last_n=0, teams=team_tokens or None)
                if not rows:
                    return {"answer": "No completed story points found across sprints."}

                # Aggregate by iteration name (leaf) for the selected team(s), if provided
                agg = {}
                for r in rows:
                    if team_tokens and not any(tok in r["team"].lower() for tok in team_tokens):
                        continue
                    it = r.get("iteration") or ""
                    agg[it] = agg.get(it, 0) + (r.get("velocity_sp") or 0)

                if not agg:
                    return {"answer": "No completed story points found for the requested team across sprints."}

                # Sort iterations by numeric part if present (Sprint 1, Sprint 2, ...)
                def _iter_sort_key(x: str):
                    num = re.sub(r"[^0-9]", "", x)
                    return (int(num) if num else 0, x)
                ordered = sorted(agg.keys(), key=_iter_sort_key)

                header = "| Sprint | Velocity (Story Points) |\n|--------|-------------------------:|"
                body = "\n".join(f"| {it} | {int(agg[it])} |" for it in ordered)
                label = (team_tokens[0] if team_tokens else "all teams")
                return {"answer": f"Velocity Trend for {label}\n\n{header}\n{body}"}
            except Exception as e:
                return {"answer": f"Velocity trend failed: {e}"}
        # --- END NEW

        # --- Heuristic: "current status of sprint X"
        if re.search(r"\b(current\s+status|status)\s+of\s+(sprint\s*\d+|release\s*\d+\s*\\\s*sprint\s*\d+)\b", q_norm):
            try:
                it_hint = _extract_iteration(q_raw, default=None) or "Sprint 1"
                rows = await commit_vs_completed_for_iteration(iteration=it_hint)
                if not isinstance(rows, list) or not rows:
                    return {"answer": f"No data found for {it_hint}."}

                # Leaf label for the title
                leaf = it_hint.split("\\")[-1] if "\\" in it_hint else it_hint.title()
                md = _format_sprint_status_md(leaf, rows)
                return {"answer": md}
            except Exception as e:
                return {"answer": f"Failed to fetch sprint status for that iteration: {e}"}


        # 1) First call — let model choose tools
        url = f"{OPENAI_ENDPOINT}/openai/deployments/{OPENAI_DEPLOYMENT_NAME}/chat/completions"
        params = {"api-version": OPENAI_API_VERSION}
        headers = {"api-key": OPENAI_API_KEY, "Content-Type": "application/json"}

        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(project=eff_project)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "system", "content":
        "Canonical work item types for WIQL: Epic, Feature, Issue, Task, Bug. "
        "Treat any 'User Story' phrasing as Issue. When presenting back to the user, "
        "you may use the label 'User Story' if they asked for it, but always query Issue."
         },
    {"role": "user", "content": normalize_terms(q_raw)}
        ]
        body_first = { "messages": messages,
        "tools": TOOLS,
        "tool_choice": "auto",
        "temperature": 0,         # <-- deterministic
        "top_p": 1,               # <-- keep full support but no extra randomness
        "presence_penalty": 0,
        "frequency_penalty": 0,}

        async with httpx.AsyncClient(timeout=120) as http:
            r1 = await http.post(url, params=params, headers=headers, json=body_first)
        if r1.status_code >= 400:
            raise HTTPException(r1.status_code, r1.text)

        first = r1.json()
        msg = first["choices"][0]["message"]
        tool_calls = msg.get("tool_calls") or []

        if not tool_calls:
            # No tool used — return model text directly (no demo filler)
            return {"answer": msg.get("content") or "(no content)"}

        # 2) Execute tool calls
        messages.append(msg)
        for tc in tool_calls:
            name = tc["function"]["name"]
            args = json.loads(tc["function"].get("arguments") or "{}")

            # Normalize any work item type argument to Basic canonical names
            wtype = (args.get("work_item_type") or args.get("type") or "").strip()
            if wtype:
                lowered = wtype.lower()
                if lowered in TYPE_ALIASES:
                    canonical = TYPE_ALIASES[lowered]
                    args["work_item_type"] = canonical
                    args["type"] = canonical

            # ---- Heuristics for parent/child/related intents ----
            q_norm = (user_message or "").lower()
            related_intent = any(k in q_norm for k in [
                "all related", "related items", "parents and children",
                "full hierarchy", "everything related"
            ])
            include_parent_intent = any(k in q_norm for k in ["include parent", "with parent", "parents too"])
            include_children_intent = any(k in q_norm for k in ["include children", "with children", "child stories", "child items"])

            if name in ("feature_or_epic_status_by_title", "feature_or_epic_status"):
                if related_intent:
                    args["include_parents"] = True
                    args["include_children"] = True
                else:
                    if include_parent_intent and "include_parents" not in args:
                        args["include_parents"] = True
                    if include_children_intent and "include_children" not in args:
                        args["include_children"] = True

            # ---- your dispatch block ----
            try:
                if name == "find_work_items_by_title":
                    result = await find_work_items_by_title(**args)
                elif name == "find_items_by_tag":
                    result = await find_items_by_tag(**args)
                elif name == "get_sprint_velocity_by_team":
                    result = await get_sprint_velocity_by_team(**args)
                elif name == "items_stuck_in_phase":
                    result = await items_stuck_in_phase(**args)
                elif name == "recent_high_priority_bugs":
                    result = await recent_high_priority_bugs(**args)
                elif name == "feature_or_epic_status":
                    result = await feature_or_epic_status(**args)
                elif name == "feature_or_epic_status_by_title":
                    result = await feature_or_epic_status_by_title(**args)
                elif name == "velocity_by_team_for_iteration":
                    result = await velocity_by_team_for_iteration(**args)
                elif name == "carried_over_between_sprints":
                # Try strict first unless caller explicitly picked a mode
                    mode = (args.get("mode") or "auto").lower()
                    if mode == "auto":
                        # run strict first
                        strict_args = {**args, "mode": "strict"}
                        result = await carried_over_between_sprints(**strict_args)
                        try:
                            no_error = isinstance(result, dict) and not result.get("error")
                            empty = isinstance(result, dict) and isinstance(result.get("items"), list) and not result["items"]
                        except Exception:
                            no_error, empty = False, False
                        if no_error and empty:
                            # fall back to loose
                            loose_args = {**args, "mode": "loose"}
                            result = await carried_over_between_sprints(**loose_args)
                    else:
                        # respect the requested mode
                        result = await carried_over_between_sprints(**args)
                elif name == "velocity_trend_by_team":
                    # --- NEW: defaults so 'across sprints' works even without explicit args ---
                    if not args.get("iteration_prefix") and not args.get("last_n"):
                        args["iteration_prefix"] = None  # include all sprints
                        args["last_n"] = 0               # 0 = no limit
                    result = await velocity_trend_by_team(**args)
                elif name == "commit_vs_completed_for_iteration":
                    result = await commit_vs_completed_for_iteration(**args)
                elif name == "top_blockers_in_iteration":
                    result = await top_blockers_in_iteration(**args)
                elif name == "epics_with_unresolved_dependencies":
                    # If the model stuck an iteration into area_prefix, redirect it.
                    ap = (args.get("area_prefix") or "").lower()
                    if ap and ("sprint" in ap or "release" in ap):
                        args["iteration"] = args.pop("area_prefix")
                    result = await epics_with_unresolved_dependencies(**args)
                elif name == "eta_for_feature":
                    result = await eta_for_feature(**args)
                elif name == "unresolved_dependencies":
                    result = await unresolved_dependencies(**args)
                elif name == "velocity_items_for_iteration":
                    result = await velocity_items_for_iteration(**args)
                elif name == "stories_per_developer_in_iteration":
                    result = await stories_per_developer_in_iteration(**args)
                elif name == "stories_not_updated_since":
                    result = await stories_not_updated_since(
                    **args,
                        ado_base=eff_base,
                        project=eff_project,
                        headers=headers_eff,
                    )
                elif name == "items_in_qa_or_code_review":
                    result = await items_in_qa_or_code_review(**args)
                elif name == "carried_over_items":
                    result = await carried_over_items(**args)
                elif name == "stories_missing_acceptance_criteria":
                    result = await stories_missing_acceptance_criteria(**args)
                elif name == "stories_without_estimates":
                    result = await stories_without_estimates(**args)
                elif name == "unassigned_high_priority_stories":
                    result = await unassigned_high_priority_stories(**args)
                elif name == "high_priority_stories":
                    result = await high_priority_stories(**args)
                elif name == "what_changed_since":
                    result = await what_changed_since(**args)
                elif name == "assigned_work_items":
                    result = await assigned_work_items(**args)
                elif name == "assigned_stories":
                    result = await assigned_stories(**args)
                elif name == "forecast_feature_completion":
                    result = await forecast_feature_completion(**args)
                elif name == "forecast_feature_completion_by_title":
                    result = await forecast_feature_completion_by_title(**args)


                else:
                    result = {"error": f"Unknown tool: {name}"}
            except Exception as e:
                result = {"error": f"Tool '{name}' failed: {e}"}

            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "name": name,
                "content": json.dumps(result, default=str)
            })

        # (Safety) If any tool returned an error, surface it directly (avoid hallucinated “nice tables”)
        for m in reversed(messages):
            if m.get("role") == "tool":
                try:
                    payload = json.loads(m["content"])
                except Exception:
                    payload = {}
                if isinstance(payload, dict) and payload.get("error"):
                    return {"answer": payload["error"]}

        # Short-circuit: deterministic markdown for feature/epic status
        if len(tool_calls) == 1 and tool_calls[0]["function"]["name"] in ("feature_or_epic_status", "feature_or_epic_status_by_title"):
            try:
                payload = json.loads(messages[-1]["content"])
            except Exception:
                payload = None
            if isinstance(payload, dict) and any(k in payload for k in ("children", "parents", "completion_pct")):
                md = _format_feature_status_md(payload)
                return {"answer": md}
    # Deterministic markdown for unresolved dependencies
        if len(tool_calls) == 1 and tool_calls[0]["function"]["name"] == "unresolved_dependencies":
            try:
                payload = json.loads(messages[-1]["content"])
            except Exception:
                payload = None
            if isinstance(payload, list):
                return {"answer": _format_unresolved_deps_md(payload)}

        # Deterministic markdown for assigned items / stories
        if len(tool_calls) == 1 and tool_calls[0]["function"]["name"] in ("assigned_work_items","assigned_stories"):
            try:
                payload = json.loads(messages[-1]["content"])
            except Exception:
                payload = None
            if isinstance(payload, list):
                # try to pull who & sprint labels from the original prompt
                who = None
                m_who = re.search(r"\bto\s+(me|[a-z0-9._-]+)\b", (q_norm or ""))
                if m_who:
                    who = "me" if m_who.group(1) == "me" else m_who.group(1)
                sprint = _extract_iteration(q_raw, default=None)
                noun = "work item" if tool_calls[0]["function"]["name"] == "assigned_work_items" else "story"
                return {"answer": _format_assigned_md(payload, who, sprint, noun)}

    # Deterministic markdown for forecast (ETA)
        if len(tool_calls) == 1 and tool_calls[0]["function"]["name"] in (
            "forecast_feature_completion", "forecast_feature_completion_by_title"
        ):
            try:
                payload = json.loads(messages[-1]["content"])
            except Exception:
                payload = None
            if isinstance(payload, dict):
                return {"answer": _format_eta_forecast_md(payload)}

        # 3) Second call — let model write the final prose from tool results
        body_second = {"messages": messages,
        "temperature": 0,         # <-- deterministic
        "top_p": 1,
        "presence_penalty": 0,
        "frequency_penalty": 0,}
        async with httpx.AsyncClient(timeout=120) as http:
            r2 = await http.post(url, params=params, headers=headers, json=body_second)
        if r2.status_code >= 400:
            raise HTTPException(r2.status_code, r2.text)

        final = r2.json()
        answer = final["choices"][0]["message"]["content"]
        return {"answer": answer}
