# heuristics.py
import re,os
import httpx
from datetime import datetime, timezone
from collections import Counter
from typing import List, Optional

from tool_handlers import (
    # existing
    top_blockers_in_iteration,
    velocity_trend_by_team,
    commit_vs_completed_for_iteration,
    find_items_by_tag,
    # used by fast-paths
    list_iterations,
    assigned_work_items,
    stories_per_developer_in_iteration,
    list_work_items,
    find_items_by_description,   # <-- was missing before
    find_work_items_by_title,
    high_priority_stories,
    unassigned_high_priority_stories,
)

# ---------------- internal helpers ----------------


TAG_HINTS = [t.strip().lower() for t in os.getenv(
    "CHATBOT_TAG_HINTS",
    "blocked,backend,frontend,qa,design,security,accessibility,perf,performance"
).split(",") if t.strip()]

IMPLICIT_TAG_HINTS = os.getenv("CHATBOT_IMPLICIT_TAG_HINTS", "true").lower() == "true"
TAG_MAX = int(os.getenv("CHATBOT_TAG_MAX", "3"))

def _extract_iteration_from_raw(extract_iteration, q_raw, default=None):
    return extract_iteration(q_raw, default=default)


def _md_table(headers: List[str], rows: List[dict]) -> str:
    if not rows:
        return "_No results._"
    head = "| " + " | ".join(headers) + " |"
    sep  = "| " + " | ".join(["---"] * len(headers)) + " |"
    body = "\n".join("| " + " | ".join(str(r.get(h, "")) for h in headers) + " |" for r in rows)
    return "\n".join([head, sep, body])

def _quoted_or_after(word: str, q: str) -> Optional[str]:
    # matches: description of "X", description: 'X', desc "X"
    m = re.search(rf"{word}\s*(?:of|for|:)?\s*['\"]([^'\"]+)['\"]", q, re.I)
    return m.group(1).strip() if m else None

def _id_after(word: str, q: str) -> Optional[int]:
    # matches: description of #12345, desc 12345
    m = re.search(rf"{word}\s*(?:of|for)?\s*#?(\d+)\b", q, re.I)
    return int(m.group(1)) if m else None

def _extract_team_like(q_norm: str) -> Optional[str]:
    import re
    s = " " + (q_norm or "") + " "

    def _looks_like_timebox(txt: str) -> bool:
        # anything that mentions sprint/iteration/release is NOT a team
        return bool(re.search(r"\b(?:sprint|iteration|release)\b", txt, re.I))

    # Try explicit forms first
    patterns = [
        # under <area> / under "<area>" [/ team]
        r"\bunder\s*(?:the\s+)?(['\"]?)([A-Za-z0-9 _\\/-]+?)\1(?:\s+team\b)?(?=[\s,?.;]|$)",
        # for the <area> team / for <area> team
        r"\bfor\s*(?:the\s+)?(['\"]?)([A-Za-z0-9 _\\/-]+?)\1\s+team\b",
        # for <area>   (no trailing 'team')
        r"\bfor\s*(?:the\s+)?(['\"]?)([A-Za-z0-9 _\\/-]+?)\1(?=\s+(?:in|under|across|over|through|during|within|on|team|area)\b|[?,.;]|$)",
        # in the <area> team
        r"\bin\s*(?:the\s+)?(['\"]?)([A-Za-z0-9 _\\/-]+?)\1\s+team\b",
    ]

    val = None
    for pat in patterns:
        m = re.search(pat, s, re.I)
        if not m:
            continue
        cand = (m.group(2) or "").strip()
        cand = re.sub(r"\s+(?:team|area)\b", "", cand, flags=re.I).strip()
        if cand and not _looks_like_timebox(cand):
            val = cand
            break

    # Fallback: “… <area> team …” / “team <area>”
    if not val:
        m = re.search(r"\b(['\"]?)([A-Za-z0-9 _\\/-]{2,60})\1\s+team\b", s, re.I)
        if m:
            cand = (m.group(2) or "").strip()
            if cand and not _looks_like_timebox(cand):
                val = cand
        elif not val:
            m = re.search(r"\bteam\s+(['\"]?)([A-Za-z0-9 _\\/-]{2,60})\1\b", s, re.I)
            if m:
                cand = (m.group(2) or "").strip()
                if cand and not _looks_like_timebox(cand):
                    val = cand

    if not val:
        return None

    # Final cleanup
    val = re.split(r"\s+(?:in|for|under|across|over|through|during|within|on)\b", val, 1)[0]
    val = val.strip(" '\"")
    val = re.sub(r"\s{2,}", " ", val)

    # Last guard: if result still looks like a timebox, drop it
    if _looks_like_timebox(val):
        return None

    return val or None



