# tool_dispatch.py
from typing import Any, Dict
from tool_handlers import (
    find_work_items_by_title, find_items_by_tag, get_sprint_velocity_by_team,
    items_stuck_in_phase, recent_high_priority_bugs, feature_or_epic_status,
    feature_or_epic_status_by_title, velocity_by_team_for_iteration, carried_over_between_sprints,
    velocity_trend_by_team, commit_vs_completed_for_iteration, top_blockers_in_iteration,
    epics_with_unresolved_dependencies, eta_for_feature, unresolved_dependencies,
    velocity_items_for_iteration, stories_per_developer_in_iteration, stories_not_updated_since,
    items_in_qa_or_code_review, carried_over_items, stories_missing_acceptance_criteria,
    stories_without_estimates, unassigned_high_priority_stories, high_priority_stories,
    what_changed_since, assigned_work_items, assigned_stories, forecast_feature_completion,
    forecast_feature_completion_by_title, list_projects, list_teams, list_iterations, current_iteration,
    list_areas, list_tags, list_work_item_types, counts_by_type,
)

TYPE_ALIASES = {
    "user story": "Issue", "user-story": "Issue", "story": "Issue", "stories": "Issues",
    "pbi": "Issue", "requirement": "Issue", "issue": "Issue", "issues": "Issues",
    "epic": "Epic", "feature": "Feature", "task": "Task", "bug": "Bug"
}

# Map tool name -> callable
_DISPATCH = {
    "find_work_items_by_title":        find_work_items_by_title,
    "find_items_by_tag":               find_items_by_tag,
    "get_sprint_velocity_by_team":     get_sprint_velocity_by_team,
    "items_stuck_in_phase":            items_stuck_in_phase,
    "recent_high_priority_bugs":       recent_high_priority_bugs,
    "feature_or_epic_status":          feature_or_epic_status,
    "feature_or_epic_status_by_title": feature_or_epic_status_by_title,
    "velocity_by_team_for_iteration":  velocity_by_team_for_iteration,
    "velocity_trend_by_team":          velocity_trend_by_team,
    "commit_vs_completed_for_iteration": commit_vs_completed_for_iteration,
    "top_blockers_in_iteration":       top_blockers_in_iteration,
    "epics_with_unresolved_dependencies": epics_with_unresolved_dependencies,
    "eta_for_feature":                 eta_for_feature,
    "unresolved_dependencies":         unresolved_dependencies,
    "velocity_items_for_iteration":    velocity_items_for_iteration,
    "stories_per_developer_in_iteration": stories_per_developer_in_iteration,
    "stories_not_updated_since":       stories_not_updated_since,
    "items_in_qa_or_code_review":      items_in_qa_or_code_review,
    "carried_over_items":              carried_over_items,
    "stories_missing_acceptance_criteria": stories_missing_acceptance_criteria,
    "stories_without_estimates":       stories_without_estimates,
    "unassigned_high_priority_stories": unassigned_high_priority_stories,
    "high_priority_stories":           high_priority_stories,
    "what_changed_since":              what_changed_since,
    "assigned_work_items":             assigned_work_items,
    "assigned_stories":                assigned_stories,
    "forecast_feature_completion":     forecast_feature_completion,
    "forecast_feature_completion_by_title": forecast_feature_completion_by_title,
    "carried_over_between_sprints":    carried_over_between_sprints,

    # Directory / metadata tools (added)
    "list_projects":                   list_projects,
    "list_teams":                      list_teams,
    "list_iterations":                 list_iterations,
    "current_iteration":               current_iteration,
    "list_areas":                      list_areas,
    "list_tags":                       list_tags,
    "list_work_item_types":            list_work_item_types,
    "counts_by_type":                  counts_by_type,
}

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
    Centralizes all the tiny special-cases we previously had inline.
    Behavior is identical; we've only moved code.
    """
    # Special-cases preserved exactly:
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

    if name == "velocity_trend_by_team":
        if not args.get("iteration_prefix") and not args.get("last_n"):
            args["iteration_prefix"] = None
            args["last_n"] = 0
        return await velocity_trend_by_team(**args)

    if name == "epics_with_unresolved_dependencies":
        ap = (args.get("area_prefix") or "").lower()
        if ap and ("sprint" in ap or "release" in ap):
            args["iteration"] = args.pop("area_prefix")
        return await epics_with_unresolved_dependencies(**args)

    if name == "stories_not_updated_since":
        # FIX: don't pass ado_base/project/headers; handler builds these internally
        return await stories_not_updated_since(**args)

    # Default path
    fn = _DISPATCH.get(name)
    if not fn:
        return {"error": f"Unknown tool: {name}"}
    return await fn(**args)
