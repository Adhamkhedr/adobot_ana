# streamlit_app.py — Minimal UI for ADO ChatBot (user cred input + single prompt)
import os, re, time, json, datetime as dt
from typing import List, Tuple, Optional

import requests
import streamlit as st
import pandas as pd

# =======================
# Config
# =======================
DEFAULT_API_BASE = os.getenv("API_BASE", "http://localhost:8000")

# =======================
# HTTP helpers
# =======================
def api_get(base: str, path: str, timeout: float = 15.0) -> requests.Response:
    return requests.get(f"{base.rstrip('/')}{path}", timeout=timeout)

def api_post(base: str, path: str, payload: dict, timeout: float = 120.0) -> requests.Response:
    headers = {"Content-Type": "application/json"}
    return requests.post(f"{base.rstrip('/')}{path}", json=payload, headers=headers, timeout=timeout)

# =======================
# Session defaults
# =======================
def ensure_session():
    st.session_state.setdefault("api_base", DEFAULT_API_BASE)
    # messages can include optional 'latency_ms' and 'ts'
    st.session_state.setdefault("messages", [])  # [{"role": "user"/"assistant", "content": str, "latency_ms": int|None, "ts": iso}]
    st.session_state.setdefault("last_latency_ms", None)
    # Per-user ADO credentials (kept only in this browser session)
    st.session_state.setdefault("ado_base", "")
    st.session_state.setdefault("ado_project", "")
    st.session_state.setdefault("ado_pat", "")

# =======================
# Markdown helpers
# =======================
def parse_markdown_table(md: str) -> Optional[pd.DataFrame]:
    """Parse the first GitHub-style markdown table in md into a DataFrame."""
    lines = [ln.rstrip() for ln in md.splitlines()]
    for i in range(len(lines) - 1):
        if "|" in lines[i] and re.search(r"^\s*\|?[-:\s\|]+\|?\s*$", lines[i + 1]):
            rows = []
            j = i
            while j < len(lines) and "|" in lines[j] and not lines[j].startswith("```"):
                if lines[j].strip():
                    rows.append(lines[j])
                j += 1
            if len(rows) >= 2:
                headers = [h.strip() for h in rows[0].strip("|").split("|")]
                body = rows[2:]
                parsed = []
                for r in body:
                    cells = [c.strip() for c in r.strip("|").split("|")]
                    cells = (cells + [""] * len(headers))[:len(headers)]
                    parsed.append(cells)
                try:
                    return pd.DataFrame(parsed, columns=headers)
                except Exception:
                    return None
    return None

def parse_velocity_trend_markdown(md: str) -> List[Tuple[str, float]]:
    """Detect a 'Sprint | Velocity' table and return (sprint, value) pairs for plotting."""
    lines = md.splitlines()
    start = None
    for i, line in enumerate(lines):
        if "|" in line and "Sprint" in line and "Velocity" in line:
            start = i
            break
    if start is None:
        return []
    table = []
    for j in range(start, len(lines)):
        L = lines[j].strip()
        if "|" in L and not L.startswith("```"):
            table.append(L)
        else:
            if j > start:
                break
    out = []
    for k, line in enumerate(table):
        if k <= 1:  # header + separator
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) < 2:
            continue
        sprint = parts[0]
        try:
            val = float(re.sub(r"[^0-9.\-]", "", parts[1]) or 0)
        except Exception:
            val = 0.0
        out.append((sprint, val))
    return out

# =======================
# UI setup
# =======================
st.set_page_config(page_title="ADO ChatBot", page_icon="🤖", layout="wide")
ensure_session()

# Subtle styling (role-colored bubbles + tiny latency badge)
st.markdown("""
<style>
/* tighten the main width a touch */
.block-container { padding-top: 1rem; }
/* chat bubbles */
.stChatMessage { border-radius: 14px; padding: 10px 14px; margin: 8px 0; border: 1px solid rgba(255,255,255,0.08); }
.stChatMessage[data-testid="stChatMessage-user"] { background: rgba(59,130,246,0.08); }
.stChatMessage[data-testid="stChatMessage-assistant"] { background: rgba(34,197,94,0.08); }
.stMarkdown p { line-height: 1.45; }
.latency-pill {
  display: inline-block; font-size: 12px; padding: 2px 8px; border-radius: 999px;
  border: 1px solid rgba(255,255,255,0.14); opacity: 0.85; margin-bottom: 6px;
}
.small-ts { font-size: 12px; opacity: 0.7; margin-left: 8px; }
.cred-ok { color: #16a34a; font-weight: 600; }
.cred-missing { color: #b91c1c; font-weight: 600; }
</style>
""", unsafe_allow_html=True)

# =======================
# Sidebar (API + ADO creds)
# =======================
with st.sidebar:
    st.header("Settings")
    st.session_state.api_base = st.text_input(
        "FastAPI base URL",
        value=st.session_state.api_base,
        help="Your FastAPI server (e.g., http://localhost:8000)"
    )

    st.divider()
    st.header("Your ADO credentials")

    st.session_state.ado_base = st.text_input(
        "Organization URL (ADO_BASE)",
        value=st.session_state.ado_base,
        placeholder="https://dev.azure.com/your-org",
        help="Your Azure DevOps organization URL.",
    )
    st.session_state.ado_project = st.text_input(
        "Project (ADO_PROJECT) — optional",
        value=st.session_state.ado_project,
        placeholder="e"
        ".g., Chatbot",
        help="Exact project name as it appears in ADO.",
    )
    st.session_state.ado_pat = st.text_input(
        "Personal Access Token (ADO_PAT)",
        value=st.session_state.ado_pat,
        type="password",
        help="Kept only in this browser session and sent to the FastAPI server with each request.",
    )

    cred_ok = bool(st.session_state.ado_base.strip() and st.session_state.ado_pat.strip())
    st.markdown(
        "Creds: " + (f"<span class='cred-ok'>✓ ready</span>" if cred_ok else f"<span class='cred-missing'>• missing</span>"),
        unsafe_allow_html=True,
    )