def _parse_dt(dt: Optional[str]):
    if not dt:
        return None
    try:
        if "T" not in dt:
            return datetime.fromisoformat(dt).replace(tzinfo=timezone.utc)
        return datetime.fromisoformat(dt.replace("Z", "+00:00"))
    except Exception:
        return None


async def _guess_current_iteration_path() -> Optional[str]:
    """Pick the current sprint by dates; else nearest sprint (past, then future)."""
    iters = await list_iterations(iteration_prefix=None, include_dates=True)
    if not isinstance(iters, list) or not iters:
        return None
    now = datetime.now(timezone.utc)

    current = None
    before, after = [], []
    for it in iters:
        s = _parse_dt(it.get("start")); f = _parse_dt(it.get("finish"))
        if s and f and s <= now <= f:
            current = it; break
        if s and s <= now: before.append((s, it))
        elif s:           after.append((s, it))
    if current:            return current.get("path") or current.get("name")
    if before:             return sorted(before, key=lambda x: x[0])[-1][1].get("path") or before[-1][1].get("name")
    if after:              return sorted(after, key=lambda x: x[0])[0][1].get("path") or after[0][1].get("name")
    return None

# ---------------- existing heuristics ----------------

async def try_tag_query(q_raw: str, q_norm: str):
    # gather tags (explicit syntax first)
    tags: List[str] = []

    # tag "security", tagged as 'security'
    for m in re.finditer(r"(?:\btagged\s+as\b|\btagged\b|\btag\b)\s*(?:'([^']+)'|\"([^\"]+)\")", q_norm, re.I):
        t = m.group(1) or m.group(2)
        if t:
            tags.append(t.strip())

    # tag security
    for m in re.finditer(r"(?:\bwith\s+tag\b|\btagged\s+as\b|\btagged\b|\btag\b)\s+([a-z0-9][\w\-]+)", q_norm, re.I):
        tags.append((m.group(1) or "").strip())

    # #security
    for m in re.finditer(r"#([a-z0-9][\w\-]+)", q_norm, re.I):
        tags.append((m.group(1) or "").strip())

    # implicit hints (optional & configurable)
    if IMPLICIT_TAG_HINTS:
        for a in TAG_HINTS:
            if re.search(rf"\b{re.escape(a)}\b", q_norm, re.I):
                tags.append(a)

    # de-dupe (case-insensitive), cap by TAG_MAX
    seen_ci = set()
    dedup: List[str] = []
    for t in tags:
        key = t.lower()
        if key not in seen_ci:
            seen_ci.add(key)
            dedup.append(t)
        if len(dedup) >= TAG_MAX:
            break

    if not dedup:
        return None

    # Optional iteration hint: “in Sprint X” or “in current/this sprint”
    iteration_hint = None
    if re.search(r"\bin\s+(sprint\s*\d+|release\s*\d+\s*\\\s*sprint\s*\d+)\b", q_norm, re.I):
        from utils import extract_iteration
        iteration_hint = extract_iteration(q_raw, default=None)
    elif re.search(r"\b(current|this)\s+sprint\b", q_norm, re.I):
        iteration_hint = await _guess_current_iteration_path()

    from utils import render_multi_tag_results
    tag_to_rows = {}
    for t in dedup:
        rows = await find_items_by_tag(tag=t, iteration=iteration_hint)
        tag_to_rows[t] = rows or []
    return render_multi_tag_results(tag_to_rows, iteration_hint)

async def try_blockers_by_team(q_raw, q_norm, ado_base, project, headers, fmt_blockers_md):
    if not (("blocker" in q_norm or "blocked" in q_norm) and ("by team" in q_norm or "per team" in q_norm)):
        return None
    from utils import extract_iteration
    it_hint = extract_iteration(q_raw, default=None) or (await _guess_current_iteration_path())
    rows = await top_blockers_in_iteration(iteration=it_hint, ado_base=ado_base, project=project, headers=headers)
    leaf = it_hint.split("\\")[-1] if "\\" in it_hint else it_hint.title()
    return fmt_blockers_md(leaf, rows)

