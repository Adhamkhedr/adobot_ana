from typing import List, Dict, Any, Optional, Sequence, Tuple, Union
from datetime import datetime, timedelta
import os, base64
import httpx
import re
import urllib.parse
from ado_client import ADOClient
from field_map import FIELD_MAP, labels_for
from html import unescape


# ---------- helpers for display/labels ----------
# --- Team → AreaPath resolution (no hardcoding) -----------------------------
def _ado_auth():
    import base64, os
    ADO_BASE = os.environ["ADO_BASE"].rstrip("/")
    token = ":" + os.environ["ADO_PAT"]
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }
    return ADO_BASE, headers

def _snippet(text: str, n: int = 140) -> str:
    t = (text or "").strip()
    if not t:
        return ""
    return t if len(t) <= n else (t[:n].rstrip() + "…")

def _norm_team(s: str) -> str:
    # normalize:
    #   "Payments team", "payments", "PAYMENTS Team  ", "Chatbot\Payments"
    # → "payments"
    s = (s or "").strip()
    s = s.replace("/", "\\")
    if "\\" in s:              # if they gave "Project\Leaf", keep just the leaf
        s = s.rsplit("\\", 1)[-1]
    s = s.lower()
    if s.endswith(" team"):
        s = s[:-5].strip()
    return s

async def _find_team_in_project(project: str, team_like: str) -> Optional[dict]:
    """
    Return the team object (has 'id' and 'name') that best matches team_like
    within the given project. Prefers exact case-insensitive match, then
    'contains', else None.
    """
    ADO_BASE, headers = _ado_auth()
    proj_enc = urllib.parse.quote(project, safe="")
    url = f"{ADO_BASE}/_apis/projects/{proj_enc}/teams?api-version=7.1"

    import httpx
    async with httpx.AsyncClient(timeout=30, headers=headers) as http:
        r = await http.get(url)
        r.raise_for_status()
        teams = (r.json() or {}).get("value") or []

    key = _norm_team(team_like)
    exact = [t for t in teams if _norm_team(t.get("name", "")) == key]
    if exact:
        return exact[0]
    contains = [t for t in teams if key and key in _norm_team(t.get("name", ""))]
    return contains[0] if contains else None

async def _resolve_team_to_area(team_like: str) -> Optional[str]:
    """
    Use the Team Settings API to discover the team's AreaPath scope.
    Tries defaultValue first; else first value (prefer includeChildren=True).
    Returns a full AreaPath string or None if not found.
    """
    import os, httpx
    project = os.environ["ADO_PROJECT"]
    team_obj = await _find_team_in_project(project, team_like)
    if not team_obj:
        return None

    ADO_BASE, headers = _ado_auth()
    team_id = team_obj.get("id") or team_obj.get("name")

    # Team field values (AreaPath scope)
    url = f"{ADO_BASE}/{project}/{team_id}/_apis/work/teamsettings/teamfieldvalues?api-version=7.1"
    async with httpx.AsyncClient(timeout=30, headers=headers) as http:
        r = await http.get(url)
        if r.is_error:
            return None
        data = r.json() or {}

    # Prefer defaultValue if present
    default_val = (data.get("defaultValue") or "").strip()
    if default_val:
        return default_val

    # Else pick first value; prefer includeChildren=True
    values = data.get("values") or []
    values.sort(key=lambda v: (not v.get("includeChildren", False), v.get("value", "")))
    if values:
        return (values[0].get("value") or "").strip() or None

    return None

def _assignee_name(val):
    if isinstance(val, dict):
        return val.get("displayName") or val.get("uniqueName") or str(val)
    return val

# Team/Area normalization
async def _normalize_team_to_area_prefix(team_like: Optional[str]) -> Optional[str]:
    if not team_like:
        return None
    s = (team_like or "").strip(" '\"\t\r\n")
    s = re.sub(r"(?i)\bteam\b", "", s).strip(" \\-/")
    proj = os.environ.get("ADO_PROJECT", "") or ""

    # If it already looks like a path, normalize and ensure it's prefixed with the project
    if "\\" in s or "/" in s:
        segs = [p.strip() for p in s.replace("/", "\\").split("\\") if p.strip()]
        s_norm = "\\".join(segs)
        if proj and not s_norm.lower().startswith(proj.lower() + "\\"):
            s_norm = f"{proj}\\{s_norm}"
        return s_norm

    # Otherwise try to match an existing area
    try:
        areas = await list_areas(area_prefix=None)
    except Exception:
        areas = None

    token = s.casefold()
    best_exact = None
    candidates = []
    for a in (areas or []):
        path = (a.get("path") or a.get("Path") or "").strip()
        if not path:
            continue
        leaf = path.rsplit("\\", 1)[-1]
        if token == leaf.casefold() or token == path.casefold():
            best_exact = path
            break
        if token in leaf.casefold() or token in path.casefold():
            candidates.append(path)
    if best_exact:
        return best_exact
    if candidates:
        candidates.sort(key=lambda p: (p.count("\\"), len(p)), reverse=True)
        return candidates[0]
    return f"{proj}\\{s}" if proj else s

# add near your other small helpers
def _truthy(x) -> bool:
    if x is True:
        return True
    if isinstance(x, str) and x.strip().lower() in {"1","true","yes","y","on"}:
        return True
    if isinstance(x, (int, float)) and x != 0:
        return True
    return False

def _rename_fields(wi_type: str, fields: dict) -> dict:
    labels = labels_for(wi_type)
    out = {}
    for label, ref in labels.items():
        if not ref:
            continue
        val = fields.get(ref)
        if ref == "System.AssignedTo":
            val = _assignee_name(val)
        out[label] = val
    return out

def _float(val):
    try:
        return float(val or 0)
    except:
        return 0.0

def _q(val: str) -> str:
    """Escape single quotes for WIQL string literals."""
    return (val or "").replace("'", "''")

def _has_tag(tags_field: Optional[str], wanted: str) -> bool:
    """
    Exact, case-insensitive tag match. ADO stores tags as a single string like:
      "UI; Design; backend"
    We split on ';', trim, and compare normalized tokens.
    """
    if not tags_field or not wanted:
        return False
    wanted_norm = wanted.strip().lower()
    tokens = [t.strip().lower() for t in tags_field.split(";")]
    return wanted_norm in tokens

async def find_items_by_description(
    text: str,
    team: Optional[str] = None,
    iteration: Optional[str] = None,
    work_item_type: Optional[str] = None,
    limit: int = 50,
) -> List[dict]:
    """
    Search items whose Description contains a given text (case-insensitive).
    Implementation: broad WIQL by scope (team/iteration/type), then client-side
    substring filter on stripped description. Returns a small snippet.
    """
    project = os.environ["ADO_PROJECT"]
    ado = ADOClient()

    # --- scope WIQL (cannot reliably CONTAINS on long text fields) ---
    where = "[System.TeamProject] = @project"
    if team:
        where += f" AND [System.AreaPath] UNDER '{_q(team)}'"
    if iteration:
        it_path = await _resolve_iteration(iteration)
        where += f" AND {_iter_filter(it_path)}"
    if work_item_type:
        where += f" AND [System.WorkItemType] = '{_q(work_item_type)}'"

    wiql = f"SELECT [System.Id] FROM WorkItems WHERE {where} ORDER BY [System.ChangedDate] DESC"
    ids = await ado.wiql(project, wiql) or []
    if not ids:
        return []

    # Keep it sane
    ids = ids[: max(1, int(limit or 50)) * 3]  # fetch a bit more, filter down

    fields = _safe_fields([
        "System.Id","System.Title","System.WorkItemType","System.State",
        "System.AssignedTo","System.AreaPath","System.IterationPath",
        "System.Description",
    ])
    items = await ado.get_workitems(ids, fields)

    needle = (text or "").strip().lower()
    out: List[dict] = []
    for it in items:
        f = (it.get("fields") or {})
        desc_txt = _html_to_text(f.get("System.Description")) if f.get("System.Description") else ""
        if not needle or needle in desc_txt.lower():
            out.append({
                "id": f.get("System.Id"),
                "type": f.get("System.WorkItemType"),
                "title": f.get("System.Title"),
                "state": f.get("System.State"),
                "assignee": _assignee_name(f.get("System.AssignedTo")),
                "area": f.get("System.AreaPath"),
                "iteration": f.get("System.IterationPath"),
                "snippet": _snippet(desc_txt, 140),
            })
        if len(out) >= int(limit or 50):
            break

    return out


def _html_to_text(html: Any) -> str:
    """
    Convert ADO rich HTML descriptions to clean text:
    - Newlines for common block tags (p/div/ul/ol/li/h1-6/table/tr/pre/br)
    - Basic handling for table cells
    - Strip remaining tags
    - Decode HTML entities (incl. &nbsp;)
    - Collapse whitespace/newlines
    """
    s = str(html or "")
    if not s:
        return ""

    # Normalize many block-ish tags to newlines (opening or closing)
    block_tags = r"(?:br|/?p|/?div|/?ul|/?ol|/?li|/?h[1-6]|/?table|/?tr|/?pre)"
    s = re.sub(rf"(?is)<\s*{block_tags}\b[^>]*>", "\n", s)

    # Separate table cells a bit so columns don't run together
    s = re.sub(r"(?is)<\s*/?\s*(?:td|th)\b[^>]*>", " | ", s)

    # Strip all remaining tags
    s = re.sub(r"(?is)<[^>]+>", "", s)

    # Decode entities and normalize non-breaking spaces
    s = unescape(s).replace("\xa0", " ")

    # Whitespace tidy-up
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)

    return s.strip()

def _assignee_name(val) -> str:
    """Return a displayable name from ADO AssignedTo (IdentityRef or string)."""
    if not val:
        return ""
    if isinstance(val, dict):
        # IdentityRef
        return val.get("displayName") or val.get("uniqueName") or val.get("name") or ""
    s = str(val).strip()  # "Jane Doe <jane@contoso.com>"
    return re.sub(r"\s*<[^>]+>\s*$", "", s) or s

def _ellipsize(s: str, limit: int = 600) -> str:
    """
    Trim long text at a word boundary and append an ellipsis.
    """
    s = (s or "").strip()
    if len(s) <= limit:
        return s
    cut = s.rfind(" ", 0, limit)
    if cut == -1:
        cut = limit
    return s[:cut].rstrip() + "…"


async def _resolve_area_prefix(area_like: str) -> Optional[str]:
    """
    Resolve a user-provided team/area hint to a full AreaPath.
    Accepts short leaf names (e.g., 'Mobile Team'), case-insensitive,
    and returns the full path (e.g., 'Chatbot\\Mobile Team').
    """
    ADO_BASE    = os.environ["ADO_BASE"].rstrip("/")
    ADO_PROJECT = os.environ["ADO_PROJECT"]
    token = ":" + os.environ["ADO_PAT"]
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }

    
    url = f"{ADO_BASE}/{ADO_PROJECT}/_apis/wit/classificationnodes/areas"
    params = {"api-version": "7.0", "$depth": "10"}

    try:
        async with httpx.AsyncClient(timeout=45, headers=headers) as http:
            r = await http.get(url, params=params)
            r.raise_for_status()
            tree = r.json() or {}
    except Exception:
        return None

    target = (area_like or "").strip().lower()

    best = None

    def walk(n):
        nonlocal best
        name = (n.get("name") or "").strip()
        path = (n.get("path") or "").strip().replace("/", "\\")
        kids = n.get("children") or []
        # exact leaf-name match first (case-insensitive)
        if name.lower() == target:
            best = path
        # also consider endswith matches: '\Mobile Team'
        if not best and path.lower().endswith("\\" + target):
            best = path
        for c in kids:
            walk(c)

    walk(tree)
    return best
# Keep only built-in ADO fields; drop org-specific Custom.* fields to avoid 400s
def _safe_fields(fields):
    if not fields:
        return []
    return [f for f in set(fields)
            if f.startswith("System.") or f.startswith("Microsoft.VSTS.")]

# tool_handlers.py
async def work_item_description_by_id(id: int, max_chars: int = 600) -> Dict[str, Any]:
    """
    Return ONLY the plain-text description for a work item by numeric ID.
    - Strips ADO HTML → text
    - Ellipsizes to max_chars (default 600)
    """
    ado = ADOClient()
    fields = ["System.Id", "System.Title", "System.Description"]
    items = await ado.get_workitems([id], fields)
    if not items:
        return {"error": f"Work item {id} not found."}

    f = (items[0].get("fields") or {})
    raw = f.get("System.Description") or ""
    txt = _html_to_text(raw)
    was_cut = len(txt) > int(max_chars or 600)
    return {
        "id": f.get("System.Id") or id,
        "title": f.get("System.Title"),
        "description": _ellipsize(txt, int(max_chars or 600)),
        "truncated": was_cut,
        "max_chars": int(max_chars or 600),
    }


