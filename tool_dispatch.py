from typing import Any, Dict
import re

# Core handlers
from tool_handlers import (
    # Search / find
    find_work_items_by_title,
    find_items_by_tag,

    # Legacy velocity alias
    get_sprint_velocity_by_team,

    # Status / hygiene / bugs
    items_stuck_in_phase,
    recent_high_priority_bugs,

    # Status & forecasting
    feature_or_epic_status,
    feature_or_epic_status_by_title,
    forecast_feature_completion,
    forecast_feature_completion_by_title,

    # Delivery / velocity
    velocity_by_team_for_iteration,
    velocity_items_for_iteration,
    velocity_trend_by_team,
    commit_vs_completed_for_iteration,

    # Blockers & risks
    top_blockers_in_iteration,
    epics_with_unresolved_dependencies,
    unresolved_dependencies,

    # Resource / team
    stories_per_developer_in_iteration,

    # Scrum masters
    stories_not_updated_since,
    items_in_qa_or_code_review,
    carried_over_items,

    # PO / backlog hygiene
    stories_missing_acceptance_criteria,
    stories_without_estimates,
    unassigned_high_priority_stories,
    high_priority_stories,

    # Generic activity
    what_changed_since,
    wiql_query,
    count_work_items,

    # Convenience
    assigned_work_items,
    assigned_stories,

    # Between sprints
    carried_over_between_sprints,

    # Mission 1 generic
    list_projects,
    list_teams,
    list_iterations,
    list_areas,
)

# Optional: only if you actually added the implementation
try:
    from tool_handlers import list_work_items  # noqa: F401
    _HAS_LIST_WORK_ITEMS = True
except Exception:
    _HAS_LIST_WORK_ITEMS = False


TYPE_ALIASES = {
    "user story": "Issue", "user-story": "Issue", "story": "Issue", "stories": "Issues",
    "pbi": "Issue", "requirement": "Issue", "issue": "Issue", "issues": "Issues",
    "epic": "Epic", "feature": "Feature", "task": "Task", "bug": "Bug"
}

# ---------- small intent helpers (no main.py changes) ----------
def _mentions_items(text: str) -> bool:
    s = (text or "").lower()
    # generous: only used to upgrade list_teams -> list_work_items
    return any(tok in s for tok in (
        "work item", "work items", "items", "stories", "story",
        "tickets", "tasks", "bugs", "bug", "issues", "issue",
    ))