async def try_velocity_trend(q_raw, q_norm):
    if not (("velocity" in q_norm and "trend" in q_norm) and (
        "across sprints" in q_norm or "across all sprints" in q_norm or "across sprint" in q_norm
    )):
        return None

    team_tokens = []
    m_team = re.search(r"(?:for the|for)\s+([a-z0-9 _\\/-]+?)\s+(?:team|across|over|through)", q_norm)
    if m_team:
        team_tokens = [m_team.group(1).strip()]

    rows = await velocity_trend_by_team(iteration_prefix=None, last_n=0, teams=team_tokens or None)
    if not rows:
        return "No completed story points found across sprints."

    agg = {}
    for r in rows:
        if team_tokens and not any(tok in r["team"].lower() for tok in team_tokens):
            continue
        it = r.get("iteration") or ""
        agg[it] = agg.get(it, 0) + (r.get("velocity_sp") or 0)

    if not agg:
        return "No completed story points found for the requested team across sprints."

    def _iter_sort_key(x: str):
        import re as _re
        num = _re.sub(r"[^0-9]", "", x)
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
    it_hint = extract_iteration(q_raw, default=None) or (await _guess_current_iteration_path())
    rows = await commit_vs_completed_for_iteration(iteration=it_hint)
    if not isinstance(rows, list) or not rows:
        return f"No data found for {it_hint}."
    leaf = it_hint.split("\\")[-1] if "\\" in it_hint else it_hint.title()
    return fmt_status_md(leaf, rows)

# ---------------- NEW: description fast-paths ----------------

async def try_description_of_single(q_raw: str, q_norm: str):
    if "description" not in q_norm and "desc" not in q_norm:
        return None

    # Title path first
    title = _quoted_or_after("description", q_raw) or _quoted_or_after("desc", q_raw)
    if title:
        try:
            from tool_handlers import work_item_description_by_title
        except Exception:
            return None
        res = await work_item_description_by_title(title=title)
        if isinstance(res, str):
            return res.strip() or "_No description._"
        if isinstance(res, dict):
            desc = (res.get("description") or "").strip()
            if not desc:
                return "_No description._"
            t = res.get("title"); wid = res.get("id")
            header = f"**{t}** (#{wid})\n\n" if (t or wid) else ""
            footer = ""
            if res.get("truncated"):
                mc = res.get("max_chars")
                footer = f"\n\n_…truncated to {mc} chars._" if mc else "\n\n_…truncated._"
            return header + desc + footer
        return None

    # ID path
    wid = _id_after("description", q_raw) or _id_after("desc", q_raw)
    if wid:
        try:
            from tool_handlers import work_item_description_by_id
        except Exception:
            return None
        res = await work_item_description_by_id(id=wid)
        if isinstance(res, str):
            return res.strip() or "_No description._"
        if isinstance(res, dict):
            desc = (res.get("description") or "").strip()
            if not desc:
                return "_No description._"
            t = res.get("title"); wid = res.get("id")
            header = f"**{t}** (#{wid})\n\n" if (t or wid) else ""
            footer = ""
            if res.get("truncated"):
                mc = res.get("max_chars")
                footer = f"\n\n_…truncated to {mc} chars._" if mc else "\n\n_…truncated._"
            return header + desc + footer
        return None

    return None

def _norm_title(t: str) -> str:
    """Make titles comparable: case-insensitive, collapse spaces, unify dashes, singularize 'stories'."""
    t = (t or "").strip().lower()
    t = t.replace("–", "-").replace("—", "-")
    t = re.sub(r"\s+", " ", t)              # collapse whitespace
    t = re.sub(r"\bstories\b", "story", t)  # very light singularization
    return t

