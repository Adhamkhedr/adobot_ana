# streamlit_app.py — Deluxe UI for ADO ChatBot
import os, re, time, json, textwrap
from typing import List, Dict, Tuple, Optional

import requests
import streamlit as st
import pandas as pd

# =======================
# Config
# =======================
DEFAULT_API_BASE = os.getenv("API_BASE", "http://localhost:8000")

SAMPLE_QUESTIONS = {
    "Velocity & Progress": [
        "What is the current velocity in Sprint 1 for each team?",
        "How many story points have been completed vs committed for Sprint 2?",
        "Show me the velocity trend across sprints",
    ],
    "Sprint & Feature Status": [
        "What is the current status of Sprint 1?",
        "When is feature Integrate PayPal SDK expected to be completed?",
        "Show blockers by team in Sprint 2",
    ],
    "Issues & Assignments": [
        "Show me all blocked issues",
        "Show me all issues tagged UI",
        "How many work items are assigned to Adhamkhedr in Sprint 1?",
    ],
    "Priorities": [
        "What are the high priority stories?",
        "Are there any unassigned high-priority stories?",
    ],
}
QUICK_PROMPTS = [
    "Show me all blocked issues",
    "What is the current status of Sprint 1?",
    "What are the high priority stories?",
    "Show me the velocity trend across sprints",
]
DEFAULT_SPRINTS = [f"Sprint {i}" for i in range(1, 11)]

# =======================
# Small helpers
# =======================
def api_get(base: str, path: str, timeout: float = 15.0) -> requests.Response:
    return requests.get(f"{base.rstrip('/')}{path}", timeout=timeout)

def api_post(base: str, path: str, payload: dict, timeout: float = 120.0) -> requests.Response:
    headers = {"Content-Type": "application/json"}
    return requests.post(f"{base.rstrip('/')}{path}", json=payload, headers=headers, timeout=timeout)

def ensure_session():
    st.session_state.setdefault("api_base", DEFAULT_API_BASE)
    st.session_state.setdefault("messages", [])  # [{"role":"user"/"assistant","content":str}]
    st.session_state.setdefault("last_latency_ms", None)
    st.session_state.setdefault("projects_count", None)
    st.session_state.setdefault("sprint_scope", None)
    st.session_state.setdefault("area_scope", "")
    st.session_state.setdefault("theme_accent", "#3B82F6")

def with_scope(question: str, sprint: Optional[str], area: Optional[str]) -> str:
    q = question.strip()
    if sprint and not re.search(r"\bsprint\s*\d+\b", q, flags=re.I):
        q += f" in {sprint}"
    if area and " under " not in q.lower():
        q += f" under {area}"
    return q

def parse_markdown_table(md: str) -> Optional[pd.DataFrame]:
    """
    Parse the first GitHub-style markdown table in md into a DataFrame.
    """
    lines = [ln.rstrip() for ln in md.splitlines()]
    # find table start (header row with | and a separator row with ---)
    for i in range(len(lines) - 1):
        if "|" in lines[i] and re.search(r"^\s*\|?[-:\s\|]+\|?\s*$", lines[i+1]):
            # collect contiguous table lines
            rows = []
            j = i
            while j < len(lines) and "|" in lines[j] and not lines[j].startswith("```"):
                if lines[j].strip():
                    rows.append(lines[j])
                j += 1
            if len(rows) >= 2:
                headers = [h.strip() for h in rows[0].strip("|").split("|")]
                data_rows = rows[2:]  # skip header + separator
                parsed = []
                for r in data_rows:
                    cells = [c.strip() for c in r.strip("|").split("|")]
                    # pad/truncate to headers
                    cells = (cells + [""] * len(headers))[:len(headers)]
                    parsed.append(cells)
                try:
                    df = pd.DataFrame(parsed, columns=headers)
                    return df
                except Exception:
                    return None
    return None