async def work_item_description_by_title(
    title: str,
    preferred_types: Optional[List[str]] = None,
    max_chars: int = 600,
) -> Dict[str, Any]:
    """
    Return JUST the description of a work item resolved by TITLE.
    - Cleans HTML to plain text
    - Ellipsizes to max_chars (default 600)
    - Works for Feature/Epic/Issue/User Story/Task/Bug
    """
    # Default preference order: Feature/Epic first, then stories, then others
    types = preferred_types or ["Feature", "Epic", "Issue", "User Story", "Task", "Bug"]

    wid = await _resolve_single_by_title(title, types)
    if not wid:
        return {"error": f"No work item found with a title like '{title}'."}

    project = os.environ["ADO_PROJECT"]
    ado = ADOClient()
    fields = ["System.Id", "System.Title", "System.WorkItemType", "System.Description"]
    items = await ado.get_workitems([wid], fields)
    if not items:
        return {"error": f"Work item {wid} not found."}

    f = (items[0].get("fields") or {})
    desc_html = f.get("System.Description") or ""
    desc_txt = _ellipsize(_html_to_text(desc_html), max_chars) if desc_html else "—"

    return {
        "id": f.get("System.Id"),
        "title": f.get("System.Title"),
        "type": f.get("System.WorkItemType"),
        "description": desc_txt,
    }

async def list_work_items(
    team: Optional[str] = None,
    iteration: Optional[str] = None,
    work_item_type: Optional[str] = None,
    state: Optional[str] = None,
    limit: Optional[int] = 50,
    include_closed: Optional[bool] = False,
    *,
    # NEW description filters
    has_description: Optional[bool] = None,
    missing_description: Optional[bool] = None,
    description_contains: Optional[str] = None,
    snippet_chars: Optional[int] = 140,
) -> Dict[str, Any]:
    """
    Always list concrete work items (never just counts).
    Filters supported: team (AreaPath), iteration, type, state.

    State rules:
      - If 'state' is given, we interpret common synonyms and filter to ONLY those states.
      - If 'state' is omitted, we exclude Done/Closed/Resolved unless include_closed=True.

    Team handling is resilient:
      1) Resolve a team name to its AreaPath via team settings.
      2) Else resolve as an Area leaf/full path.
      3) Else accept as-is if it looks like a path (contains a backslash).

    NEW:
      - has_description / missing_description  → filter by presence of Description
      - description_contains                   → case-insensitive substring search in Description (client-side)
      - snippet_chars                          → include a 'snippet' of Description when any description filter is used
    """
    project = os.environ["ADO_PROJECT"]
    ado = ADOClient()

    # ---- local helpers -----------------------------------------------------
    def _state_list(s: Optional[str]) -> Optional[List[str]]:
        if not s:
            return None
        k = (s or "").strip().lower()
        k = k.replace("in-flight", "in flight").replace("inflight", "in flight")
        synonyms = {
            "done": ["Done", "Closed", "Resolved"],
            "closed": ["Closed", "Done", "Resolved"],
            "resolved": ["Resolved", "Done", "Closed"],
            "completed": ["Done", "Closed", "Resolved"],
            "finished": ["Done", "Closed", "Resolved"],
            "shipped": ["Done", "Closed", "Resolved"],
            "doing": ["Doing", "In Progress"],
            "in progress": ["In Progress", "Doing"],
            "in flight": ["In Progress", "Doing"],
            "active": ["In Progress", "Doing"],
            "ongoing": ["In Progress", "Doing"],
            "wip": ["In Progress", "Doing"],
            "working on": ["In Progress", "Doing"],
            "to do": ["To Do", "New"],
            "todo": ["To Do", "New"],
            "new": ["New", "To Do"],
            "not started": ["To Do", "New"],
            "not yet started": ["To Do", "New"],
            "haven't started": ["To Do", "New"],
            "hasn't started": ["To Do", "New"],
            "haven't started yet": ["To Do", "New"],
            "hasn't started yet": ["To Do", "New"],
            "yet to start": ["To Do", "New"],
            "not begun": ["To Do", "New"],
            "unstarted": ["To Do", "New"],
        }
        if k in synonyms:
            return synonyms[k]
        for needle, mapped in [
            ("in progress", ["In Progress", "Doing"]),
            ("in flight", ["In Progress", "Doing"]),
            ("working on", ["In Progress", "Doing"]),
            ("not yet started", ["To Do", "New"]),
            ("haven't started", ["To Do", "New"]),
            ("hasn't started", ["To Do", "New"]),
            ("yet to start", ["To Do", "New"]),
        ]:
            if needle in k:
                return mapped
        return [s]  # passthrough if no synonym match

    # Are we going to use description fields?
    desc_filter_used = bool(
        (has_description is True) or (missing_description is True) or (description_contains or "").strip()
    )

    # ---------- Build WHERE ----------
    where = "[System.TeamProject] = @project"

    if team:
        team_area = await _resolve_team_to_area(team)
        if not team_area:
            hint_area = await _resolve_area_prefix(team)
            if hint_area:
                team_area = hint_area
        if not team_area:
            t = (team or "").strip().replace("/", "\\")
            if "\\" in t:
                team_area = t

        if team_area:
            where += f" AND [System.AreaPath] UNDER '{_q(team_area)}'"
        else:
            return {
                "items": [],
                "meta": {
                    "note": f"Team '{team}' could not be resolved to an Area Path.",
                    "total": 0,
                    "returned": 0,
                    "filters": {
                        "team": team, "iteration": iteration, "type": work_item_type,
                        "state": state, "include_closed": bool(include_closed),
                        "has_description": has_description,
                        "missing_description": missing_description,
                        "description_contains": description_contains,
                    },
                }
            }

    if iteration:
        it_path = await _resolve_iteration(iteration)
        where += f" AND {_iter_filter(it_path)}"

    if work_item_type:
        where += f" AND [System.WorkItemType] = '{_q(work_item_type)}'"

    # --- state logic (explicit vs default) ----------------------------------
    default_note = None
    state_list = _state_list(state)
    if state_list:
        if len(state_list) == 1:
            where += f" AND [System.State] = '{_q(state_list[0])}'"
        else:
            csv = ",".join(f"'{_q(x)}'" for x in state_list)
            where += f" AND [System.State] IN ({csv})"
    else:
        if not include_closed:
            where += " AND [System.State] NOT IN ('Done','Closed','Resolved')"
            default_note = ("Showing open items only (Done/Closed/Resolved are hidden). "
                            "To include completed items, say “include done” or set include_closed=true.")

    # ---------- Query ----------
    wiql = f"SELECT [System.Id] FROM WorkItems WHERE {where} ORDER BY [System.ChangedDate] DESC"
    ids = await ado.wiql(project, wiql) or []
    total = len(ids)

    if not ids:
        return {
            "items": [],
            "meta": {
                "note": default_note or "No items match your filters.",
                "total": 0,
                "returned": 0,
                "filters": {
                    "team": team, "iteration": iteration, "type": work_item_type,
                    "state": state, "include_closed": bool(include_closed),
                    "has_description": has_description,
                    "missing_description": missing_description,
                    "description_contains": description_contains,
                },
            },
        }

    lim = max(1, int(limit or 50))
    ids = ids[:lim]

    # Fetch Description only when needed
    fields = _safe_fields([
        "System.Id","System.Title","System.WorkItemType","System.State",
        "System.AssignedTo","System.AreaPath","System.IterationPath","System.ChangedDate",
        *(["System.Description"] if desc_filter_used else []),
    ])
    items = await ado.get_workitems(ids, fields)

    # ---------- client-side description filtering ----------
    want_sub = (description_contains or "").strip().lower()
    rows = []
    for it in items:
        f = (it.get("fields", {}) or {})
        desc_txt = ""
        if desc_filter_used:
            raw = f.get("System.Description")
            desc_txt = _html_to_text(raw) if raw else ""

        if has_description and not desc_txt.strip():
            continue
        if missing_description and desc_txt.strip():
            continue
        if want_sub and (want_sub not in desc_txt.lower()):
            continue

        row = {
            "id": f.get("System.Id"),
            "type": f.get("System.WorkItemType"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "assignee": _assignee_name(f.get("System.AssignedTo")),
            "area": f.get("System.AreaPath"),
            "iteration": f.get("System.IterationPath"),
            "changed": f.get("System.ChangedDate"),
        }
        if desc_filter_used and snippet_chars and int(snippet_chars) > 0:
            row["snippet"] = _snippet(desc_txt, int(snippet_chars))

        rows.append(row)

    return {
        "items": rows,
        "meta": {
            "note": default_note,
            "total": total,
            "returned": len(rows),
            "filters": {
                "team": team, "iteration": iteration, "type": work_item_type,
                "state": state, "include_closed": bool(include_closed),
                "has_description": has_description,
                "missing_description": missing_description,
                "description_contains": description_contains,
            },
        },
    }


# add this near other small helpers (top of file with imports available)
async def _pat_identity_for_filter() -> Tuple[Optional[str], Optional[str]]:
    """
    Return (display_name, email) for the PAT owner, using connectionData + Graph.
    Either may be None depending on org settings.
    """
    ADO_BASE = os.environ["ADO_BASE"].rstrip("/")
    token = ":" + os.environ["ADO_PAT"]
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }
    try:
        async with httpx.AsyncClient(timeout=30, headers=headers) as http:
            r = await http.get(
                f"{ADO_BASE}/_apis/connectionData?connectOptions=IncludeServices"
                "&lastChangeId=-1&lastChangeId64=-1"
            )
            if r.is_error:
                return None, None
            au = (r.json() or {}).get("authenticatedUser") or {}
            disp = (au.get("providerDisplayName") or "").strip() or None
            uid  = (au.get("id") or "").strip()
            email = None
            if uid:
                g = await http.get(f"{ADO_BASE}/_apis/graph/users/{uid}?api-version=7.1-preview.1")
                if not g.is_error:
                    email = ((g.json() or {}).get("mailAddress") or "").strip() or None
            return disp, email
    except Exception:
        return None, None

_STORY_TYPES = ("Issue", "User Story")
# ---------- iteration handling ----------
def _clean_iter_path(p: str) -> str:
    """Normalize an Iteration Path for WIQL."""
    if not p:
        return ""
    p = p.strip().replace("/", "\\")
    # kill leading backslashes
    while p.startswith("\\"):
        p = p[1:]
    # remove any accidental 'Iteration\' segment (API returns Project\Iteration\...)
    if "\\Iteration\\" in p:
        p = p.replace("\\Iteration\\", "\\")
    # also handle a trailing '\Iteration'
    if p.endswith("\\Iteration"):
        p = p[: -len("\\Iteration")]
    # optional: collapse duplicate backslashes
    while "\\\\" in p:
        p = p.replace("\\\\", "\\")
    return p

def _iter_filter(iteration: str) -> str:
    """Support exact path or any child under that path."""
    it = _clean_iter_path(iteration)
    return f"([System.IterationPath] = '{_q(it)}' OR [System.IterationPath] UNDER '{_q(it)}')"

# --- AreaPath helper -------------------------------------------------
def _area_predicate(prefix: str) -> str:
    """
    Normalize a user-supplied area like 'Payments' into a valid UNDER predicate.
    If the project segment is missing, prefix it (Project\Payments).
    """
    proj = os.environ["ADO_PROJECT"]
    ap = (prefix or "").strip().strip("\\")
    if not ap:
        return ""
    # If user didn't include the project path, assume it's under the current project.
    if "\\" not in ap and not ap.lower().startswith(proj.lower() + "\\"):
        ap = f"{proj}\\{ap}"
    return f"[System.AreaPath] UNDER '{_q(ap)}'"

# ---------- iteration discovery ----------
async def _list_iterations(iteration_prefix: Optional[str] = None, depth: int = 12) -> List[str]:
    """
    Return ALL leaf iteration paths in the project (or under a given prefix).
    Example leaf: 'Chatbot\\Release 1\\Sprint 1'
    """
    ADO_BASE = os.environ["ADO_BASE"].rstrip("/")
    ADO_PROJECT = os.environ["ADO_PROJECT"]
    ADO_PAT = os.environ["ADO_PAT"]

    token = ":" + ADO_PAT
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }
    url = f"{ADO_BASE}/{ADO_PROJECT}/_apis/wit/classificationnodes/iterations"
    params = {"api-version": "7.0", "$depth": str(depth)}

    async with httpx.AsyncClient(timeout=45, headers=headers) as http:
        res = await http.get(url, params=params)
    if res.is_error:
        return []

    tree = res.json() or {}
    leaves: List[str] = []

    def walk(node):
        kids = node.get("children") or []
        path = _clean_iter_path(node.get("path") or "")
        if not kids and path:
            leaves.append(path)
        for c in kids:
            walk(c)

    walk(tree)
    # Optional prefix filter
    pref = _clean_iter_path(iteration_prefix or "")
    if pref:
        leaves = [p for p in leaves if p == pref or p.startswith(pref + "\\")]
    # deterministic order: by path
    return sorted(leaves)