async def try_status_by_title_or_id(q_raw: str, q_norm: str):
    """
    Fast-path for 'status/info/details of/about <title or #id>'.
    Works with:
      - status of Checkout revamp feature
      - tell me info about Test story for velocity issue
      - status of #7 / status #7
      - status of "Exact Title"
    """
    if not re.search(r"\b(status|state|tell me about|details?\s+of|info(?:rmation)?\s+about)\b", q_norm, re.I):
        return None

    # ---------- 1) Prefer explicit numeric ID ----------
    m_id = re.search(r"\b#?(\d{1,8})\b", q_raw)
    if m_id:
        wid = int(m_id.group(1))

        # Try rich Feature/Epic status first
        try:
            from tool_handlers import feature_or_epic_status
            res = await feature_or_epic_status(
                work_item_id=wid, include_children=True, include_parents=True
            )
            if isinstance(res, dict) and res.get("type") in ("Feature", "Epic"):
                from utils import format_feature_status_md
                return format_feature_status_md(res)
        except Exception:
            pass  # fall through to simple row lookup

        # Generic row by ID via WIQL
        from tool_handlers import wiql_query
        wiql = (
            "SELECT [System.Id],[System.WorkItemType],[System.Title],[System.State],"
            " [System.AssignedTo],[System.AreaPath],[System.IterationPath],[System.ChangedDate] "
            "FROM WorkItems WHERE [System.Id] = " + str(wid)
        )
        rows = await wiql_query(wiql=wiql)
        if rows:
            r = rows[0]
            return (f"**{r.get('title','')}** (#{r.get('id','')} · {r.get('type','')})\n\n"
                    f"_State_: {r.get('state','—')} · _Assignee_: {(r.get('assignee') or '—')} · "
                    f"_Iteration_: {r.get('iteration','—')} · _Area_: {r.get('area','—')}")
        return f"No work item found with ID **#{wid}**."

    # ---------- 2) Title paths ----------
    # (a) Quoted title stays literal
    m_quoted = re.search(r"['\"]([^'\"]+)['\"]", q_raw)
    if m_quoted:
        title_like = m_quoted.group(1).strip()
        type_hint = "feature" if re.search(r"\b(feature|epic)\b", q_norm, re.I) else None
    else:
        # (b) Unquoted: capture title before an optional type word
        m_unquoted = (re.search(
            r"\b(?:status|state|info(?:rmation)?|details?)\s+(?:of|about)\s+(.+?)\s+"
            r"(feature|epic|issue|story|bug|task)\b", q_raw, re.I
        ) or re.search(
            r"\b(?:status|state)\s+(?:of\s+)?(.+?)\s+(feature|epic|issue|story|bug|task)\b",
            q_raw, re.I
        ))
        if m_unquoted:
            title_like = m_unquoted.group(1).strip(" '\"")
            type_hint  = (m_unquoted.group(2) or "").lower()
        else:
            # (c) Very loose: take words after 'status of/about' up to punctuation
            m_loose = re.search(
                r"\b(?:status|state|info(?:rmation)?|details?)\s+(?:of|about)\s+([A-Za-z0-9 _./\\-]{2,80})",
                q_raw, re.I
            )
            title_like = m_loose.group(1).strip(" '\"") if m_loose else None
            type_hint = None

    if not title_like:
        return None  # let the LLM path handle it

    # If explicitly Feature/Epic → rich renderer
    if type_hint in ("feature", "epic") or re.search(r"\b(feature|epic)\b", q_norm, re.I):
        from tool_handlers import feature_or_epic_status_by_title
        res = await feature_or_epic_status_by_title(
            title=title_like, include_children=True, include_parents=True
        )
        if isinstance(res, dict):
            from utils import format_feature_status_md
            return format_feature_status_md(res)
        return f"No Feature/Epic found with a title like **{title_like}**."

    # Otherwise: generic title lookup (Issue/Task/Bug/etc.)
    from tool_handlers import find_work_items_by_title
    rows = await find_work_items_by_title(title=title_like)
    rows = rows or []
    if not rows:
        return f"No work item found with a title like **{title_like}**."

    # --- NEW: prefer a type hint (issue/story/task/bug) when there are multiple matches
    # Try to derive a type hint if we didn't capture one in the unquoted patterns
    if not type_hint:
        if re.search(r"\b(user\s*story|story|issue|pbi|requirement)\b", q_norm, re.I):
            type_hint = "issue"
        elif re.search(r"\b(bug|defect)\b", q_norm, re.I):
            type_hint = "bug"
        elif re.search(r"\btask\b", q_norm, re.I):
            type_hint = "task"

    def _norm_type_hint(th: Optional[str]) -> Optional[str]:
        if not th:
            return None
        th = th.lower()
        if th in ("issue", "story", "user story", "pbi", "requirement"):
            return "Issue"
        if th in ("bug", "defect"):
            return "Bug"
        if th == "task":
            return "Task"
        return None

    norm_hint = _norm_type_hint(type_hint)
    if norm_hint:
        pref = [r for r in rows if (r.get("type") or "").lower() == norm_hint.lower()]
        if len(pref) == 1:
            r = pref[0]
            return (f"**{r.get('title','')}** (#{r.get('id','')} · {r.get('type','')})\n\n"
                    f"_State_: {r.get('state','—')} · _Assignee_: {(r.get('assignee') or '—')} · "
                    f"_Iteration_: {r.get('iteration','—')} · _Area_: {r.get('area','—')}")
        if pref:
            rows = pref  # narrow the candidate list if multiple remain

    # --- NEW: prefer an exact title match (case-insensitive)
    exact = [r for r in rows if _norm_title(r.get("title", "")) == _norm_title(title_like)]

    if len(exact) == 1:
        r = exact[0]
        return (f"**{r.get('title','')}** (#{r.get('id','')} · {r.get('type','')})\n\n"
                f"_State_: {r.get('state','—')} · _Assignee_: {(r.get('assignee') or '—')} · "
                f"_Iteration_: {r.get('iteration','—')} · _Area_: {r.get('area','—')}")

    # Single remaining row after filters
    if len(rows) == 1:
        r = rows[0]
        return (f"**{r.get('title','')}** (#{r.get('id','')} · {r.get('type','')})\n\n"
                f"_State_: {r.get('state','—')} · _Assignee_: {(r.get('assignee') or '—')} · "
                f"_Iteration_: {r.get('iteration','—')} · _Area_: {r.get('area','—')}")

    # Disambiguate a few matches
    def _tbl(headers, rows_):
        lines = ["| " + " | ".join(headers) + " |",
                 "| " + " | ".join(["---"] * len(headers)) + " |"]
        for rr in rows_:
            lines.append("| " + " | ".join(str(rr.get(h, "")) for h in headers) + " |")
        return "\n".join(lines)

    headers = ["ID", "Type", "Title", "State", "Assignee", "Iteration"]
    tbl_rows = [{
        "ID": r.get("id",""), "Type": r.get("type",""), "Title": r.get("title",""),
        "State": r.get("state",""), "Assignee": (r.get("assignee") or "—"),
        "Iteration": r.get("iteration","")
    } for r in rows[:8]]

    return "**Did you mean one of these?**\n\n" + _tbl(headers, tbl_rows)