def _extract_team(text: str) -> str | None:
    s = text or ""
    # patterns like: "for Mobile team", "for Mobile", "Mobile team"
    for pat in (r"\bfor\s+(.+?)\s+team\b", r"\bfor\s+(.+?)\b", r"\b(.+?)\s+team\b"):
        m = re.search(pat, s, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip(" .,:;")
    return None

def _extract_iteration(text: str) -> str | None:
    m = re.search(r"\b(sprint|iteration)\s+(\d+)\b", text, flags=re.IGNORECASE)
    if m:
        return f"Sprint {m.group(2)}"
    if re.search(r"\b(current|this sprint)\b", text, flags=re.IGNORECASE):
        return "current"
    return None

# NEW: phrasing helpers for include/exclude closed
def _wants_including_closed(text: str) -> bool:
    s = (text or "").lower()
    return any(p in s for p in [
        "include done", "including done", "with done",
        "include closed", "including closed",
        "all states", "everything",
    ])

def _wants_excluding_closed(text: str) -> bool:
    s = (text or "").lower()
    return any(p in s for p in [
        "exclude done", "excluding done", "open only",
        "not done", "exclude closed",
    ])

# Base map for simple one-to-one handlers (no special params)
_DISPATCH = {
    "find_work_items_by_title":            find_work_items_by_title,
    "find_items_by_tag":                   find_items_by_tag,
    "get_sprint_velocity_by_team":         get_sprint_velocity_by_team,

    "items_stuck_in_phase":                items_stuck_in_phase,
    "recent_high_priority_bugs":           recent_high_priority_bugs,

    "feature_or_epic_status":              feature_or_epic_status,
    "feature_or_epic_status_by_title":     feature_or_epic_status_by_title,
    "forecast_feature_completion":         forecast_feature_completion,
    "forecast_feature_completion_by_title": forecast_feature_completion_by_title,

    "velocity_by_team_for_iteration":      velocity_by_team_for_iteration,
    "velocity_items_for_iteration":        velocity_items_for_iteration,
    "velocity_trend_by_team":              velocity_trend_by_team,
    "commit_vs_completed_for_iteration":   commit_vs_completed_for_iteration,

    # NOTE: top_blockers_in_iteration needs ado_base / headers (handled in execute_tool special-case)
    # "top_blockers_in_iteration":         top_blockers_in_iteration,

    "epics_with_unresolved_dependencies":  epics_with_unresolved_dependencies,
    "unresolved_dependencies":             unresolved_dependencies,

    "stories_per_developer_in_iteration":  stories_per_developer_in_iteration,

    # NOTE: stories_not_updated_since needs ado_base / headers (handled in execute_tool special-case)
    # "stories_not_updated_since":         stories_not_updated_since,

    "items_in_qa_or_code_review":          items_in_qa_or_code_review,
    "carried_over_items":                  carried_over_items,

    "stories_missing_acceptance_criteria": stories_missing_acceptance_criteria,
    "stories_without_estimates":           stories_without_estimates,
    "unassigned_high_priority_stories":    unassigned_high_priority_stories,
    "high_priority_stories":               high_priority_stories,

    "what_changed_since":                  what_changed_since,
    "assigned_work_items":                 assigned_work_items,
    "assigned_stories":                    assigned_stories,

    # Between sprints (carried_over_between_sprints has its own auto/strict/loose logic in execute_tool)
    "carried_over_between_sprints":        carried_over_between_sprints,

    # Mission 1 generic
    "list_projects":                       list_projects,
    "list_teams":                          list_teams,
    "list_iterations":                     list_iterations,
    "list_areas":                          list_areas,

    "wiql_query":                          wiql_query,
    "count_work_items":                    count_work_items,
}

# Add optional tool mapping if available
if _HAS_LIST_WORK_ITEMS:
    # type: ignore[name-defined]
    _DISPATCH["list_work_items"] = list_work_items  # noqa: F821


async def execute_tool(
    name: str,
    args: Dict[str, Any],
    q_text: str,
    q_norm: str,
    ado_base: str,
    project: str,
    headers: Dict[str, str],
):
    """
    Central executor. Most tools route through _DISPATCH; a few need org headers / ado_base
    or extra logic and are handled explicitly below.
    """

    # --- Normalize include_closed for count_work_items based on phrasing ---
    if name == "count_work_items":
        if "include_closed" not in args:
            args["include_closed"] = False  # default: exclude Done/Closed/Resolved
        if _wants_including_closed(q_text):
            args["include_closed"] = True
        elif _wants_excluding_closed(q_text):
            args["include_closed"] = False

    # --- Guardrail: fix mis-pick where LLM chose list_teams for an "items" request ---
    if _HAS_LIST_WORK_ITEMS and name == "list_teams" and _mentions_items(q_text):
        reroute_args = {
            "team": _extract_team(q_text),
            "iteration": _extract_iteration(q_text),
            "limit": 50,
            "include_closed": False,  # default: exclude Done/Closed/Resolved
        }
        fn_items = _DISPATCH.get("list_work_items")
        if fn_items:
            res = await fn_items(**reroute_args)
            # Attach a friendly note about the default
            if isinstance(res, dict):
                meta = res.setdefault("meta", {})
                note = meta.get("note")
                if not note:
                    meta["note"] = (
                        "Showing open items only (Done/Closed/Resolved are hidden). "
                        "To include completed items, say “include done” or set include_closed=true."
                    )
            return res

    # --- Special handling: direct calls to list_work_items ---
    if _HAS_LIST_WORK_ITEMS and name == "list_work_items":
        # If caller didn’t specify, default to exclude closed
        if "include_closed" not in args:
            args["include_closed"] = False
        fn_items = _DISPATCH.get("list_work_items")
        if fn_items:
            res = await fn_items(**args)
            if isinstance(res, dict) and args.get("include_closed") is False:
                meta = res.setdefault("meta", {})
                note = meta.get("note")
                if not note:
                    meta["note"] = (
                        "Showing open items only (Done/Closed/Resolved are hidden). "
                        "To include completed items, say “include done” or set include_closed=true."
                    )
            return res

    # --- Special handling: carried_over_between_sprints (auto → try strict then loose) ---
    if name == "carried_over_between_sprints":
        mode = (args.get("mode") or "auto").lower()
        if mode == "auto":
            strict_args = {**args, "mode": "strict"}
            result = await carried_over_between_sprints(**strict_args)

            # If strict returned clean but empty, fall back to loose
            try:
                no_error = isinstance(result, dict) and not result.get("error")
                empty = isinstance(result, dict) and isinstance(result.get("items"), list) and not result["items"]
            except Exception:
                no_error, empty = False, False

            if no_error and empty:
                loose_args = {**args, "mode": "loose"}
                return await carried_over_between_sprints(**loose_args)
            return result
        return await carried_over_between_sprints(**args)

    # --- Special handling: velocity_trend_by_team defaults ---
    if name == "velocity_trend_by_team":
        if not args.get("iteration_prefix") and not args.get("last_n"):
            args["iteration_prefix"] = None
            args["last_n"] = 0
        return await velocity_trend_by_team(**args)

    # --- Special handling: epics_with_unresolved_dependencies (area_prefix overload) ---
    if name == "epics_with_unresolved_dependencies":
        ap = (args.get("area_prefix") or "").lower()
        if ap and ("sprint" in ap or "release" in ap):
            args["iteration"] = args.pop("area_prefix")
        return await epics_with_unresolved_dependencies(**args)

    # --- Special handling: stories_not_updated_since (requires ado_base/project/headers) ---
    if name == "stories_not_updated_since":
        return await stories_not_updated_since(**args, ado_base=ado_base, project=project, headers=headers)

    # --- Special handling: top_blockers_in_iteration (requires ado_base/project/headers) ---
    if name == "top_blockers_in_iteration":
        return await top_blockers_in_iteration(**args, ado_base=ado_base, project=project, headers=headers)

    # --- Default path ---
    fn = _DISPATCH.get(name)
    if not fn:
        return {"error": f"Unknown tool: {name}"}
    return await fn(**args)