# --- Assigned items / stories ------------------------------------------
# --- Assigned items / stories ------------------------------------------
async def assigned_work_items(
    iteration: Optional[str] = None,
    assignee: Optional[str] = None,
    include_types: Optional[Sequence[str]] = None,
):
    """
    Return list of work items assigned to a person.

    Iteration behavior:
      - If `iteration` is a non-empty string:
          • 'current' / 'this sprint' / '@current' => resolve to the team's current sprint
          • otherwise => resolve to the concrete iteration path provided
      - If `iteration` is None or "" => do NOT filter by iteration (project-wide).

    `include_types` defaults to ["Issue", "Task", "Bug"].
    """
    project = os.environ["ADO_PROJECT"]
    ado = ADOClient()

    # ---- resolve iteration filter (optional)
    it_path: Optional[str] = None
    hint = (iteration or "").strip().lower()
    if hint:
        if hint in {"@current", "current", "current sprint", "this sprint"}:
            # only fetch current when explicitly requested
            ADO_BASE = os.environ["ADO_BASE"].rstrip("/")
            token = ":" + os.environ["ADO_PAT"]
            headers = {
                "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
                "Content-Type": "application/json",
            }
            it_path = await _resolve_current_iteration_path(project, None, ADO_BASE, headers)
        else:
            it_path = await _resolve_iteration(iteration)

    # ---- types
    types = list(include_types) if include_types else ["Issue", "Task", "Bug"]
    type_list = ",".join(f"'{_q(t)}'" for t in types)

    # ---- resolve assignee (default to PAT owner)
    if assignee is None or (assignee or "").strip().lower() == "me":
        disp, email = await _pat_identity_for_filter()
        who_filter = email or disp
    else:
        who_filter = assignee

    # ---- Build WIQL
    where_parts = ["[System.TeamProject] = @project", f"[System.WorkItemType] IN ({type_list})"]
    if it_path:
        where_parts.append(_iter_filter(it_path))
    if who_filter:
        where_parts.append(f"[System.AssignedTo] CONTAINS '{_q(who_filter)}'")

    wiql = f"""
    SELECT [System.Id]
    FROM WorkItems
    WHERE {' AND '.join(where_parts)}
    ORDER BY [System.State] ASC, [System.Id] ASC
    """

    ids = await ado.wiql(project, wiql) or []
    if not ids:
        return []

    fields = [
        "System.Id","System.Title","System.State","System.WorkItemType",
        "System.AssignedTo","System.IterationPath","System.AreaPath"
    ]
    rows = await ado.get_workitems(ids, fields)

    out = []
    for it in rows:
        f = (it.get("fields") or {})
        assigned_to = f.get("System.AssignedTo")
        if isinstance(assigned_to, dict):
            assigned_to = assigned_to.get("displayName") or assigned_to.get("uniqueName") or ""
        out.append({
            "id": f.get("System.Id"),
            "type": f.get("System.WorkItemType"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "assignee": assigned_to or "—",
            "iteration": f.get("System.IterationPath"),
            "area": f.get("System.AreaPath"),
        })
    return out


async def assigned_stories(iteration: str, assignee: Optional[str] = None):
    """
    Stories == Issues only.
    """
    return await assigned_work_items(iteration=iteration, assignee=assignee, include_types=["Issue"])
# ---------- iteration handling (robust resolver) ----------
def _normalize_iter_text(s: str) -> str:
    s = (s or "").strip()
    s = s.replace("/", "\\")
    # collapse duplicate backslashes / spaces around backslashes
    s = re.sub(r"\s*\\\s*", r"\\", s)

    return s

async def _resolve_iteration(iteration: str) -> str:
    """
    Resolve user input like 'Sprint 1', 'Release1\\Sprint 1', or a full path
    to the canonical full IterationPath in ADO (e.g., 'Chatbot\\Release1\\Sprint 1').

    When multiple nodes share the same leaf name:
      1) Prefer the one ACTIVE now (startDate <= now <= finishDate).
      2) Else prefer the one with the latest finishDate.
      3) Else fall back to first match by path order.
    """
    q = _normalize_iter_text(iteration)
    if not q:
        return q

    ADO_BASE = os.environ["ADO_BASE"].rstrip("/")
    ADO_PROJECT = os.environ["ADO_PROJECT"]
    ADO_PAT = os.environ["ADO_PAT"]

    token = ":" + ADO_PAT
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }

    url = f"{ADO_BASE}/{ADO_PROJECT}/_apis/wit/classificationnodes/iterations"
    params = {"api-version": "7.0", "$depth": "12"}

    try:
        async with httpx.AsyncClient(timeout=45, headers=headers) as http:
            res = await http.get(url, params=params)
        res.raise_for_status()
        tree = res.json() or {}
    except Exception:
        return _clean_iter_path(q)

    nodes = []
    def walk(node):
        if not node:
            return
        nodes.append({
            "name": (node.get("name") or "").strip(),
            "path": (node.get("path") or "").strip(),
            "start": ((node.get("attributes") or {}).get("startDate") or "").strip() or None,
            "finish": ((node.get("attributes") or {}).get("finishDate") or "").strip() or None,
        })
        for c in node.get("children") or []:
            walk(c)
    walk(tree)

    def _parse_iso_maybe_z(s: Optional[str]):
        try:
            s = (s or "").strip()
            if not s:
                return None
            if s.endswith("Z"):
                s = s[:-1]
            return datetime.fromisoformat(s)
        except Exception:
            return None

    q_lower = q.lower()
    now = datetime.utcnow()

    def pick_best(candidates):
        if not candidates:
            return None
        active = []
        for n in candidates:
            st = _parse_iso_maybe_z(n["start"]); fn = _parse_iso_maybe_z(n["finish"])
            if st and fn and st <= now <= fn:
                active.append(n)
        if active:
            return active[0]["path"]
        candidates.sort(key=lambda n: (_parse_iso_maybe_z(n["finish"]) or datetime.min), reverse=True)
        return candidates[0]["path"]

    # If query looks like a path
    if "\\" in q:
        for n in nodes:
            if n["path"].lower() == q_lower:
                return n["path"]
        for n in nodes:
            if n["path"].lower().endswith(q_lower):
                return n["path"]
        tail = q_lower.split("\\")[-1]
        same_name = [n for n in nodes if (n["name"] or "").lower() == tail]
        best = pick_best(same_name)
        return best or _clean_iter_path(q)

    # Short name like "Sprint 2"
    exact = [n for n in nodes if (n["name"] or "").lower() == q_lower]
    best = pick_best(exact)
    if best:
        return best

    tail_matches = [n for n in nodes if n["path"].lower().endswith("\\" + q_lower)]
    best = pick_best(tail_matches)
    if best:
        return best

    contains = [n for n in nodes if q_lower in (n["name"] or "").lower()]
    best = pick_best(contains)
    if best:
        return best

    return _clean_iter_path(q)

# ===== Mission 1 + Mission 2 generic handlers =====

async def list_projects() -> List[Dict[str, Any]]:
    """
    List all projects visible to the PAT.
    """
    ADO_BASE = os.environ["ADO_BASE"].rstrip("/")
    ADO_PAT  = os.environ["ADO_PAT"]
    token = ":" + ADO_PAT
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }
    url = f"{ADO_BASE}/_apis/projects?api-version=7.1"
    async with httpx.AsyncClient(timeout=30, headers=headers) as http:
        r = await http.get(url)
        r.raise_for_status()
        data = r.json() or {}
    out: List[Dict[str, Any]] = []
    for p in data.get("value", []):
        out.append({
            "id": p.get("id"),
            "name": p.get("name"),
            "state": p.get("state"),
            "description": (p.get("description") or "").strip() or None,
        })
    return out