async def try_items_with_or_without_description(q_raw: str, q_norm: str):
    # Normalize unicode hyphens and work with a normalized copy
    norm = (
        q_norm
        .replace("–", "-")
        .replace("—", "-")
        .replace("-", "-")
    )

    if "description" not in norm and "desc" not in norm:
        return None

    want_has  = any(p in norm for p in [
        "with description", "has description", "have a description",
        "non empty description", "non-empty description", "nonempty description",
        "filled description"
    ])
    want_none = any(p in norm for p in [
        "missing description", "no description", "without description",
        "empty description", "blank description"
    ])
    if not (want_has or want_none):
        return None

    from utils import extract_iteration
    it = extract_iteration(q_raw, default=None)
    team = _extract_team_like(norm)

    include_closed = any(p in norm for p in [
        "include done", "including done", "with done",
        "include closed", "including closed", "with closed",
        "include resolved", "including resolved",
        "include completed", "including completed", "with completed",
        "include finished", "including finished", "with finished",
        "all items", "show all items", "everything", "all states", "regardless of state"
    ]) or (" all " in f" {norm} ")

    try:
        res = await list_work_items(
            team=team, iteration=it, limit=50,
            has_description=True if want_has else None,
            missing_description=True if want_none else None,
            snippet_chars=120,
            include_closed=True if include_closed else False,
        )
    except TypeError:
        res = await list_work_items(
            team=team, iteration=it, limit=50,
            has_description=True if want_has else None,
            missing_description=True if want_none else None,
            snippet_chars=120,
        )

    if not isinstance(res, dict):
        return None
    items = res.get("items") or []
    if not items:
        scope = []
        if team: scope.append(f"team **{team}**")
        if it:   scope.append(f"**{it}**")
        where = (" in " + ", ".join(scope)) if scope else ""
        note = " (open items only)" if not include_closed else ""
        return f"_No items found{where}{note}._"

    headers = ["id","type","title","snippet","state","assignee","area","iteration","changed"]
    rows = [{
        "id": r.get("id",""),
        "type": r.get("type",""),
        "title": r.get("title",""),
        "snippet": r.get("snippet",""),
        "state": r.get("state",""),
        "assignee": r.get("assignee",""),
        "area": r.get("area",""),
        "iteration": r.get("iteration",""),
        "changed": r.get("changed",""),
    } for r in items]
    prefix = "**Items with descriptions**" if want_has else "**Items missing descriptions**"
    return f"{prefix}\n\n" + _md_table(headers, rows)

