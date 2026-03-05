from typing import Any, Dict, Optional 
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

    work_item_description_by_title,
    work_item_description_by_id,
    find_items_by_description,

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

# ---------- small intent helpers ----------
def _mentions_items(text: str) -> bool:
    s = (text or "").lower()
    return any(tok in s for tok in (
        "work item", "work items", "items", "stories", "story",
        "tickets", "tasks", "bugs", "bug", "issues", "issue",
    ))

def _extract_team(text: str) -> Optional[str]:
    s = text or ""
    for pat in (
        r"\bfor\s+(.+?)\s+team\b",
        r"\bin\s+the\s+(.+?)\s+team\b",
        r"\bunder\s+(.+?)\b",
        r"\bfor\s+(.+?)\b",
        r"\b(.+?)\s+team\b",
    ):
        m = re.search(pat, s, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip(" .,:;")
    return None

def _extract_iteration(text: str) -> Optional[str]:
    m = re.search(r"\b(sprint|iteration)\s+(\d+)\b", text, flags=re.IGNORECASE)
    if m:
        return f"Sprint {m.group(2)}"
    if re.search(r"\b(current|this sprint)\b", text, flags=re.IGNORECASE):
        return "current"
    return None

# include/exclude phrasing
def _wants_including_closed(text: str) -> bool:
    s = (text or "").lower()
    return any(p in s for p in [
        "include done", "including done", "with done",
        "include closed", "including closed", "with closed",
        "include resolved", "including resolved",
        "include completed", "including completed", "with completed",
        "include finished", "including finished", "with finished",
        "even done", "even the done", "even completed", "even finished",
        "all states", "everything", "show everything",
    ])

def _wants_excluding_closed(text: str) -> bool:
    s = (text or "").lower()
    return any(p in s for p in [
        "exclude done", "excluding done", "without done", "hide done",
        "exclude closed", "excluding closed", "without closed", "hide closed",
        "exclude resolved", "excluding resolved",
        "exclude completed", "excluding completed", "without completed", "hide completed",
        "open only", "only open", "not done",
    ])

# “only …” → force an exact state (wins over include/exclude)
def _wants_only_state(text: str) -> Optional[str]:
    """
    Infer an explicit single-state ask.
    Returns: "Done", "Doing", "To Do", or None.
    """
    if not text:
        return None
    s = text.lower().replace("’", "'").replace("‘", "'")

    # If user said "include done/closed/resolved", don't interpret as ONLY
    if _wants_including_closed(s):
        return None

    # Strong "only ..." phrasing
    if any(p in s for p in ["only done", "done only", "just done",
                            "only closed", "closed only", "only resolved", "resolved only",
                            "only completed", "completed only", "finished only", "only finished"]):
        return "Done"
    if any(p in s for p in ["only doing", "doing only",
                            "in progress only", "only in progress",
                            "only progress", "progress only",
                            "only active", "active only"]):
        return "Doing"
    if any(p in s for p in ["only todo", "only to do", "to do only",
                            "not started only", "only not started",
                            "only new", "new only"]):
        return "To Do"

    # Natural asks (no "only")
    if re.search(r"\b(done|completed|closed|resolved|finished|shipped)\b", s) and "not done" not in s:
        return "Done"
    if re.search(r"\b(in\s*progress|doing|in[-\s]?flight|active|ongoing|wip|working\s+on)\b", s):
        return "Doing"
    if re.search(r"\b(to\s*do|todo|new|not\s*started|not\s*yet\s*started|"
                 r"haven'?t\s*(yet\s*)?started|hasn'?t\s*(yet\s*)?started|"
                 r"yet\s*to\s*start|not\s*begun|unstarted)\b", s):
        return "To Do"
    return None


# Base map for simple one-to-one handlers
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

    "epics_with_unresolved_dependencies":  epics_with_unresolved_dependencies,
    "unresolved_dependencies":             unresolved_dependencies,

    "stories_per_developer_in_iteration":  stories_per_developer_in_iteration,

    "items_in_qa_or_code_review":          items_in_qa_or_code_review,
    "carried_over_items":                  carried_over_items,

    "stories_missing_acceptance_criteria": stories_missing_acceptance_criteria,
    "stories_without_estimates":           stories_without_estimates,
    "unassigned_high_priority_stories":    unassigned_high_priority_stories,
    "high_priority_stories":               high_priority_stories,

    "what_changed_since":                  what_changed_since,
    "assigned_work_items":                 assigned_work_items,
    "assigned_stories":                    assigned_stories,

    "carried_over_between_sprints":        carried_over_between_sprints,

    "list_projects":                       list_projects,
    "list_teams":                          list_teams,
    "list_iterations":                     list_iterations,
    "list_areas":                          list_areas,

    "wiql_query":                          wiql_query,
    "count_work_items":                    count_work_items,

    "work_item_description_by_title": work_item_description_by_title,
    "work_item_description_by_id":    work_item_description_by_id,    
    "find_items_by_description":      find_items_by_description,  
}