async def list_teams(project: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    List teams for a project (defaults to ADO_PROJECT). If no project is given,
    list all teams in the organization.
    """
    import urllib.parse

    ADO_BASE    = os.environ["ADO_BASE"].rstrip("/")
    ADO_PROJECT = project or os.environ.get("ADO_PROJECT", "")
    ADO_PAT     = os.environ["ADO_PAT"]

    token = ":" + ADO_PAT
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }

    if ADO_PROJECT:
        proj_enc = urllib.parse.quote(ADO_PROJECT, safe="")
        url = f"{ADO_BASE}/_apis/projects/{proj_enc}/teams?api-version=7.1"
    else:
        # org-wide teams
        url = f"{ADO_BASE}/_apis/teams?api-version=7.1"

    async with httpx.AsyncClient(timeout=30, headers=headers) as http:
        r = await http.get(url)
        r.raise_for_status()
        data = r.json() or {}

    out: List[Dict[str, Any]] = []
    for t in data.get("value", []):
        out.append({
            "id": t.get("id"),
            "name": t.get("name"),
            "projectName": (t.get("projectName") 
                            or (t.get("project") or {}).get("name") 
                            or (ADO_PROJECT or "")),
        })
    return out


async def list_iterations(iteration_prefix: Optional[str] = None, include_dates: bool = True) -> List[Dict[str, Any]]:
    """
    List iteration leaf paths in the project (optionally under a prefix).
    If include_dates=True, enrich with start/finish from the classification tree.
    """
    leaves = await _list_iterations(iteration_prefix)

    if not include_dates:
        return [{"path": p, "name": p.split("\\")[-1]} for p in leaves]

    # Pull the full tree once to map dates
    ADO_BASE    = os.environ["ADO_BASE"].rstrip("/")
    ADO_PROJECT = os.environ["ADO_PROJECT"]
    ADO_PAT     = os.environ["ADO_PAT"]
    token = ":" + ADO_PAT
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }
    url = f"{ADO_BASE}/{ADO_PROJECT}/_apis/wit/classificationnodes/iterations?api-version=7.0&$depth=12"
    async with httpx.AsyncClient(timeout=45, headers=headers) as http:
        r = await http.get(url)
        r.raise_for_status()
        tree = r.json() or {}

    # Build path -> (start, finish)
    dates: Dict[str, Tuple] = {}

    def walk(n: Dict[str, Any]):
        path = _clean_iter_path(n.get("path") or "")
        attrs = (n.get("attributes") or {})
        start = attrs.get("startDate")
        finish = attrs.get("finishDate")
        kids = n.get("children") or []
        if not kids and path:
            dates[path] = (start, finish)
        for c in kids:
            walk(c)

    walk(tree)

    out: List[Dict[str, Any]] = []
    for p in leaves:
        s, f = dates.get(p, (None, None))
        out.append({"path": p, "name": p.split("\\")[-1], "start": s, "finish": f})
    return out


async def list_areas(area_prefix: Optional[str] = None, depth: int = 8) -> List[Dict[str, Any]]:
    """
    List area leaf paths; optionally only those UNDER a given prefix.
    """
    ADO_BASE    = os.environ["ADO_BASE"].rstrip("/")
    ADO_PROJECT = os.environ["ADO_PROJECT"]
    ADO_PAT     = os.environ["ADO_PAT"]
    token = ":" + ADO_PAT
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }
    url = f"{ADO_BASE}/{ADO_PROJECT}/_apis/wit/classificationnodes/areas?api-version=7.0&$depth={depth}"
    async with httpx.AsyncClient(timeout=45, headers=headers) as http:
        r = await http.get(url)
        r.raise_for_status()
        tree = r.json() or {}

    leaves: List[str] = []

    def walk(n: Dict[str, Any]):
        kids = n.get("children") or []
        path = (n.get("path") or "").strip()
        if not kids and path:
            leaves.append(path)
        for c in kids:
            walk(c)

    walk(tree)
    pref = _clean_iter_path(area_prefix or "")
    if pref:
        leaves = [p for p in leaves if p == pref or p.startswith(pref + "\\")]
    return [{"path": p, "name": p.split("\\")[-1]} for p in sorted(leaves)]


async def wiql_query(wiql: str, fields: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """
    Run arbitrary WIQL (read-only) and return items with the requested or safe fields.
    """
    project = os.environ["ADO_PROJECT"]
    ado = ADOClient()

    ids = await ado.wiql(project, wiql)
    want = fields or [
        "System.Id","System.Title","System.WorkItemType","System.State",
        "System.AssignedTo","System.AreaPath","System.IterationPath","System.ChangedDate"
    ]
    want = _safe_fields(want)
    items = await ado.get_workitems(ids, want)

    out: List[Dict[str, Any]] = []
    for it in items:
        f = it.get("fields", {}) or {}
        out.append({
            "id": f.get("System.Id"),
            "title": f.get("System.Title"),
            "type": f.get("System.WorkItemType"),
            "state": f.get("System.State"),
            "assignee": _assignee_name(f.get("System.AssignedTo")),
            "area": f.get("System.AreaPath"),
            "iteration": f.get("System.IterationPath"),
            "changed": f.get("System.ChangedDate"),
        })
    return out


async def count_work_items(
    work_item_type: Optional[str] = None,
    state: Optional[str] = None,
    iteration: Optional[str] = None,
    area_prefix: Optional[str] = None,
    team: Optional[str] = None,
    include_closed: Optional[bool] = False,
) -> Dict[str, Any]:
    """
    Count items with optional filters. If 'team' is omitted, return per-team grouping (AreaPath leaf).
    If 'team' provided, return a single total and echo the team scope.
    Default: exclude Done/Closed/Resolved unless include_closed=True.

    NOTE: understands natural state synonyms:
      - "done"/"completed"/"closed"/"resolved"  -> Done|Closed|Resolved
      - "in progress"/"doing"/"active"          -> In Progress|Doing
      - "to do"/"not started"/"new"             -> To Do|New
    """
    project = os.environ["ADO_PROJECT"]
    ado = ADOClient()

    def _state_list(s: Optional[str]) -> Optional[List[str]]:
        if not s:
            return None
        k = (s or "").strip().lower()
        synonyms = {
            # completion-ish
            "done": ["Done", "Closed", "Resolved"],
            "completed": ["Done", "Closed", "Resolved"],
            "closed": ["Closed", "Done", "Resolved"],
            "resolved": ["Resolved", "Done", "Closed"],
            "finished": ["Done", "Closed", "Resolved"],
            "shipped": ["Done", "Closed", "Resolved"],
            # in-progress-ish
            "doing": ["Doing", "In Progress"],
            "in progress": ["In Progress", "Doing"],
            "in-flight": ["In Progress", "Doing"],
            "active": ["In Progress", "Doing"],
            "ongoing": ["In Progress", "Doing"],
            "wip": ["In Progress", "Doing"],
            # not-started-ish
            "to do": ["To Do", "New"],
            "todo": ["To Do", "New"],
            "not started": ["To Do", "New"],
            "not yet started": ["To Do", "New"],
            "haven't started": ["To Do", "New"],
            "hasn't started": ["To Do", "New"],
            "yet to start": ["To Do", "New"],
            "new": ["New", "To Do"],
        }
        return synonyms.get(k) or [s]  # passthrough if no synonym match

    where = "[System.TeamProject] = @project"
    if work_item_type:
        where += f" AND [System.WorkItemType] = '{_q(work_item_type)}'"

    # State filter: explicit list if provided, else default open-only (unless include_closed=True)
    state_list = _state_list(state)
    if state_list:
        if len(state_list) == 1:
            where += f" AND [System.State] = '{_q(state_list[0])}'"
        else:
            csv = ",".join(f"'{_q(x)}'" for x in state_list)
            where += f" AND [System.State] IN ({csv})"
    else:
        if not include_closed:
            where += " AND [System.State] NOT IN ('Done','Closed','Resolved')"

    if area_prefix:
        where += f" AND [System.AreaPath] UNDER '{_q(area_prefix)}'"
    if iteration:
        it_path = await _resolve_iteration(iteration)
        where += f" AND {_iter_filter(it_path)}"
    if team:
        where += f" AND [System.AreaPath] UNDER '{_q(team)}'"

    wiql = f"SELECT [System.Id] FROM WorkItems WHERE {where}"
    ids = await ado.wiql(project, wiql) or []

    if team:
        total = len(ids)
        return {
            "total": total,
            "by_team": [{"team": (team or '').split('\\')[-1] or team, "count": total}],
            "meta": {
                "team_scope": team,
                "filters": {
                    "type": work_item_type, "state": state,
                    "iteration": iteration, "area_prefix": area_prefix
                },
                "include_closed": bool(include_closed),
            },
        }

    if not ids:
        return {
            "total": 0,
            "by_team": [],
            "meta": {
                "team_scope": "all",
                "filters": {
                    "type": work_item_type, "state": state,
                    "iteration": iteration, "area_prefix": area_prefix
                },
                "include_closed": bool(include_closed),
            },
        }

    want = ["System.Id", "System.AreaPath"]
    rows = await ado.get_workitems(ids, want)
    bucket: Dict[str, int] = {}
    for it in rows:
        f = it.get("fields", {}) or {}
        leaf = (f.get("System.AreaPath") or "Unknown").rsplit("\\", 1)[-1]
        bucket[leaf] = bucket.get(leaf, 0) + 1

    by_team = [{"team": k, "count": v} for k, v in sorted(bucket.items(), key=lambda x: (-x[1], x[0]))]
    return {
        "total": len(ids),
        "by_team": by_team,
        "meta": {
            "team_scope": "all",
            "filters": {
                "type": work_item_type, "state": state,
                "iteration": iteration, "area_prefix": area_prefix
            },
            "include_closed": bool(include_closed),
        },
    }

async def _get_iteration_node_by_path(iteration_like: str) -> Optional[dict]:
    """
    Resolve an iteration by short name (e.g., 'Sprint 1') or full path (e.g., 'Chatbot\\Release 1\\Sprint 1')
    and return the classification node (has attributes.startDate/finishDate and path).
    """
    it_path = await _resolve_iteration(iteration_like)

    ADO_BASE = os.environ["ADO_BASE"].rstrip("/")
    ADO_PROJECT = os.environ["ADO_PROJECT"]
    ADO_PAT = os.environ["ADO_PAT"]

    token = ":" + ADO_PAT
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }
    url = f"{ADO_BASE}/{ADO_PROJECT}/_apis/wit/classificationnodes/iterations"
    params = {"api-version": "7.0", "$depth": "12"}

    async with httpx.AsyncClient(timeout=45, headers=headers) as http:
        res = await http.get(url, params=params)
    if res.is_error:
        return None

    tree = res.json() or {}

    def walk(node):
        path = node.get("path") or ""
        if path.lower() == it_path.lower():
            return node
        for c in node.get("children") or []:
            found = walk(c)
            if found:
                return found
        return None

    return walk(tree)

async def carried_over_between_sprints(
    iteration_from: str,
    iteration_to: str,
    team: Optional[str] = None,
    mode: Optional[str] = "auto",   # <— NEW: "auto" | "strict" | "loose"
):
    """
    Carry-over = items currently in iteration_to that, at/before the end of iteration_from,
    were in iteration_from AND not Done/Closed/Resolved.

    mode:
      - "strict": only the ASOF-based definition (no fallback)
      - "loose" : ignore ASOF; show items now in 'to' that were EVER in 'from'
      - "auto"  : try strict first, fall back to loose if strict is empty
    Set env ADO_DEBUG_CARRYOVER=1 to attach a 'debug' object in the response.
    """
    DEBUG = os.getenv("ADO_DEBUG_CARRYOVER", "0") == "1"
    m = (mode or "auto").strip().lower()
    prefer_strict = (m in ("auto", "strict"))
    allow_fallback = (m in ("auto", "loose"))

    project = os.environ["ADO_PROJECT"]; ado = ADOClient()

    # ---- resolve nodes and compute an end-of-day snapshot for "from" ----
    node_from = await _get_iteration_node_by_path(iteration_from)
    if not node_from:
        return {"items": [], "summary": f"Iteration not found: {iteration_from}"}
    node_to = await _get_iteration_node_by_path(iteration_to)

    def _parse_iso_maybe_z(s: str):
        try:
            s = (s or "").strip()
            if not s:
                return None
            if s.endswith("Z"):
                s = s[:-1]
            return datetime.fromisoformat(s)
        except Exception:
            return None

    finish_raw = ((node_from.get("attributes") or {}).get("finishDate") or "").strip()
    dt = _parse_iso_maybe_z(finish_raw)
    if dt and dt.time() == datetime.min.time():
        # if exactly 00:00:00, push to 23:59:59 that same day
        dt = dt + timedelta(days=1) - timedelta(seconds=1)
    from_asof = (dt.strftime("%Y-%m-%dT%H:%M:%SZ") if dt
                 else datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"))

    it_from_path = await _resolve_iteration(iteration_from)
    it_to_path   = await _resolve_iteration(iteration_to)

    # ---- step 1: pull ALL story items currently in 'to' ----
    types_csv = ",".join([f"'{t}'" for t in _STORY_TYPES])
    wiql_to = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] IN ({types_csv})
      AND {_iter_filter(it_to_path)}
    """
    if team:
        wiql_to += f" AND [System.AreaPath] UNDER '{_q(team)}'"
    ids_now = await ado.wiql(project, wiql_to)

    if DEBUG:
        print("[carryover] it_from:", it_from_path)
        print("[carryover] it_to  :", it_to_path)
        print("[carryover] ASOF   :", from_asof)
        print("[carryover] now-in-to count:", len(ids_now or []))

    if not ids_now:
        scope = f" for {team}" if team else ""
        return {"items": [], "summary": f"No items currently in {iteration_to}{scope}.",
                "debug": DEBUG and {"it_from": it_from_path, "it_to": it_to_path, "asof": from_asof, "now_in_to": 0} or None}

    # ---- fetch current fields and (optionally) revision history ----
    ADO_BASE = os.environ["ADO_BASE"].rstrip("/")
    token = ":" + os.environ["ADO_PAT"]
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }
    done_set = {"done", "closed", "resolved"}

    fields = list({*FIELD_MAP["User Story"], "System.IterationPath", "System.State"})
    items_now = await ado.get_workitems(ids_now, fields)

    carried_strict = []
    carried_loose  = []

    # Only fetch revisions if we need strict or loose checks
    async with httpx.AsyncClient(timeout=60, headers=headers) as http:
        for it in items_now:
            wid = it.get("id") or (it.get("fields", {}) or {}).get("System.Id")
            if not wid:
                continue

            # fetch all revisions once
            revs = []
            try:
                r = await http.get(f"{ADO_BASE}/_apis/wit/workitems/{wid}/revisions", params={"api-version": "7.0"})
                if not r.is_error:
                    revs = (r.json() or {}).get("value") or []
            except Exception:
                pass

            was_in_from_not_done = False
            was_ever_in_from = False

            for rev in revs:
                rd = (rev.get("revisedDate") or "").strip()
                f  = (rev.get("fields") or {})
                iter_at_rev  = (f.get("System.IterationPath") or "").strip()
                state_at_rev = (f.get("System.State") or "").strip().lower()

                if iter_at_rev.lower() == it_from_path.lower():
                    was_ever_in_from = True
                if prefer_strict:
                    if rd and rd > from_asof:
                        continue
                    if iter_at_rev.lower() == it_from_path.lower() and state_at_rev not in done_set:
                        was_in_from_not_done = True

            fnow = it.get("fields", {}) or {}
            row = _rename_fields("User Story", fnow)
            row["Now Iteration"] = fnow.get("System.IterationPath")

            if prefer_strict and was_in_from_not_done:
                carried_strict.append(row)
            elif allow_fallback and was_ever_in_from:
                carried_loose.append(row)

    # ---- choose result according to mode ----
    scope = f" (team filter: {team})" if team else ""
    if m == "strict":
        carried_strict.sort(key=lambda r: (r.get("Area") or "", r.get("Title") or ""))
        out = {"items": carried_strict,
               "summary": f"Carried-over items from {iteration_from} → {iteration_to}{scope} (strict ASOF {from_asof})"}
        if DEBUG:
            out["debug"] = {"it_from": it_from_path, "it_to": it_to_path, "asof": from_asof,
                            "now_in_to": len(ids_now or []), "strict_count": len(carried_strict)}
        return out

    if m == "loose":
        carried_loose.sort(key=lambda r: (r.get("Area") or "", r.get("Title") or ""))
        out = {"items": carried_loose,
               "summary": f"Items that were ever in {iteration_from} and are now in {iteration_to}{scope} (loose)."}
        if DEBUG:
            out["debug"] = {"it_from": it_from_path, "it_to": it_to_path, "asof": from_asof,
                            "now_in_to": len(ids_now or []), "fallback_count": len(carried_loose)}
        return out

    # auto: prefer strict, else loose
    if carried_strict:
        carried_strict.sort(key=lambda r: (r.get("Area") or "", r.get("Title") or ""))
        out = {"items": carried_strict,
               "summary": f"Carried-over items from {iteration_from} → {iteration_to}{scope} (strict ASOF {from_asof})"}
        if DEBUG:
            out["debug"] = {"it_from": it_from_path, "it_to": it_to_path, "asof": from_asof,
                            "now_in_to": len(ids_now or []), "strict_count": len(carried_strict),
                            "fallback_count": len(carried_loose)}
        return out

    if carried_loose:
        carried_loose.sort(key=lambda r: (r.get("Area") or "", r.get("Title") or ""))
        out = {"items": carried_loose,
               "summary": (f"No items met the strict rule; showing items that were ever in {iteration_from} "
                           f"and are now in {iteration_to}{scope}.")}
        if DEBUG:
            out["debug"] = {"it_from": it_from_path, "it_to": it_to_path, "asof": from_asof,
                            "now_in_to": len(ids_now or []), "strict_count": 0,
                            "fallback_count": len(carried_loose)}
        return out

    out = {"items": [], "summary": f"No work carried over from {iteration_from} to {iteration_to}{scope}."}
    if DEBUG:
        out["debug"] = {"it_from": it_from_path, "it_to": it_to_path, "asof": from_asof,
                        "now_in_to": len(ids_now or []), "strict_count": 0, "fallback_count": 0}
    return out

# ---------- title discovery ----------
async def find_work_items_by_title(title: str, types: Optional[List[str]] = None):
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()

    # Normalize types so 'User Story' finds 'Issue' too (Basic orgs)
    type_filter = ""
    if types:
        normalized: List[str] = []
        for t in types:
            tl = (t or "").strip().lower()
            if tl in ("user story", "user-story", "story", "pbi", "requirement"):
                normalized.extend(["Issue", "User Story"])
            else:
                normalized.append(t)
        seen = set()
        norm_unique = [x for x in normalized if not (x in seen or seen.add(x))]
        quoted = ",".join([f"'{_q(t)}'" for t in norm_unique])
        type_filter = f" AND [System.WorkItemType] IN ({quoted})"

    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.Title] CONTAINS '{_q(title)}'
      {type_filter}
    ORDER BY [System.ChangedDate] DESC
    """

    ids = await ado.wiql(project, wiql)
    if not ids:
        return []

    # ⬇️ include AssignedTo so we can show who owns it
    fields = [
        "System.Id",
        "System.Title",
        "System.WorkItemType",
        "System.AreaPath",
        "System.IterationPath",
        "System.State",
        "System.AssignedTo",
    ]
    items = await ado.get_workitems(ids, fields)

    out = []
    for it in (items or []):
        f = it.get("fields", {}) or {}
        out.append({
            "id": f.get("System.Id"),
            "type": f.get("System.WorkItemType"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "assignee": _assignee_name(f.get("System.AssignedTo")),  # <-- now populated
            "area": f.get("System.AreaPath"),
            "iteration": f.get("System.IterationPath"),
        })
    return out


async def _resolve_single_by_title(title: str, allowed_types: List[str]) -> Optional[int]:
    """
    Find ONE work item by title among allowed types.
    Prefer an exact (case-insensitive) title match; else fall back to most-recently-changed match.
    """
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    types_csv = ",".join([f"'{_q(t)}'" for t in allowed_types])

    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] IN ({types_csv})
      AND [System.Title] CONTAINS '{_q(title)}'
    ORDER BY [System.ChangedDate] DESC
    """
    ids = await ado.wiql(project, wiql)
    if not ids:
        return None

    items = await ado.get_workitems(ids, ["System.Id","System.Title","System.ChangedDate"])
    norm = (title or "").strip().lower()
    exact = [it for it in items if ((it.get("fields", {}).get("System.Title") or "").strip().lower() == norm)]
    chosen = exact[0] if exact else items[0]
    return (chosen.get("fields", {}) or {}).get("System.Id")

