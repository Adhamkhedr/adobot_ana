# heuristics.py
import re
from tool_handlers import (
    top_blockers_in_iteration,
    velocity_trend_by_team,
    commit_vs_completed_for_iteration,
    find_items_by_tag,
)

def _extract_iteration_from_raw(extract_iteration, q_raw, default=None):
    return extract_iteration(q_raw, default=default)

async def try_tag_query(q_raw: str, q_norm: str):
    # gather tags (same logic as before)
    tags = []
    for m in re.finditer(r"(?:\btagged\s+as\b|\btagged\b|\btag\b)\s*(?:'([^']+)'|\"([^\"]+)\")", q_norm):
        t = m.group(1) or m.group(2)
        if t: tags.append(t.strip())
    for m in re.finditer(r"(?:\bwith\s+tag\b|\btagged\s+as\b|\btagged\b|\btag\b)\s+([a-z0-9][\w\-]+)", q_norm):
        tags.append((m.group(1) or "").strip())
    for m in re.finditer(r"#([a-z0-9][\w\-]+)", q_norm):
        tags.append((m.group(1) or "").strip())
    for a in ["blocked","backend","frontend","qa","design","security","accessibility","perf","performance"]:
        if re.search(rf"\b{re.escape(a)}\b", q_norm): tags.append(a)
    # de-dupe
    seen=set(); tags=[t for t in tags if not (t in seen or seen.add(t))][:3]

    if not tags:
        return None

    # Optional iteration hint “in sprint X”
    iteration_hint = None
    m_in_sprint = re.search(r"\bin\s+(sprint\s*\d+|release\s*\d+\s*\\\s*sprint\s*\d+)", q_norm, re.I)
    if m_in_sprint:
        from utils import extract_iteration
        iteration_hint = extract_iteration(q_raw, default=None)

    from utils import render_multi_tag_results
    tag_to_rows = {}
    for t in tags:
        rows = await find_items_by_tag(tag=t, iteration=iteration_hint)
        tag_to_rows[t] = rows or []
    return render_multi_tag_results(tag_to_rows, iteration_hint)

async def try_blockers_by_team(q_raw, q_norm, ado_base, project, headers, fmt_blockers_md):
    if not (("blocker" in q_norm or "blocked" in q_norm) and ("by team" in q_norm or "per team" in q_norm)):
        return None
    from utils import extract_iteration
    it_hint = extract_iteration(q_raw, default="Sprint 1")
    rows = await top_blockers_in_iteration(iteration=it_hint, ado_base=ado_base, project=project, headers=headers)
    leaf = it_hint.split("\\")[-1] if "\\" in it_hint else it_hint.title()
    return fmt_blockers_md(leaf, rows)

async def try_velocity_trend(q_raw, q_norm):
    if not (("velocity" in q_norm and "trend" in q_norm) and (
        "across sprints" in q_norm or "across all sprints" in q_norm or "across sprint" in q_norm
    )):
        return None
    team_tokens=[]
    m_team = re.search(r"(?:for the|for)\s+([a-z0-9 _\\/-]+?)\s+(?:team|across|over|through)", q_norm)
    if m_team: team_tokens=[m_team.group(1).strip()]
    elif "payments" in q_norm: team_tokens=["payments"]

    rows = await velocity_trend_by_team(iteration_prefix=None, last_n=0, teams=team_tokens or None)
    if not rows: return "No completed story points found across sprints."

    agg={}
    for r in rows:
        if team_tokens and not any(tok in r["team"].lower() for tok in team_tokens): continue
        it = r.get("iteration") or ""
        agg[it] = agg.get(it, 0) + (r.get("velocity_sp") or 0)
    if not agg: return "No completed story points found for the requested team across sprints."

    def _iter_sort_key(x:str):
        import re
        num = re.sub(r"[^0-9]", "", x)
        return (int(num) if num else 0, x)
    ordered = sorted(agg.keys(), key=_iter_sort_key)
    header = "| Sprint | Velocity (Story Points) |\n|--------|-------------------------:|"
    body = "\n".join(f"| {it} | {int(agg[it])} |" for it in ordered)
    label = (team_tokens[0] if team_tokens else "all teams")
    return f"Velocity Trend for {label}\n\n{header}\n{body}"

async def try_sprint_status(q_raw, q_norm, fmt_status_md):
    if not re.search(r"\b(current\s+status|status)\s+of\s+(sprint\s*\d+|release\s*\d+\s*\\\s*sprint\s*\d+)\b", q_norm):
        return None
    from utils import extract_iteration
    it_hint = extract_iteration(q_raw, default=None) or "Sprint 1"
    rows = await commit_vs_completed_for_iteration(iteration=it_hint)
    if not isinstance(rows, list) or not rows:
        return f"No data found for {it_hint}."
    leaf = it_hint.split("\\")[-1] if "\\" in it_hint else it_hint.title()
    return fmt_status_md(leaf, rows)
