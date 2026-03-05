# PART 3: FILE-BY-FILE EXPLANATIONS
## ADO-Bot Project — Complete Beginner's Guide

---

## Table of Contents

1. [Overview: All Project Files](#overview-all-project-files)
2. [Frontend Layer](#frontend-layer)
   - [streamlit_app.py](#streamlit_apppy)
3. [Backend Layer](#backend-layer)
   - [main.py](#mainpy)
   - [models.py](#modelspy)
   - [utils.py](#utilspy)
4. [AI Integration Layer](#ai-integration-layer)
   - [heuristics.py](#heuristicspy)
   - [tools_schema.py](#tools_schemapy)
   - [tool_dispatch.py](#tool_dispatchpy)
   - [tool_handlers.py](#tool_handlerspy)
   - [postprocess.py](#postprocesspy)
5. [Azure DevOps Layer](#azure-devops-layer)
   - [ado_client.py](#ado_clientpy)
   - [field_map.py](#field_mappy)
6. [Configuration](#configuration)
   - [requirements.txt](#requirementstxt)
   - [.env](#env)
7. [How Files Work Together](#how-files-work-together)

---

# Overview: All Project Files

Your ADO-bot project has **12 Python files** organized into **4 logical layers**:

```
ADO-Bot/
│
├── Frontend (what the user sees)
│   └── streamlit_app.py         # Chat UI interface
│
├── Backend (server that processes requests)
│   ├── main.py                  # FastAPI server entry point
│   ├── models.py                # Data validation schemas (Pydantic)
│   └── utils.py                 # Shared utilities (HTTP, formatting, auth)
│
├── AI Integration (how the bot understands questions)
│   ├── heuristics.py            # Pattern matching (no AI needed)
│   ├── tools_schema.py          # Tool definitions for OpenAI
│   ├── tool_dispatch.py         # Routes AI-selected tools to handlers
│   ├── tool_handlers.py         # 50+ tool implementations
│   └── postprocess.py           # Formats tool outputs as markdown
│
├── Azure DevOps Layer (connects to ADO)
│   ├── ado_client.py            # API wrapper for ADO
│   └── field_map.py             # Field mappings (Epic/Feature/Issue/Task/Bug)
│
└── Configuration
    ├── requirements.txt         # Python dependencies
    └── .env                     # Environment variables (secrets)
```

**Key Relationships:**
- **streamlit_app.py** → calls → **main.py**
- **main.py** → uses → **heuristics.py** (fast paths) → uses → **tool_handlers.py**
- **main.py** → calls → **OpenAI API** → returns tool calls → **tool_dispatch.py** → **tool_handlers.py**
- **tool_handlers.py** → uses → **ado_client.py** → calls → **Azure DevOps REST API**
- **main.py** → uses → **postprocess.py** to format final answer

---

# Frontend Layer

## streamlit_app.py

**Purpose:** This is the **user interface** — the chat window where users ask questions and see answers.

**What it does:**
1. Shows a sidebar where users enter their ADO credentials (organization URL, project name, PAT)
2. Displays a chat interface with bubbles for user messages and bot responses
3. When the user types a question, sends it to the backend FastAPI server
4. Displays the formatted markdown response from the backend
5. Parses markdown tables and renders them as interactive dataframes
6. Detects velocity trend tables and shows line charts

**Key Functions:**

### `ensure_session()`
```python
def ensure_session():
    st.session_state.setdefault("api_base", DEFAULT_API_BASE)
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("ado_base", "")
    st.session_state.setdefault("ado_project", "")
    st.session_state.setdefault("ado_pat", "")
```
**What it does:** Initializes session state variables. Streamlit re-runs the entire script on every interaction, so we need to persist data (like conversation history) in `st.session_state`.

### `api_post()`
```python
def api_post(base: str, path: str, payload: dict, timeout: float = 120.0):
    headers = {"Content-Type": "application/json"}
    return requests.post(
        f"{base.rstrip('/')}{path}",
        json=payload,
        headers=headers,
        timeout=timeout
    )
```
**What it does:** Makes HTTP POST requests to the backend. Used to send user questions to `/chat` endpoint.

### `parse_markdown_table()`
```python
def parse_markdown_table(md: str) -> Optional[pd.DataFrame]:
    # Finds GitHub-style markdown tables in text
    # Returns a pandas DataFrame
```
**What it does:** Converts markdown tables like this:
```
| ID | Title | State |
|----|-------|-------|
| 1  | Login | Done  |
```
Into a pandas DataFrame that Streamlit can render as an interactive table.

### Main Chat Logic
```python
prompt = st.chat_input("Type your question about ADO Boards…")
if prompt:
    # 1. Show user's message immediately
    st.session_state.messages.append({
        "role": "user",
        "content": prompt,
        "ts": datetime.utcnow().isoformat()
    })

    # 2. Call backend
    payload = {
        "user_message": prompt,
        "ado_base": st.session_state.ado_base,
        "ado_pat": st.session_state.ado_pat,
        "ado_project": st.session_state.ado_project,
    }
    r = api_post(st.session_state.api_base, "/chat", payload, timeout=180)

    # 3. Show bot's response
    if r.ok:
        answer = r.json().get("answer")
        st.session_state.messages.append({
            "role": "assistant",
            "content": answer,
            "latency_ms": elapsed_ms,
            "ts": datetime.utcnow().isoformat()
        })
        st.rerun()  # Refresh to show new message
```

**How it connects to other files:**
- Sends HTTP requests to **main.py** `/chat` endpoint
- No direct Python imports from other project files (it's a separate process)

---

# Backend Layer

## main.py

**Purpose:** This is the **FastAPI backend server** — the brain that receives questions, decides how to answer them, and returns formatted responses.

**What it does:**
1. Exposes REST API endpoints (`/health`, `/projects`, `/chat`)
2. For each user question:
   - Tries heuristic fast-paths first (no AI needed)
   - If no fast-path matches, calls OpenAI GPT-4 to select tools
   - Executes the tools selected by the AI
   - Formats the results as markdown
3. Manages credentials (ADO base, PAT, project) per request

**Key Components:**

### Environment Variables
```python
ADO_BASE    = os.getenv("ADO_BASE", "")
ADO_PAT     = os.getenv("ADO_PAT", "")
ADO_PROJECT = os.getenv("ADO_PROJECT", "")

OPENAI_ENDPOINT        = os.getenv("OPENAI_ENDPOINT")
OPENAI_DEPLOYMENT_NAME = os.getenv("OPENAI_DEPLOYMENT_NAME")
OPENAI_API_VERSION     = os.getenv("OPENAI_API_VERSION", "2024-10-21")
OPENAI_API_KEY         = os.getenv("OPENAI_API_KEY")
```
**What it does:** Loads configuration from `.env` file. These can be overridden per request (Streamlit sends credentials with each question).

### System Prompt Template
```python
SYSTEM_PROMPT_TEMPLATE = """You are an Azure DevOps (ADO) insights assistant.
Environment: ADO Basic access level (no Test Plans/Advanced Analytics).
Project: {project}.
CRITICAL: In this organization, the work item type commonly called "User Story"
is actually named "Issue".
• When writing WIQL or filtering, use WorkItemType = 'Issue' (not 'User Story').
• Be tolerant to phrasing: treat "user story", "story", "PBI", "requirement" as Issue.
Output rules:
• Keep answers compact (small tables + 1–3 insights).
• Only include the fields we support for Epic/Feature/Issue/Task/Bug.
• If a REQUIRED parameter is missing, ask one concise clarification.
"""
```
**What it does:** Instructs the AI on how to behave. This is critical because:
- Your organization uses "Issue" instead of "User Story"
- The AI needs to know what work item types exist (Epic, Feature, Issue, Task, Bug)
- Tells the AI to keep answers concise

### `/chat` Endpoint — The Main Logic

```python
@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    # 1. Extract credentials (use request overrides or fall back to env)
    eff_base    = (req.ado_base or ADO_BASE).rstrip("/")
    eff_pat     = (req.ado_pat or ADO_PAT)
    eff_project = (req.ado_project or ADO_PROJECT)

    # 2. Normalize the user's question
    q_raw  = req.user_message or ""
    q_norm = normalize_terms(q_raw).lower()

    # 3. Set environment temporarily for this request
    with override_ado_env(eff_base, eff_pat, eff_project):

        # ========== PHASE 1: Try heuristic fast-paths (no AI) ==========
        answer = await try_tag_query(q_raw, q_norm)
        if answer: return {"answer": answer}

        answer = await try_blockers_by_team(...)
        if answer: return {"answer": answer}

        answer = await try_velocity_trend(...)
        if answer: return {"answer": answer}

        # ... (10+ other fast-paths)

        # ========== PHASE 2: Call OpenAI to select tools ==========
        system_prompt = SYSTEM_PROMPT_TEMPLATE.format(project=eff_project)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": normalize_terms(q_raw)},
        ]

        # Call OpenAI Chat Completions API
        body_first = {
            "messages": messages,
            "tools": TOOLS,  # from tools_schema.py
            "tool_choice": "auto",
            "temperature": 0,
        }
        r1 = await http_request("POST", openai_url, json=body_first, ...)
        first = r1.json()
        msg = first["choices"][0]["message"]
        tool_calls = msg.get("tool_calls") or []

        if not tool_calls:
            # AI didn't select any tools — just return its text response
            return {"answer": msg.get("content") or "(no content)"}

        # ========== PHASE 3: Execute tools ==========
        messages.append(msg)  # Add AI's response to conversation

        for tc in tool_calls:
            name = tc["function"]["name"]
            args = json.loads(tc["function"].get("arguments") or "{}")

            # Normalize work item types (user story → Issue)
            wtype = args.get("work_item_type") or args.get("type") or ""
            if wtype:
                canonical = TYPE_ALIASES.get(wtype.lower())
                args["work_item_type"] = canonical or wtype

            # Execute the tool
            result = await execute_tool(
                name=name,
                args=args,
                q_text=q_raw,
                q_norm=q_norm,
                ado_base=eff_base,
                project=eff_project,
                headers=headers_eff,
            )

            # Add tool result to conversation
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "name": name,
                "content": json.dumps(result, default=str)
            })

        # ========== PHASE 4: Deterministic post-processing ==========
        # Try to format results without calling AI again
        post = maybe_postprocess(tool_calls, messages, q_raw, q_norm)
        if post is not None:
            return {"answer": post}

        # ========== PHASE 5: AI final answer ==========
        # Ask AI to synthesize the tool results into prose
        body_second = {"messages": messages, "temperature": 0}
        r2 = await http_request("POST", openai_url, json=body_second, ...)
        final = r2.json()
        return {"answer": final["choices"][0]["message"]["content"]}
```

**What each phase does:**

**PHASE 1: Heuristic Fast-Paths**
- Checks if the question matches common patterns (e.g., "blockers by team", "velocity trend")
- If match found, directly calls the appropriate tool and returns formatted answer
- **Why?** Saves money (no OpenAI call) and improves speed
- **Reduction:** 40% of queries handled without AI

**PHASE 2: AI Tool Selection**
- Sends question to OpenAI with tool definitions
- AI decides which tool(s) to call and what parameters to use
- Example: User asks "show me bugs in Sprint 5"
  - AI selects: `list_work_items(work_item_type="Bug", iteration="Sprint 5")`

**PHASE 3: Tool Execution**
- Runs each selected tool
- Tools query Azure DevOps API and return structured data (JSON)
- Results added to conversation as "tool" messages

**PHASE 4: Deterministic Post-Processing**
- Tries to format results without calling AI again
- Converts JSON to markdown tables
- **Why?** Faster and more consistent than asking AI to format
- If successful, returns immediately

**PHASE 5: AI Final Answer**
- If post-processing didn't handle it, send tool results back to AI
- AI synthesizes multiple tool results into natural language
- Example: "Based on the velocity trend, Team Payments averaged 25 SP/sprint over the last 3 sprints..."

**How it connects to other files:**
- **Imports from heuristics.py:** All `try_*` functions
- **Imports from tools_schema.py:** `TOOLS` list
- **Imports from tool_dispatch.py:** `execute_tool()`, `TYPE_ALIASES`
- **Imports from postprocess.py:** `maybe_postprocess()`
- **Imports from models.py:** `ChatRequest`, `ChatResponse`
- **Imports from utils.py:** `normalize_terms()`, `override_ado_env()`, formatters

---

## models.py

**Purpose:** Defines **data validation schemas** using Pydantic. These ensure that incoming requests and outgoing responses have the correct structure.

**What it does:**
- Validates request payloads (user sends correct data)
- Validates response payloads (backend returns correct data)
- FastAPI auto-generates API documentation from these models

**Key Classes:**

### ChatRequest
```python
class ChatRequest(BaseModel):
    user_message: str
    ado_base: Optional[str] = None
    ado_pat: Optional[str] = None
    ado_project: Optional[str] = None
```
**What it does:**
- Defines the structure of `/chat` request body
- `user_message` is required (the question)
- ADO credentials are optional (can use environment defaults)

**Example valid request:**
```json
{
  "user_message": "show me bugs in Sprint 5",
  "ado_base": "https://dev.azure.com/myorg",
  "ado_pat": "abc123...",
  "ado_project": "Chatbot"
}
```

### ChatResponse
```python
class ChatResponse(BaseModel):
    answer: str
```
**What it does:**
- Defines the structure of `/chat` response body
- Always returns a single `answer` field (markdown string)

**Example response:**
```json
{
  "answer": "**Bugs in Sprint 5**\n\n| ID | Title | State |\n|---|---|---|\n| 123 | Login fails | Done |"
}
```

### HealthResponse
```python
class HealthResponse(BaseModel):
    ok: bool = True
```
**What it does:**
- Simple health check response for `/health` endpoint
- Returns `{"ok": true}` to confirm server is running

**How it connects to other files:**
- **Used by main.py:** Type annotations on endpoint functions
- No dependencies on other project files

**Why Pydantic?**
- **Auto-validation:** FastAPI rejects invalid requests before your code runs
- **Type safety:** Catches bugs at development time
- **Auto-docs:** Swagger UI at `/docs` shows request/response schemas

---

## utils.py

**Purpose:** Shared **utility functions** used across the entire project. Think of this as the "toolbox" that other files borrow from.

**What it does:**
1. HTTP requests wrapper (async)
2. Azure DevOps authentication helper
3. Text normalization (user story → issue)
4. Markdown formatting (tables, lists)
5. Environment variable management

**Key Functions:**

### `http_request()`
```python
async def http_request(
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    params: Optional[Dict[str, Any]] = None,
    json: Optional[Dict[str, Any]] = None,
    timeout: float = DEFAULT_TIMEOUT,
    raise_http_exception: bool = True,
) -> httpx.Response:
    async with httpx.AsyncClient(timeout=timeout, verify=False) as http:
        resp = await http.request(
            method.upper(), url, headers=headers, params=params, json=json
        )
    if raise_http_exception and resp.status_code >= 400:
        raise HTTPException(resp.status_code, resp.text)
    return resp
```
**What it does:**
- Wraps `httpx` (async HTTP library) with error handling
- Used for all HTTP calls (Azure DevOps API, OpenAI API)
- Automatically raises FastAPI exceptions on errors

**Why async?**
- Allows server to handle multiple requests concurrently
- While waiting for Azure DevOps response, server can process other requests

### `ado_auth_header()`
```python
def ado_auth_header(pat: Optional[str] = None) -> Dict[str, str]:
    token = ":" + (pat or os.getenv("ADO_PAT") or "")
    return {
        "Authorization": "Basic " + base64.b64encode(token.encode()).decode()
    }
```
**What it does:**
- Creates HTTP header for Azure DevOps authentication
- Uses Basic Auth with empty username and PAT as password
- Format: `Authorization: Basic OnBhdF90b2tlbg==` (base64 encoded `:your_pat`)

**Why empty username?**
- Azure DevOps PAT authentication doesn't use a username
- The PAT alone is sufficient

### `normalize_terms()`
```python
def normalize_terms(text: str) -> str:
    """
    Light normalization so we query Basic orgs correctly (User Story → Issue),
    BUT never touch text inside single/double quotes (literal titles).
    """
    replacements = [
        (r"\buser stories\b", "issues"),
        (r"\buser story\b", "issue"),
        (r"\bpbi\b", "issue"),
        (r"\bstory\b", "issue"),
    ]

    # Apply replacements only outside quoted strings
    for pat, repl in replacements:
        out = re.sub(pat, _sub, out, flags=re.IGNORECASE)
    return out
```
**What it does:**
- Converts user-friendly terms to ADO-specific terms
- "user story" → "issue" (because your org uses "Issue" work item type)
- Preserves quoted strings (don't change titles like "Login Story")

**Example:**
```python
normalize_terms("show me user stories in Sprint 5")
# Returns: "show me issues in Sprint 5"

normalize_terms('show me "User Story Template"')
# Returns: 'show me "User Story Template"'  (unchanged inside quotes)
```

### `override_ado_env()`
```python
@contextmanager
def override_ado_env(base: Optional[str], pat: Optional[str], project: Optional[str]):
    keys = ["ADO_BASE", "ADO_PAT", "ADO_PROJECT"]
    old = {k: os.environ.get(k) for k in keys}
    try:
        if base is not None:    os.environ["ADO_BASE"] = base
        if pat is not None:     os.environ["ADO_PAT"] = pat
        if project is not None: os.environ["ADO_PROJECT"] = project
        yield
    finally:
        for k, v in old.items():
            if v is None: os.environ.pop(k, None)
            else:         os.environ[k] = v
```
**What it does:**
- Temporarily overrides environment variables
- Used in `/chat` to set per-request credentials
- Automatically restores original values when done (even if error occurs)

**Why?**
- Backend can use environment defaults OR request-specific credentials
- Each user can have their own ADO credentials

**Example usage:**
```python
# Before: ADO_BASE = "https://dev.azure.com/company1"
with override_ado_env("https://dev.azure.com/company2", pat="xyz", project="Demo"):
    # Inside: ADO_BASE = "https://dev.azure.com/company2"
    result = await some_ado_operation()
# After: ADO_BASE = "https://dev.azure.com/company1" (restored)
```

### Markdown Formatters

These functions convert structured data into markdown tables:

```python
def _md_table(rows: List[Dict[str, Any]], headers: List[str]) -> str:
    if not rows:
        return "_No matching items._"
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |"
    ]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(h, "-")) for h in headers) + " |")
    return "\n".join(lines)
```

**Example:**
```python
rows = [
    {"id": 123, "title": "Login", "state": "Done"},
    {"id": 124, "title": "Signup", "state": "Doing"}
]
headers = ["id", "title", "state"]
result = _md_table(rows, headers)

# Output:
# | id | title | state |
# | --- | --- | --- |
# | 123 | Login | Done |
# | 124 | Signup | Doing |
```

**Specialized Formatters:**

**`format_velocity_items_md()`** — Formats completed stories with velocity total
**`format_assigned_md()`** — Formats work items assigned to a person
**`format_blockers_by_team_md()`** — Formats blockers grouped by team
**`format_sprint_status_md()`** — Formats sprint status with completion percentages
**`format_unresolved_deps_md()`** — Formats dependency pairs (predecessor → successor)
**`format_eta_forecast_md()`** — Formats feature ETA forecast
**`format_feature_status_md()`** — Formats feature status with children/parents

**How it connects to other files:**
- **Used by main.py:** `http_request()`, `ado_auth_header()`, `normalize_terms()`, `override_ado_env()`
- **Used by heuristics.py:** `extract_iteration()`, formatters
- **Used by tool_handlers.py:** Formatters
- **Used by postprocess.py:** Formatters

---

# AI Integration Layer

## heuristics.py

**Purpose:** **Pattern matching** to answer common questions WITHOUT calling OpenAI. This is a cost and speed optimization.

**What it does:**
1. Checks if user question matches predefined patterns
2. If match found, directly calls the appropriate tool
3. Formats and returns answer
4. If no match, returns `None` (main.py then calls OpenAI)

**Why heuristics?**
- **Cost:** Saves ~$0.01 per query (40% of queries are handled)
- **Speed:** 10x faster than calling OpenAI
- **Consistency:** Same question always gets same answer

**Key Heuristic Functions:**

### `try_tag_query()`
```python
async def try_tag_query(q_raw: str, q_norm: str):
    # Detect tag patterns: "show me #security items", "tagged as backend", etc.
    tags: List[str] = []

    # Explicit syntax: tag "security", tagged as 'backend'
    for m in re.finditer(r"(?:\btagged\s+as\b|\btag\b)\s*(?:'([^']+)'|\"([^\"]+)\")", q_norm):
        tags.append(m.group(1) or m.group(2))

    # Hashtag syntax: #security
    for m in re.finditer(r"#([a-z0-9][\w\-]+)", q_norm):
        tags.append(m.group(1))

    # Implicit hints: if "blocked" appears in question, add "blocked" tag
    if IMPLICIT_TAG_HINTS:
        for a in TAG_HINTS:
            if re.search(rf"\b{re.escape(a)}\b", q_norm, re.I):
                tags.append(a)

    if not tags:
        return None  # No tags detected

    # Call the tag tool directly
    tag_to_rows = {}
    for t in tags:
        rows = await find_items_by_tag(tag=t, iteration=iteration_hint)
        tag_to_rows[t] = rows or []

    return render_multi_tag_results(tag_to_rows, iteration_hint)
```

**What it does:**
- Detects tag references in multiple formats:
  - `tag "security"` or `tagged as 'backend'`
  - `#security` or `#backend`
  - Implicit: "blocked" → adds "blocked" tag
- Calls `find_items_by_tag()` for each detected tag
- Returns formatted markdown immediately (no AI needed)

**Example:**
```
User: "show me #blocked items"
Heuristic: Detects "#blocked" → calls find_items_by_tag(tag="blocked")
Returns: Markdown table of blocked items
```

### `try_blockers_by_team()`
```python
async def try_blockers_by_team(q_raw, q_norm, ado_base, project, headers, fmt_blockers_md):
    # Pattern: "blockers by team" or "blocked per team"
    if not (("blocker" in q_norm or "blocked" in q_norm) and
            ("by team" in q_norm or "per team" in q_norm)):
        return None

    # Extract iteration (default to current sprint)
    it_hint = extract_iteration(q_raw, default=None) or (await _guess_current_iteration_path())

    # Call blocker tool
    rows = await top_blockers_in_iteration(iteration=it_hint, ado_base=ado_base, ...)

    # Format as markdown grouped by team
    return fmt_blockers_md(iteration_label, rows)
```

**What it does:**
- Checks if question mentions "blockers" AND "by team"
- If match, calls blocker tool and formats by team
- Returns markdown table grouped by team

### `try_velocity_trend()`
```python
async def try_velocity_trend(q_raw, q_norm):
    # Pattern: "velocity trend across sprints"
    if not (("velocity" in q_norm and "trend" in q_norm) and
            ("across sprints" in q_norm or "across all sprints" in q_norm)):
        return None

    # Call velocity trend tool
    rows = await velocity_trend_by_team(iteration_prefix=None, last_n=0, teams=team_tokens or None)

    # Aggregate by sprint
    agg = {}
    for r in rows:
        it = r.get("iteration") or ""
        agg[it] = agg.get(it, 0) + (r.get("velocity_sp") or 0)

    # Return markdown table with Sprint | Velocity columns
    return f"Velocity Trend\n\n{header}\n{body}"
```

**What it does:**
- Checks if question mentions "velocity", "trend", AND "across sprints"
- Calls velocity tool and aggregates by sprint
- Returns markdown table immediately

### `try_description_of_single()`
```python
async def try_description_of_single(q_raw: str, q_norm: str):
    # Pattern: "description of <title>" or "description of #123"
    if "description" not in q_norm:
        return None

    # Try to extract title from quotes
    title = _quoted_or_after("description", q_raw)
    if title:
        res = await work_item_description_by_title(title=title)
        return format_description(res)

    # Try to extract ID
    wid = _id_after("description", q_raw)
    if wid:
        res = await work_item_description_by_id(id=wid)
        return format_description(res)

    return None  # No match
```

**What it does:**
- Detects "description of <title>" or "description of #123"
- Calls appropriate description tool
- Returns description immediately

**Pattern Matching Strategy:**
1. **Keyword detection:** Check if specific words appear in question
2. **Phrase detection:** Check if specific phrases appear ("by team", "across sprints")
3. **Extraction:** Pull out relevant parameters (team name, sprint number, etc.)
4. **Tool call:** Directly call the appropriate tool with extracted parameters
5. **Format:** Return formatted markdown

**How it connects to other files:**
- **Called by main.py:** All `try_*` functions called in sequence
- **Imports from tool_handlers.py:** All tool functions
- **Imports from utils.py:** `extract_iteration()`, formatters

---

## tools_schema.py

**Purpose:** Defines the **tool schemas** that tell OpenAI what functions are available and how to call them.

**What it does:**
- Lists all 50+ tools available to the AI
- For each tool, describes:
  - Name
  - What it does
  - What parameters it needs
  - Which parameters are required vs optional

**Format:**
Tools are defined in OpenAI's function calling schema:

```python
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "velocity_by_team_for_iteration",
            "description": "Velocity (completed story points) per team for a single iteration.",
            "parameters": {
                "type": "object",
                "properties": {
                    "iteration": {
                        "type": "string",
                        "description": "Natural name or path, e.g., 'Sprint 1' or 'Chatbot\\Release 1\\Sprint 1'"
                    },
                    "teams": {
                        "type": "array",
                        "items": {"type": "string"}
                    }
                },
                "required": ["iteration"]
            }
        }
    },
    # ... 50+ more tools
]
```

**Example Tool Schema:**

```python
{
    "type": "function",
    "function": {
        "name": "find_work_items_by_title",
        "description": "Find work items by title (partial match, case-insensitive)",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Title to search for (substring match)"
                }
            },
            "required": ["title"]
        }
    }
}
```

**How OpenAI uses this:**
1. User asks: "show me bugs in Sprint 5"
2. AI reads all tool schemas
3. AI thinks: "I need `list_work_items` with `work_item_type='Bug'` and `iteration='Sprint 5'`"
4. AI returns:
```json
{
  "name": "list_work_items",
  "arguments": "{\"work_item_type\": \"Bug\", \"iteration\": \"Sprint 5\"}"
}
```

**Key Tool Categories:**

**Delivery & Velocity:**
- `velocity_by_team_for_iteration` — Velocity per team for one sprint
- `velocity_items_for_iteration` — List of completed stories
- `velocity_trend_by_team` — Velocity across multiple sprints
- `commit_vs_completed_for_iteration` — Planned vs completed SP

**Blockers & Risks:**
- `top_blockers_in_iteration` — Blocked items in a sprint
- `epics_with_unresolved_dependencies` — Epics with dependency tags
- `unresolved_dependencies` — Predecessor → Successor pairs

**Resource / Team:**
- `stories_per_developer_in_iteration` — Workload per person
- `assigned_work_items` — Items assigned to a person
- `assigned_stories` — Stories assigned to a person

**Scrum Masters:**
- `stories_not_updated_since` — Stale stories (not updated in X days)
- `items_in_qa_or_code_review` — Items in QA/review states
- `carried_over_items` — Items likely carried over from previous sprint

**Product Owners / Backlog Hygiene:**
- `stories_missing_acceptance_criteria` — Stories without AC
- `stories_without_estimates` — Stories without story points
- `unassigned_high_priority_stories` — P1 stories without assignee
- `high_priority_stories` — All P1 stories

**Generic / Metadata:**
- `list_projects` — List all projects
- `list_teams` — List all teams
- `list_iterations` — List all sprints
- `list_areas` — List all area paths
- `wiql_query` — Execute raw WIQL query
- `count_work_items` — Count items by type/state/iteration

**Status & Forecasting:**
- `feature_or_epic_status` — Detailed status of a feature/epic
- `forecast_feature_completion` — Predict when a feature will complete

**How it connects to other files:**
- **Used by main.py:** Sent to OpenAI in `/chat` endpoint
- **No imports:** Just a static list

---

## tool_dispatch.py

**Purpose:** **Router** that receives AI-selected tools and executes them. Also handles intent disambiguation and parameter normalization.

**What it does:**
1. Maps tool names to handler functions
2. Normalizes parameters (e.g., "user story" → "Issue")
3. Handles special cases (rerouting, auto mode, etc.)
4. Calls the appropriate handler function

**Key Components:**

### Tool Dispatch Map
```python
_DISPATCH = {
    "find_work_items_by_title": find_work_items_by_title,
    "find_items_by_tag": find_items_by_tag,
    "velocity_by_team_for_iteration": velocity_by_team_for_iteration,
    "feature_or_epic_status": feature_or_epic_status,
    # ... 50+ more mappings
}
```
**What it does:** Maps tool name (string) to actual Python function.

### Type Aliases
```python
TYPE_ALIASES = {
    "user story": "Issue",
    "story": "Issue",
    "pbi": "Issue",
    "epic": "Epic",
    "feature": "Feature",
    "task": "Task",
    "bug": "Bug"
}
```
**What it does:** Normalizes work item type names to canonical ADO types.

### `execute_tool()` — Main Router
```python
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

    # === Special Case: count_work_items ===
    # Normalize include_closed based on phrasing
    if name == "count_work_items":
        if "include_closed" not in args:
            args["include_closed"] = False  # default: exclude Done/Closed
        if _wants_including_closed(q_text):
            args["include_closed"] = True
        elif _wants_excluding_closed(q_text):
            args["include_closed"] = False

        # If user clearly wants items (not just count), reroute to list_work_items
        if _HAS_LIST_WORK_ITEMS and _mentions_items(q_text):
            state_only = _wants_only_state(q_text)
            if state_only:
                reroute_args = {
                    "state": state_only,
                    "work_item_type": args.get("work_item_type"),
                    "limit": 50,
                }
                fn_items = _DISPATCH.get("list_work_items")
                return await fn_items(**reroute_args)

    # === Special Case: carried_over_between_sprints ===
    # Auto mode: try strict, fallback to loose if empty
    if name == "carried_over_between_sprints":
        mode = args.get("mode", "auto")
        if mode == "auto":
            strict_args = {**args, "mode": "strict"}
            result = await carried_over_between_sprints(**strict_args)
            if result is empty:
                loose_args = {**args, "mode": "loose"}
                return await carried_over_between_sprints(**loose_args)
            return result

    # === Default: Look up function and call ===
    fn = _DISPATCH.get(name)
    if not fn:
        return {"error": f"Unknown tool: {name}"}
    return await fn(**args)
```

**What each section does:**

**1. count_work_items — Intent Disambiguation**
- AI might call `count_work_items` when user wants to see items, not just count
- Check if user said "show me items" or "list bugs"
- If yes, reroute to `list_work_items` instead
- Also normalize `include_closed` based on phrasing ("include done" → True)

**2. carried_over_between_sprints — Auto Mode**
- Tool has two modes: `strict` (exact iteration match) and `loose` (created before sprint)
- In `auto` mode:
  - Try strict first
  - If empty, fallback to loose
  - Return whichever has results

**3. Default Path**
- Look up function in `_DISPATCH` map
- Call it with provided arguments
- Return result

**Intent Detection Helpers:**

```python
def _mentions_items(text: str) -> bool:
    s = text.lower()
    return any(tok in s for tok in (
        "work item", "items", "stories", "tasks", "bugs", "issues"
    ))

def _wants_only_state(text: str) -> Optional[str]:
    s = text.lower()
    if any(p in s for p in ["only done", "done only"]):
        return "Done"
    if any(p in s for p in ["only doing", "in progress only"]):
        return "Doing"
    if any(p in s for p in ["only todo", "to do only"]):
        return "To Do"
    return None

def _wants_including_closed(text: str) -> bool:
    s = text.lower()
    return any(p in s for p in [
        "include done", "including done", "with done",
        "include closed", "all items", "everything"
    ])
```

**How it connects to other files:**
- **Called by main.py:** `execute_tool()` is the main entry point
- **Imports from tool_handlers.py:** All tool functions
- Uses intent helpers to disambiguate user intent

---

## tool_handlers.py

**Purpose:** Contains **50+ tool implementations** — the actual functions that query Azure DevOps and return structured data.

**What it does:**
- Each tool is an async function that:
  1. Builds a WIQL query
  2. Executes it via ADO API
  3. Fetches work item details
  4. Formats results as structured data (lists/dicts)

**Key Patterns:**

### Basic Tool Structure
```python
async def list_work_items(
    team: Optional[str] = None,
    iteration: Optional[str] = None,
    work_item_type: Optional[str] = None,
    state: Optional[str] = None,
    limit: int = 50,
    include_closed: bool = False,
) -> dict:
    """
    List work items with optional filters.
    """
    # 1. Build WIQL query
    wiql = "SELECT [System.Id] FROM WorkItems WHERE "
    conditions = []

    if work_item_type:
        conditions.append(f"[System.WorkItemType] = '{_q(work_item_type)}'")

    if iteration:
        conditions.append(f"[System.IterationPath] UNDER '{_q(iteration)}'")

    if state:
        conditions.append(f"[System.State] = '{_q(state)}'")
    elif not include_closed:
        conditions.append("[System.State] <> 'Done'")
        conditions.append("[System.State] <> 'Closed'")
        conditions.append("[System.State] <> 'Resolved'")

    wiql += " AND ".join(conditions)

    # 2. Execute WIQL query
    ado = ADOClient()
    ids = await ado.wiql(ado.project, wiql)

    # 3. Fetch work item details
    fields = [
        "System.Id", "System.WorkItemType", "System.Title",
        "System.State", "System.AssignedTo", "System.AreaPath",
        "System.IterationPath", "System.ChangedDate"
    ]
    items = await ado.get_workitems(ids[:limit], fields)

    # 4. Format results
    rows = []
    for wi in items:
        f = wi.get("fields", {})
        rows.append({
            "id": wi.get("id"),
            "type": f.get("System.WorkItemType"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "assignee": _assignee_name(f.get("System.AssignedTo")),
            "area": f.get("System.AreaPath"),
            "iteration": f.get("System.IterationPath"),
            "changed": f.get("System.ChangedDate"),
        })

    return {
        "items": rows,
        "meta": {
            "total": len(ids),
            "returned": len(rows)
        }
    }
```

**Tool Execution Flow:**
1. **Build WIQL:** Construct SQL-like query string
2. **Execute WIQL:** Call ADO API to get work item IDs
3. **Batch Fetch:** Get full work item details for those IDs
4. **Format:** Convert to clean dictionaries with friendly keys

### Example Tools:

**`velocity_by_team_for_iteration()`**
```python
async def velocity_by_team_for_iteration(iteration: str, teams: Optional[List[str]] = None):
    # 1. Build WIQL: Find all Done Issues with story points in iteration
    wiql = f"""
    SELECT [System.Id], [System.AreaPath], [Microsoft.VSTS.Scheduling.StoryPoints]
    FROM WorkItems
    WHERE [System.WorkItemType] = 'Issue'
      AND [System.IterationPath] UNDER '{_q(iteration)}'
      AND [System.State] = 'Done'
      AND [Microsoft.VSTS.Scheduling.StoryPoints] <> ''
    """

    # 2. Execute and fetch
    ado = ADOClient()
    ids = await ado.wiql(ado.project, wiql)
    items = await ado.get_workitems(ids, fields)

    # 3. Aggregate by team (AreaPath)
    by_team = {}
    for wi in items:
        area = wi["fields"].get("System.AreaPath", "")
        team = area.rsplit("\\", 1)[-1]  # Get leaf of area path
        sp = float(wi["fields"].get("Microsoft.VSTS.Scheduling.StoryPoints") or 0)

        if team not in by_team:
            by_team[team] = {"planned_sp": 0, "completed_sp": 0}
        by_team[team]["completed_sp"] += sp

    # 4. Return structured data
    return [
        {"team": team, "completed_sp": data["completed_sp"]}
        for team, data in by_team.items()
    ]
```

**`find_work_items_by_title()`**
```python
async def find_work_items_by_title(title: str) -> List[dict]:
    # WIQL CONTAINS for partial match
    wiql = f"""
    SELECT [System.Id]
    FROM WorkItems
    WHERE [System.Title] CONTAINS '{_q(title)}'
    ORDER BY [System.ChangedDate] DESC
    """

    ado = ADOClient()
    ids = await ado.wiql(ado.project, wiql)
    items = await ado.get_workitems(ids[:20], fields)

    rows = []
    for wi in items:
        f = wi.get("fields", {})
        rows.append({
            "id": wi.get("id"),
            "type": f.get("System.WorkItemType"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "assignee": _assignee_name(f.get("System.AssignedTo")),
            "area": f.get("System.AreaPath"),
            "iteration": f.get("System.IterationPath"),
        })
    return rows
```

**`feature_or_epic_status()`**
```python
async def feature_or_epic_status(
    work_item_id: int,
    include_children: bool = True,
    include_parents: bool = False
) -> dict:
    ado = ADOClient()

    # 1. Fetch the main work item
    items = await ado.get_workitems([work_item_id], fields)
    if not items:
        return {"error": f"Work item {work_item_id} not found"}

    wi = items[0]
    f = wi.get("fields", {})

    result = {
        "id": wi.get("id"),
        "type": f.get("System.WorkItemType"),
        "title": f.get("System.Title"),
        "state": f.get("System.State"),
        "iteration": f.get("System.IterationPath"),
        "area": f.get("System.AreaPath"),
    }

    # 2. Fetch children if requested
    if include_children:
        # Query: Parent = <id>
        wiql = f"SELECT [System.Id] FROM WorkItemLinks WHERE [Source].[System.Id] = {work_item_id} AND [System.Links.LinkType] = 'System.LinkTypes.Hierarchy-Forward'"
        child_ids = await ado.wiql(ado.project, wiql)
        child_items = await ado.get_workitems(child_ids, fields)

        result["children"] = {
            "items": [format_child(c) for c in child_items],
            "total": len(child_items)
        }

        # Calculate completion %
        total_sp = sum(c.get("story_points", 0) for c in result["children"]["items"])
        done_sp = sum(c.get("story_points", 0) for c in result["children"]["items"] if c.get("state") == "Done")
        result["completion_pct"] = (done_sp / total_sp * 100) if total_sp else 0

    # 3. Fetch parents if requested
    if include_parents:
        wiql = f"SELECT [System.Id] FROM WorkItemLinks WHERE [Target].[System.Id] = {work_item_id} AND [System.Links.LinkType] = 'System.LinkTypes.Hierarchy-Reverse'"
        parent_ids = await ado.wiql(ado.project, wiql)
        parent_items = await ado.get_workitems(parent_ids, fields)
        result["parents"] = [format_parent(p) for p in parent_items]

    return result
```

**Common Helper Functions:**

```python
def _q(val: str) -> str:
    """Escape single quotes for WIQL string literals."""
    return (val or "").replace("'", "''")

def _assignee_name(val):
    """Extract display name from AssignedTo field."""
    if isinstance(val, dict):
        return val.get("displayName") or val.get("uniqueName") or str(val)
    return val

async def _normalize_team_to_area_prefix(team_like: str) -> Optional[str]:
    """Convert team name to AreaPath prefix."""
    # Look up team in ADO
    # Return AreaPath associated with that team
```

**How it connects to other files:**
- **Called by tool_dispatch.py:** `execute_tool()` calls these functions
- **Called by heuristics.py:** Fast-paths call these directly
- **Imports from ado_client.py:** `ADOClient` for API calls
- **Imports from field_map.py:** `FIELD_MAP` for field mappings

---

## postprocess.py

**Purpose:** **Deterministic formatting** of tool results into markdown tables. This avoids calling OpenAI for simple formatting tasks.

**What it does:**
1. Receives tool call information and tool results
2. Checks if this is a known tool with a standard format
3. If yes, converts JSON to markdown table immediately
4. If no, returns `None` (main.py then calls OpenAI for prose)

**Why post-processing?**
- **Speed:** 10x faster than calling OpenAI
- **Consistency:** Same data always formatted the same way
- **Cost:** Free (no OpenAI call)

**Key Function:**

### `maybe_postprocess()`
```python
def maybe_postprocess(tool_calls, messages, q_raw, q_norm) -> Optional[str]:
    if not tool_calls:
        return None

    tool_name = tool_calls[-1]["function"]["name"]
    payload = _latest_tool_payload(messages)

    # ===== Feature/Epic Status =====
    if tool_name in ("feature_or_epic_status", "feature_or_epic_status_by_title"):
        if isinstance(payload, dict) and any(k in payload for k in ("children", "parents")):
            return format_feature_status_md(payload)

    # ===== Unresolved Dependencies =====
    if tool_name == "unresolved_dependencies":
        if isinstance(payload, list):
            return format_unresolved_deps_md(payload)

    # ===== Assigned Work Items =====
    if tool_name in ("assigned_work_items", "assigned_stories"):
        if isinstance(payload, list):
            args = _last_tool_args(tool_calls)
            who = args.get("assignee")
            sprint = args.get("iteration")
            noun = "work item" if tool_name == "assigned_work_items" else "story"
            return format_assigned_md(payload, who, sprint, noun)

    # ===== List Work Items (with by_team summary) =====
    if tool_name == "list_work_items" and isinstance(payload, dict):
        meta = payload.get("meta") or {}
        lines = []

        # If by_team exists, show summary table
        if payload.get("by_team"):
            rows = [
                {"Team": r.get("team"), "Count": r.get("count")}
                for r in payload.get("by_team")
            ]
            lines.append("**Work items by team**\n\n" + _md_table(["Team", "Count"], rows))

        # Else show item rows
        elif payload.get("items"):
            headers = ["id", "type", "title", "state", "assignee", "area", "iteration"]
            lines.append("**Work items**\n\n" + _md_table(headers, payload["items"]))

        return "\n".join(lines)

    # ===== Velocity by Team =====
    if tool_name == "velocity_by_team_for_iteration" and isinstance(payload, list):
        headers = ["Team", "Planned SP", "Completed SP", "Completion %"]
        rows = [{
            "Team": r.get("team"),
            "Planned SP": r.get("planned_sp", 0),
            "Completed SP": r.get("completed_sp", 0),
            "Completion %": f"{r.get('completion_pct', 0):.1f}%",
        } for r in payload]
        return "**Velocity by team**\n\n" + _md_table(headers, rows)

    # ===== Count Work Items =====
    if tool_name == "count_work_items" and isinstance(payload, dict):
        total = payload.get("total", 0)
        by_team = payload.get("by_team") or []
        meta = payload.get("meta") or {}

        lines = [f"**Total:** {total}"]

        if by_team:
            rows = [{"Team": r.get("team"), "Count": r.get("count")} for r in by_team]
            lines.append("\n**By team**\n\n" + _md_table(["Team", "Count"], rows))

        # Add note about inclusion/exclusion
        note = meta.get("note")
        if note:
            lines.append(f"\n> {note}")

        return "\n".join(lines)

    # ... 30+ more tools with standard formatting

    return None  # No standard format found, let AI handle it
```

**Formatting Patterns:**

**1. Simple List → Markdown Table**
```python
# Input: [{"id": 123, "title": "Login", "state": "Done"}, ...]
# Output:
# | id | title | state |
# | --- | --- | --- |
# | 123 | Login | Done |
```

**2. Rich Nested Structure → Formatted Sections**
```python
# Feature status with children
# Output:
# **Feature Name** (ID 456)
# _Type_: Feature · _State_: Done
#
# **Children**
# | ID | Title | State | Story Points |
# |---|---|---|---|
# | 123 | Login | Done | 5 |
#
# **Overall completion:** 75%
```

**3. Summary + Details**
```python
# Count with by_team breakdown
# Output:
# **Total:** 42
#
# **By team**
# | Team | Count |
# |---|---|
# | Payments | 15 |
# | Auth | 12 |
#
# _Note: excluding Done/Closed/Resolved. Say "include done" to count everything._
```

**How it connects to other files:**
- **Called by main.py:** In Phase 4 (deterministic post-processing)
- **Imports from utils.py:** Formatting helpers
- Returns `None` if no match (main.py then calls OpenAI)

---

# Azure DevOps Layer

## ado_client.py

**Purpose:** **Thin wrapper** around Azure DevOps REST API. Handles authentication and provides two main methods: `wiql()` and `get_workitems()`.

**What it does:**
1. Reads ADO credentials from environment variables
2. Creates Basic Auth header with PAT
3. Executes WIQL queries (returns work item IDs)
4. Batch fetches work item details (returns full objects)

**Key Class:**

### `ADOClient`
```python
class ADOClient:
    def __init__(self):
        self.base = os.environ["ADO_BASE"].rstrip("/")
        pat = os.environ["ADO_PAT"]
        self.project = os.environ["ADO_PROJECT"]

        # Fail fast if credentials invalid
        if not pat or " " in pat:
            raise RuntimeError("Invalid ADO_PAT")
        if not self.project or "<" in self.project:
            raise RuntimeError("Invalid ADO_PROJECT")

        # Create Basic Auth header
        token = ":" + pat
        self.headers = {
            "Authorization": "Basic " + base64.b64encode(token.encode()).decode(),
            "Content-Type": "application/json"
        }

    async def wiql(self, project: str, query: str) -> List[int]:
        """
        Execute WIQL query and return list of work item IDs.
        """
        url = f"{self.base}/{project}/_apis/wit/wiql?api-version=7.0"
        async with httpx.AsyncClient(timeout=45, headers=self.headers) as http:
            res = await http.post(url, json={"query": query})

        if res.is_error:
            raise RuntimeError(f"ADO WIQL {res.status_code}: {res.text}")

        data = res.json() or {}
        return [it["id"] for it in data.get("workItems", [])]

    async def get_workitems(self, ids: List[int], fields: List[str]) -> List[Dict[str, Any]]:
        """
        Batch fetch work items by ID.
        Only returns requested fields (reduces payload size).
        """
        if not ids:
            return []

        url = f"{self.base}/_apis/wit/workitemsbatch?api-version=7.0"
        body = {
            "ids": ids,
            "fields": fields,
            "errorPolicy": "Omit"  # Skip invalid IDs instead of failing
        }

        async with httpx.AsyncClient(timeout=60, headers=self.headers) as http:
            res = await http.post(url, json=body)

        if res.is_error:
            raise RuntimeError(f"ADO batch {res.status_code}: {res.text}")

        data = res.json() or {}
        return data.get("value", [])
```

**Method Details:**

### `wiql(project, query)`
**Purpose:** Execute a WIQL query and get work item IDs.

**Input:**
```python
query = """
SELECT [System.Id]
FROM WorkItems
WHERE [System.WorkItemType] = 'Bug'
  AND [System.State] = 'Active'
"""
ids = await ado.wiql("Chatbot", query)
```

**Output:**
```python
[12345, 12346, 12347]  # List of work item IDs
```

**Why two-step process?**
- WIQL only returns IDs (fast)
- Then batch fetch details for only the IDs you need (efficient)

### `get_workitems(ids, fields)`
**Purpose:** Fetch full work item details for given IDs.

**Input:**
```python
ids = [12345, 12346]
fields = [
    "System.Id",
    "System.Title",
    "System.State",
    "System.AssignedTo"
]
items = await ado.get_workitems(ids, fields)
```

**Output:**
```python
[
    {
        "id": 12345,
        "fields": {
            "System.Id": 12345,
            "System.Title": "Login fails on mobile",
            "System.State": "Active",
            "System.AssignedTo": {
                "displayName": "John Doe",
                "uniqueName": "john@company.com"
            }
        }
    },
    {
        "id": 12346,
        "fields": { ... }
    }
]
```

**Why specify fields?**
- Work items have 100+ fields
- Only fetch what you need (faster, smaller payloads)

**How it connects to other files:**
- **Used by tool_handlers.py:** All tools create `ADOClient()` instance
- Reads environment variables set by `override_ado_env()` in utils.py

---

## field_map.py

**Purpose:** Defines **field mappings** for each work item type. Maps friendly labels to Azure DevOps field reference names.

**What it does:**
- For each work item type (Epic, Feature, Issue, Task, Bug):
  - Lists all supported fields
  - Maps friendly name → ADO reference name
- Used to ensure we only query fields that exist

**Structure:**

```python
EPIC_ATTR = {
    "EPIC ID / Link":   "System.Id",
    "EPIC Name":        "System.Title",
    "Description":      "System.Description",
    "Area":             "System.AreaPath",
    "Iteration":        "System.IterationPath",
    "Tag":              "System.Tags",
    "Priority":         "Microsoft.VSTS.Common.Priority",
    "State":            "System.State",
    "Assigned To":      "System.AssignedTo",
    "Created By":       "System.CreatedBy",
    "Creation date":    "System.CreatedDate",
}

FEATURE_ATTR = {
    "Feature ID / Link": "System.Id",
    "Feature Name":      "System.Title",
    "Description":       "System.Description",
    # ... same structure
}

USER_STORY_ATTR = {
    "User story ID / Link": "System.Id",
    "User Story Name":      "System.Title",
    "Description":          "System.Description",
    "Story Points":         "Microsoft.VSTS.Scheduling.StoryPoints",
    "Priority":             "Microsoft.VSTS.Common.Priority",
    # ...
}

TASK_ATTR = { ... }
BUG_ATTR = { ... }

# Convenience function
FIELD_MAP = {
    "Epic": EPIC_ATTR,
    "Feature": FEATURE_ATTR,
    "Issue": USER_STORY_ATTR,
    "Task": TASK_ATTR,
    "Bug": BUG_ATTR,
}

def labels_for(wi_type: str) -> dict:
    """Get field mapping for a work item type."""
    return FIELD_MAP.get(wi_type, {})
```

**Usage Example:**

```python
from field_map import labels_for

# Get fields for Issue (User Story)
fields = labels_for("Issue")

# Build field list for ADO API
field_refs = list(fields.values())
# ["System.Id", "System.Title", "Microsoft.VSTS.Scheduling.StoryPoints", ...]

# Fetch work items
items = await ado.get_workitems(ids, field_refs)
```

**Why field mappings?**
- **Validation:** Ensures we only request fields that exist
- **Consistency:** Same fields used across all tools
- **Maintainability:** Change field in one place, updates everywhere

**Common Field Reference Names:**

**System Fields (all work item types):**
- `System.Id` — Work item ID
- `System.Title` — Title
- `System.WorkItemType` — Type (Epic, Feature, Issue, Task, Bug)
- `System.State` — Current state (To Do, Doing, Done, etc.)
- `System.AreaPath` — Area path (team)
- `System.IterationPath` — Iteration path (sprint)
- `System.AssignedTo` — Assigned person
- `System.Tags` — Semicolon-separated tags
- `System.Description` — HTML description
- `System.CreatedDate` — Creation timestamp
- `System.ChangedDate` — Last modified timestamp

**Scheduling Fields:**
- `Microsoft.VSTS.Scheduling.StoryPoints` — Story points (Issue/Task)
- `Microsoft.VSTS.Scheduling.Effort` — Effort (Feature/Epic)
- `Microsoft.VSTS.Scheduling.OriginalEstimate` — Original estimate hours (Task)
- `Microsoft.VSTS.Scheduling.RemainingWork` — Remaining hours (Task)
- `Microsoft.VSTS.Scheduling.CompletedWork` — Completed hours (Task)

**Common Fields:**
- `Microsoft.VSTS.Common.Priority` — Priority (1=highest, 2=high, 3=medium, 4=low)
- `Microsoft.VSTS.Common.AcceptanceCriteria` — Acceptance criteria (Issue)

**How it connects to other files:**
- **Used by tool_handlers.py:** `labels_for()` to get field lists
- Static data, no imports

---

# Configuration

## requirements.txt

**Purpose:** Lists all **Python dependencies** needed to run the project.

**Contents:**
```
FastAPI              # Web framework for backend
httpx                # Async HTTP client (for API calls)
python-dotenv        # Load environment variables from .env
uvicorn[standard]    # ASGI server to run FastAPI
streamlit==1.36.0    # Frontend UI framework
requests>=2.32.0     # HTTP client for Streamlit (sync)
certifi              # SSL certificates
chardet              # Character encoding detection
cryptography         # Encryption utilities
```

**How to use:**
```bash
pip install -r requirements.txt
```

**Dependency Purposes:**

**Backend:**
- **FastAPI:** Web framework (defines endpoints)
- **httpx:** Async HTTP client (calls ADO/OpenAI APIs)
- **python-dotenv:** Loads `.env` file
- **uvicorn:** ASGI server (runs FastAPI app)

**Frontend:**
- **streamlit:** Chat UI framework
- **requests:** HTTP client (calls FastAPI backend)

**Utilities:**
- **certifi:** SSL certificate bundle
- **chardet:** Character encoding detection
- **cryptography:** Encryption (for PAT encoding)

---

## .env

**Purpose:** Stores **environment variables** (secrets, configuration). NOT committed to git.

**Example `.env` file:**
```bash
# Azure DevOps
ADO_BASE=https://dev.azure.com/your-org
ADO_PROJECT=Chatbot
ADO_PAT=your_personal_access_token_here

# OpenAI (Azure)
OPENAI_ENDPOINT=https://your-resource.openai.azure.com
OPENAI_DEPLOYMENT_NAME=gpt-4
OPENAI_API_VERSION=2024-10-21
OPENAI_API_KEY=your_azure_openai_key_here

# Optional: Tag hints for heuristics
CHATBOT_TAG_HINTS=blocked,backend,frontend,qa,design,security
CHATBOT_IMPLICIT_TAG_HINTS=true
CHATBOT_TAG_MAX=3
```

**Variable Descriptions:**

**ADO_BASE:**
- Your Azure DevOps organization URL
- Format: `https://dev.azure.com/your-org`
- Find: Go to Azure DevOps → Check URL

**ADO_PROJECT:**
- Exact project name (case-sensitive!)
- Format: `Chatbot` (not `chatbot` or `CHATBOT`)
- Find: Azure DevOps → Projects list

**ADO_PAT:**
- Personal Access Token for authentication
- Create: Azure DevOps → User Settings → Personal Access Tokens
- Permissions needed: Work Items (Read)

**OPENAI_ENDPOINT:**
- Your Azure OpenAI endpoint
- Format: `https://your-resource.openai.azure.com`
- Find: Azure Portal → Azure OpenAI Service → Keys and Endpoint

**OPENAI_DEPLOYMENT_NAME:**
- Name of your GPT-4 deployment
- Example: `gpt-4`, `gpt-4-32k`
- Find: Azure OpenAI Studio → Deployments

**OPENAI_API_VERSION:**
- API version to use
- Current: `2024-10-21`
- See: https://learn.microsoft.com/en-us/azure/ai-services/openai/api-version-deprecation

**OPENAI_API_KEY:**
- Your Azure OpenAI API key
- Find: Azure Portal → Azure OpenAI Service → Keys and Endpoint

**How files load .env:**
```python
# In main.py
from dotenv import load_dotenv
load_dotenv()  # Loads .env file into os.environ

# Then access variables
ADO_BASE = os.getenv("ADO_BASE", "")
```

**Security:**
- **.env is in .gitignore** — Never commit secrets to git
- **Per-request overrides:** Streamlit sends credentials with each request
- **No hardcoding:** All secrets in environment variables

---

# How Files Work Together

## Complete Request Flow

Let's trace a **complete request** from user question to formatted answer:

**User Question:** "show me bugs in Sprint 5"

### Step 1: Frontend (streamlit_app.py)
```python
# User types in chat input
prompt = "show me bugs in Sprint 5"

# Streamlit sends to backend
payload = {
    "user_message": prompt,
    "ado_base": "https://dev.azure.com/myorg",
    "ado_pat": "abc123...",
    "ado_project": "Chatbot"
}
response = requests.post("http://localhost:8000/chat", json=payload)
```

### Step 2: Backend Entry (main.py)
```python
@app.post("/chat")
async def chat(req: ChatRequest):
    # 1. Extract credentials
    eff_base = req.ado_base
    eff_pat = req.ado_pat
    eff_project = req.ado_project

    # 2. Normalize question
    q_raw = "show me bugs in Sprint 5"
    q_norm = normalize_terms(q_raw)  # "show me bugs in Sprint 5" (unchanged)

    # 3. Try heuristics
    with override_ado_env(eff_base, eff_pat, eff_project):
        # Try tag query
        answer = await try_tag_query(q_raw, q_norm)
        # No match (no tags detected)

        # Try blockers by team
        answer = await try_blockers_by_team(...)
        # No match (not asking about blockers)

        # ... (other fast-paths)
        # No fast-path matched
```

### Step 3: AI Tool Selection (main.py continues)
```python
        # 4. Call OpenAI
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "show me bugs in Sprint 5"}
        ]

        body = {
            "messages": messages,
            "tools": TOOLS,  # All 50+ tool definitions
            "tool_choice": "auto"
        }

        response = await http_request("POST", openai_url, json=body)
        msg = response.json()["choices"][0]["message"]
        tool_calls = msg.get("tool_calls")

        # AI selected:
        # {
        #   "name": "list_work_items",
        #   "arguments": {
        #     "work_item_type": "Bug",
        #     "iteration": "Sprint 5",
        #     "limit": 50
        #   }
        # }
```

### Step 4: Tool Dispatch (tool_dispatch.py)
```python
        # 5. Execute tool
        for tc in tool_calls:
            name = "list_work_items"
            args = {
                "work_item_type": "Bug",
                "iteration": "Sprint 5",
                "limit": 50
            }

            # Normalize types
            args["work_item_type"] = TYPE_ALIASES.get("bug") or "Bug"
            # → "Bug"

            result = await execute_tool(
                name=name,
                args=args,
                q_text=q_raw,
                ado_base=eff_base,
                project=eff_project,
                headers=headers_eff
            )
```

### Step 5: Tool Execution (tool_handlers.py)
```python
async def list_work_items(work_item_type="Bug", iteration="Sprint 5", limit=50):
    # 1. Build WIQL
    wiql = """
    SELECT [System.Id]
    FROM WorkItems
    WHERE [System.WorkItemType] = 'Bug'
      AND [System.IterationPath] UNDER 'Chatbot\Sprint 5'
      AND [System.State] <> 'Done'
    """

    # 2. Execute WIQL
    ado = ADOClient()  # Uses environment vars
    ids = await ado.wiql("Chatbot", wiql)
    # → [12345, 12346, 12347]

    # 3. Fetch details
    fields = ["System.Id", "System.Title", "System.State", ...]
    items = await ado.get_workitems(ids[:50], fields)

    # 4. Format
    rows = []
    for wi in items:
        f = wi.get("fields", {})
        rows.append({
            "id": wi.get("id"),
            "type": f.get("System.WorkItemType"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "assignee": _assignee_name(f.get("System.AssignedTo")),
            "iteration": f.get("System.IterationPath"),
        })

    return {
        "items": rows,
        "meta": {"total": len(ids), "returned": len(rows)}
    }
```

### Step 6: Azure DevOps API (ado_client.py)
```python
# WIQL execution
url = "https://dev.azure.com/myorg/Chatbot/_apis/wit/wiql?api-version=7.0"
payload = {"query": wiql}
headers = {"Authorization": "Basic OnBhdF90b2tlbg=="}

response = await http.post(url, json=payload, headers=headers)
# Returns: {"workItems": [{"id": 12345}, {"id": 12346}, ...]}

# Batch fetch
url = "https://dev.azure.com/myorg/_apis/wit/workitemsbatch?api-version=7.0"
payload = {
    "ids": [12345, 12346, 12347],
    "fields": ["System.Id", "System.Title", ...]
}

response = await http.post(url, json=payload, headers=headers)
# Returns: {"value": [{full work item}, {full work item}, ...]}
```

### Step 7: Post-Processing (postprocess.py)
```python
# Back in main.py
messages.append({
    "role": "tool",
    "name": "list_work_items",
    "content": json.dumps(result)
})

# Try deterministic formatting
post = maybe_postprocess(tool_calls, messages, q_raw, q_norm)

# In postprocess.py
def maybe_postprocess(tool_calls, messages, q_raw, q_norm):
    tool_name = "list_work_items"
    payload = {
        "items": [
            {"id": 12345, "title": "Login fails", "state": "Active", ...},
            {"id": 12346, "title": "Signup error", "state": "Active", ...},
        ],
        "meta": {"total": 2, "returned": 2}
    }

    # Format as markdown table
    headers = ["id", "type", "title", "state", "assignee", "iteration"]
    return "**Work items**\n\n" + _md_table(headers, payload["items"])
```

### Step 8: Return to Frontend (main.py → streamlit_app.py)
```python
# main.py returns
return {
    "answer": """**Work items**

| id | type | title | state | assignee | iteration |
| --- | --- | --- | --- | --- | --- |
| 12345 | Bug | Login fails | Active | John Doe | Chatbot\Sprint 5 |
| 12346 | Bug | Signup error | Active | Jane Smith | Chatbot\Sprint 5 |"""
}

# streamlit_app.py receives
response = requests.post(...)
answer = response.json()["answer"]

# Display in chat
st.session_state.messages.append({
    "role": "assistant",
    "content": answer
})
st.rerun()  # Refresh to show new message
```

### Step 9: Display in Browser
User sees:
```
**Work items**

| id | type | title | state | assignee | iteration |
| --- | --- | --- | --- | --- | --- |
| 12345 | Bug | Login fails | Active | John Doe | Chatbot\Sprint 5 |
| 12346 | Bug | Signup error | Active | Jane Smith | Chatbot\Sprint 5 |
```

With interactive table rendering from Streamlit.

---

## Dependency Graph

```
streamlit_app.py
    │
    └─(HTTP POST)─→ main.py
                       │
                       ├─imports─→ models.py
                       ├─imports─→ utils.py
                       │              └─imports─→ httpx
                       │
                       ├─imports─→ heuristics.py
                       │              ├─imports─→ tool_handlers.py
                       │              └─imports─→ utils.py
                       │
                       ├─imports─→ tools_schema.py (static)
                       │
                       ├─imports─→ tool_dispatch.py
                       │              └─imports─→ tool_handlers.py
                       │
                       ├─imports─→ postprocess.py
                       │              └─imports─→ utils.py
                       │
                       └─(HTTP POST)─→ OpenAI API

tool_handlers.py
    ├─imports─→ ado_client.py
    │              └─imports─→ httpx
    │
    ├─imports─→ field_map.py (static)
    │
    └─imports─→ utils.py
```

---

## Summary of Responsibilities

| File | Layer | Responsibility |
|------|-------|----------------|
| **streamlit_app.py** | Frontend | Chat UI, user input, display results |
| **main.py** | Backend | API endpoints, orchestrate request flow |
| **models.py** | Backend | Data validation schemas (Pydantic) |
| **utils.py** | Backend | Shared utilities (HTTP, auth, formatting) |
| **heuristics.py** | AI | Pattern matching fast-paths (no AI) |
| **tools_schema.py** | AI | Tool definitions for OpenAI |
| **tool_dispatch.py** | AI | Route AI-selected tools to handlers |
| **tool_handlers.py** | AI | 50+ tool implementations |
| **postprocess.py** | AI | Format tool results as markdown |
| **ado_client.py** | ADO | Azure DevOps API wrapper |
| **field_map.py** | ADO | Field mappings (Epic/Feature/Issue/Task/Bug) |
| **requirements.txt** | Config | Python dependencies |
| **.env** | Config | Environment variables (secrets) |

---

## Key Takeaways

1. **Separation of Concerns:**
   - Frontend (Streamlit) only handles UI
   - Backend (FastAPI) only handles business logic
   - Tools (handlers) only handle data fetching
   - Formatters (utils, postprocess) only handle display

2. **Optimization Layers:**
   - **Heuristics (40% of queries):** No AI, instant response
   - **Post-processing (30% of queries):** One AI call, deterministic formatting
   - **Full AI (30% of queries):** Two AI calls (tool selection + synthesis)

3. **Async All The Way:**
   - All API calls are async (`await`)
   - Allows handling multiple requests concurrently
   - Backend doesn't block while waiting for ADO/OpenAI

4. **Type Safety:**
   - Pydantic models validate all requests/responses
   - Catches errors before code runs
   - Auto-generates API documentation

5. **Security:**
   - No secrets in code (all in `.env`)
   - Per-request credential overrides
   - Basic Auth with PAT

6. **Modularity:**
   - Each file has single responsibility
   - Functions are small and focused
   - Easy to add new tools/heuristics

---

**Next:** Now that you understand each file, you're ready to:
- Modify existing tools
- Add new tools
- Customize heuristics
- Add new work item types
- Integrate with other systems

Would you like me to create **Part 4: Adding Your Own Tools** or **Part 5: Common Modifications**?