# === Handlers ===



# --- Delivery & Velocity ---
# --- Delivery & Velocity ---
async def velocity_by_team_for_iteration(
    iteration: str,
    teams: Optional[List[str]] = None,
):
    """
    Return velocity for ALL teams in a sprint, including teams with 0 completed SP.
    - planned_sp  = sum of Story Points for all stories in the sprint (any state)
    - completed_sp (velocity) = sum of Story Points for stories in Done/Closed/Resolved
    - completion_pct = completed_sp / planned_sp
    """
    iteration = await _resolve_iteration(iteration)
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()

    # stories in this org can be "Issue" (Basic) and/or "User Story"
    types_csv = ",".join([f"'{t}'" for t in _STORY_TYPES])

    # 1) ALL stories in the iteration (any state) -> planned
    wiql_all = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] IN ({types_csv})
      AND {_iter_filter(iteration)}
    """
    ids_all = await ado.wiql(project, wiql_all)
    fields = list({*FIELD_MAP["User Story"], "System.State"})  # ensure we have Area/StoryPoints/State
    items_all = await ado.get_workitems(ids_all, fields)

    # 2) DONE stories in the iteration -> completed/velocity
    wiql_done = wiql_all + " AND [System.State] IN ('Done','Closed','Resolved')"
    ids_done = await ado.wiql(project, wiql_done)
    items_done = await ado.get_workitems(ids_done, fields)

    # --- bucket helpers
    def bucket(items):
        out = {}
        for it in items:
            f = it.get("fields", {}) or {}
            team = f.get("System.AreaPath", "Unknown")
            sp = _float(f.get("Microsoft.VSTS.Scheduling.StoryPoints"))
            if sp <= 0:
                continue  # ignore tasks/hour-based/no-points
            out[team] = out.get(team, 0.0) + sp
        return out

    planned_by_team   = bucket(items_all)
    completed_by_team = bucket(items_done)

    # Union so teams with 0 completed still show
    all_teams = sorted(set(planned_by_team) | set(completed_by_team))
    rows = []
    for team in all_teams:
        planned   = float(planned_by_team.get(team, 0.0))
        completed = float(completed_by_team.get(team, 0.0))
        pct = (completed / planned * 100.0) if planned else 0.0
        rows.append({
            "team": team,
            "planned_sp": planned,
            "completed_sp": completed,     # this is the velocity
            "completion_pct": pct,
        })

    # Optional filter param (substring, case-insensitive)
    if teams:
        tks = [t.lower() for t in teams if t]
        rows = [r for r in rows if any(tok in r["team"].lower() for tok in tks)]

    # Sort: highest completed first, then team name
    rows.sort(key=lambda r: (-r["completed_sp"], r["team"].lower()))
    return rows


async def velocity_items_for_iteration(iteration: str):
    iteration = await _resolve_iteration(iteration)
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    types_csv = ",".join([f"'{t}'" for t in _STORY_TYPES])
    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] IN ({types_csv})
      AND [System.State] IN ('Done','Closed','Resolved')
      AND {_iter_filter(iteration)}
    """
    ids = await ado.wiql(project, wiql)
    items = await ado.get_workitems(ids, FIELD_MAP["User Story"])

    out = []
    for it in items:
        f = it.get("fields", {})
        out.append({
            "id": f.get("System.Id"),
            "title": f.get("System.Title"),
            "team": f.get("System.AreaPath"),
            "story_points": _float(f.get("Microsoft.VSTS.Scheduling.StoryPoints")),
        })
    return out

# Back-compat alias for main.py
async def get_sprint_velocity_by_team(iteration: str, teams: Optional[List[str]] = None):
    return await velocity_by_team_for_iteration(iteration, teams)


async def velocity_trend_by_team(iteration_prefix: Optional[str] = None, last_n: int = 0,
                                 teams: Optional[List[str]] = None):
    """
    Velocity trend across sprints.
    - If iteration_prefix is provided, use all iterations UNDER that prefix.
    - If iteration_prefix is None, use ALL project iterations.
    - If last_n > 0, limit to the last N iterations (by path order).
    - If teams provided, filter rows to those whose AreaPath contains any team token (case-insensitive substring).
    Returns rows like: { "iteration": "Sprint 1", "team": "Chatbot\\payments", "velocity_sp": 8 }
    """
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    iters = await _list_iterations(iteration_prefix)
    if last_n and last_n > 0:
        iters = iters[-last_n:]  # keep the most recent N by path order

    types_csv = ",".join([f"'{t}'" for t in _STORY_TYPES])
    rows: List[Dict[str, Any]] = []

    for it in iters:
        wiql = f"""
        SELECT [System.Id] FROM WorkItems
        WHERE [System.TeamProject] = @project
          AND [System.WorkItemType] IN ({types_csv})
          AND [System.State] IN ('Done','Closed','Resolved')
          AND {_iter_filter(it)}
        """
        ids = await ado.wiql(project, wiql)
        if not ids:
            continue
        items = await ado.get_workitems(ids, FIELD_MAP["User Story"])

        # bucket by AreaPath (team)
        bucket: Dict[str, float] = {}
        for w in items:
            f = w.get("fields", {}) or {}
            team_path = f.get("System.AreaPath", "Unknown")
            sp = _float(f.get("Microsoft.VSTS.Scheduling.StoryPoints"))
            bucket[team_path] = bucket.get(team_path, 0.0) + sp

        # append rows for this iteration
        leaf_name = it.split("\\")[-1] if "\\" in it else it
        for team_path, total in bucket.items():
            rows.append({"iteration": leaf_name, "team": team_path, "velocity_sp": total})

    # optional filter by teams param (substring match, case-insensitive)
    if teams:
        tks = [t.lower() for t in teams if t]
        rows = [r for r in rows if any(tok in r["team"].lower() for tok in tks)]

    # stable sort: by iteration then team
    rows.sort(key=lambda r: (r["iteration"], r["team"]))
    return rows

# --- Commit vs Completed ---
async def commit_vs_completed_for_iteration(iteration: str, teams: Optional[List[str]] = None):
    iteration = await _resolve_iteration(iteration)
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    types_csv = ",".join([f"'{t}'" for t in _STORY_TYPES])
    wiql_all = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] IN ({types_csv})
      AND {_iter_filter(iteration)}
    """
    ids_all = await ado.wiql(project, wiql_all)
    items_all = await ado.get_workitems(ids_all, FIELD_MAP["User Story"])

    wiql_done = wiql_all + " AND [System.State] IN ('Done','Closed','Resolved')"
    ids_done = await ado.wiql(project, wiql_done)
    items_done = await ado.get_workitems(ids_done, FIELD_MAP["User Story"])

    def bucket(items):
        out = {}
        for it in items:
            f = it.get("fields", {})
            team = f.get("System.AreaPath", "Unknown")
            sp = _float(f.get("Microsoft.VSTS.Scheduling.StoryPoints"))
            out[team] = out.get(team, 0) + sp
        return out

    b_all = bucket(items_all); b_done = bucket(items_done)
    teams_all = sorted(set(b_all) | set(b_done))
    rows = []
    for t in teams_all:
        committed = b_all.get(t, 0.0); completed = b_done.get(t, 0.0)
        pct = (completed / committed * 100.0) if committed else 0.0
        rows.append({"team": t, "committed_sp": committed, "completed_sp": completed, "completion_pct": pct})
    if teams:
        tl = [x.lower() for x in teams]
        rows = [r for r in rows if any(t in r["team"].lower() for t in tl)]
    return rows

# --- Blockers & Risks ---
# tool_handlers.py  (only the relevant bits)

async def top_blockers_in_iteration(
    iteration: str,
    team: Optional[str] = None,
    *,
    ado_base: str,
    project: str,
    headers: dict
) -> List[dict]:
    """
    Return items considered 'blocked' in a given iteration, grouped by team (AreaPath leaf).
    Detection cascade:
      1) If a boolean Blocked field exists, use it (Common.Blocked or CMMI.Blocked).
      2) Else if a 'Blocked'/'Impediment' tag exists, use tags.
      3) Else fallback to Reason/State text contains 'blocked' or 'imped'.
    Never uses @current; we resolve iteration to a concrete path.
    """
    ado = ADOClient()

    # -- resolve iteration to a concrete path
    iter_path = await _resolve_iteration(iteration)
    if not iter_path:
        raise RuntimeError(f"Could not resolve iteration '{iteration}' to a valid IterationPath.")

    # -- detect an available boolean Blocked field (varies by process)
    blocked_fields_try = [
        "Microsoft.VSTS.Common.Blocked",   # Agile/Scrum
        "Microsoft.VSTS.CMMI.Blocked",     # CMMI
    ]
    existing_blocked_field = None
    async with httpx.AsyncClient(timeout=30, headers=headers) as http:
        for fname in blocked_fields_try:
            r = await http.get(f"{ado_base}/_apis/wit/fields/{fname}?api-version=7.0")
            if r.status_code == 200:
                existing_blocked_field = fname
                break

    # -- build WHERE parts
    where_parts = [
        "[System.TeamProject] = @project",
        _iter_filter(iter_path),
        "[System.WorkItemType] IN ('Issue','Task','Bug')",
    ]
    if team:
        where_parts.append(f"[System.AreaPath] UNDER '{_q(team)}'")

    # primary blocker condition
    if existing_blocked_field:
        where_parts.append(f"[{existing_blocked_field}] = True")
        blocker_condition = "boolean"
    else:
        # try tags first; still AND additional text signals to reduce noise
        tag_clause = "([System.Tags] CONTAINS 'Blocked' OR [System.Tags] CONTAINS 'Impediment' OR [System.Tags] CONTAINS 'Blocker')"
        text_clause = "([System.Reason] CONTAINS 'block' OR [System.State] = 'Blocked')"
        where_parts.append(f"({tag_clause} OR {text_clause})")
        blocker_condition = "tags/text"

    wiql = f"""
    SELECT [System.Id]
    FROM WorkItems
    WHERE {' AND '.join(where_parts)}
    ORDER BY [System.AreaPath], [System.Id]
    """

    # -- run WIQL
    ids = await ado.wiql(project, wiql)
    if not ids:
        return []

    # -- hydrate fields
    fields = [
        "System.Id","System.Title","System.State","System.AssignedTo",
        "System.AreaPath","System.IterationPath","System.Reason","System.Tags"
    ]
    if existing_blocked_field:
        fields.append(existing_blocked_field)

    items = await ado.get_workitems(ids, fields)

    # -- normalize rows
    out = []
    for it in items:
        f = it.get("fields", {}) or {}
        assignee = f.get("System.AssignedTo")
        if isinstance(assignee, dict):
            assignee = assignee.get("displayName") or assignee.get("uniqueName")
        out.append({
            "id": f.get("System.Id"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "assignee": assignee or "—",
            "area": f.get("System.AreaPath") or "",
            "team": (f.get("System.AreaPath") or "").rsplit("\\", 1)[-1] or "Unknown",
            "iteration": f.get("System.IterationPath") or "",
            "reason": f.get("System.Reason"),
            "tags": f.get("System.Tags"),
            "blocked_signal": blocker_condition,
        })
    return out

async def epics_with_unresolved_dependencies(area_prefix: Optional[str] = None,
                                             iteration: Optional[str] = None):
    """
    Return Epics/Features that have dependency-related tags AND are not Done/Closed/Resolved.
    Optional filters:
      - area_prefix: AreaPath UNDER this value
      - iteration:   IterationPath filter (exact or UNDER)
    """
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()

    # Build WIQL
    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] IN ('Epic','Feature')
      AND [System.State] NOT IN ('Done','Closed','Resolved')
      AND (
           [System.Tags] CONTAINS 'dependency'
        OR [System.Tags] CONTAINS 'blocked'
        OR [System.Tags] CONTAINS 'depends'
      )
    """

    # If they accidentally put an iteration into area_prefix (e.g., "Sprint 1"),
    # ignore it as area and use it as iteration instead.
    _ap = (area_prefix or "").strip()
    _it = (iteration or "").strip()
    if _ap and (("sprint" in _ap.lower()) or ("\\" in _ap and "release" in _ap.lower())) and not _it:
        iteration = _ap
        area_prefix = None

    if area_prefix:
        wiql += f" AND [System.AreaPath] UNDER '{_q(area_prefix)}'"

    if iteration:
        it_path = await _resolve_iteration(iteration)
        wiql += f" AND {_iter_filter(it_path)}"

    ids = await ado.wiql(project, wiql)

    fields = list({*FIELD_MAP["Epic"], *FIELD_MAP["Feature"], "System.WorkItemType"})
    items = await ado.get_workitems(ids, fields)

    out = []
    for it in items:
        f = it.get("fields", {}) or {}
        wi_type = f.get("System.WorkItemType") or "Epic"
        kind = wi_type if wi_type in FIELD_MAP else "Epic"
        out.append(_rename_fields(kind, f))
    return out