if _HAS_LIST_WORK_ITEMS:
    _DISPATCH["list_work_items"] = list_work_items  # noqa: F821

def _mentions_description(text: str) -> bool:
    s = (text or "").lower()
    return any(p in s for p in [
        "description", "desc ", "desc:", "non empty description", "non-empty description",
        "empty description", "no description", "missing description",
        "with description", "without description",
        "description contains", "in the description", "description has",
    ])

def _wants_nonempty_description(text: str) -> bool:
    s = (text or "").lower()
    return any(p in s for p in [
        "with description", "has description", "non empty description", "non-empty description",
        "not empty description", "filled description"
    ])

def _wants_missing_description(text: str) -> bool:
    s = (text or "").lower()
    return any(p in s for p in [
        "without description", "no description", "empty description", "missing description", "blank description"
    ])

def _extract_description_contains(text: str) -> Optional[str]:
    s = text or ""
    # description contains "..."
    m = re.search(r"description\s+(?:contains|has|with|including)\s+['\"]([^'\"]+)['\"]", s, re.IGNORECASE)
    if m: return m.group(1).strip()
    # in the description "..."
    m = re.search(r"in\s+the\s+description\s+['\"]([^'\"]+)['\"]", s, re.IGNORECASE)
    if m: return m.group(1).strip()
    # unquoted single word/phrase (best-effort)
    m = re.search(r"description\s+(?:contains|has|with)\s+([A-Za-z0-9][\w .-]{1,60})", s, re.IGNORECASE)
    if m: return m.group(1).strip(" .")
    return None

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
    Central executor. Most tools route through _DISPATCH; some need org headers / ado_base
    or intent disambiguation and are handled explicitly here.
    """

    # Normalize include_closed for count_work_items based on phrasing
    if name == "count_work_items":
        if "include_closed" not in args:
            args["include_closed"] = False  # default: exclude Done/Closed/Resolved
        if _wants_including_closed(q_text):
            args["include_closed"] = True
        elif _wants_excluding_closed(q_text):
            args["include_closed"] = False

        # NEW: if the user clearly wants the *items* in a specific state, reroute to list_work_items
        if _HAS_LIST_WORK_ITEMS and _mentions_items(q_text):
            state_only = _wants_only_state(q_text)
            if state_only:
                reroute_args = {
                    "team": _extract_team(q_text),
                    "iteration": _extract_iteration(q_text),
                    "work_item_type": args.get("work_item_type"),
                    "state": state_only,
                    "limit": 50,
                    "include_closed": True if _wants_including_closed(q_text) else False,
                }
                fn_items = _DISPATCH.get("list_work_items")
                if fn_items:
                    res = await fn_items(**reroute_args)
                    # add a simple count alongside the items
                    if isinstance(res, dict):
                        meta = res.setdefault("meta", {})
                        meta["count"] = len(res.get("items") or [])
                        note = meta.get("note")
                        if not note and reroute_args.get("include_closed") is False and not reroute_args.get("state"):
                            meta["note"] = (
                                "Showing open items only (Done/Closed/Resolved are hidden). "
                                "To include completed items, say “include done” or set include_closed=true."
                            )
                    return res

    # Guardrail: if LLM picked list_teams but user clearly wants items → reroute
    if _HAS_LIST_WORK_ITEMS and name == "list_teams" and _mentions_items(q_text):
        state_only = _wants_only_state(q_text)
        reroute_args = {
            "team": _extract_team(q_text),
            "iteration": _extract_iteration(q_text),
            "limit": 50,
            "include_closed": True if _wants_including_closed(q_text) else False,
        }
        if state_only:
            reroute_args["state"] = state_only

        fn_items = _DISPATCH.get("list_work_items")
        if fn_items:
            res = await fn_items(**reroute_args)
            if isinstance(res, dict):
                meta = res.setdefault("meta", {})
                note = meta.get("note")
                # Only show default note when excluding completed AND no explicit state filter
                if not note and reroute_args.get("include_closed") is False and not reroute_args.get("state"):
                    meta["note"] = (
                        "Showing open items only (Done/Closed/Resolved are hidden). "
                        "To include completed items, say “include done” or set include_closed=true."
                    )
            return res

    # Direct calls to list_work_items: infer defaults from phrasing
    if _HAS_LIST_WORK_ITEMS and name == "list_work_items":
        state_only = _wants_only_state(q_text)
        if state_only and "state" not in args:
            args["state"] = state_only

        if "state" not in args:
            if "include_closed" not in args:
                args["include_closed"] = False
            if _wants_including_closed(q_text):
                args["include_closed"] = True
            elif _wants_excluding_closed(q_text):
                args["include_closed"] = False

        fn_items = _DISPATCH.get("list_work_items")
        if fn_items:
            res = await fn_items(**args)
            if isinstance(res, dict) and args.get("include_closed") is False and not args.get("state"):
                meta = res.setdefault("meta", {})
                note = meta.get("note")
                if not note:
                    meta["note"] = (
                        "Showing open items only (Done/Closed/Resolved are hidden). "
                        "To include completed items, say “include done” or set include_closed=true."
                    )
            return res

    # carried_over_between_sprints: auto → strict then loose
    if name == "carried_over_between_sprints":
        mode = (args.get("mode") or "auto").lower()
        if mode == "auto":
            strict_args = {**args, "mode": "strict"}
            result = await carried_over_between_sprints(**strict_args)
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

    # velocity_trend_by_team: sensible defaults
    if name == "velocity_trend_by_team":
        if not args.get("iteration_prefix") and not args.get("last_n"):
            args["iteration_prefix"] = None
            args["last_n"] = 0
        return await velocity_trend_by_team(**args)

    # epics_with_unresolved_dependencies: treat area_prefix that looks like iteration
    if name == "epics_with_unresolved_dependencies":
        ap = (args.get("area_prefix") or "").lower()
        if ap and ("sprint" in ap or "release" in ap):
            args["iteration"] = args.pop("area_prefix")
        return await epics_with_unresolved_dependencies(**args)

    # stories_not_updated_since requires ado_base/project/headers
    if name == "stories_not_updated_since":
        return await stories_not_updated_since(**args, ado_base=ado_base, project=project, headers=headers)

    # top_blockers_in_iteration requires ado_base/project/headers
    if name == "top_blockers_in_iteration":
        return await top_blockers_in_iteration(**args, ado_base=ado_base, project=project, headers=headers)

    # Default path
    fn = _DISPATCH.get(name)
    if not fn:
        return {"error": f"Unknown tool: {name}"}
    return await fn(**args)
