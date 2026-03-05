# utils.py
import os
import re
import base64
from contextlib import contextmanager
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import HTTPException

# ---------- HTTP wrapper (reuse everywhere) ----------

DEFAULT_TIMEOUT = 120.0

async def http_request(
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
    json: Optional[Dict[str, Any]] = None,
    timeout: float = DEFAULT_TIMEOUT,
    raise_http_exception: bool = True,
) -> httpx.Response:
    async with httpx.AsyncClient(timeout=timeout, verify=False) as http:  # <-- disable SSL verification
        resp = await http.request(
            method.upper(), url, headers=headers, params=params, json=json,
        )
    if raise_http_exception and resp.status_code >= 400:
        raise HTTPException(resp.status_code, resp.text)
    return resp


# ---------- ADO helpers ----------

def ado_auth_header(pat: Optional[str] = None) -> Dict[str, str]:
    token = ":" + (pat or os.getenv("ADO_PAT") or "")
    return {"Authorization": "Basic " + base64.b64encode(token.encode()).decode()}

@contextmanager
def override_ado_env(base: Optional[str], pat: Optional[str], project: Optional[str]):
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


# ---------- NL → ADO normalization ----------

TYPE_ALIASES = {
    "user story": "Issue", "user-story": "Issue", "story": "Issue", "stories": "Issues",
    "pbi": "Issue", "requirement": "Issue", "issue": "Issue", "issues": "Issues",
    "epic": "Epic", "feature": "Feature", "task": "Task", "bug": "Bug"
}

def normalize_terms(text: str) -> str:
    """
    Light normalization so we query Basic orgs correctly (User Story → Issue),
    BUT never touch text inside single/double quotes (literal titles).
    """
    if not text:
        return text

    # find quoted ranges
    quoted: List[Tuple[int, int]] = []
    i, n, q = 0, len(text), None
    start = None
    while i < n:
        ch = text[i]
        if q is None and ch in ("'", '"'):
            q = ch; start = i
        elif q is not None and ch == q:
            quoted.append((start, i))  # inclusive bounds
            q = None; start = None
        i += 1

    def in_quoted(span: tuple[int,int]) -> bool:
        a, b = span
        for qa, qb in quoted:
            if a >= qa and b <= qb:
                return True
        return False

    # apply replacements only outside quotes
    replacements = [
        (r"\buser stories\b", "issues"),
        (r"\buser story\b", "issue"),
        (r"\bpbi\b", "issue"),
        (r"\brequirement\b", "issue"),
        (r"\bstory points\b", "story points"),
        (r"\bstory\b", "issue"),   # OK because we skip quoted regions
    ]

    out = text
    for pat, repl in replacements:
        def _sub(m):
            return m.group(0) if in_quoted(m.span()) else repl
        out = re.sub(pat, _sub, out, flags=re.IGNORECASE)
    return out


def _normalize_path(path: str) -> str:
    """Trim each segment; normalize 'sprint/iteration' spacing but keep user naming."""
    segs = [s.strip().replace("/", "\\") for s in path.split("\\") if s.strip()]
    return "\\".join(segs)

def _extract_iteration(text: str, default: Optional[str] = None) -> Optional[str]:
    """
    Heuristic: pull an iteration reference from free text without hardcoding names.
    Returns a best-effort string (e.g., 'Sprint 12', 'Release A\\Iteration 3', or a full path)
    or `default`/None if not found.

    Supported patterns (case-insensitive):
      - any full path ending with '(Sprint|Iteration) <num>', e.g. 'Project\\Rel X\\Sprint 3'
      - simple 'Sprint 3' or 'Iteration 3' (returns the exact matched phrase)
    """
    t = (text or "").strip()

    # Full/partial path that ends with Sprint/Iteration + number
    m_path = re.search(
        r"([A-Za-z0-9 _.-]+(?:\\[A-Za-z0-9 _.-]+)*)\\(?:Sprint|Iteration)\s*\d+\b",
        t, flags=re.IGNORECASE
    )
    if m_path:
        return _normalize_path(m_path.group(0))

    # Simple: 'Sprint 12' or 'Iteration 7' — return as-is (preserves 'Sprint' vs 'Iteration')
    m_simple = re.search(r"\b(?:Sprint|Iteration)\s*\d+\b", t, flags=re.IGNORECASE)
    if m_simple:
        # normalize internal spacing/case a bit
        s = re.sub(r"\s+", " ", m_simple.group(0)).strip()
        # Title-case the leading word only (Sprint/Iteration), keep number as-is
        head, num = s.split(" ", 1)
        return f"{head.title()} {num}"

    return default