async def unresolved_dependencies(iteration: Optional[str] = None, area_prefix: Optional[str] = None):
    """
    Return unresolved dependency pairs using true Predecessor/Successor links.
    Rule: predecessor.state NOT IN (Done/Closed/Resolved) AND successor.state NOT IN (Done/Closed/Resolved).
    If 'iteration' is provided, include pairs where EITHER side sits in that iteration (so cross-sprint links appear).

    Set ADO_DEBUG_DEPS=1 to include a 'debug' block in the response.
    """
    DEBUG = os.getenv("ADO_DEBUG_DEPS", "0") == "1"

    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    done_set = {"done", "closed", "resolved"}

    # ----- 1) Seed set: items in scope (iteration/area) -----
    where = "[System.TeamProject] = @project"
    if area_prefix:
        where += f" AND [System.AreaPath] UNDER '{_q(area_prefix)}'"
    it_path = None
    if iteration:
        it_path = await _resolve_iteration(iteration)
        where += f" AND {_iter_filter(it_path)}"

    wiql = f"SELECT [System.Id] FROM WorkItems WHERE {where}"
    seed_ids = await ado.wiql(project, wiql)
    if not seed_ids:
        return []

    # ----- 2) Fetch relations for the seed items -----
    ADO_BASE = os.environ["ADO_BASE"].rstrip("/")
    token = ":" + os.environ["ADO_PAT"]
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }

    async def fetch_with_rel(chunk):
        url = f"{ADO_BASE}/_apis/wit/workitems"
        params = {"api-version": "7.0", "ids": ",".join(map(str, chunk)), "$expand": "relations"}
        async with httpx.AsyncClient(timeout=60, headers=headers) as http:
            r = await http.get(url, params=params)
        r.raise_for_status()
        return (r.json() or {}).get("value") or []

    ITEMS_PER = 160
    seeds_with_rel = []
    for i in range(0, len(seed_ids), ITEMS_PER):
        seeds_with_rel.extend(await fetch_with_rel(seed_ids[i:i+ITEMS_PER]))

    # Collect *all* related IDs so we can fetch their fields too
    related_ids = set()
    dep_rel_total = 0
    for it in seeds_with_rel:
        for rel in it.get("relations") or []:
            rtype = (rel.get("rel") or "").lower()
            # be permissive: match exactly Dependency-* but also allow stray casing
            if "system.linktypes.dependency" in rtype:
                dep_rel_total += 1
                try:
                    rid = int((rel.get("url") or "").rsplit("/", 1)[-1])
                    related_ids.add(rid)
                except Exception:
                    pass

    # ----- 3) Fetch fields for seed + related items -----
    want_fields = [
        "System.Id","System.Title","System.State",
        "System.AreaPath","System.IterationPath","System.WorkItemType"
    ]
    all_needed_ids = list({*seed_ids, *related_ids})
    details = await ado.get_workitems(all_needed_ids, want_fields)
    f_by_id = { (it.get("fields", {}) or {}).get("System.Id"): (it.get("fields", {}) or {}) for it in details }

    # ----- 4) Walk dependency links and apply "unresolved" rule -----
    def _row(fid, sid):
        pf = f_by_id.get(fid, {}) or {}; sf = f_by_id.get(sid, {}) or {}
        return {
            "predecessor_id": pf.get("System.Id"),
            "predecessor_title": pf.get("System.Title"),
            "predecessor_state": pf.get("System.State"),
            "predecessor_iteration": pf.get("System.IterationPath"),
            "successor_id": sf.get("System.Id"),
            "successor_title": sf.get("System.Title"),
            "successor_state": sf.get("System.State"),
            "successor_iteration": sf.get("System.IterationPath"),
        }

    out = []
    examined = 0
    for it in seeds_with_rel:
        me_id = (it.get("fields") or {}).get("System.Id")
        if not me_id:
            continue
        for rel in it.get("relations") or []:
            rtype = (rel.get("rel") or "").lower()
            if "system.linktypes.dependency" not in rtype:
                continue
            examined += 1
            try:
                other_id = int((rel.get("url") or "").rsplit("/", 1)[-1])
            except Exception:
                continue

            # Normalize direction → predecessor / successor
            # ADO uses Dependency-Forward / Dependency-Reverse
            if rtype.endswith("forward"):      # me -> other (me is predecessor)
                pred_id, succ_id = me_id, other_id
            elif rtype.endswith("reverse"):    # me <- other (other is predecessor)
                pred_id, succ_id = other_id, me_id
            else:
                # if we can't tell, skip
                continue

            pf = f_by_id.get(pred_id, {}) or {}
            sf = f_by_id.get(succ_id, {}) or {}
            p_open = (pf.get("System.State", "").strip().lower() not in done_set)
            s_open = (sf.get("System.State", "").strip().lower() not in done_set)
            if not (p_open and s_open):
                continue

            # If 'iteration' provided, include pairs where either side is in that iteration scope
            if it_path:
                tip = it_path.lower()
                pi = (pf.get("System.IterationPath") or "").lower()
                si = (sf.get("System.IterationPath") or "").lower()
                in_scope = (pi == tip or pi.startswith(tip + "\\")
                            or si == tip or si.startswith(tip + "\\"))
                if not in_scope:
                    continue

            out.append(_row(pred_id, succ_id))

    # Remove dup pairs (can appear when both ends are in the seed set)
    seen_pairs = set()
    deduped = []
    for r in out:
        key = (r["predecessor_id"], r["successor_id"])
        if key in seen_pairs:
            continue
        seen_pairs.add(key)
        deduped.append(r)

    # Optional debug payload
    if DEBUG:
        return {
            "rows": deduped,
            "debug": {
                "seed_ids": len(seed_ids),
                "dep_links_seen": dep_rel_total,
                "dep_links_examined": examined,
                "all_needed_ids": len(all_needed_ids),
                "iteration_scope": it_path or "(project-wide)"
            }
        }

    return deduped


# --- Timeline & Forecasting ---
async def eta_for_feature(feature_id: int, iteration_velocity_hint: Optional[float] = None):
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    parent = await ado.get_workitems([feature_id], FIELD_MAP["Feature"])
    parent_fields = parent[0].get("fields", {}) if parent else {}
    wiql_children = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project AND [System.Parent] = {feature_id}
    """
    ids = await ado.wiql(project, wiql_children)
    items = await ado.get_workitems(ids, FIELD_MAP["User Story"])
    total, done = 0.0, 0.0
    for it in items:
        f = it.get("fields", {})
        sp = _float(f.get("Microsoft.VSTS.Scheduling.StoryPoints"))
        total += sp
        state = (f.get("System.State") or "").lower()
        if state in ("done", "closed", "resolved"):
            done += sp
    remaining = max(total - done, 0.0)
    velocity = iteration_velocity_hint or 0.0
    sprints_needed = (remaining / velocity) if velocity else None
    return {
        "feature": _rename_fields("Feature", parent_fields),
        "total_sp": total, "done_sp": done, "remaining_sp": remaining,
        "assumed_velocity_sp_per_sprint": iteration_velocity_hint,
        "forecast_sprints_needed": sprints_needed
    }


# === Forecast: When is feature/story expected to complete? ====================

def _parse_iso_utc(s: Optional[str]):
    try:
        s = (s or "").strip()
        if not s:
            return None
        if s.endswith("Z"):
            s = s[:-1]
        return datetime.fromisoformat(s)
    except Exception:
        return None

async def _iteration_finish_date(iteration_like: Optional[str]):
    """
    Return (iteration_path, finish_dt) for a short or full iteration name.
    finish_dt is a naive datetime (UTC-like) or None if not found.
    """
    if not iteration_like:
        return None, None
    node = await _get_iteration_node_by_path(iteration_like)
    if not node:
        it_path = await _resolve_iteration(iteration_like)
        node = await _get_iteration_node_by_path(it_path)
    if not node:
        return None, None

    it_path = (node.get("path") or "").strip()
    fin_raw = ((node.get("attributes") or {}).get("finishDate") or "").strip()
    fin_dt = _parse_iso_utc(fin_raw)
    if fin_dt and fin_dt.time() == datetime.min.time():
        fin_dt = fin_dt + timedelta(days=1) - timedelta(seconds=1)
    return it_path, fin_dt

async def forecast_feature_completion(feature_like: Union[int, str]):
    """
    Forecast completion for a single feature/story:
    - Base forecast = latest sprint end date across the item and all true children.
    - Risk = 'blocked' if any open predecessor; else 'at risk' if any child not Done;
             else 'on track'.
    Returns a structured dict with summary + details.
    """
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    done_set = {"done", "closed", "resolved"}

    # Resolve ID from int or title
    if isinstance(feature_like, int):
        wid = feature_like
    else:
        wid = await _resolve_single_by_title(str(feature_like), ["Feature", "Issue", "User Story"])
        if not wid:
            return {"error": f"No work item found like '{feature_like}'."}

    # Fetch relations (children + predecessors)
    ADO_BASE = os.environ["ADO_BASE"].rstrip("/")
    token = ":" + os.environ["ADO_PAT"]
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=45, headers=headers) as http:
        rel_res = await http.get(
            f"{ADO_BASE}/_apis/wit/workitems",
            params={"api-version": "7.0", "ids": str(wid), "$expand": "relations"},
        )
        rel_res.raise_for_status()
        rel_payload = (rel_res.json() or {}).get("value") or []
    if not rel_payload:
        return {"error": f"Work item {wid} not found."}
    relations = rel_payload[0].get("relations") or []

    child_ids: List[int] = []
    predecessor_ids: List[int] = []
    for rel in relations:
        rtype = (rel.get("rel") or "").lower()
        urlref = rel.get("url") or ""
        try:
            other_id = int(urlref.rsplit("/", 1)[-1])
        except Exception:
            continue
        if rtype == "system.linktypes.hierarchy-forward":
            child_ids.append(other_id)
        elif rtype.endswith("dependency-reverse"):
            predecessor_ids.append(other_id)

    # Fallback for children via System.Parent if no explicit hierarchy link
    if not child_ids:
        wiql_children = f"""
        SELECT [System.Id] FROM WorkItems
        WHERE [System.TeamProject] = @project AND [System.Parent] = {wid}
        """
        child_ids = await ado.wiql(project, wiql_children) or []

    # Fetch fields for: me + children + predecessors
    want_fields = list({
        *FIELD_MAP["Feature"],
        *FIELD_MAP["User Story"],
        *FIELD_MAP["Task"],
        *FIELD_MAP["Bug"],
        "System.WorkItemType",
        "Microsoft.VSTS.Scheduling.StoryPoints",
        "Microsoft.VSTS.Scheduling.Effort",
    })
    all_ids = [wid, *child_ids, *predecessor_ids]
    items = await ado.get_workitems(all_ids, want_fields)

    # Index by ID
    f_by_id: Dict[int, dict] = {}
    for it in items:
        f = (it.get("fields") or {})
        if "System.Id" in f:
            f_by_id[int(f["System.Id"])] = f

    me = f_by_id.get(wid, {}) or {}
    me_iter = me.get("System.IterationPath")
    me_iter_path, me_finish = await _iteration_finish_date(me_iter)

    # Children → latest finish date + open-state check
    child_rows = []
    any_child_open = False
    latest_finish = me_finish
    target_iteration = me_iter_path
    for cid in child_ids:
        cf = f_by_id.get(cid, {}) or {}
        cstate = (cf.get("System.State") or "").strip().lower()
        citer = cf.get("System.IterationPath")
        citer_path, cfinish = await _iteration_finish_date(citer)
        if cfinish and (not latest_finish or cfinish > latest_finish):
            latest_finish = cfinish
            target_iteration = citer_path or target_iteration
        if cstate not in done_set:
            any_child_open = True
        child_rows.append({
            "id": cf.get("System.Id"),
            "title": cf.get("System.Title"),
            "type": cf.get("System.WorkItemType"),
            "state": cf.get("System.State"),
            "iteration": citer,
            "story_points": cf.get("Microsoft.VSTS.Scheduling.StoryPoints")
                            or cf.get("Microsoft.VSTS.Scheduling.Effort") or 0,
        })

    # Predecessors → blocked if any not done
    is_blocked = False
    open_predecessors = []
    for pid in predecessor_ids:
        pf = f_by_id.get(pid, {}) or {}
        pstate = (pf.get("System.State") or "").strip().lower()
        if pstate not in done_set:
            is_blocked = True
            open_predecessors.append({
                "id": pf.get("System.Id"),
                "title": pf.get("System.Title"),
                "state": pf.get("System.State"),
                "iteration": pf.get("System.IterationPath"),
            })

    # Risk classification
    if is_blocked:
        risk = "blocked"; reason = "Open predecessor(s) must complete first."
    elif any_child_open:
        risk = "at risk"; reason = "One or more child items are not completed."
    else:
        risk = "on track"; reason = "All known child items are completed."

    forecast_dt = latest_finish
    forecast_iso = forecast_dt.strftime("%Y-%m-%d") if forecast_dt else None
    iteration_label = (target_iteration or me_iter_path or me_iter or "(unknown)").split("\\")[-1]

    return {
        "feature": {
            "id": me.get("System.Id"),
            "title": me.get("System.Title"),
            "type": me.get("System.WorkItemType"),
            "state": me.get("System.State"),
            "iteration": me.get("System.IterationPath"),
        },
        "forecast": {
            "target_iteration": target_iteration or me_iter_path or me_iter,
            "target_iteration_name": iteration_label,
            "target_end_date_utc": forecast_iso,
            "risk": risk,
            "reason": reason,
        },
        "children": {
            "count": len(child_rows),
            "items": sorted(child_rows, key=lambda r: (r["type"] or "", r["id"] or 0)),
        },
        "dependencies": {
            "blocked": is_blocked,
            "open_predecessors": open_predecessors,
        },
    }

async def forecast_feature_completion_by_title(title: str):
    return await forecast_feature_completion(title)

# --- Resource / Team load ---
async def stories_per_developer_in_iteration(iteration: str, team: Optional[str] = None):
    iteration = await _resolve_iteration(iteration)
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    types_csv = ",".join([f"'{t}'" for t in _STORY_TYPES])
    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] IN ({types_csv})
      AND {_iter_filter(iteration)}
    """
    if team:
        wiql += f" AND [System.AreaPath] UNDER '{_q(team)}'"
    ids = await ado.wiql(project, wiql)
    items = await ado.get_workitems(ids, FIELD_MAP["User Story"])
    bucket = {}
    for it in items:
        f = it.get("fields", {})
        who = _assignee_name(f.get("System.AssignedTo")) or "(unassigned)"
        bucket[who] = bucket.get(who, 0) + 1
    return [{"assignee": k, "stories": v} for k, v in sorted(bucket.items(), key=lambda x: (-x[1], x[0]))]

