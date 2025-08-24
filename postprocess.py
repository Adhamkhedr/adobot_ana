import json, re
from typing import Any, List, Optional, Dict
from utils import (
    extract_iteration,
    format_feature_status_md,
    format_unresolved_deps_md,
    format_assigned_md,
    format_eta_forecast_md,
)

def _latest_tool_payload(messages: List[Dict[str, Any]]) -> Any:
    for m in reversed(messages):
        if m.get("role") == "tool":
            try:
                return json.loads(m["content"])
            except Exception:
                return None
    return None

def _last_tool_args(tool_calls) -> Dict[str, Any]:
    """Safely decode the arguments of the last tool call."""
    if not tool_calls:
        return {}
    try:
        raw = tool_calls[-1]["function"].get("arguments") or "{}"
        return json.loads(raw)
    except Exception:
        return {}

def _md_table(headers: list[str], rows: list[dict]) -> str:
    if not rows:
        return "_No results._"
    head = "| " + " | ".join(headers) + " |"
    sep  = "| " + " | ".join(["---"] * len(headers)) + " |"
    body = "\n".join("| " + " | ".join(str(r.get(h, "")) for h in headers) + " |" for r in rows)
    return "\n".join([head, sep, body])

def maybe_postprocess(tool_calls, messages, q_raw, q_norm) -> Optional[str]:
    # Use the last tool call if there are multiple; bail if none
    if not tool_calls:
        return None

    tool_name = tool_calls[-1]["function"]["name"]
    payload = _latest_tool_payload(messages)

    # -------- existing rich renderers you already had --------
    if tool_name in ("feature_or_epic_status", "feature_or_epic_status_by_title"):
        if isinstance(payload, dict) and any(k in payload for k in ("children", "parents", "completion_pct")):
            return format_feature_status_md(payload)

    # Support both list payload and debug dict with rows
    if tool_name == "unresolved_dependencies":
        if isinstance(payload, list):
            return format_unresolved_deps_md(payload)
        if isinstance(payload, dict) and isinstance(payload.get("rows"), list):
            out = format_unresolved_deps_md(payload["rows"])
            # optional tiny debug footer if present
            dbg = payload.get("debug")
            if dbg:
                out += "\n\n<sub>Debug: " + ", ".join(f"{k}={v}" for k, v in dbg.items()) + "</sub>"
            return out

    # --- UPDATED: use actual tool args for who/iteration (no regex on user text) ---
    if tool_name in ("assigned_work_items", "assigned_stories") and isinstance(payload, list):
        args = _last_tool_args(tool_calls)
        who = args.get("assignee") or None
        # prefer the iteration passed to the tool, otherwise fall back to extracting from the question
        sprint = (args.get("iteration") or extract_iteration(q_raw, default=None))
        noun = "work item" if tool_name == "assigned_work_items" else "story"
        return format_assigned_md(payload, who, sprint, noun)

    if tool_name in ("forecast_feature_completion", "forecast_feature_completion_by_title") and isinstance(payload, dict):
        return format_eta_forecast_md(payload)

    # ---------------- NEW renderers ----------------

    # Plain description by TITLE (return description as-is, no headers)
    if tool_name == "work_item_description_by_title":
        if isinstance(payload, dict):
            desc = payload.get("description")
            return (desc or "").strip() or "_No description._"
        if isinstance(payload, str):
            return payload.strip() or "_No description._"
        return "_No description._"

    # Plain description by ID (same behavior as by title)
    if tool_name == "work_item_description_by_id":
        if isinstance(payload, dict):
            desc = payload.get("description")
            return (desc or "").strip() or "_No description._"
        if isinstance(payload, str):
            return payload.strip() or "_No description._"
        return "_No description._"

    # General-purpose list with smart defaults (items or by-team summary)
    if tool_name == "list_work_items" and isinstance(payload, dict):
        meta = payload.get("meta") or {}
        note = meta.get("note")
        total = meta.get("total")
        returned = meta.get("returned")
        lines: list[str] = []
        note_added = False

        # if by_team exists, show the summary table
        if payload.get("by_team"):
            rows = [{"Team": r.get("team", ""), "Count": r.get("count", 0)} for r in (payload.get("by_team") or [])]
            lines.append("**Work items by team**\n\n" + _md_table(["Team", "Count"], rows))
            if total is not None:
                lines.append(f"\n_Total items in scope: {total}_")
        # else show the concrete item rows
        elif payload.get("items"):
            items = payload["items"]
            # If any row includes a 'snippet' (from description filtering), show that column
            if items and any("snippet" in r for r in items):
                headers = ["id","type","title","snippet","state","assignee","area","iteration","changed"]
            else:
                headers = ["id","type","title","state","assignee","area","iteration","changed"]
            lines.append("**Work items**\n\n" + _md_table(headers, items))
            if total is not None and returned is not None and returned < total:
                lines.append(f"\n_Showing {returned} of {total}. Add more filters to narrow._")
        else:
            # nothing present → meta note or generic empty
            if note:
                lines.append(f"> {note}")
                note_added = True
            else:
                lines.append("_No results._")

        # add the default note (once) if present
        if note and not note_added:
            lines.append(f"\n> {note}")
        return "\n".join(lines)

    # Carryover (strict/loose/auto)
    if tool_name == "carried_over_between_sprints" and isinstance(payload, dict):
        items = payload.get("items") or []
        summary = payload.get("summary") or ""
        if not items:
            return summary or "_No results._"
        headers = ["ID", "Title", "Area", "Iteration", "Now Iteration", "Assignee", "State", "Story Points"]
        rows = [{
            "ID": r.get("ID") or r.get("id") or "",
            "Title": r.get("Title") or r.get("title") or "",
            "Area": r.get("Area") or r.get("area") or "",
            "Iteration": r.get("Iteration") or r.get("iteration") or "",
            "Now Iteration": r.get("Now Iteration") or r.get("now_iteration") or "",
            "Assignee": r.get("Assignee") or r.get("assignee") or "",
            "State": r.get("State") or r.get("state") or "",
            "Story Points": r.get("Story Points") or r.get("story_points") or "",
        } for r in items]
        return f"**{summary}**\n\n" + _md_table(headers, rows)

    # Velocity by team for an iteration
    if tool_name == "velocity_by_team_for_iteration" and isinstance(payload, list):
        def fmt_pct(x):
            try:
                return f"{float(x):.1f}%"
            except:
                return str(x)
        headers = ["Team", "Planned SP", "Completed SP", "Completion %"]
        rows = [{
            "Team": r.get("team", ""),
            "Planned SP": r.get("planned_sp", 0),
            "Completed SP": r.get("completed_sp", 0),
            "Completion %": fmt_pct(r.get("completion_pct", 0)),
        } for r in payload]
        return "**Velocity by team**\n\n" + _md_table(headers, rows)

    # Completed stories (velocity items)
    if tool_name == "velocity_items_for_iteration" and isinstance(payload, list):
        headers = ["ID", "Title", "Team", "Story Points"]
        rows = [{
            "ID": r.get("id", ""),
            "Title": r.get("title", ""),
            "Team": r.get("team", ""),
            "Story Points": r.get("story_points", ""),
        } for r in payload]
        return "**Completed stories (velocity items)**\n\n" + _md_table(headers, rows)

    # Velocity trend across sprints
    if tool_name == "velocity_trend_by_team" and isinstance(payload, list):
        headers = ["Iteration", "Team", "Velocity (SP)"]
        rows = [{
            "Iteration": r.get("iteration", ""),
            "Team": r.get("team", ""),
            "Velocity (SP)": r.get("velocity_sp", 0),
        } for r in payload]
        return "**Velocity trend**\n\n" + _md_table(headers, rows)

    # Commit vs Completed
    if tool_name == "commit_vs_completed_for_iteration" and isinstance(payload, list):
        def fmt_pct(x):
            try:
                return f"{float(x):.1f}%"
            except:
                return str(x)
        headers = ["Team", "Committed SP", "Completed SP", "Completion %"]
        rows = [{
            "Team": r.get("team", ""),
            "Committed SP": r.get("committed_sp", 0),
            "Completed SP": r.get("completed_sp", 0),
            "Completion %": fmt_pct(r.get("completion_pct", 0)),
        } for r in payload]
        return "**Commit vs Completed**\n\n" + _md_table(headers, rows)

    # Top blockers in iteration
    if tool_name == "top_blockers_in_iteration" and isinstance(payload, list):
        headers = ["Team", "ID", "Title", "State", "Assignee", "Reason", "Tags", "Iteration", "Area", "Signal"]
        rows = [{
            "Team": r.get("team", ""),
            "ID": r.get("id", ""),
            "Title": r.get("title", ""),
            "State": r.get("state", ""),
            "Assignee": r.get("assignee", ""),
            "Reason": r.get("reason", ""),
            "Tags": r.get("tags", ""),
            "Iteration": r.get("iteration", ""),
            "Area": r.get("area", ""),
            "Signal": r.get("blocked_signal", ""),
        } for r in payload]
        return "**Blocked items**\n\n" + _md_table(headers, rows)

    # Epics/Features with unresolved dependency tags
    if tool_name == "epics_with_unresolved_dependencies" and isinstance(payload, list):
        headers = ["ID", "Title", "Type", "State", "Area", "Iteration"]
        rows = [{
            "ID": r.get("ID") or r.get("id") or "",
            "Title": r.get("Title") or r.get("title") or "",
            "Type": r.get("Type") or r.get("type") or "",
            "State": r.get("State") or r.get("state") or "",
            "Area": r.get("Area") or r.get("area") or "",
            "Iteration": r.get("Iteration") or r.get("iteration") or "",
        } for r in payload]
        return "**Epics/Features with unresolved dependency tags**\n\n" + _md_table(headers, rows)

    # Stories per developer in iteration
    if tool_name == "stories_per_developer_in_iteration" and isinstance(payload, list):
        headers = ["Assignee", "Stories"]
        rows = [{"Assignee": r.get("assignee", ""), "Stories": r.get("stories", 0)} for r in payload]
        return "**Stories per developer**\n\n" + _md_table(headers, rows)

    # Stale in-progress stories
    if tool_name == "stories_not_updated_since" and isinstance(payload, list):
        headers = ["ID", "Title", "State", "Assignee", "Changed", "Iteration", "Area"]
        rows = [{
            "ID": r.get("id", ""),
            "Title": r.get("title", ""),
            "State": r.get("state", ""),
            "Assignee": r.get("assignee", ""),
            "Changed": r.get("changed_date", ""),
            "Iteration": r.get("iteration", ""),
            "Area": r.get("area", ""),
        } for r in payload]
        return "**Stale in-progress stories**\n\n" + _md_table(headers, rows)

    # Items in QA / Code Review
    if tool_name == "items_in_qa_or_code_review" and isinstance(payload, list):
        headers = ["ID", "Title", "State", "Assignee", "Area", "Iteration"]
        rows = [{
            "ID": r.get("ID") or r.get("id") or "",
            "Title": r.get("Title") or r.get("title") or "",
            "State": r.get("State") or r.get("state") or "",
            "Assignee": r.get("Assignee") or r.get("assignee") or "",
            "Area": r.get("Area") or r.get("area") or "",
            "Iteration": r.get("Iteration") or r.get("iteration") or "",
        } for r in payload]
        return "**Items in QA / Code Review**\n\n" + _md_table(headers, rows)

    # Heuristic carried-over (created before sprint start guess)
    if tool_name == "carried_over_items" and isinstance(payload, list):
        headers = ["ID", "Title", "State", "Assignee", "Area", "Iteration"]
        rows = [{
            "ID": r.get("ID") or r.get("id") or "",
            "Title": r.get("Title") or r.get("title") or "",
            "State": r.get("State") or r.get("state") or "",
            "Assignee": r.get("Assignee") or r.get("assignee") or "",
            "Area": r.get("Area") or r.get("area") or "",
            "Iteration": r.get("Iteration") or r.get("iteration") or "",
        } for r in payload]
        return "**Potentially carried-over items (created before sprint)**\n\n" + _md_table(headers, rows)

    # Stories missing acceptance criteria
    if tool_name == "stories_missing_acceptance_criteria" and isinstance(payload, list):
        headers = ["ID", "Title", "State", "Assignee", "Area", "Iteration"]
        rows = [{
            "ID": r.get("ID") or r.get("id") or "",
            "Title": r.get("Title") or r.get("title") or "",
            "State": r.get("State") or r.get("state") or "",
            "Assignee": r.get("Assignee") or r.get("assignee") or "",
            "Area": r.get("Area") or r.get("area") or "",
            "Iteration": r.get("Iteration") or r.get("iteration") or "",
        } for r in payload]
        return "**Stories missing acceptance criteria**\n\n" + _md_table(headers, rows)

    # Stories without estimates
    if tool_name == "stories_without_estimates" and isinstance(payload, list):
        headers = ["ID", "Title", "State", "Assignee", "Area", "Iteration"]
        rows = [{
            "ID": r.get("ID") or r.get("id") or "",
            "Title": r.get("Title") or r.get("title") or "",
            "State": r.get("State") or r.get("state") or "",
            "Assignee": r.get("Assignee") or r.get("assignee") or "",
            "Area": r.get("Area") or r.get("area") or "",
            "Iteration": r.get("Iteration") or r.get("iteration") or "",
        } for r in payload]
        return "**Stories without estimates**\n\n" + _md_table(headers, rows)

    # Unassigned high-priority stories
    if tool_name == "unassigned_high_priority_stories" and isinstance(payload, list):
        headers = ["ID", "Type", "Title", "Priority", "State", "Assignee", "Area", "Iteration", "Story Points"]
        rows = [{
            "ID": r.get("id", ""),
            "Type": r.get("type", ""),
            "Title": r.get("title", ""),
            "Priority": r.get("priority", ""),
            "State": r.get("state", ""),
            "Assignee": r.get("assignee", ""),
            "Area": r.get("area", ""),
            "Iteration": r.get("iteration", ""),
            "Story Points": r.get("story_points", ""),
        } for r in payload]
        return "**Unassigned high-priority stories (P1)**\n\n" + _md_table(headers, rows)

    # High-priority stories (any assignment)
    if tool_name == "high_priority_stories" and isinstance(payload, list):
        headers = ["ID", "Title", "State", "Assignee", "Area", "Iteration", "Story Points"]
        rows = [{
            "ID": r.get("ID") or r.get("id") or "",
            "Title": r.get("Title") or r.get("title") or "",
            "State": r.get("State") or r.get("state") or "",
            "Assignee": r.get("Assignee") or r.get("assignee") or "",
            "Area": r.get("Area") or r.get("area") or "",
            "Iteration": r.get("Iteration") or r.get("iteration") or "",
            "Story Points": r.get("Story Points") or r.get("story_points") or "",
        } for r in payload]
        return "**High-priority stories (P1)**\n\n" + _md_table(headers, rows)

    # Recent high priority bugs
    if tool_name == "recent_high_priority_bugs" and isinstance(payload, list):
        headers = ["ID", "Title", "Priority", "State", "Assignee", "Created (UTC)", "Iteration", "Area"]
        rows = [{
            "ID": r.get("id", ""),
            "Title": r.get("title", ""),
            "Priority": r.get("priority", ""),
            "State": r.get("state", ""),
            "Assignee": r.get("assignee", ""),
            "Created (UTC)": r.get("created_utc", ""),
            "Iteration": r.get("iteration", ""),
            "Area": r.get("area", ""),
        } for r in payload]
        return "**Recent high-priority bugs**\n\n" + _md_table(headers, rows)

    # Find items by tag
    if tool_name == "find_items_by_tag" and isinstance(payload, list):
        headers = ["ID", "Title", "Type", "State", "Assignee", "Area", "Iteration", "Tags"]
        rows = [{
            "ID": r.get("id", ""),
            "Title": r.get("title", ""),
            "Type": r.get("type", ""),
            "State": r.get("state", ""),
            "Assignee": r.get("assignee", ""),
            "Area": r.get("area", ""),
            "Iteration": r.get("iteration", ""),
            "Tags": r.get("tags", ""),
        } for r in payload]
        return "**Items with tag**\n\n" + _md_table(headers, rows)

    # Find items by DESCRIPTION text (shows snippet)
    if tool_name == "find_items_by_description" and isinstance(payload, list):
        headers = ["ID", "Type", "Title", "Snippet", "State", "Assignee", "Area", "Iteration"]
        rows = [{
            "ID": r.get("id", ""),
            "Type": r.get("type", ""),
            "Title": r.get("title", ""),
            "Snippet": r.get("snippet", ""),
            "State": r.get("state", ""),
            "Assignee": r.get("assignee", ""),
            "Area": r.get("area", ""),
            "Iteration": r.get("iteration", ""),
        } for r in payload]
        return "**Matches in Description**\n\n" + _md_table(headers, rows)

    # What changed since ...
    if tool_name == "what_changed_since" and isinstance(payload, list):
        headers = ["ID", "Type", "Title", "State", "Assignee", "Changed", "Area", "Iteration"]
        rows = [{
            "ID": r.get("id", ""),
            "Type": r.get("type", ""),
            "Title": r.get("title", ""),
            "State": r.get("state", ""),
            "Assignee": r.get("assignee", ""),
            "Changed": r.get("changed", ""),
            "Area": r.get("area", ""),
            "Iteration": r.get("iteration", ""),
        } for r in payload]
        return "**Recent changes**\n\n" + _md_table(headers, rows)

    # ---------- existing generic tools you already had ----------
    if tool_name == "list_projects" and isinstance(payload, list):
        rows = [{"Project": r.get("name", ""), "State": r.get("state", ""), "ID": r.get("id", "")} for r in payload]
        return "**Projects**\n\n" + _md_table(["Project", "State", "ID"], rows)

    if tool_name == "list_teams" and isinstance(payload, list):
        rows = [{"Team": r.get("name", ""), "Project": r.get("projectName", ""), "ID": r.get("id", "")} for r in payload]
        return "**Teams**\n\n" + _md_table(["Team", "Project", "ID"], rows)

    if tool_name == "list_iterations" and isinstance(payload, list):
        headers = ["Name", "Start", "Finish", "Path"]
        rows = [{
            "Name": r.get("name", ""),
            "Start": (r.get("start") or "—"),
            "Finish": (r.get("finish") or "—"),
            "Path": r.get("path", ""),
        } for r in payload]
        return "**Iterations**\n\n" + _md_table(headers, rows)

    if tool_name == "list_areas" and isinstance(payload, list):
        rows = [{"Area": r.get("name", ""), "Path": r.get("path", "")} for r in payload]
        return "**Areas**\n\n" + _md_table(["Area", "Path"], rows)

    if tool_name == "wiql_query" and isinstance(payload, list):
        if not payload:
            return "_No results._"
        headers = ["id", "type", "title", "state", "assignee", "area", "iteration", "changed"]
        return "**Query Results**\n\n" + _md_table(headers, payload)

    # --- UPDATED: Count work items (adds include/exclude note) ---
    if tool_name == "count_work_items" and isinstance(payload, dict):
        total = payload.get("total", 0)
        by_team = payload.get("by_team") or []
        meta = payload.get("meta") or {}
        include_closed = (meta.get("include_closed") is True)
        note = meta.get("note")

        lines = [f"**Total:** {total}"]
        if by_team:
            rows = [{"Team": r.get("team", ""), "Count": r.get("count", 0)} for r in by_team]
            lines.append("\n**By team**\n\n" + _md_table(["Team", "Count"], rows))

        filters = meta.get("filters") or {}
        filts = []
        for k in ("type", "state", "iteration", "area_prefix"):
            v = filters.get(k)
            if v:
                filts.append(f"{k}={v}")
        if filts:
            lines.append("\n_Scope:_ " + ", ".join(filts))

        # Friendly footer about inclusion/exclusion of closed
        if note:
            lines.append(f"\n> {note}")
        else:
            if include_closed:
                lines.append("\n_Note: including Done/Closed/Resolved._")
            else:
                lines.append("\n_Note: excluding Done/Closed/Resolved. Say “including done” to count everything._")

        return "\n".join(lines)

    # --- Simple ETA renderer (covers eta_for_feature) ---
    if tool_name == "eta_for_feature" and isinstance(payload, dict):
        feat = payload.get("feature") or {}
        rows = [{
            "Metric": "Assumed velocity (SP/sprint)",
            "Value": payload.get("assumed_velocity_sp_per_sprint") or "—",
        },{
            "Metric": "Total SP",
            "Value": payload.get("total_sp", 0),
        },{
            "Metric": "Done SP",
            "Value": payload.get("done_sp", 0),
        },{
            "Metric": "Remaining SP",
            "Value": payload.get("remaining_sp", 0),
        },{
            "Metric": "Forecast sprints needed",
            "Value": payload.get("forecast_sprints_needed", "—"),
        }]
        title = feat.get("Title") or feat.get("title") or f"Feature {feat.get('ID') or ''}".strip()
        return f"**ETA for {title}**\n\n" + _md_table(["Metric","Value"], rows)

    return None