def parse_velocity_trend_markdown(md: str) -> List[Tuple[str, float]]:
    # specific helper for the velocity trend heuristic
    lines = md.splitlines()
    start_idx = None
    for i, line in enumerate(lines):
        if "|" in line and "Sprint" in line and "Velocity" in line:
            start_idx = i
            break
    if start_idx is None:
        return []
    table_lines = []
    for j in range(start_idx, len(lines)):
        L = lines[j].strip()
        if "|" in L and not L.startswith("```"):
            table_lines.append(L)
        else:
            if j > start_idx:
                break
    rows = []
    for k, line in enumerate(table_lines):
        if k <= 1:  # header & separator
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) < 2:
            continue
        sprint_label = parts[0]
        try:
            vel = float(re.sub(r"[^0-9.\-]", "", parts[1]) or 0)
        except Exception:
            vel = 0.0
        rows.append((sprint_label, vel))
    return rows

def nice_toast(text: str, icon: str = "✅"):
    try:
        st.toast(f"{icon} {text}")
    except Exception:
        st.info(text)

# =======================
# Page config & CSS
# =======================
st.set_page_config(page_title="ADO ChatBot", page_icon="🤖", layout="wide")
ensure_session()

# Minimal CSS polish (rounded chat bubbles + accent color)
st.markdown(f"""
<style>
:root {{
  --accent: {st.session_state.theme_accent};
}}
.stChatMessage {{
  border-radius: 14px;
  padding: 10px 14px;
  margin-bottom: 10px;
  border: 1px solid #ececec;
}}
[data-testid="stSidebar"] .stButton>button {{
  border-radius: 10px;
}}
.st-emotion-cache-1r6slb0 p, .stMarkdown p {{
  line-height: 1.4;
}}
a, .stMarkdown a {{ color: var(--accent) !important; }}
</style>
""", unsafe_allow_html=True)

# =======================
# Sidebar: settings & quick checks
# =======================
with st.sidebar:
    st.header("Settings ⚙️")
    st.session_state.api_base = st.text_input(
        "FastAPI base URL",
        value=st.session_state.api_base,
        help="Your FastAPI server (e.g., http://localhost:8000)"
    )

    c1, c2 = st.columns(2)
    with c1:
        if st.button("Health check", use_container_width=True):
            ok = False
            try:
                r = api_get(st.session_state.api_base, "/health")
                ok = r.ok and r.json().get("ok") is True
            except Exception:
                ok = False
            nice_toast("Backend healthy" if ok else "Backend not reachable", "🩺" if ok else "❌")

    with c2:
        if st.button("List projects", use_container_width=True):
            try:
                r = api_get(st.session_state.api_base, "/projects", timeout=30)
                if r.ok:
                    data = r.json()
                    count = len(data.get("value", [])) if isinstance(data, dict) else None
                    st.session_state.projects_count = count
                    with st.expander("Projects payload", expanded=False):
                        st.code(json.dumps(data, indent=2), language="json")
                else:
                    st.error(f"/projects failed: {r.status_code}\n\n{r.text[:300]}")
            except Exception as e:
                st.error(f"/projects error: {e}")

    st.divider()

    st.caption("Environment")
    st.write(f"API_BASE: `{st.session_state.api_base}`")
    if st.session_state.projects_count is not None:
        st.write(f"Projects: **{st.session_state.projects_count}**")

    st.divider()
    st.caption("Theme")
    st.session_state.theme_accent = st.color_picker("Accent", st.session_state.theme_accent)

# =======================
# Header & scope bar
# =======================
st.title("ADO ChatBot")
st.caption("Ask natural-language questions about your Azure DevOps Boards. The app calls `/chat` and renders markdown + insights.")

with st.container(border=True):
    c1, c2, c3 = st.columns([1, 2, 2])
    with c1:
        sprint_choice = st.selectbox("Sprint", ["(none)"] + DEFAULT_SPRINTS, index=0)
        sprint_final = None if sprint_choice == "(none)" else sprint_choice
    with c2:
        custom_sprint = st.text_input("Custom sprint (overrides)", placeholder="e.g., Release 1\\Sprint 2")
        if custom_sprint.strip():
            sprint_final = custom_sprint.strip()
    with c3:
        area_path = st.text_input("Area path (optional)", placeholder="e.g., Chatbot\\Payments")
    st.session_state.sprint_scope = sprint_final
    st.session_state.area_scope = area_path

st.caption("Tip: If Sprint/Area is set here and missing in your prompt, the app will append “in Sprint X” / “under Area\\Path” automatically.")