async def try_search_in_description(q_raw: str, q_norm: str):
    if "description" not in q_norm and "desc" not in q_norm:
        return None

    m = re.search(
        r"(?:description\s+(?:contains|has|including|like)|in\s+the\s+description|search\s+description\s+for)\s+(?:['\"]([^'\"]+)['\"]|([^\n,]+))",
        q_raw,
        re.I
    )
    if not m:
        return None
    text = (m.group(1) or m.group(2) or "").strip()
    if not text:
        return None

    from utils import extract_iteration
    it = extract_iteration(q_raw, default=None)
    team = _extract_team_like(q_norm)

    rows = await find_items_by_description(text=text, iteration=it, team=team, limit=50)
    rows = rows or []

    if not rows:
        scope = []
        if team: scope.append(f"team **{team}**")
        if it:   scope.append(f"**{it}**")
        where = (" in " + ", ".join(scope)) if scope else ""
        return f"_No matches for **{text}**{where}._"

    headers = ["ID","Type","Title","Snippet","State","Assignee","Area","Iteration"]
    out_rows = [{
        "ID": r.get("id",""),
        "Type": r.get("type",""),
        "Title": r.get("title",""),
        "Snippet": r.get("snippet",""),
        "State": r.get("state",""),
        "Assignee": r.get("assignee",""),
        "Area": r.get("area",""),
        "Iteration": r.get("iteration",""),
    } for r in rows]
    return f"**Matches in Description for _{text}_**\n\n" + _md_table(headers, out_rows)

# ---------------- NEW: developers fast-path ----------------
# ---------------- NEW: priority fast-paths ----------------

def _has_high_priority_words(q: str) -> bool:
    # "high priority", "priority 1/2", "p1/p2" etc.
    return bool(
        re.search(r"\bhigh\s*priority\b", q, re.I)
        or re.search(r"\bpriority\s*[12]\b", q, re.I)
        or re.search(r"\bp[12]\b", q, re.I)
    )

def _mentions_story_like(q: str) -> bool:
    return bool(
        re.search(r"\b(user\s*stories?|stories|story|issues?)\b", q, re.I)
        or re.search(r"\bpbi\b", q, re.I)
        or re.search(r"\brequirements?\b", q, re.I)
    )

async def try_unassigned_high_priority_stories(q_raw: str, q_norm: str):
    """
    e.g.:
      - unassigned high priority stories
      - high priority stories without assignee
      - show unassigned P1 issues under Payments
      - high priority user stories (unassigned) this sprint
    """
    if not (_has_high_priority_words(q_norm) and _mentions_story_like(q_norm)):
        return None
    if not re.search(r"\b(unassigned|no\s+owner|without\s+assignee)\b", q_norm, re.I):
        return None

    # Optional scoping
    team = _extract_team_like(q_norm)                # mapped to area prefix by the tool
    from utils import extract_iteration
    it = extract_iteration(q_raw, default=None)
    if not it and re.search(r"\b(current|this)\s+sprint\b", q_norm, re.I):
        it = await _guess_current_iteration_path()

    rows = await unassigned_high_priority_stories(iteration=it, area_prefix=team)
    rows = rows or []
    if not rows:
        where = []
        if team: where.append(f"team **{team}**")
        if it:   where.append(f"**{it}**")
        return "_No unassigned high-priority stories{}._".format(" in " + ", ".join(where) if where else "")

    headers = ["id","title","state","priority","area","iteration"]
    out_rows = [{
        "id": r.get("id",""),
        "title": r.get("title",""),
        "state": r.get("state",""),
        "priority": r.get("priority",""),
        "area": r.get("area",""),
        "iteration": r.get("iteration",""),
    } for r in rows]
    return "**Unassigned high-priority stories**\n\n" + _md_table(headers, out_rows)

async def try_high_priority_stories(q_raw: str, q_norm: str):
    """
    e.g.:
      - high priority stories
      - list P1/P2 issues for Payments
      - high priority user stories in Sprint 3
    """
    if not (_has_high_priority_words(q_norm) and _mentions_story_like(q_norm)):
        return None
    if re.search(r"\b(unassigned|no\s+owner|without\s+assignee)\b", q_norm, re.I):
        return None  # let the unassigned handler take it

    team = _extract_team_like(q_norm)
    from utils import extract_iteration
    it = extract_iteration(q_raw, default=None)
    if not it and re.search(r"\b(current|this)\s+sprint\b", q_norm, re.I):
        it = await _guess_current_iteration_path()

    rows = await high_priority_stories(iteration=it, area_prefix=team, assignee=None)
    rows = rows or []
    if not rows:
        where = []
        if team: where.append(f"team **{team}**")
        if it:   where.append(f"**{it}**")
        return "_No high-priority stories{}._".format(" in " + ", ".join(where) if where else "")

    # Note: this tool may not return 'priority' field; keep the table simple
    headers = ["id","title","state","assignee","area","iteration"]
    out_rows = [{
        "id": r.get("id",""),
        "title": r.get("title",""),
        "state": r.get("state",""),
        "assignee": r.get("assignee","") or "Unassigned",
        "area": r.get("area",""),
        "iteration": r.get("iteration",""),
    } for r in rows]
    return "**High-priority stories**\n\n" + _md_table(headers, out_rows)