# --- Scrum masters / hygiene ---
# in tool_handlers.py (inside stories_not_updated_since)

ASYNC_TIMEOUT = 30

async def _resolve_current_iteration_path(project: str, team: Optional[str], ado_base: str, headers: dict):
    # 1) pick a team: use given team or the project’s default team via projects API
    chosen_team = team
    if not chosen_team:
        # get project to read default team name
        async with httpx.AsyncClient(timeout=ASYNC_TIMEOUT) as http:
            r = await http.get(f"{ado_base}/_apis/projects/{project}?api-version=7.1", headers=headers)
            r.raise_for_status()
            data = r.json()
            chosen_team = (data.get("defaultTeam") or {}).get("name")
    if not chosen_team:
        raise RuntimeError("Could not resolve a team to determine @CurrentIteration.")

    # 2) fetch current iteration for that team
    async with httpx.AsyncClient(timeout=ASYNC_TIMEOUT) as http:
        url = f"{ado_base}/{project}/{chosen_team}/_apis/work/teamsettings/iterations?$timeframe=current&api-version=7.1"
        r = await http.get(url, headers=headers)
        r.raise_for_status()
        items = (r.json().get("value") or [])
        if not items:
            raise RuntimeError(f"No current iteration for team '{chosen_team}'.")
        return items[0]["path"]  # e.g., "Chatbot\\Release 1\\Sprint 2"

def _looks_like_current(hint: Optional[str]) -> bool:
    if hint is None: return True
    t = hint.strip().lower()
    return t in {"@current", "current", "this sprint", "current sprint"}