# =======================
# Quick prompts
# =======================
st.subheader("Quick prompts")
cols = st.columns(len(QUICK_PROMPTS))
for i, q in enumerate(QUICK_PROMPTS):
    if cols[i].button(q, key=f"qp-{i}", use_container_width=True):
        scoped = with_scope(q, st.session_state.sprint_scope, st.session_state.area_scope)
        st.session_state.messages.append({"role": "user", "content": scoped})

with st.expander("Try sample questions"):
    tabs = st.tabs(list(SAMPLE_QUESTIONS.keys()))
    for (tab, group) in zip(tabs, SAMPLE_QUESTIONS.keys()):
        with tab:
            for q in SAMPLE_QUESTIONS[group]:
                if st.button(q, key=f"samp-{q}"):
                    scoped = with_scope(q, st.session_state.sprint_scope, st.session_state.area_scope)
                    st.session_state.messages.append({"role": "user", "content": scoped})

# =======================
# Conversation (chat bubbles)
# =======================
st.subheader("Conversation")

# replay messages
for m in st.session_state.messages:
    with st.chat_message("user" if m["role"] == "user" else "assistant"):
        # Render assistant content as markdown; user content as plain text for clarity
        if m["role"] == "assistant":
            st.markdown(m["content"])
            # auto-detect a table → show a DataFrame toggle
            df = parse_markdown_table(m["content"])
            if df is not None and not df.empty:
                with st.expander("View as table"):
                    st.dataframe(df, use_container_width=True)
                # velocity trend chart if recognizable
                vt = parse_velocity_trend_markdown(m["content"])
                if vt:
                    sprints, values = zip(*vt)
                    st.line_chart({"Velocity (SP)": list(values)}, x=list(sprints))
        else:
            st.write(m["content"])

# =======================
# Chat input
# =======================
prompt = st.chat_input("Ask about your ADO Boards…", key="chat_input")
if prompt:
    scoped = with_scope(prompt, st.session_state.sprint_scope, st.session_state.area_scope)
    st.session_state.messages.append({"role": "user", "content": scoped})

    t0 = time.time()
    with st.chat_message("assistant"):
        with st.spinner("Working on it…"):
            try:
                r = api_post(st.session_state.api_base, "/chat", {"user_message": scoped}, timeout=180)
                st.session_state.last_latency_ms = int((time.time() - t0) * 1000)
                if r.ok:
                    payload = r.json()
                    answer_md = payload.get("answer") or "(no answer)"
                    st.session_state.messages.append({"role": "assistant", "content": answer_md})
                    st.rerun()
                else:
                    err = f"Request failed: {r.status_code}\n\n```\n{r.text[:2000]}\n```"
                    st.session_state.messages.append({"role": "assistant", "content": err})
                    st.rerun()
            except Exception as e:
                st.session_state.last_latency_ms = None
                st.session_state.messages.append({"role": "assistant", "content": f"Error calling backend:\n\n```\n{e}\n```"})
                st.rerun()

# =======================
# Utilities
# =======================
st.divider()
c1, c2, c3, c4 = st.columns(4)
with c1:
    if st.button("Clear chat", use_container_width=True):
        st.session_state.messages = []
        st.session_state.last_latency_ms = None
        st.rerun()
with c2:
    if st.button("Download transcript", use_container_width=True):
        ts = int(time.time())
        lines = []
        for m in st.session_state.messages:
            role = m["role"].upper()
            lines.append(f"{role}:\n{m['content']}\n")
        st.download_button(
            "Save .txt",
            data="\n".join(lines),
            file_name=f"transcript_{ts}.txt",
            mime="text/plain",
            use_container_width=True,
        )
with c3:
    last = next((m for m in reversed(st.session_state.messages) if m["role"] == "assistant"), None)
    if st.button("Copy latest answer (show)", use_container_width=True):
        if last:
            st.code(last["content"])
        else:
            st.info("No assistant message yet.")
with c4:
    if st.session_state.last_latency_ms is not None:
        st.metric("Last response time", f"{st.session_state.last_latency_ms} ms")
    else:
        st.metric("Last response time", "—")