# =======================
# Main
# =======================
st.title("ADO ChatBot")
st.caption("Ask your Azure DevOps questions. We’ll use the credentials you entered in the sidebar for this session.")

# Show existing conversation (bubbles + per-reply latency for assistant)
for m in st.session_state.messages:
    avatar = "🧑‍💻" if m["role"] == "user" else "🤖"
    with st.chat_message(m["role"], avatar=avatar):
        # header row for assistant: latency + timestamp (if available)
        if m["role"] == "assistant":
            parts = []
            if m.get("latency_ms") is not None:
                parts.append(f"<span class='latency-pill'>⏱ {int(m['latency_ms'])} ms</span>")
            if m.get("ts"):
                ts = dt.datetime.fromisoformat(m["ts"]).strftime("%H:%M:%S")
                parts.append(f"<span class='small-ts'>{ts}</span>")
            if parts:
                st.markdown(" ".join(parts), unsafe_allow_html=True)
            st.markdown(m["content"])
            df = parse_markdown_table(m["content"])
            if df is not None and not df.empty:
                with st.expander("View as table"):
                    st.dataframe(df, use_container_width=True)
                vt = parse_velocity_trend_markdown(m["content"])
                if vt:
                    sprints, values = zip(*vt)
                    # ---- FIX: build a DataFrame and reference column names for x/y
                    chart_df = pd.DataFrame({
                        "Sprint": list(sprints),
                        "Velocity (SP)": [float(v) for v in values],
                    })
                    # Show the line chart using column names
                    st.line_chart(chart_df, x="Sprint", y="Velocity (SP)")
        else:
            # user
            st.write(m["content"])

# Single prompt input
prompt = st.chat_input("Type your question about ADO Boards…")
if prompt:
    if not st.session_state.ado_base.strip() or not st.session_state.ado_pat.strip():
        st.error("Please enter your ADO Organization URL and PAT in the sidebar before asking.")
    else:
        # show user bubble immediately
        st.session_state.messages.append({"role": "user", "content": prompt, "latency_ms": None, "ts": dt.datetime.utcnow().isoformat()})
        t0 = time.time()
        with st.chat_message("assistant", avatar="🤖"):
            with st.spinner("Working on it…"):
                try:
                    # Build history from previous turns (exclude the message just appended)
                    history = [
                        {"role": m["role"], "content": m["content"]}
                        for m in st.session_state.messages[:-1]  # exclude the current user message
                        if m["role"] in ("user", "assistant")
                    ]
                    payload = {
                        "user_message": prompt,
                        "ado_base": st.session_state.ado_base.strip(),
                        "ado_pat": st.session_state.ado_pat.strip(),
                        "ado_project": (st.session_state.ado_project.strip() or None),
                        "history": history,
                    }
                    r = api_post(st.session_state.api_base, "/chat", payload, timeout=180)
                    elapsed_ms = int((time.time() - t0) * 1000)
                    st.session_state.last_latency_ms = elapsed_ms
                    now_iso = dt.datetime.utcnow().isoformat()

                    if r.ok:
                        resp = r.json()
                        answer_md = resp.get("answer") or "(no answer)"
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": answer_md,
                            "latency_ms": elapsed_ms,
                            "ts": now_iso
                        })
                        st.rerun()
                    else:
                        err = f"Request failed: {r.status_code}\n\n```\n{r.text[:2000]}\n```"
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": err,
                            "latency_ms": elapsed_ms,
                            "ts": now_iso
                        })
                        st.rerun()
                except Exception as e:
                    elapsed_ms = int((time.time() - t0) * 1000)
                    st.session_state.last_latency_ms = None
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": f"Error calling backend:\n\n```\n{e}\n```",
                        "latency_ms": elapsed_ms,
                        "ts": dt.datetime.utcnow().isoformat()
                    })
                    st.rerun()

# Footer utilities
st.divider()
c1, c2, c3 = st.columns(3)
with c1:
    if st.button("Clear chat", use_container_width=True):
        st.session_state.messages = []
        st.session_state.last_latency_ms = None
        st.rerun()
with c2:
    last_ms = st.session_state.last_latency_ms
    st.metric("Last response time", f"{last_ms} ms" if last_ms is not None else "—")
with c3:
    if st.button("Download transcript", use_container_width=True):
        ts = int(time.time())
        lines = []
        for m in st.session_state.messages:
            role = m["role"].upper()
            when = m.get("ts", "")
            lat = f" ({m['latency_ms']} ms)" if m.get("latency_ms") is not None else ""
            lines.append(f"{role} {when}{lat}:\n{m['content']}\n")
        st.download_button(
            "Save .txt",
            data="\n".join(lines),
            file_name=f"transcript_{ts}.txt",
            mime="text/plain",
            use_container_width=True,
        )