# ---------- Markdown helpers / renderers ----------

def _md_table(rows: List[Dict[str, Any]], headers: List[str]) -> str:
    if not rows:
        return "_No matching items._"
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join(["---"] * len(headers)) + " |"]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(h, "-")) for h in headers) + " |")
    return "\n".join(lines)

def _format_velocity_items_md(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "No completed Issues/User Stories found in that iteration."
    hdr = "| ID | Title | Team | Story Points |\n|---:|-------|------|--------------:|"
    body = "\n".join(
        f"| {r.get('id','')} | {r.get('title','')} | {r.get('team','')} | {int(r.get('story_points') or 0)} |"
        for r in rows
    )
    total = int(sum((r.get("story_points") or 0) for r in rows))
    return f"Completed items\n\n{hdr}\n{body}\n\n**Total velocity**: {total}"

def _format_assigned_md(items: List[Dict[str, Any]], who_label: Optional[str], scope_label: Optional[str], noun: str) -> str:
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

def _format_blockers_by_team_md(iteration_label: str, rows: List[Dict[str, Any]]) -> str:
    rows = rows or []
    if not rows:
        return f"No blockers found in **{iteration_label}**."
    by_team: Dict[str, List[Dict[str, Any]]] = {}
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

def _format_sprint_status_md(iteration_label: str, rows: List[Dict[str, Any]]) -> str:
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
        insights.append(f"- **Best:** {_leaf(best.get('team',''))} at {int(round(best.get('completion_pct') or 0))}%")
        insights.append(f"- **Needs attention:** {_leaf(worst.get('team',''))} at {int(round(worst.get('completion_pct') or 0))}%")
    overall = f"**Overall:** {int(tot_completed)}/{int(tot_committed)} SP · {tot_pct}% complete"
    return f"**{iteration_label} – Status by Team**\n\n{header}\n{body}\n\n{overall}\n\n" + ("**Insights:**\n" + "\n".join(insights) if insights else "")

def render_tag_items(payload: List[Dict[str, Any]], limit: int = 20, tag_label: str = "(tag)") -> str:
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

def render_multi_tag_results(tag_to_rows: Dict[str, List[Dict[str, Any]]], iteration_hint: Optional[str]) -> str:
    sections = []
    for tag, rows in tag_to_rows.items():
        sections.append(render_tag_items(rows, limit=20, tag_label=tag))
    if iteration_hint:
        sections.append(f"\n_Scope: {iteration_hint}_")
    return "\n\n".join(sections)

def _format_unresolved_deps_md(rows: List[Dict[str, Any]]) -> str:
    rows = rows or []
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

def _format_eta_forecast_md(payload: Dict[str, Any]) -> str:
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

def _format_feature_status_md(result: Dict[str, Any]) -> str:
    parent_title = result.get("title") or ""
    parent_type  = result.get("type") or ""
    parent_state = result.get("state") or ""
    parent_iter  = result.get("iteration") or ""
    parent_area  = result.get("area") or ""
    comp = result.get("completion_pct", None)

    lines: List[str] = []
    lines.append(f"**{parent_title}**")
    lines.append(f"_Type_: {parent_type} · _State_: {parent_state} · _Iteration_: {parent_iter} · _Area_: {parent_area}")
    lines.append("")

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

    if comp is not None:
        lines.append(f"**Overall completion:** {comp:.0f}%")
    return "\n".join(lines)

# --- public aliases (no behavior change) ---
extract_iteration = _extract_iteration
format_velocity_items_md = _format_velocity_items_md
format_assigned_md = _format_assigned_md
format_blockers_by_team_md = _format_blockers_by_team_md
format_sprint_status_md = _format_sprint_status_md
format_unresolved_deps_md = _format_unresolved_deps_md
format_eta_forecast_md = _format_eta_forecast_md
format_feature_status_md = _format_feature_status_md


# Public exports
__all__ = [
    # HTTP
    "http_request", "DEFAULT_TIMEOUT",

    # ADO env/auth
    "ado_auth_header", "override_ado_env",

    # NL normalization
    "TYPE_ALIASES", "normalize_terms", "extract_iteration",

    # Markdown / formatting (public names)
    "format_velocity_items_md", "format_assigned_md",
    "format_blockers_by_team_md", "format_sprint_status_md",
    "render_tag_items", "render_multi_tag_results",
    "format_unresolved_deps_md", "format_eta_forecast_md",
    "format_feature_status_md",
]