async def try_assignee_of_title(q_raw: str, q_norm: str):
    """
    Handles queries like:
      • 'who is assigned to <title>'
      • 'who owns <title>' / 'owner of <title>'
      • 'does <title> have a developer/assignee/owner'
    Uses title search and returns assignee(s) in a small table.
    """
    # patterns that capture the title
    m = (
        re.search(r"\bwho\s+(?:is\s+)?assigned\s+to\s+([^\n?]+)", q_norm, re.I)
        or re.search(r"\bassignee\s+of\s+([^\n?]+)", q_norm, re.I)
        or re.search(r"\bowner\s+of\s+([^\n?]+)", q_norm, re.I)
        or re.search(r"\bwho\s+owns\s+([^\n?]+)", q_norm, re.I)
        or re.search(r"\bdoes\s+([^\n?]+?)\s+have\s+(?:a|an)?\s*(?:developer|assignee|owner)\b", q_norm, re.I)
    )
    if not m:
        return None

    title_like = m.group(1).strip(" ?'\"").strip()
    if not title_like:
        return None

    rows = await find_work_items_by_title(title=title_like)
    rows = rows or []

    if not rows:
        return f"No work items for **{title_like}**."

    # Prefer a compact table showing who is assigned
    headers = ["ID", "Type", "Title", "Assignee", "State", "Iteration"]
    table_rows = [{
        "ID": r.get("id", ""),
        "Type": r.get("type", ""),
        "Title": r.get("title", ""),
        "Assignee": r.get("assignee", "") or "Unassigned",
        "State": r.get("state", ""),
        "Iteration": r.get("iteration", ""),
    } for r in rows]

    # Nice single-line answer if it's an exact single hit
    if len(rows) == 1:
        assignee = table_rows[0]["Assignee"]
        return f"**Assignee:** {assignee}\n\n" + _md_table(headers, table_rows)

    return "**Matching items (by title)**\n\n" + _md_table(headers, table_rows)




async def try_developer_count(q_raw: str, q_norm: str):
    """
    Lists developers (unique assignees) and counts.
    DEFAULT: project-wide unless the user explicitly scopes to a sprint.
    """
    norm = q_norm.strip()

    has_role = re.search(r"\b(developers?|devs?|engineers?)\b", norm, re.I)
    intent   = re.search(r"\b(how\s+many|list|show|who|name|get|give|tell|all)\b", norm, re.I)
    if not (has_role and intent):
        return None

    # Optional team scope
    team = _extract_team_like(norm)

    # Scope: project-wide by default; only use an iteration if user explicitly asks
    explicit_sprint = (
        re.search(r"\b(current|this)\s+sprint\b", norm, re.I) or
        re.search(r"\b(sprint|iteration)\s*\d+\b", norm, re.I) or
        re.search(r"\brelease\s*\d+\s*\\\s*sprint\s*\d+\b", norm, re.I)
    )
    from utils import extract_iteration
    it = None
    if explicit_sprint:
        it = extract_iteration(q_raw, default=None) or (await _guess_current_iteration_path())

    # Count unique assignees on any Issue/Task/Bug (include Done so we don't miss people)
    names: List[str] = []
    counts: Counter[str] = Counter()

    try:
        try:
            res = await list_work_items(team=team, iteration=it, limit=1000, include_closed=True)
        except TypeError:
            res = await list_work_items(team=team, iteration=it, limit=1000)
        if isinstance(res, dict):
            for row in (res.get("items") or []):
                a = (row.get("assignee") or "").strip()
                if a:
                    names.append(a)
                    counts[a] += 1
        else:
            raise RuntimeError("Unexpected list_work_items payload")
    except Exception:
        rows = await stories_per_developer_in_iteration(iteration=(it or ""), team=team)
        for r in (rows or []):
            a = (r.get("assignee") or "").strip()
            if a:
                names.append(a); counts[a] += int(r.get("stories") or 0)

    # Unique names, case-insensitive
    uniq, seen = [], set()
    for a in sorted(names, key=str.casefold):
        k = a.casefold()
        if k not in seen:
            seen.add(k)
            uniq.append(a)

    scope_txt = "project-wide" if it is None else (it.split("\\")[-1])
    if team:
        scope_txt += f" · {team}"
    count = len(uniq)
    hdr = f"**Developers in _{scope_txt}_: {count}**"

    if count == 0:
        return f"{hdr}\n\n_No assignees found in scope._"

    names_line = ", ".join(uniq)
    table_rows = [{"Assignee": a, "Items": counts[a]} for a in uniq]
    table = _md_table(["Assignee", "Items"], table_rows)
    note = "\n\n_Note: counted unique assignees on any Issue/Task/Bug in scope (including Done)._"

    return f"{hdr}\n\n**Names:** {names_line}\n\n{table}{note}"