async def stories_not_updated_since(
    iteration: Optional[str],
    older_than_days: int = 3,
    team: Optional[str] = None,
    *,
    ado_base: str,
    project: str,
    headers: dict
) -> List[dict]:
    """
    Issues (user stories) in Doing/In Progress that haven't changed in N+ days.
    Uses a concrete IterationPath (no @current macro); if iteration hints "current",
    we resolve the team's current iteration via the team settings API.
    """
    ado = ADOClient()
    days = max(1, int(older_than_days or 3))

    # Resolve iteration path
    if _looks_like_current(iteration):
        it_path = await _resolve_current_iteration_path(project, team, ado_base, headers)
    else:
        it_path = await _resolve_iteration(iteration or "")

    # Build WIQL (no @current)
    wiql = f"""
    SELECT [System.Id]
    FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] IN ('Issue','User Story')
      AND [System.State] IN ('Doing','In Progress')
      AND [System.ChangedDate] <= @Today - {days}
      AND {_iter_filter(it_path)}
    ORDER BY [System.ChangedDate] ASC
    """
    if team:
        wiql = wiql.rstrip()  # just to be safe with trailing newline
        wiql = wiql.replace("ORDER BY", f" AND [System.AreaPath] UNDER '{_q(team)}'\nORDER BY")

    ids = await ado.wiql(project, wiql)
    if not ids:
        return []

    fields = [
        "System.Id","System.Title","System.State","System.AssignedTo",
        "System.IterationPath","System.AreaPath","System.ChangedDate"
    ]
    items = await ado.get_workitems(ids, fields)

    out = []
    for it in items:
        f = it.get("fields", {}) or {}
        assignee = _assignee_name(f.get("System.AssignedTo"))
        out.append({
            "id": f.get("System.Id"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "assignee": assignee or "—",
            "iteration": f.get("System.IterationPath"),
            "area": f.get("System.AreaPath"),
            "changed_date": f.get("System.ChangedDate"),
        })
    return out

async def items_in_qa_or_code_review(iteration: str, team: Optional[str] = None):
    """
    Works for both Agile (states like QA/Code Review) and Basic (use tags 'QA'/'Code Review'/'Review').
    """
    iteration = await _resolve_iteration(iteration)
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()

    qa_states = ("QA", "Code Review", "Review")
    states_csv = ",".join([f"'{s}'" for s in qa_states])

    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND {_iter_filter(iteration)}
      AND (
           [System.State] IN ({states_csv})
        OR [System.Tags] CONTAINS 'QA'
        OR [System.Tags] CONTAINS 'Code Review'
        OR [System.Tags] CONTAINS 'Review'
      )
    """
    if team:
        wiql += f" AND [System.AreaPath] UNDER '{_q(team)}'"

    ids = await ado.wiql(project, wiql)
    items = await ado.get_workitems(ids, FIELD_MAP["User Story"])
    return [_rename_fields("User Story", it.get("fields", {})) for it in items]

async def carried_over_items(iteration: str, team: Optional[str] = None):
    iteration = await _resolve_iteration(iteration)
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    start_guess = (datetime.utcnow() - timedelta(days=14)).strftime("%Y-%m-%d")
    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND {_iter_filter(iteration)}
      AND [System.CreatedDate] < '{start_guess}'
    """
    if team:
        wiql += f" AND [System.AreaPath] UNDER '{_q(team)}'"
    ids = await ado.wiql(project, wiql)
    items = await ado.get_workitems(ids, FIELD_MAP["User Story"])
    return [_rename_fields("User Story", it.get("fields", {})) for it in items]

# --- Product owners / backlog hygiene ---
async def stories_missing_acceptance_criteria(area_prefix: Optional[str] = None, iteration: Optional[str] = None):
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    acc = "Custom.AcceptanceCriteria"  # confirm in your org
    types_csv = ",".join([f"'{t}'" for t in _STORY_TYPES])
    wiql = f"""
    SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] IN ({types_csv})
      AND ([{acc}] = '' OR [{acc}] = NULL)
    """
    if area_prefix:
        wiql += f" AND [System.AreaPath] UNDER '{_q(area_prefix)}'"
    if iteration:
        iteration = await _resolve_iteration(iteration)
        wiql += f" AND {_iter_filter(iteration)}"
    ids = await ado.wiql(project, wiql)
    items = await ado.get_workitems(ids, FIELD_MAP["User Story"])
    return [_rename_fields("User Story", it.get("fields", {})) for it in items]

async def stories_without_estimates(area_prefix: Optional[str] = None, iteration: Optional[str] = None):
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    types_csv = ",".join([f"'{t}'" for t in _STORY_TYPES])
    wiql = f"""
    SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] IN ({types_csv})
      AND ([Microsoft.VSTS.Scheduling.StoryPoints] = '' OR [Microsoft.VSTS.Scheduling.StoryPoints] = 0)
    """
    if area_prefix:
        wiql += f" AND [System.AreaPath] UNDER '{_q(area_prefix)}'"
    if iteration:
        iteration = await _resolve_iteration(iteration)
        wiql += f" AND {_iter_filter(iteration)}"
    ids = await ado.wiql(project, wiql)
    items = await ado.get_workitems(ids, FIELD_MAP["User Story"])
    return [_rename_fields("User Story", it.get("fields", {})) for it in items]

# tool_handlers.py
# tool_handlers.py

async def unassigned_high_priority_stories(
    iteration: Optional[str] = None,
    area_prefix: Optional[str] = None,
) -> List[dict]:
    """
    High-priority (Priority = 1) user stories that are *unassigned*.
    - Supports both 'Issue' (Basic) and 'User Story' (Agile).
    - Optional filters: iteration (UNDER scope) and area prefix.
    """
    project = os.environ["ADO_PROJECT"]
    ado = ADOClient()

    story_types = ["Issue", "User Story"]
    types_csv = ",".join(f"'{t}'" for t in story_types)

    where = (
        "[System.TeamProject] = @project"
        f" AND [System.WorkItemType] IN ({types_csv})"
        " AND [Microsoft.VSTS.Common.Priority] = 1"
        " AND [System.AssignedTo] = ''"  # <-- unassigned check (no '= null')
    )
    if area_prefix:
            pred = _area_predicate(area_prefix)
            if pred:
                where += f" AND {pred}"
    if iteration:
        it_path = await _resolve_iteration(iteration)
        where += f" AND {_iter_filter(it_path)}"

    wiql = f"SELECT [System.Id] FROM WorkItems WHERE {where}"
    try:
        ids = await ado.wiql(project, wiql)
    except Exception:
        return []   # treat invalid AreaPath as "no results"


    fields = [
        "System.Id",
        "System.WorkItemType",
        "System.Title",
        "System.State",
        "System.AreaPath",
        "System.IterationPath",
        "System.AssignedTo",
        "Microsoft.VSTS.Common.Priority",
        "Microsoft.VSTS.Scheduling.StoryPoints",
    ]
    items = await ado.get_workitems(ids, fields)

    rows = []
    for it in items:
        f = (it.get("fields") or {})
        rows.append({
            "id": f.get("System.Id"),
            "title": f.get("System.Title"),
            "priority": f.get("Microsoft.VSTS.Common.Priority"),
            "state": f.get("System.State"),
            "assignee": f.get("System.AssignedTo") or "—",
            "area": f.get("System.AreaPath"),
            "iteration": f.get("System.IterationPath"),
            "story_points": f.get("Microsoft.VSTS.Scheduling.StoryPoints"),
        })

    rows.sort(key=lambda r: (r["iteration"] or "", r["id"] or 0))
    return rows


# NEW: high priority stories (Priority = 1), regardless of assignment
# NEW: high priority stories (Priority = 1), regardless of assignment
async def high_priority_stories(
    iteration: Optional[str] = None,
    area_prefix: Optional[str] = None,
    assignee: Optional[str] = None,
) -> List[dict]:
    """
    Return user stories (Issues/User Story) with Priority = 1.
    Optional filters:
      - iteration: include items in that sprint (supports short name like "Sprint 1" or full path)
      - area_prefix: only items UNDER this AreaPath
      - assignee: if provided, restrict to items whose AssignedTo contains this text
    """
    project = os.environ["ADO_PROJECT"]
    ado = ADOClient()

    # Support both Basic ("Issue") and Agile ("User Story")
    story_types = ["Issue", "User Story"]
    types_csv = ",".join(f"'{t}'" for t in story_types)

    where = (
        "[System.TeamProject] = @project"
        f" AND [System.WorkItemType] IN ({types_csv})"
        " AND [Microsoft.VSTS.Common.Priority] = 1"
    )
    if area_prefix:
        pred = _area_predicate(area_prefix)
        if pred:
            where += f" AND {pred}"

    if iteration:
        it_path = await _resolve_iteration(iteration)
        where += f" AND {_iter_filter(it_path)}"
    if assignee:
        # Flexible match on display name or email
        where += f" AND [System.AssignedTo] CONTAINS '{_q(assignee)}'"

    wiql = f"SELECT [System.Id] FROM WorkItems WHERE {where}"
    try:
        ids = await ado.wiql(project, wiql)
    except Exception:
        return []   # treat invalid AreaPath as "no results"

    fields = [
        "System.Id",
        "System.WorkItemType",
        "System.Title",
        "System.State",
        "System.AreaPath",
        "System.IterationPath",
        "System.AssignedTo",
        "Microsoft.VSTS.Common.Priority",
        "Microsoft.VSTS.Scheduling.StoryPoints",
    ]
    items = await ado.get_workitems(ids, fields)

    rows = []
    for it in items:
        f = (it.get("fields") or {})
        rows.append({
            "id": f.get("System.Id"),
            "title": f.get("System.Title"),
            "type": f.get("System.WorkItemType"),
            "state": f.get("System.State"),
            "assignee": f.get("System.AssignedTo") or "—",
            "area": f.get("System.AreaPath"),
            "iteration": f.get("System.IterationPath"),
            "priority": f.get("Microsoft.VSTS.Common.Priority"),
            "story_points": f.get("Microsoft.VSTS.Scheduling.StoryPoints"),
        })

    rows.sort(key=lambda r: (r["iteration"] or "", r["id"] or 0))
    return rows



# --- Generic activity ---
async def what_changed_since(since_yyyy_mm_dd: str, area_prefix: Optional[str] = None,
                             iteration: Optional[str] = None):
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    wiql = f"""
    SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project
      AND [System.ChangedDate] >= '{_q(since_yyyy_mm_dd)}'
    """
    if area_prefix:
        wiql += f" AND [System.AreaPath] UNDER '{_q(area_prefix)}'"
    if iteration:
        iteration = await _resolve_iteration(iteration)
        wiql += f" AND {_iter_filter(iteration)}"
    ids = await ado.wiql(project, wiql)
    fields = ["System.Id","System.Title","System.State","System.WorkItemType","System.AreaPath","System.IterationPath","System.ChangedDate","System.AssignedTo"]
    items = await ado.get_workitems(ids, fields)
    out = []
    for it in items:
        f = it.get("fields", {})
        out.append({
            "id": f.get("System.Id"),
            "type": f.get("System.WorkItemType"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "area": f.get("System.AreaPath"),
            "iteration": f.get("System.IterationPath"),
            "changed": f.get("System.ChangedDate"),
            "assignee": _assignee_name(f.get("System.AssignedTo"))
        })
    return out

# === Convenience: by-title wrapper so users don’t need IDs ===
async def feature_or_epic_status_by_title(
    title: str,
    include_children: bool = False,   # default: only the item
    include_parents: bool = False,    # optionally include parents
):
    """
    Resolve a work item by TITLE (Feature/Epic/Issue/Task/Bug) and return status.
    - If include_children=True: add true children (forward hierarchy).
    - If include_parents=True: add true parents (reverse hierarchy).
    """
    # Allow matching Feature/Epic but also Issue/Task/Bug if the title points to one of those
    wid = await _resolve_single_by_title(title, ["Feature", "Epic", "Issue", "Task", "Bug"])
    if not wid:
        return {"error": f"No work item found with a title like '{title}'."}

    return await feature_or_epic_status(
        work_item_id=wid,
        include_children=include_children,
        include_parents=include_parents,
    )


async def items_stuck_in_phase(
    state: str,
    older_than_days: int = 3,
    team: Optional[str] = None,
    iteration: Optional[str] = None
):
    """
    List items stuck in a given state for N+ days.
    - Reads assignee strictly from each item (no parent fallback).
    - Set ONLY_ASSIGNED=True to hide items with no assignee.
    """
    ONLY_ASSIGNED = False  # set True if you want to hide unassigned items

    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    cutoff = (datetime.utcnow() - timedelta(days=older_than_days)).strftime("%Y-%m-%d")

    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.State] = '{_q(state)}'
      AND [System.ChangedDate] <= '{cutoff}'
    """
    if team:
        wiql += f" AND [System.AreaPath] UNDER '{_q(team)}'"
    if iteration:
        iteration = await _resolve_iteration(iteration)
        wiql += f" AND {_iter_filter(iteration)}"

    ids = await ado.wiql(project, wiql)

    # Include AssignedTo explicitly
    fields = list({*FIELD_MAP["User Story"], "System.AssignedTo"})
    items = await ado.get_workitems(ids, fields)

    out = []
    for it in items:
        f = it.get("fields", {}) or {}
        assignee = _assignee_name(f.get("System.AssignedTo"))
        if ONLY_ASSIGNED and not assignee:
            continue

        out.append({
            "id": f.get("System.Id"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "assignee": assignee or "—",
            "iteration": f.get("System.IterationPath"),
            "area": f.get("System.AreaPath"),
            "age_days": older_than_days,
        })
    return out

async def recent_high_priority_bugs(days: int = 7, team: Optional[str] = None):
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()
    cutoff = (datetime.utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")

    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] = 'Bug'
      AND [Microsoft.VSTS.Common.Priority] <= 2
      AND [System.CreatedDate] >= '{cutoff}'
    """
    if team:
        wiql += f" AND [System.AreaPath] UNDER '{_q(team)}'"

    ids = await ado.wiql(project, wiql)
    items = await ado.get_workitems(ids, FIELD_MAP["Bug"])

    out = []
    for it in items:
        f = it.get("fields", {})
        out.append({
            "id": f.get("System.Id"),                  
            "title": f.get("System.Title"),
            "priority": f.get("Microsoft.VSTS.Common.Priority"),
            "state": f.get("System.State"),
            "assignee": _assignee_name(f.get("System.AssignedTo")),
            "created_utc": f.get("System.CreatedDate"),
            "iteration": f.get("System.IterationPath"),
            "area": f.get("System.AreaPath")
        })
    return out

async def find_items_by_tag(
    tag: str,
    area_prefix: Optional[str] = None,
    iteration: Optional[str] = None,
    limit: Optional[int] = None
):
    """
    Project-wide by default. Optionally filter by area/iteration. Optional 'limit' to cap result size.

    Implementation details:
    - Use WIQL CONTAINS to pull candidates (fast + indexed).
    - Then post-filter to an exact, case-insensitive tag match with _has_tag().
    - Return only real ADO rows (no synthesized data).
    """
    project = os.environ["ADO_PROJECT"]; ado = ADOClient()

    wanted = (tag or "").strip()
    if not wanted:
        return []

    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.Tags] CONTAINS '{_q(wanted)}'
    """
    if area_prefix:
        wiql += f" AND [System.AreaPath] UNDER '{_q(area_prefix)}'"
    if iteration:
        iteration = await _resolve_iteration(iteration)
        wiql += f" AND {_iter_filter(iteration)}"

    ids = await ado.wiql(project, wiql)

    # Read a safe set of core fields only
    fields = [
        "System.Id",
        "System.Title",
        "System.WorkItemType",
        "System.State",
        "System.AssignedTo",
        "System.AreaPath",
        "System.IterationPath",
        "System.Tags",
    ]
    items = await ado.get_workitems(ids, fields)

    out = []
    for it in items:
        f = it.get("fields", {}) or {}
        # strict tag check (exact token match, case-insensitive)
        if not _has_tag(f.get("System.Tags"), wanted):
            continue
        out.append({
            "id": f.get("System.Id"),
            "title": f.get("System.Title"),
            "type": f.get("System.WorkItemType"),
            "state": f.get("System.State"),
            "assignee": _assignee_name(f.get("System.AssignedTo")),
            "area": f.get("System.AreaPath"),
            "iteration": f.get("System.IterationPath"),
            "tags": f.get("System.Tags"),
        })

    if limit is not None and limit > 0:
        out = out[:limit]

    return out

async def feature_or_epic_status(
    work_item_id: int,
    include_children: bool = False,   # default: only this item
    include_parents: bool = False,    # optionally include parents
):
    """
    Return status for a single work item (Feature/Epic/Issue/Task/Bug).
    - If include_children=True: add true children (forward hierarchy).
    - If include_parents=True: add true parents (reverse hierarchy).
    NOTE: $expand=relations and fields are fetched in separate calls.
          We fetch FIELDS first (to get description), and only fetch
          RELATIONS if children/parents were requested.
    """
    project = os.environ["ADO_PROJECT"]
    ado = ADOClient()

    # ---------- 1) Fetch FIELDS (no $expand) ----------
    parent_fields = list({
        *FIELD_MAP["Feature"],
        *FIELD_MAP["Epic"],
        *FIELD_MAP["User Story"],
        *FIELD_MAP["Bug"],
        *FIELD_MAP["Task"],
        "System.WorkItemType",
        "System.Description",  # <-- ensure description is present
    })
    me_with_fields = await ado.get_workitems([work_item_id], parent_fields)
    fme = (me_with_fields[0] or {}).get("fields", {}) if me_with_fields else {}

    my_type = (fme.get("System.WorkItemType") or "").strip() or "Work Item"

    result = {
        "id": work_item_id,
        "title": fme.get("System.Title"),
        "type": my_type,
        "state": fme.get("System.State"),
        "area": fme.get("System.AreaPath"),
        "iteration": fme.get("System.IterationPath"),
    }

    # --- Description (clean + ellipsize) ---
    try:
        desc_html_me = fme.get("System.Description")
        if desc_html_me:
            result["description"] = _ellipsize(_html_to_text(desc_html_me), 1000)
        else:
            result["description"] = "—"
    except Exception:
        result["description"] = "—"

    # If neither flag is set, return only the item info (avoid relations fetch)
    if not include_children and not include_parents:
        return result

    # ---------- 2) Fetch RELATIONS ONLY (no fields, with $expand=relations) ----------
    ADO_BASE = os.environ["ADO_BASE"].rstrip("/")
    token = ":" + os.environ["ADO_PAT"]
    headers = {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
        "Content-Type": "application/json",
    }

    url = f"{ADO_BASE}/_apis/wit/workitems"
    params_rel = {
        "api-version": "7.0",
        "ids": str(work_item_id),
        "$expand": "relations",
    }
    async with httpx.AsyncClient(timeout=45, headers=headers) as http:
        res = await http.get(url, params=params_rel)
    if res.is_error:
        raise RuntimeError(f"ADO batch {res.status_code}: {res.text}")

    items = (res.json() or {}).get("value") or []
    if not items:
        raise RuntimeError(f"Work item {work_item_id} not found")
    me_rel = items[0]  # contains relations

    # ---------- Split relations by direction ----------
    child_ids: List[int] = []
    parent_ids: List[int] = []

    for rel in me_rel.get("relations") or []:
        reltype = (rel.get("rel") or "").lower()
        urlref = rel.get("url") or ""
        try:
            wid = int(urlref.rsplit("/", 1)[-1])
        except Exception:
            continue

        if reltype == "system.linktypes.hierarchy-forward":
            child_ids.append(wid)      # true children
        elif reltype == "system.linktypes.hierarchy-reverse":
            parent_ids.append(wid)     # true parents

            parent_ids.append(wid)     # true parents

    # Fallback to WIQL on System.Parent if relations didn’t contain children
    if include_children and not child_ids:
        wiql_children = f"""
        SELECT [System.Id] FROM WorkItems
        WHERE [System.TeamProject] = @project
          AND [System.Parent] = {work_item_id}
        """
        child_ids = await ado.wiql(project, wiql_children)

    # ---------- Children (if requested) ----------
    if include_children and child_ids:
        child_fields = list({
            *FIELD_MAP["User Story"],
            *FIELD_MAP["Task"],
            *FIELD_MAP["Bug"],
            "System.WorkItemType",
            "Microsoft.VSTS.Scheduling.StoryPoints",
            "Microsoft.VSTS.Scheduling.Effort",
        })
        children = await ado.get_workitems(child_ids, child_fields)

        def _sp(fields: dict) -> float:
            # prefer StoryPoints; fall back to Effort if SP is empty/missing
            val = fields.get("Microsoft.VSTS.Scheduling.StoryPoints")
            if val in (None, "", 0):
                val = fields.get("Microsoft.VSTS.Scheduling.Effort")
            try:
                return float(val or 0)
            except Exception:
                return 0.0

        total_sp, done_sp = 0.0, 0.0
        rows = []
        for ch in children:
            f = ch.get("fields", {}) or {}
            wi_type = f.get("System.WorkItemType") or "User Story"
            sp = _sp(f)
            total_sp += sp
            if (f.get("System.State") or "").lower() in ("done", "closed", "resolved"):
                done_sp += sp
            rows.append({
                "id": f.get("System.Id"),
                "title": f.get("System.Title"),
                "type": wi_type,
                "state": f.get("System.State"),
                "area": f.get("System.AreaPath"),
                "iteration": f.get("System.IterationPath"),
                "story_points": sp,
                "assignee": (f.get("System.AssignedTo") or {}).get("displayName")
                            if isinstance(f.get("System.AssignedTo"), dict)
                            else f.get("System.AssignedTo"),
            })

        result["children"] = {
            "count": len(rows),
            "story_points_total": total_sp,
            "story_points_done": done_sp,
            "items": sorted(rows, key=lambda r: (r["type"], r["id"] or 0)),
        }
        result["completion_pct"] = (done_sp / total_sp * 100.0) if total_sp else 0.0

    # ---------- Parents (if requested) ----------
    if include_parents and parent_ids:
        parent_fields_full = list({
            *FIELD_MAP["Epic"], *FIELD_MAP["Feature"],
            *FIELD_MAP["User Story"], *FIELD_MAP["Task"], *FIELD_MAP["Bug"],
            "System.WorkItemType",
        })
        parents = await ado.get_workitems(parent_ids, parent_fields_full)
        prows = []
        for p in parents:
            f = p.get("fields", {}) or {}
            prows.append({
                "id": f.get("System.Id"),
                "title": f.get("System.Title"),
                "type": f.get("System.WorkItemType"),
                "state": f.get("System.State"),
                "area": f.get("System.AreaPath"),
                "iteration": f.get("System.IterationPath"),
            })
        result["parents"] = sorted(prows, key=lambda r: (r["type"], r["id"] or 0))

    return result
