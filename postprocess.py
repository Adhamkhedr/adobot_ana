# postprocess.py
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
            try: return json.loads(m["content"])
            except Exception: return None
    return None

def maybe_postprocess(tool_calls, messages, q_raw, q_norm) -> Optional[str]:
    """
    Returns a final markdown string when we can deterministically render
    the tool output (exactly the same as before), otherwise None.
    """
    if len(tool_calls) != 1:
        return None

    tool_name = tool_calls[0]["function"]["name"]
    payload = _latest_tool_payload(messages)

    if tool_name in ("feature_or_epic_status", "feature_or_epic_status_by_title"):
        if isinstance(payload, dict) and any(k in payload for k in ("children","parents","completion_pct")):
            return format_feature_status_md(payload)

    if tool_name == "unresolved_dependencies" and isinstance(payload, list):
        return format_unresolved_deps_md(payload)

    if tool_name in ("assigned_work_items","assigned_stories") and isinstance(payload, list):
        who = None
        m_who = re.search(r"\bto\s+(me|[a-z0-9._-]+)\b", (q_norm or ""))
        if m_who:
            who = "me" if m_who.group(1) == "me" else m_who.group(1)
        sprint = extract_iteration(q_raw, default=None)
        noun = "work item" if tool_name == "assigned_work_items" else "story"
        return format_assigned_md(payload, who, sprint, noun)

    if tool_name in ("forecast_feature_completion", "forecast_feature_completion_by_title") and isinstance(payload, dict):
        return format_eta_forecast_md(payload)

    return None