# ---------------- NEW: "what items are assigned to <person>" fast-path ----------------

async def try_assigned_items_to_person(q_raw: str, q_norm: str):
    """
    Handles: 'what items are assigned to AdhamKhedr' / 'items assigned to me'.
    If the user does NOT specify a sprint, we return items across ALL iterations.
    Only use the current sprint when they explicitly say 'current/this sprint'.
    Also infers include_types (Issue/Task/Bug/Feature/Epic) from the user's wording.
    """
    norm = " " + q_norm + " "

    m = (
        re.search(r"\b(items|work\s*items|stories|issues|tasks|bugs)?\s*are\s*assigned\s*to\s+([^\n,?]+)", norm, re.I)
        or re.search(r"\b(?:show|list|what|name)\s+(?:items|work\s*items|stories|issues|tasks|bugs)?\s*(?:assigned\s*to|for)\s+([^\n,?]+)", norm, re.I)
        or re.search(r"\bassigned\s+to\s+([^\n,?]+)", norm, re.I)
    )
    assignee = None
    if m:
        assignee = (m.group(2) if m.lastindex and m.lastindex >= 2 else m.group(1)) or ""
        assignee = re.split(r"\s+in\s+sprint|\s+under\s+|[?]", assignee, maxsplit=1)[0].strip()
        assignee = assignee.strip("'\"")

    if not assignee and " to me " in norm:
        assignee = "me"
    if not assignee:
        return None

    from utils import extract_iteration, format_assigned_md
    it = extract_iteration(q_raw, default=None)
    if not it and re.search(r"\b(current|this)\s+sprint\b", q_norm, re.I):
        it = await _guess_current_iteration_path()

    kinds = []
    if re.search(r"\bissues?\b|\buser\s*stories?\b|\bstor(?:y|ies)\b|\bpbi\b|\brequirements?\b", q_norm, re.I):
        kinds.append("Issue")
    if re.search(r"\btasks?\b", q_norm, re.I):
        kinds.append("Task")
    if re.search(r"\bbugs?\b", q_norm, re.I):
        kinds.append("Bug")
    if re.search(r"\bfeatures?\b", q_norm, re.I):
        kinds.append("Feature")
    if re.search(r"\bepics?\b", q_norm, re.I):
        kinds.append("Epic")
    include_types = list(dict.fromkeys(kinds)) or None

    try:
        rows = await assigned_work_items(iteration=it, assignee=assignee, include_types=include_types)
    except httpx.HTTPStatusError as e:
        return f"ADO error {e.response.status_code}: {e.response.text}"
    except Exception as e:
        return f"Failed to fetch assigned items: {e}"

    noun = "work item"
    if include_types and len(include_types) == 1:
        noun = {"Issue": "story", "Task": "task", "Bug": "bug", "Feature": "feature", "Epic": "epic"}.get(include_types[0], "work item")

    # NEW: handle dict error payloads gracefully
    if isinstance(rows, dict):
        err = rows.get("error")
        if err:
            return f"Failed to fetch assigned items: {err}"
        items = rows.get("items")
        if isinstance(items, list):
            return format_assigned_md(items, assignee, it, noun)
        return f"No {noun}s for **{assignee}**" + (f" in _{it}_." if it else ".")

    if isinstance(rows, list):
        return format_assigned_md(rows, assignee, it, noun)

    return f"No {noun}s for **{assignee}**" + (f" in _{it}_." if it else ".")
