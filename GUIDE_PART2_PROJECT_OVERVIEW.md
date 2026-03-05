# ADO-BOT PROJECT GUIDE - PART 2: HOW YOUR PROJECT WORKS

**Understanding Your Specific ADO-Bot Implementation**

---

## TABLE OF CONTENTS

1. [What Is This Project?](#what-is-this-project)
2. [The Problem It Solves](#the-problem-it-solves)
3. [High-Level Architecture](#high-level-architecture)
4. [Technology Stack](#technology-stack)
5. [Project Structure](#project-structure)
6. [How Data Flows](#how-data-flows)
7. [Component Interactions](#component-interactions)
8. [System Architecture Diagrams](#system-architecture-diagrams)
9. [How the Backend Works](#how-the-backend-works)
10. [How the Frontend Works](#how-the-frontend-works)
11. [How AI Uses Tools](#how-ai-uses-tools)
12. [How It Talks to Azure DevOps](#how-it-talks-to-azure-devops)
13. [How Data Gets Cleaned](#how-data-gets-cleaned)
14. [Quick Reference](#quick-reference)

---

## WHAT IS THIS PROJECT?

### Simple Explanation

**ADO-Bot** is a chatbot that lets you ask questions about your Azure DevOps data in plain English and get instant, formatted answers.

Instead of:
- Opening Azure DevOps website
- Clicking through multiple menus
- Learning WIQL (Work Item Query Language)
- Running complex queries
- Exporting to Excel to analyze
- Repeating for every new question

You can:
- Type: "Show me bugs in Sprint 5"
- Get: A nicely formatted table with all bugs
- Ask follow-ups: "Which ones are high priority?"
- Get: Filtered results instantly

### Restaurant Analogy

**Traditional Azure DevOps:**
```
You: Go to the kitchen (website)
You: Open the recipe book (query builder)
You: Write a complex recipe (WIQL query)
You: Cook it yourself (run query)
You: Serve it yourself (format results)
```

**ADO-Bot:**
```
You: "I'd like to see the bugs in Sprint 5"
Bot: "Coming right up!" → fetches data → formats nicely
Bot: "Here are 3 bugs..." (beautiful table)
```

### Real Examples

**Question 1:**
```
YOU: "Show me high priority bugs"

BOT: **High Priority Bugs**

| id  | title                     | priority | state  | assignee   |
|-----|---------------------------|----------|--------|------------|
| 123 | Login crashes on mobile   | 1        | Doing  | John Doe   |
| 456 | Payment API timeout       | 1        | To Do  | Jane Smith |
| 789 | Data loss on network fail | 2        | Doing  | Bob Jones  |

3 high-priority bugs found.
```

**Question 2:**
```
YOU: "What's the velocity for the Payments team in Sprint 5?"

BOT: **Velocity by Team - Sprint 5**

| team     | planned | completed | % complete |
|----------|---------|-----------|------------|
| Payments | 25.0    | 20.0      | 80%        |

The Payments team completed 20 out of 25 planned story points (80% completion).
```

**Question 3:**
```
YOU: "Show me work assigned to John in the current sprint"

BOT: **Work Assigned to John**

| id  | type | title                | state  | iteration |
|-----|------|----------------------|--------|-----------|
| 101 | Task | Write unit tests     | Doing  | Sprint 5  |
| 102 | Bug  | Fix login validation | To Do  | Sprint 5  |
| 103 | Task | Code review          | To Do  | Sprint 5  |

John has 3 items assigned in Sprint 5.
```

---

## THE PROBLEM IT SOLVES

### Without ADO-Bot

**Scenario:** You're a manager and want to check on sprint progress.

**Step 1:** Open Azure DevOps website
```
Time: 10 seconds (loading, login)
```

**Step 2:** Navigate to Boards → Queries
```
Time: 15 seconds (clicking, waiting)
```

**Step 3:** Create or find a query
```
Time: 2 minutes (remembering WIQL syntax, typing)

Example WIQL:
SELECT [System.Id], [System.Title], [System.State]
FROM WorkItems
WHERE [System.TeamProject] = @project
  AND [System.WorkItemType] = 'Bug'
  AND [System.IterationPath] = 'MyProject\Release 1\Sprint 5'
  AND [Microsoft.VSTS.Common.Priority] <= 2
ORDER BY [Microsoft.VSTS.Common.Priority] ASC
```

**Step 4:** Run query and wait
```
Time: 10 seconds
```

**Step 5:** Export to Excel for better formatting
```
Time: 30 seconds
```

**Step 6:** Format in Excel
```
Time: 2 minutes (adjusting columns, sorting)
```

**Step 7:** Share with team
```
Time: 1 minute (copy, paste into email/Slack)
```

**Total time: ~6 minutes per question**

And if you want to ask a slightly different question? Start over!

### With ADO-Bot

**Step 1:** Type question
```
YOU: "Show me high priority bugs in Sprint 5"
Time: 5 seconds
```

**Step 2:** Get answer
```
BOT: [Beautiful formatted table]
Time: 3 seconds
```

**Step 3:** Follow-up question
```
YOU: "Who's assigned to the most bugs?"
BOT: [Grouped summary]
Time: 3 seconds
```

**Total time: ~11 seconds for multiple questions**

**Time saved: ~97% reduction!**

### Who Benefits?

**1. Engineering Managers**
- Quick sprint health checks
- Track team velocity
- Identify blockers
- Monitor bug trends

**2. Scrum Masters**
- Sprint planning
- Standup preparation
- Carryover analysis
- Workload balancing

**3. Product Owners**
- Backlog health
- Feature progress
- Dependency tracking
- Priority management

**4. Developers**
- "What am I working on?"
- "What's blocked?"
- "What's in code review?"

**5. Leadership**
- High-level metrics
- Cross-team visibility
- Trend analysis
- Forecasting

---

## HIGH-LEVEL ARCHITECTURE

### The Big Picture

```
┌─────────────────────────────────────────────────────────────┐
│                         YOUR COMPUTER                       │
│                                                             │
│  ┌──────────────────┐              ┌──────────────────┐   │
│  │   FRONTEND       │              │    BACKEND       │   │
│  │   (Streamlit)    │◄────────────►│    (FastAPI)     │   │
│  │                  │   HTTP       │                  │   │
│  │  localhost:8501  │              │  localhost:8000  │   │
│  └──────────────────┘              └─────────┬────────┘   │
│                                               │            │
└───────────────────────────────────────────────┼────────────┘
                                                │
                                                │ HTTPS
                                                │
                        ┌───────────────────────┼───────────────────────┐
                        │                       │                       │
                        ↓                       ↓                       ↓
              ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐
              │   AZURE DEVOPS   │  │     OPENAI       │  │   ENVIRONMENT    │
              │       API        │  │   GPT-4 API      │  │    VARIABLES     │
              │                  │  │                  │  │                  │
              │ Work Items Data  │  │ Tool Selection   │  │ ADO_PAT, Keys    │
              └──────────────────┘  └──────────────────┘  └──────────────────┘
```

### Three-Layer Architecture

**Layer 1: Presentation (Frontend)**
- **Technology:** Streamlit
- **Purpose:** User interface
- **Runs on:** Your browser (localhost:8501)
- **Does:**
  - Shows chat interface
  - Accepts user questions
  - Displays formatted answers

**Layer 2: Application (Backend)**
- **Technology:** FastAPI
- **Purpose:** Business logic and orchestration
- **Runs on:** Python server (localhost:8000)
- **Does:**
  - Receives questions
  - Calls AI to understand intent
  - Executes appropriate tools
  - Formats responses
  - Returns answers

**Layer 3: Data (External Services)**
- **Azure DevOps:** Work item data
- **OpenAI:** AI intelligence
- **Environment:** Configuration and credentials

### Communication Flow

```
1. USER types question in browser
        ↓
2. STREAMLIT sends HTTP POST to FastAPI
        ↓
3. FASTAPI receives question
        ↓
4. FASTAPI calls OPENAI with question + tools list
        ↓
5. OPENAI analyzes and picks appropriate tool
        ↓
6. FASTAPI executes tool (queries AZURE DEVOPS)
        ↓
7. AZURE DEVOPS returns raw JSON data
        ↓
8. FASTAPI formats data into markdown tables
        ↓
9. FASTAPI sends formatted answer back to STREAMLIT
        ↓
10. STREAMLIT displays beautiful table to USER
```

---

## TECHNOLOGY STACK

### Frontend

**Streamlit 1.36.0**
- **What:** Python framework for building web apps
- **Why:** Create UI with just Python (no HTML/CSS/JavaScript)
- **Used for:**
  - Chat interface
  - Text input boxes
  - Displaying formatted markdown
  - Session management (conversation history)

**Requests 2.32.0+**
- **What:** HTTP library for Python
- **Why:** Simple API for making HTTP calls
- **Used for:** Sending questions to backend

### Backend

**FastAPI**
- **What:** Modern Python web framework
- **Why:** Fast, async, automatic validation, auto-docs
- **Used for:**
  - Creating REST API endpoints
  - Receiving questions
  - Validating requests
  - Returning responses

**Uvicorn[standard]**
- **What:** ASGI server
- **Why:** Runs FastAPI applications with async support
- **Used for:** Serving the backend API

**Pydantic (via FastAPI)**
- **What:** Data validation library
- **Why:** Automatic request/response validation
- **Used for:** Request/response models

### Communication

**httpx**
- **What:** Async HTTP client
- **Why:** Better async support than requests
- **Used for:**
  - Calling Azure DevOps API (async)
  - Making concurrent API calls

**Python-dotenv**
- **What:** Environment variable loader
- **Why:** Keep secrets out of code
- **Used for:** Loading .env file with credentials

### AI

**OpenAI API (GPT-4)**
- **What:** AI language model
- **Why:** Understands natural language, picks appropriate tools
- **Used for:**
  - Understanding user questions
  - Deciding which tools to call
  - Generating natural language responses

### Security

**certifi**
- **What:** SSL certificate bundle
- **Why:** Secure HTTPS connections
- **Used for:** Verifying SSL certificates

**cryptography**
- **What:** Cryptographic recipes
- **Why:** Secure data handling
- **Used for:** Secure token management

**Base64 encoding (built-in)**
- **What:** Binary-to-text encoding
- **Why:** Azure DevOps API authentication format
- **Used for:** Encoding Personal Access Tokens (PAT)

### Full Dependency List

From your `requirements.txt`:
```
FastAPI           - Web framework
httpx             - Async HTTP client
python-dotenv     - Environment variables
uvicorn[standard] - ASGI server
streamlit==1.36.0 - Frontend framework
requests>=2.32.0  - HTTP client (for Streamlit)
certifi           - SSL certificates
chardet           - Character encoding detection
cryptography      - Cryptographic operations
```

---

## PROJECT STRUCTURE

### File Organization

```
ado-bot/
│
├── 📄 main.py                    # Backend server (FastAPI)
├── 📄 streamlit_app.py          # Frontend UI (Streamlit)
│
├── 📁 Core Backend Files
│   ├── 📄 ado_client.py         # Azure DevOps API wrapper
│   ├── 📄 tool_handlers.py      # 50+ tool implementations
│   ├── 📄 tool_dispatch.py      # Route tool calls to handlers
│   ├── 📄 tools_schema.py       # Tool definitions for AI
│   ├── 📄 models.py             # Request/response models
│   └── 📄 postprocess.py        # Data formatting
│
├── 📁 Utilities
│   ├── 📄 utils.py              # Helper functions
│   ├── 📄 heuristics.py         # Fast pattern matching
│   └── 📄 field_map.py          # Azure DevOps field mappings
│
├── 📁 Configuration
│   ├── 📄 .env                  # Environment variables (secrets)
│   ├── 📄 .streamlit/config.toml # Streamlit configuration
│   └── 📄 requirements.txt      # Python dependencies
│
└── 📁 Documentation
    ├── 📄 README.md             # Project overview
    ├── 📄 GUIDE_PART1_FUNDAMENTALS.md
    └── 📄 GUIDE_PART2_PROJECT_OVERVIEW.md (this file)
```

### File Sizes & Line Counts

| File | Lines of Code | Purpose |
|------|--------------|---------|
| `tool_handlers.py` | ~3,059 | Largest - contains all 50+ tools |
| `main.py` | ~254 | Backend orchestration |
| `streamlit_app.py` | ~180 | Frontend UI |
| `tools_schema.py` | ~500 | Tool definitions for AI |
| `postprocess.py` | ~400 | Data formatting |
| `heuristics.py` | ~300 | Pattern matching |
| `ado_client.py` | ~100 | Azure DevOps wrapper |
| `tool_dispatch.py` | ~200 | Tool routing |
| `utils.py` | ~200 | Utilities |
| `field_map.py` | ~150 | Field mappings |
| `models.py` | ~30 | Data models |

**Total: ~5,400 lines of code**

### File Relationships

```
streamlit_app.py
    │
    └──► HTTP POST ──► main.py
                           │
                           ├──► heuristics.py (try fast paths)
                           │
                           ├──► OpenAI API (get tool selection)
                           │
                           ├──► tool_dispatch.py
                           │       │
                           │       └──► tool_handlers.py
                           │               │
                           │               └──► ado_client.py
                           │                       │
                           │                       └──► Azure DevOps API
                           │
                           ├──► postprocess.py (format results)
                           │
                           └──► Response ──► streamlit_app.py
```

### Key Files Deep Dive

**1. main.py - The Orchestrator**
```python
Purpose: Backend entry point
Responsibilities:
  - Create FastAPI app
  - Define /health and /chat endpoints
  - Receive user questions
  - Try heuristics first
  - Call OpenAI if needed
  - Execute tools
  - Format responses
  - Return answers

Key Endpoints:
  GET  /health → {"ok": true}
  POST /chat   → {"answer": "..."}
```

**2. streamlit_app.py - The Interface**
```python
Purpose: User interface
Responsibilities:
  - Display chat interface
  - Accept user input
  - Send questions to backend
  - Display formatted answers
  - Manage conversation history
  - Handle configuration (credentials)

Key Components:
  - Chat input box
  - Message display
  - Configuration sidebar
  - Clear/download buttons
```

**3. ado_client.py - The Azure DevOps Connector**
```python
Purpose: Azure DevOps API wrapper
Responsibilities:
  - Authenticate with PAT token
  - Execute WIQL queries
  - Fetch work item details
  - Handle API errors

Key Methods:
  - wiql(project, query) → list of IDs
  - get_workitems(ids, fields) → work item data
```

**4. tool_handlers.py - The Workers**
```python
Purpose: Implement all tools
Responsibilities:
  - 50+ tool functions
  - Query Azure DevOps
  - Process data
  - Return structured results

Categories:
  - List/Query tools (list_work_items, find_items_by_tag)
  - Velocity tools (velocity_by_team, velocity_trend)
  - Blocker tools (top_blockers, unresolved_dependencies)
  - Assignment tools (assigned_work_items)
  - Forecast tools (forecast_feature_completion)
  - Hygiene tools (stories_missing_estimates)
```

**5. tool_dispatch.py - The Router**
```python
Purpose: Route tool calls to handlers
Responsibilities:
  - Map tool names to functions
  - Handle special cases
  - Normalize parameters

Flow:
  AI says "use tool X" → dispatch → execute X → return result
```

**6. tools_schema.py - The Tool Menu**
```python
Purpose: Define tools for AI
Responsibilities:
  - List all available tools
  - Describe what each tool does
  - Define parameters
  - Provide usage hints

Format:
  {
    "name": "tool_name",
    "description": "What it does",
    "parameters": {...}
  }
```

**7. postprocess.py - The Formatter**
```python
Purpose: Format raw data into markdown
Responsibilities:
  - Convert JSON to tables
  - Add summaries
  - Format dates/numbers
  - Handle special cases

Output:
  Markdown tables ready for Streamlit
```

**8. heuristics.py - The Fast Path**
```python
Purpose: Pattern matching for common queries
Responsibilities:
  - Detect common patterns
  - Execute directly (skip AI)
  - Return formatted results
  - Save time and money

Patterns:
  - "show items tagged X"
  - "velocity trend"
  - "blockers by team"
  - "carryover from Sprint X to Y"
```

**9. field_map.py - The Translator**
```python
Purpose: Map Azure DevOps fields
Responsibilities:
  - Define which fields to fetch per type
  - Map technical names to display names
  - Organize field lists

Example:
  "Story Points" → "Microsoft.VSTS.Scheduling.StoryPoints"
```

**10. utils.py - The Helpers**
```python
Purpose: Shared utility functions
Responsibilities:
  - Normalize terminology
  - Extract iteration names
  - Format output
  - Common patterns

Functions:
  - normalize_terms()
  - extract_iteration()
  - format_assigned_md()
```

**11. models.py - The Contracts**
```python
Purpose: Define data structures
Responsibilities:
  - Define request format
  - Define response format
  - Automatic validation

Models:
  - ChatRequest (what /chat accepts)
```

---

## HOW DATA FLOWS

### Complete Data Journey

Let's trace what happens when you ask: **"Show me bugs in Sprint 5"**

### PHASE 1: User Input (Frontend)

**Location:** Browser → Streamlit (localhost:8501)

```
┌─────────────────────────────────┐
│  Streamlit Web Interface        │
│                                 │
│  YOU: Show me bugs in Sprint 5  │ ← User types here
│       [Enter]                   │
└─────────────────────────────────┘
```

**Code:** `streamlit_app.py:72-100`
```python
# User types in chat input
user_message = st.chat_input("Ask about your Azure DevOps data...")

if user_message:
    # Display user message
    st.session_state.messages.append({
        "role": "user",
        "content": user_message
    })
```

**Data at this point:**
```python
user_message = "Show me bugs in Sprint 5"
```

---

### PHASE 2: HTTP Request (Frontend → Backend)

**Location:** Streamlit → FastAPI

```
FRONTEND (Streamlit)                    BACKEND (FastAPI)
localhost:8501                          localhost:8000
      │                                       │
      │  HTTP POST /chat                     │
      │  {                                    │
      │    "user_message": "Show...",        │
      │    "ado_base": "https://...",        │
      │    "ado_pat": "token",               │
      │    "ado_project": "MyProject"        │
      │  }                                    │
      ├──────────────────────────────────────►│
```

**Code:** `streamlit_app.py:105-115`
```python
response = requests.post(
    f"{backend_url}/chat",  # http://localhost:8000/chat
    json={
        "user_message": user_message,
        "ado_base": ado_base,
        "ado_pat": ado_pat,
        "ado_project": ado_project
    },
    timeout=120
)
```

**HTTP Request:**
```http
POST http://localhost:8000/chat
Content-Type: application/json

{
  "user_message": "Show me bugs in Sprint 5",
  "ado_base": "https://dev.azure.com/myorg",
  "ado_pat": "abc123xyz",
  "ado_project": "MyProject"
}
```

---

### PHASE 3: Request Reception (Backend)

**Location:** FastAPI receives and validates

**Code:** `main.py:68-85`
```python
@app.post("/chat")
async def chat(req: ChatRequest):  # ← FastAPI validates against model
    # Extract question
    q_raw = req.user_message.strip()
    # q_raw = "Show me bugs in Sprint 5"

    # Set environment variables
    os.environ["ADO_BASE"] = req.ado_base
    os.environ["ADO_PAT"] = req.ado_pat
    os.environ["ADO_PROJECT"] = req.ado_project

    # Normalize terminology
    q_norm = normalize_terms(q_raw)
    # q_norm = "show me bugs in iteration 5"
```

**Data transformations:**
```python
# Input
req = {
    "user_message": "Show me bugs in Sprint 5",
    "ado_base": "https://dev.azure.com/myorg",
    "ado_pat": "abc123xyz",
    "ado_project": "MyProject"
}

# After normalization
q_raw = "Show me bugs in Sprint 5"
q_norm = "show me bugs in iteration 5"  # "sprint" → "iteration"
```

---

### PHASE 4: Heuristic Check (Fast Path Attempt)

**Location:** Backend checks for pattern matches

**Code:** `main.py:90-120`
```python
# Try heuristics first (skip AI if possible)
answer = await try_tag_query(q_raw, q_norm, ...)
if answer:
    return {"answer": answer}

answer = await try_velocity_trend(q_raw, q_norm, ...)
if answer:
    return {"answer": answer}

# ... more heuristic checks

# No heuristic matched - need AI
```

**For our question:**
```
"Show me bugs in Sprint 5"
  ↓
Checking heuristics...
  ❌ Not a tag query
  ❌ Not a velocity trend
  ❌ Not a blocker query
  ❌ No heuristic matches

→ Continue to AI
```

---

### PHASE 5: AI Request (Backend → OpenAI)

**Location:** Backend asks AI which tool to use

**Code:** `main.py:125-155`
```python
# Build conversation
messages = [
    {
        "role": "system",
        "content": """You are an Azure DevOps assistant.
        You can call tools to retrieve data.
        Available work item types: Issue, Task, Bug, Feature, Epic."""
    },
    {
        "role": "user",
        "content": "Show me bugs in Sprint 5"
    }
]

# Call OpenAI
response = await openai.chat.completions.create(
    model="gpt-4",
    messages=messages,
    tools=TOOLS,  # List of 50+ tools
    tool_choice="auto"
)
```

**What gets sent to OpenAI:**
```json
{
  "model": "gpt-4",
  "messages": [
    {
      "role": "system",
      "content": "You are an Azure DevOps assistant..."
    },
    {
      "role": "user",
      "content": "Show me bugs in Sprint 5"
    }
  ],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "list_work_items",
        "description": "List work items with filters...",
        "parameters": {
          "work_item_type": {"type": "string"},
          "iteration": {"type": "string"},
          "limit": {"type": "integer"}
        }
      }
    },
    // ... 50+ more tools
  ]
}
```

---

### PHASE 6: AI Response (OpenAI → Backend)

**Location:** OpenAI analyzes and picks tool

**AI's thinking process:**
```
User wants: "bugs in Sprint 5"
  - "bugs" → work_item_type = "Bug"
  - "Sprint 5" → iteration = "Sprint 5"

Best tool: list_work_items
Parameters:
  - work_item_type: "Bug"
  - iteration: "Sprint 5"
  - limit: 50 (default)
```

**OpenAI Response:**
```json
{
  "choices": [{
    "message": {
      "role": "assistant",
      "content": null,
      "tool_calls": [{
        "id": "call_abc123",
        "type": "function",
        "function": {
          "name": "list_work_items",
          "arguments": "{\"work_item_type\": \"Bug\", \"iteration\": \"Sprint 5\", \"limit\": 50}"
        }
      }]
    }
  }]
}
```

---

### PHASE 7: Tool Extraction (Backend)

**Location:** Backend parses AI's decision

**Code:** `main.py:160-175`
```python
tool_calls = response.choices[0].message.tool_calls

if tool_calls:
    tool_call = tool_calls[0]

    # Extract tool name
    tool_name = tool_call.function.name
    # tool_name = "list_work_items"

    # Extract arguments
    tool_args = json.loads(tool_call.function.arguments)
    # tool_args = {
    #     "work_item_type": "Bug",
    #     "iteration": "Sprint 5",
    #     "limit": 50
    # }
```

**Data at this point:**
```python
tool_name = "list_work_items"
tool_args = {
    "work_item_type": "Bug",
    "iteration": "Sprint 5",
    "limit": 50
}
```

---

### PHASE 8: Tool Dispatch (Backend)

**Location:** Router sends to handler

**Code:** `tool_dispatch.py:30-60`
```python
async def execute_tool(name, args, ...):
    from tool_handlers import list_work_items

    if name == "list_work_items":
        return await list_work_items(**args)
    # ... other tools
```

**Flow:**
```
main.py
   │
   └──► tool_dispatch.execute_tool("list_work_items", {...})
            │
            └──► tool_handlers.list_work_items(
                     work_item_type="Bug",
                     iteration="Sprint 5",
                     limit=50
                 )
```

---

### PHASE 9: Tool Execution (Backend → Azure DevOps)

**Location:** Tool handler queries Azure DevOps

**Code:** `tool_handlers.py::list_work_items` (simplified)
```python
async def list_work_items(
    work_item_type="Bug",
    iteration="Sprint 5",
    limit=50
):
    # 1. Get project name
    project = os.environ["ADO_PROJECT"]  # "MyProject"

    # 2. Create ADO client
    ado = ADOClient()

    # 3. Resolve iteration to full path
    it_path = await _resolve_iteration(iteration)
    # it_path = "MyProject\\Release 1\\Sprint 5"

    # 4. Build WIQL query
    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.TeamProject] = @project
      AND [System.WorkItemType] = 'Bug'
      AND ([System.IterationPath] = '{it_path}'
           OR [System.IterationPath] UNDER '{it_path}')
    ORDER BY [System.ChangedDate] DESC
    """

    # 5. Execute query (get IDs only)
    ids = await ado.wiql(project, wiql)
    # ids = [123, 456, 789]

    # 6. Fetch full details
    fields = [
        "System.Id", "System.Title", "System.State",
        "System.AssignedTo", "System.AreaPath",
        "System.IterationPath", "Microsoft.VSTS.Common.Priority"
    ]
    items = await ado.get_workitems(ids, fields)

    # 7. Format results
    rows = []
    for it in items:
        f = it.get("fields", {})
        rows.append({
            "id": f.get("System.Id"),
            "type": f.get("System.WorkItemType"),
            "title": f.get("System.Title"),
            "state": f.get("System.State"),
            "assignee": _assignee_name(f.get("System.AssignedTo")),
            "area": f.get("System.AreaPath"),
            "iteration": f.get("System.IterationPath"),
            "priority": f.get("Microsoft.VSTS.Common.Priority")
        })

    return {
        "items": rows,
        "meta": {"total": len(ids), "returned": len(rows)}
    }
```

**Sub-steps in tool execution:**

**9a. Resolve iteration name**
```python
# Convert "Sprint 5" to full path
it_path = await _resolve_iteration("Sprint 5")
# it_path = "MyProject\\Release 1\\Sprint 5"
```

**9b. Execute WIQL query**
```python
# ado_client.py::wiql
async def wiql(self, project, query):
    url = f"{ADO_BASE}/{project}/_apis/wit/wiql?api-version=7.0"

    async with httpx.AsyncClient() as http:
        response = await http.post(
            url,
            json={"query": query},
            headers=self.headers  # Contains PAT auth
        )

    data = response.json()
    return [item["id"] for item in data["workItems"]]
```

**9c. HTTP Request to Azure DevOps**
```http
POST https://dev.azure.com/myorg/MyProject/_apis/wit/wiql?api-version=7.0
Authorization: Basic OnlrLXNlY3JldC10b2tlbg==
Content-Type: application/json

{
  "query": "SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project AND [System.WorkItemType] = 'Bug' AND ..."
}
```

---

### PHASE 10: Azure DevOps Response

**Location:** Azure DevOps returns work item IDs

**Response from Azure DevOps:**
```json
{
  "queryType": "flat",
  "queryResultType": "workItem",
  "asOf": "2024-01-15T10:30:00Z",
  "workItems": [
    {"id": 123, "url": "https://dev.azure.com/myorg/_apis/wit/workItems/123"},
    {"id": 456, "url": "https://dev.azure.com/myorg/_apis/wit/workItems/456"},
    {"id": 789, "url": "https://dev.azure.com/myorg/_apis/wit/workItems/789"}
  ]
}
```

**Parsed to:**
```python
ids = [123, 456, 789]
```

---

### PHASE 11: Fetch Work Item Details

**Location:** Get full details for each ID

**Code:** `ado_client.py::get_workitems`
```python
async def get_workitems(self, ids, fields):
    url = f"{ADO_BASE}/_apis/wit/workitemsbatch?api-version=7.0"

    body = {
        "ids": [123, 456, 789],
        "fields": [
            "System.Id", "System.Title", "System.State",
            "System.AssignedTo", "System.AreaPath",
            "System.IterationPath", "Microsoft.VSTS.Common.Priority"
        ]
    }

    async with httpx.AsyncClient() as http:
        response = await http.post(url, json=body, headers=self.headers)

    return response.json()["value"]
```

**HTTP Request:**
```http
POST https://dev.azure.com/myorg/_apis/wit/workitemsbatch?api-version=7.0
Authorization: Basic OnlrLXNlY3JldC10b2tlbg==

{
  "ids": [123, 456, 789],
  "fields": ["System.Id", "System.Title", ...]
}
```

**Azure DevOps Response:**
```json
{
  "count": 3,
  "value": [
    {
      "id": 123,
      "rev": 5,
      "fields": {
        "System.Id": 123,
        "System.Title": "Login page crashes on mobile",
        "System.WorkItemType": "Bug",
        "System.State": "Doing",
        "System.AssignedTo": {
          "displayName": "John Doe",
          "uniqueName": "john@company.com",
          "id": "abc-123"
        },
        "System.AreaPath": "MyProject\\Payments",
        "System.IterationPath": "MyProject\\Release 1\\Sprint 5",
        "Microsoft.VSTS.Common.Priority": 1
      }
    },
    {
      "id": 456,
      "fields": {
        "System.Id": 456,
        "System.Title": "Button styling broken in dark mode",
        "System.WorkItemType": "Bug",
        "System.State": "To Do",
        "System.AssignedTo": {
          "displayName": "Jane Smith",
          "uniqueName": "jane@company.com"
        },
        "System.AreaPath": "MyProject\\Mobile",
        "System.IterationPath": "MyProject\\Release 1\\Sprint 5",
        "Microsoft.VSTS.Common.Priority": 2
      }
    },
    {
      "id": 789,
      "fields": {
        "System.Id": 789,
        "System.Title": "Memory leak in payment processing",
        "System.WorkItemType": "Bug",
        "System.State": "Done",
        "System.AssignedTo": {
          "displayName": "Bob Jones",
          "uniqueName": "bob@company.com"
        },
        "System.AreaPath": "MyProject\\Payments",
        "System.IterationPath": "MyProject\\Release 1\\Sprint 5",
        "Microsoft.VSTS.Common.Priority": 1
      }
    }
  ]
}
```

---

### PHASE 12: Data Processing (Backend)

**Location:** Tool handler formats the data

**Code:** Still in `tool_handlers.py::list_work_items`
```python
# Format results
rows = []
for it in items:
    f = it.get("fields", {})
    rows.append({
        "id": f.get("System.Id"),
        "type": f.get("System.WorkItemType"),
        "title": f.get("System.Title"),
        "state": f.get("System.State"),
        "assignee": _assignee_name(f.get("System.AssignedTo")),
        "area": f.get("System.AreaPath"),
        "iteration": f.get("System.IterationPath"),
        "priority": f.get("Microsoft.VSTS.Common.Priority")
    })

return {
    "items": rows,
    "meta": {"total": 3, "returned": 3}
}
```

**Result:**
```python
{
    "items": [
        {
            "id": 123,
            "type": "Bug",
            "title": "Login page crashes on mobile",
            "state": "Doing",
            "assignee": "John Doe",
            "area": "MyProject\\Payments",
            "iteration": "MyProject\\Release 1\\Sprint 5",
            "priority": 1
        },
        {
            "id": 456,
            "type": "Bug",
            "title": "Button styling broken in dark mode",
            "state": "To Do",
            "assignee": "Jane Smith",
            "area": "MyProject\\Mobile",
            "iteration": "MyProject\\Release 1\\Sprint 5",
            "priority": 2
        },
        {
            "id": 789,
            "type": "Bug",
            "title": "Memory leak in payment processing",
            "state": "Done",
            "assignee": "Bob Jones",
            "area": "MyProject\\Payments",
            "iteration": "MyProject\\Release 1\\Sprint 5",
            "priority": 1
        }
    ],
    "meta": {
        "total": 3,
        "returned": 3
    }
}
```

---

### PHASE 13: Post-Processing (Backend)

**Location:** Format into markdown table

**Code:** `postprocess.py`
```python
def maybe_postprocess(tool_calls, messages, q_raw, q_norm):
    tool_name = tool_calls[0].function.name  # "list_work_items"
    result = json.loads(messages[-1]["content"])  # Tool result

    if tool_name == "list_work_items":
        return format_list_work_items(result, q_raw)


def format_list_work_items(data, q_raw):
    items = data["items"]
    meta = data["meta"]

    if not items:
        return "No work items found."

    # Build markdown table
    md = "**Work items**\n\n"
    md += "| id | type | title | state | assignee | area | priority |\n"
    md += "|---|---|---|---|---|---|---|\n"

    for item in items:
        md += f"| {item['id']} "
        md += f"| {item['type']} "
        md += f"| {item['title']} "
        md += f"| {item['state']} "
        md += f"| {item['assignee']} "
        md += f"| {item['area'].split('\\')[-1]} "  # Just team name
        md += f"| {item['priority']} |\n"

    md += f"\nShowing {meta['returned']} of {meta['total']} items."

    return md
```

**Formatted output:**
```markdown
**Work items**

| id  | type | title                               | state  | assignee   | area     | priority |
|-----|------|-------------------------------------|--------|------------|----------|----------|
| 123 | Bug  | Login page crashes on mobile        | Doing  | John Doe   | Payments | 1        |
| 456 | Bug  | Button styling broken in dark mode  | To Do  | Jane Smith | Mobile   | 2        |
| 789 | Bug  | Memory leak in payment processing   | Done   | Bob Jones  | Payments | 1        |

Showing 3 of 3 items.
```

---

### PHASE 14: HTTP Response (Backend → Frontend)

**Location:** Backend sends answer back

**Code:** `main.py:210`
```python
return {"answer": formatted_answer}
```

**HTTP Response:**
```http
HTTP/1.1 200 OK
Content-Type: application/json
Content-Length: 456

{
  "answer": "**Work items**\n\n| id | type | title | state | assignee | area | priority |\n|---|---|---|---|---|---|---|\n| 123 | Bug | Login page crashes on mobile | Doing | John Doe | Payments | 1 |\n..."
}
```

---

### PHASE 15: Display (Frontend)

**Location:** Streamlit receives and displays

**Code:** `streamlit_app.py:105-125`
```python
# Get response
response = requests.post(...)
data = response.json()

# Extract answer
answer = data.get("answer", "No response")

# Display in chat
with st.chat_message("assistant"):
    st.markdown(answer)  # ← Renders markdown as table

# Add to history
st.session_state.messages.append({
    "role": "assistant",
    "content": answer
})
```

**What user sees:**

```
┌──────────────────────────────────────────────────────────────────┐
│  Azure DevOps Assistant                                          │
│                                                                  │
│  💬 Chat                                                         │
│                                                                  │
│  🧑 YOU                                                          │
│  Show me bugs in Sprint 5                                       │
│                                                                  │
│  🤖 ASSISTANT                                                    │
│  Work items                                                      │
│                                                                  │
│  ┌────┬──────┬───────────────────┬────────┬────────────┬───────┐│
│  │ id │ type │ title             │ state  │ assignee   │ pri   ││
│  ├────┼──────┼───────────────────┼────────┼────────────┼───────┤│
│  │123 │ Bug  │ Login crashes...  │ Doing  │ John Doe   │ 1     ││
│  │456 │ Bug  │ Button broken...  │ To Do  │ Jane Smith │ 2     ││
│  │789 │ Bug  │ Memory leak...    │ Done   │ Bob Jones  │ 1     ││
│  └────┴──────┴───────────────────┴────────┴────────────┴───────┘│
│                                                                  │
│  Showing 3 of 3 items.                                           │
│                                                                  │
│  Ask about your Azure DevOps data... ▌                          │
└──────────────────────────────────────────────────────────────────┘
```

---

### Data Flow Summary

```
USER INPUT
  "Show me bugs in Sprint 5"
        ↓
STREAMLIT
  Creates HTTP POST request
        ↓
FASTAPI /chat endpoint
  Receives: {"user_message": "Show me bugs in Sprint 5", ...}
        ↓
HEURISTICS
  Check for patterns → No match
        ↓
OPENAI API
  Send: question + 50 tools
  Receive: "Use list_work_items with work_item_type='Bug', iteration='Sprint 5'"
        ↓
TOOL DISPATCH
  Route to: tool_handlers.list_work_items(...)
        ↓
TOOL HANDLER
  1. Resolve "Sprint 5" → "MyProject\\Release 1\\Sprint 5"
  2. Build WIQL query
  3. Call ADO Client
        ↓
ADO CLIENT
  1. Send WIQL query to Azure DevOps
  2. Get IDs: [123, 456, 789]
  3. Fetch full details
        ↓
AZURE DEVOPS API
  Returns: Raw JSON with work items
        ↓
TOOL HANDLER
  Parse and format: {items: [...], meta: {...}}
        ↓
POST-PROCESSOR
  Convert to markdown table
        ↓
FASTAPI
  Return: {"answer": "**Work items**\n\n| id | ..."}
        ↓
STREAMLIT
  Display: Beautiful formatted table
        ↓
USER
  Sees: Nice table with bugs!
```

---

## COMPONENT INTERACTIONS

### How Components Talk to Each Other

```
┌──────────────────────────────────────────────────────────────┐
│                    STREAMLIT (Frontend)                      │
│  - Chat interface                                            │
│  - User input                                                │
│  - Display results                                           │
└────────────────────────┬─────────────────────────────────────┘
                         │
                         │ HTTP POST /chat
                         │ {"user_message": "..."}
                         ↓
┌──────────────────────────────────────────────────────────────┐
│                     MAIN.PY (Orchestrator)                   │
│  - Receive requests                                          │
│  - Coordinate components                                     │
│  - Return responses                                          │
└─┬────────┬─────────┬─────────┬─────────┬─────────┬──────────┘
  │        │         │         │         │         │
  │        │         │         │         │         │
  ↓        ↓         ↓         ↓         ↓         ↓
┌─────┐ ┌─────┐  ┌──────┐  ┌──────┐  ┌─────┐  ┌────────┐
│Heur │ │Utils│  │Models│  │OpenAI│  │Tool │  │Post-   │
│istics│ │     │  │      │  │ API  │  │Disp.│  │process │
└─────┘ └─────┘  └──────┘  └──┬───┘  └──┬──┘  └────────┘
                               │         │
                               │         ↓
                               │    ┌──────────┐
                               │    │  Tool    │
                               │    │ Handlers │
                               │    └────┬─────┘
                               │         │
                               │         ↓
                               │    ┌──────────┐
                               │    │   ADO    │
                               │    │ Client   │
                               │    └────┬─────┘
                               │         │
                               │         ↓
                               │    ┌──────────────┐
                               │    │ Azure DevOps │
                               │    │     API      │
                               └───→└──────────────┘
```

### Interaction Patterns

**Pattern 1: Request Flow (Main Path)**
```
Streamlit → main.py → OpenAI → tool_dispatch → tool_handlers → ado_client → Azure DevOps
```

**Pattern 2: Fast Path (Heuristics)**
```
Streamlit → main.py → heuristics → tool_handlers → ado_client → Azure DevOps
(Skips OpenAI)
```

**Pattern 3: Response Flow**
```
Azure DevOps → ado_client → tool_handlers → postprocess → main.py → Streamlit
```

### Component Dependencies

**Who depends on whom:**

```
streamlit_app.py
    │
    └─ depends on ─→ main.py (via HTTP)

main.py
    ├─ depends on ─→ models.py
    ├─ depends on ─→ heuristics.py
    ├─ depends on ─→ tool_dispatch.py
    ├─ depends on ─→ postprocess.py
    ├─ depends on ─→ utils.py
    └─ depends on ─→ tools_schema.py

tool_dispatch.py
    └─ depends on ─→ tool_handlers.py

tool_handlers.py
    ├─ depends on ─→ ado_client.py
    ├─ depends on ─→ field_map.py
    └─ depends on ─→ utils.py

heuristics.py
    ├─ depends on ─→ tool_handlers.py
    └─ depends on ─→ utils.py

postprocess.py
    ├─ depends on ─→ field_map.py
    └─ depends on ─→ utils.py

ado_client.py
    └─ depends on ─→ environment variables
```

**Dependency graph:**

```
                    ┌──────────────┐
                    │ streamlit_   │
                    │    app.py    │
                    └──────┬───────┘
                           │
                           ↓
                    ┌──────────────┐
                    │   main.py    │
                    └───┬──┬───┬───┘
                        │  │   │
          ┌─────────────┘  │   └────────────┐
          │                │                │
          ↓                ↓                ↓
    ┌─────────┐     ┌─────────┐     ┌──────────┐
    │heuristics│     │  tool_  │     │postprocess│
    │   .py   │     │dispatch │     │   .py    │
    └────┬────┘     └────┬────┘     └────┬─────┘
         │               │                │
         └───────┬───────┘                │
                 │                        │
                 ↓                        │
          ┌─────────────┐                │
          │    tool_    │                │
          │  handlers   │                │
          │    .py      │                │
          └──────┬──────┘                │
                 │                       │
                 ↓                       │
          ┌─────────────┐                │
          │     ado_    │                │
          │   client    │                │
          │    .py      │                │
          └─────────────┘                │
                                         │
    ┌────────────────────────────────────┘
    │
    ↓
┌──────────┐      ┌──────────┐
│field_map │      │  utils   │
│   .py    │      │   .py    │
└──────────┘      └──────────┘
```

---

## SYSTEM ARCHITECTURE DIAGRAMS

### Overall System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         YOUR COMPUTER                           │
│                                                                 │
│  ┌─────────────────────┐          ┌─────────────────────┐     │
│  │     FRONTEND        │          │      BACKEND        │     │
│  │   (Streamlit)       │◄────────►│     (FastAPI)       │     │
│  │                     │   HTTP   │                     │     │
│  │  • Chat UI          │          │  • Request handler  │     │
│  │  • Input box        │          │  • AI coordinator   │     │
│  │  • Message display  │          │  • Tool executor    │     │
│  │  • Config sidebar   │          │  • Data formatter   │     │
│  │                     │          │                     │     │
│  │  localhost:8501     │          │  localhost:8000     │     │
│  └─────────────────────┘          └──────────┬──────────┘     │
│                                               │                │
└───────────────────────────────────────────────┼────────────────┘
                                                │
                ┌───────────────────────────────┼───────────────┐
                │                               │               │
                │                               │               │
        ┌───────▼─────────┐          ┌─────────▼────────┐     │
        │  AZURE DEVOPS   │          │     OPENAI       │     │
        │      API        │          │    GPT-4 API     │     │
        │                 │          │                  │     │
        │ • Work items    │          │ • Tool selection │     │
        │ • Teams         │          │ • NL processing  │     │
        │ • Iterations    │          │                  │     │
        └─────────────────┘          └──────────────────┘     │
                                                               │
                                     ┌─────────────────────────▼──┐
                                     │   ENVIRONMENT VARIABLES    │
                                     │                            │
                                     │ • ADO_BASE                 │
                                     │ • ADO_PAT                  │
                                     │ • ADO_PROJECT              │
                                     │ • OPENAI_API_KEY           │
                                     └────────────────────────────┘
```

### Backend Internal Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│                        FASTAPI BACKEND                           │
│                                                                  │
│  ┌────────────────────────────────────────────────────────────┐ │
│  │                     ENDPOINTS                              │ │
│  │  GET  /health  →  health check                            │ │
│  │  POST /chat    →  main chat handler                       │ │
│  └────────────────────────────┬───────────────────────────────┘ │
│                               │                                 │
│  ┌────────────────────────────▼───────────────────────────────┐ │
│  │                   ORCHESTRATION LAYER                      │ │
│  │                       (main.py)                            │ │
│  │                                                            │ │
│  │  1. Receive request                                        │ │
│  │  2. Normalize question                                     │ │
│  │  3. Try heuristics (fast path)                            │ │
│  │  4. Call OpenAI (if needed)                               │ │
│  │  5. Execute tools                                          │ │
│  │  6. Format response                                        │ │
│  │  7. Return to frontend                                     │ │
│  └────┬───────┬──────┬─────────┬──────────┬──────────────────┘ │
│       │       │      │         │          │                    │
│  ┌────▼───┐ ┌▼─────┐│    ┌────▼──────┐  ┌▼────────┐          │
│  │Heurist-│ │Utils ││    │  OpenAI   │  │Post-    │          │
│  │ics     │ │      ││    │  Client   │  │process  │          │
│  └────────┘ └──────┘│    └───────────┘  └─────────┘          │
│                      │                                         │
│  ┌───────────────────▼──────────────────────────────────────┐ │
│  │                    TOOL LAYER                            │ │
│  │                                                          │ │
│  │  ┌─────────────┐          ┌──────────────────────────┐ │ │
│  │  │    Tool     │          │     Tool Handlers        │ │ │
│  │  │  Dispatch   │─────────►│                          │ │ │
│  │  │             │          │  • list_work_items()     │ │ │
│  │  │  Routes     │          │  • velocity_by_team()    │ │ │
│  │  │  tool calls │          │  • assigned_work_items() │ │ │
│  │  │  to handlers│          │  • top_blockers()        │ │ │
│  │  │             │          │  • ... 50+ more tools    │ │ │
│  │  └─────────────┘          └────────────┬─────────────┘ │ │
│  │                                        │               │ │
│  └────────────────────────────────────────┼───────────────┘ │
│                                           │                 │
│  ┌────────────────────────────────────────▼───────────────┐ │
│  │                   DATA LAYER                           │ │
│  │                                                        │ │
│  │  ┌──────────────┐        ┌─────────────────────────┐ │ │
│  │  │  ADO Client  │───────►│  Azure DevOps REST API  │ │ │
│  │  │              │ HTTPS  │                         │ │ │
│  │  │  • wiql()    │        │  • WIQL queries         │ │ │
│  │  │  • get_work  │        │  • Work item batch      │ │ │
│  │  │    items()   │        │  • Teams/Iterations     │ │ │
│  │  └──────────────┘        └─────────────────────────┘ │ │
│  │                                                        │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                              │
└──────────────────────────────────────────────────────────────┘
```

### Request Processing Flow

```
┌──────────┐
│  USER    │ Types question
└────┬─────┘
     │
     ↓
┌──────────────────────┐
│   STREAMLIT          │ 1. Capture input
│   (streamlit_app.py) │ 2. Build request
└────┬─────────────────┘ 3. Send HTTP POST
     │
     ↓
┌──────────────────────┐
│   FASTAPI            │ 1. Validate request
│   (main.py)          │ 2. Set environment
└────┬─────────────────┘ 3. Normalize question
     │
     ├─────────────────────────────┐
     │                             │
     ↓ Fast path?                  ↓ Need AI?
┌──────────────────────┐     ┌──────────────────────┐
│   HEURISTICS         │     │   OPENAI API         │
│   (heuristics.py)    │     │                      │
│                      │     │ 1. Analyze question  │
│ • Pattern matching   │     │ 2. Pick tool         │
│ • Instant execution  │     │ 3. Return tool call  │
└────┬─────────────────┘     └────┬─────────────────┘
     │                             │
     │                             ↓
     │                    ┌──────────────────────┐
     │                    │   TOOL DISPATCH      │
     │                    │   (tool_dispatch.py) │
     │                    │                      │
     │                    │ Route to handler     │
     │                    └────┬─────────────────┘
     │                         │
     └──────────┬──────────────┘
                │
                ↓
┌──────────────────────────────────┐
│   TOOL HANDLERS                  │
│   (tool_handlers.py)             │
│                                  │
│ 1. Build WIQL query              │
│ 2. Call ADO Client               │
│ 3. Process results               │
│ 4. Return formatted data         │
└────┬─────────────────────────────┘
     │
     ↓
┌──────────────────────────────────┐
│   ADO CLIENT                     │
│   (ado_client.py)                │
│                                  │
│ 1. Execute WIQL                  │
│ 2. Fetch work items              │
│ 3. Return raw JSON               │
└────┬─────────────────────────────┘
     │
     ↓
┌──────────────────────────────────┐
│   AZURE DEVOPS API               │
│                                  │
│ Returns work item data           │
└────┬─────────────────────────────┘
     │
     ↓ (back up the chain)
┌──────────────────────────────────┐
│   POST-PROCESS                   │
│   (postprocess.py)               │
│                                  │
│ 1. Convert to markdown           │
│ 2. Format tables                 │
│ 3. Add summaries                 │
└────┬─────────────────────────────┘
     │
     ↓
┌──────────────────────────────────┐
│   FASTAPI                        │
│   (main.py)                      │
│                                  │
│ Return HTTP response             │
└────┬─────────────────────────────┘
     │
     ↓
┌──────────────────────────────────┐
│   STREAMLIT                      │
│   (streamlit_app.py)             │
│                                  │
│ Display formatted answer         │
└────┬─────────────────────────────┘
     │
     ↓
┌──────────┐
│  USER    │ Sees result!
└──────────┘
```

---

## HOW THE BACKEND WORKS

### FastAPI Server Initialization

**Code:** `main.py:1-66`

```python
# 1. Imports
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
import os
import openai

# 2. Create FastAPI application
app = FastAPI(
    title="Azure DevOps Assistant API",
    version="1.0.0"
)

# 3. Configure CORS (allow frontend to call backend)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins (for local dev)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 4. Health check endpoint
@app.get("/health")
def health():
    """Simple health check"""
    return {"ok": True}

# 5. Main chat endpoint (defined later)
@app.post("/chat")
async def chat(req: ChatRequest):
    # ... (main logic)
```

**Starting the server:**
```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# Explanation:
# uvicorn - ASGI server
# main:app - module:app_instance
# --reload - Restart on code changes
# --host 0.0.0.0 - Accept connections from any IP
# --port 8000 - Listen on port 8000
```

### Request Processing Pipeline

**Main chat endpoint:** `main.py:68-254`

```python
@app.post("/chat")
async def chat(req: ChatRequest):
    """
    Main endpoint for processing user questions.

    Flow:
    1. Validate request (automatic via Pydantic)
    2. Extract question and credentials
    3. Set environment variables
    4. Normalize question
    5. Try heuristics (fast path)
    6. Call OpenAI if needed
    7. Execute tools
    8. Format response
    9. Return answer
    """

    # STEP 1: Extract and normalize
    q_raw = req.user_message.strip()
    q_norm = normalize_terms(q_raw)

    # STEP 2: Set environment (for tools to access)
    if req.ado_base:
        os.environ["ADO_BASE"] = req.ado_base
    if req.ado_pat:
        os.environ["ADO_PAT"] = req.ado_pat
    if req.ado_project:
        os.environ["ADO_PROJECT"] = req.ado_project

    # STEP 3: Try heuristics (skip AI if possible)
    answer = await try_tag_query(q_raw, q_norm, ...)
    if answer:
        return {"answer": answer}

    answer = await try_velocity_trend(q_raw, q_norm, ...)
    if answer:
        return {"answer": answer}

    # ... more heuristic checks

    # STEP 4: No heuristic matched - use AI
    openai_api_key = req.openai_api_key or os.environ.get("OPENAI_API_KEY")
    openai_model = req.openai_model or "gpt-4"

    # Build conversation
    messages = [
        {
            "role": "system",
            "content": "You are an Azure DevOps assistant..."
        },
        {
            "role": "user",
            "content": q_raw
        }
    ]

    # STEP 5: Call OpenAI
    client = openai.AsyncClient(api_key=openai_api_key)
    response = await client.chat.completions.create(
        model=openai_model,
        messages=messages,
        tools=TOOLS,
        tool_choice="auto"
    )

    # STEP 6: Extract tool calls
    tool_calls = response.choices[0].message.tool_calls

    if tool_calls:
        # STEP 7: Execute tools
        for tool_call in tool_calls:
            name = tool_call.function.name
            args = json.loads(tool_call.function.arguments)

            # Execute the tool
            result = await execute_tool(
                name=name,
                args=args,
                q_text=q_raw,
                q_norm=q_norm,
                ado_base=req.ado_base,
                ado_project=req.ado_project,
                headers=headers
            )

            # Add to conversation
            messages.append({
                "role": "assistant",
                "tool_calls": tool_calls
            })
            messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result)
            })

        # STEP 8: Post-process (format as markdown)
        final_answer = maybe_postprocess(
            tool_calls=tool_calls,
            messages=messages,
            q_raw=q_raw,
            q_norm=q_norm
        )

        return {"answer": final_answer}

    # STEP 9: No tool calls - return AI's text response
    return {"answer": response.choices[0].message.content}
```

### Error Handling

**Built-in FastAPI validation:**
```python
# If request doesn't match ChatRequest model
@app.post("/chat")
async def chat(req: ChatRequest):  # ← Validation happens here
    # FastAPI automatically returns 422 if validation fails
```

**Example validation error:**
```
Request: {"wrong_field": "test"}

Response: 422 Unprocessable Entity
{
  "detail": [
    {
      "loc": ["body", "user_message"],
      "msg": "field required",
      "type": "value_error.missing"
    }
  ]
}
```

**Custom error handling:**
```python
try:
    result = await execute_tool(...)
except Exception as e:
    # Log error
    print(f"Tool execution failed: {e}")
    # Return friendly error
    return {"answer": f"Sorry, I encountered an error: {str(e)}"}
```

---

## HOW THE FRONTEND WORKS

### Streamlit Application Structure

**Code:** `streamlit_app.py`

```python
# 1. IMPORTS
import streamlit as st
import requests
import json

# 2. PAGE CONFIGURATION
st.set_page_config(
    page_title="Azure DevOps Assistant",
    page_icon="📊",
    layout="wide"
)

# 3. TITLE AND DESCRIPTION
st.title("📊 Azure DevOps Assistant")
st.markdown("""
Ask questions about your Azure DevOps data in plain English.

**Examples:**
- "Show me bugs in Sprint 5"
- "What's the velocity for the Payments team?"
- "Show me high priority items"
""")

# 4. SIDEBAR CONFIGURATION
with st.sidebar:
    st.header("⚙️ Configuration")

    # Backend URL
    backend_url = st.text_input(
        "Backend URL",
        value="http://localhost:8000",
        help="URL of the FastAPI backend"
    )

    # Azure DevOps credentials
    ado_base = st.text_input(
        "Azure DevOps Base URL",
        value=st.secrets.get("ADO_BASE", ""),
        type="password",
        help="https://dev.azure.com/yourorg"
    )

    ado_pat = st.text_input(
        "Personal Access Token (PAT)",
        value=st.secrets.get("ADO_PAT", ""),
        type="password",
        help="Your Azure DevOps PAT"
    )

    ado_project = st.text_input(
        "Project Name",
        value=st.secrets.get("ADO_PROJECT", ""),
        help="Your Azure DevOps project name"
    )

# 5. INITIALIZE SESSION STATE
if "messages" not in st.session_state:
    st.session_state.messages = []

# 6. DISPLAY CHAT HISTORY
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# 7. CHAT INPUT
if user_message := st.chat_input("Ask about your Azure DevOps data..."):

    # Add user message to history
    st.session_state.messages.append({
        "role": "user",
        "content": user_message
    })

    # Display user message
    with st.chat_message("user"):
        st.markdown(user_message)

    # Show assistant response with spinner
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):

            # Call backend
            response = requests.post(
                f"{backend_url}/chat",
                json={
                    "user_message": user_message,
                    "ado_base": ado_base,
                    "ado_pat": ado_pat,
                    "ado_project": ado_project
                },
                timeout=120
            )

            # Get answer
            data = response.json()
            answer = data.get("answer", "No response")

            # Display answer
            st.markdown(answer)

            # Add to history
            st.session_state.messages.append({
                "role": "assistant",
                "content": answer
            })

# 8. UTILITY BUTTONS
col1, col2 = st.columns(2)

with col1:
    if st.button("🗑️ Clear Chat"):
        st.session_state.messages = []
        st.rerun()

with col2:
    if st.button("💾 Download Transcript"):
        transcript = "\n\n".join([
            f"{msg['role'].upper()}: {msg['content']}"
            for msg in st.session_state.messages
        ])
        st.download_button(
            "Download",
            transcript,
            file_name="chat_transcript.txt"
        )
```

### Session State Management

Streamlit uses **session state** to persist data between interactions:

```python
# Initialize (runs once)
if "messages" not in st.session_state:
    st.session_state.messages = []

# Add message
st.session_state.messages.append({
    "role": "user",
    "content": "Show me bugs"
})

# Access messages
for msg in st.session_state.messages:
    print(msg["content"])
```

**Session state is like:**
- A dictionary that persists between page reloads
- Survives button clicks
- Lost when you close the browser

### Running the Frontend

```bash
# Start Streamlit
streamlit run streamlit_app.py

# Output:
#   You can now view your Streamlit app in your browser.
#   Local URL: http://localhost:8501
#   Network URL: http://192.168.1.10:8501
```

**What happens:**
1. Streamlit starts a local web server
2. Opens your default browser
3. Serves the app at http://localhost:8501
4. Auto-reloads when you change the code

---

## HOW AI USES TOOLS

### Tool Definition

Tools are defined in `tools_schema.py`:

```python
{
    "type": "function",
    "function": {
        "name": "list_work_items",
        "description": """
        List work items with optional filters.

        Use this when user asks to:
        - See/show/list work items
        - Find bugs/tasks/stories
        - Query by team, iteration, state

        Examples:
        - "Show me bugs in Sprint 5"
        - "List tasks for the Payments team"
        - "Find completed stories"
        """,
        "parameters": {
            "type": "object",
            "properties": {
                "work_item_type": {
                    "type": "string",
                    "description": "Type: Bug, Task, Issue, User Story, Feature, Epic",
                    "enum": ["Bug", "Task", "Issue", "User Story", "Feature", "Epic"]
                },
                "iteration": {
                    "type": "string",
                    "description": "Sprint or iteration name (e.g., 'Sprint 5', 'Release 1\\Sprint 2')"
                },
                "team": {
                    "type": "string",
                    "description": "Team or area path filter"
                },
                "state": {
                    "type": "string",
                    "description": "State filter (To Do, Doing, Done, etc.)"
                },
                "limit": {
                    "type": "integer",
                    "description": "Max number of items to return",
                    "default": 50
                }
            },
            "required": []  # All parameters optional
        }
    }
}
```

### AI Decision Process

When AI receives a question, it:

**1. Analyzes the intent**
```
Question: "Show me bugs in Sprint 5"

AI's analysis:
- Action: "show/list" → wants to see items
- What: "bugs" → work_item_type = "Bug"
- Where: "Sprint 5" → iteration = "Sprint 5"
- Best tool: list_work_items
```

**2. Matches to tool**
```
Scanning tools...
  ❌ velocity_by_team - Not about velocity
  ❌ top_blockers - Not specifically about blockers
  ✅ list_work_items - Perfect match!
      - Has work_item_type parameter
      - Has iteration parameter
      - Description mentions "show/list work items"
```

**3. Fills parameters**
```
Tool: list_work_items
Parameters:
  - work_item_type: "Bug" (from "bugs")
  - iteration: "Sprint 5" (from "Sprint 5")
  - team: null (not mentioned)
  - state: null (not mentioned)
  - limit: 50 (use default)
```

**4. Returns tool call**
```json
{
  "tool_calls": [{
    "function": {
      "name": "list_work_items",
      "arguments": {
        "work_item_type": "Bug",
        "iteration": "Sprint 5",
        "limit": 50
      }
    }
  }]
}
```

### Multiple Tool Calls

AI can call multiple tools for complex questions:

```
Question: "Show me bugs in Sprint 5 and the velocity for Payments team"

AI decides:
  - Need TWO tools:
    1. list_work_items (for bugs)
    2. velocity_by_team_for_iteration (for velocity)

Tool calls:
[
  {
    "function": {
      "name": "list_work_items",
      "arguments": {"work_item_type": "Bug", "iteration": "Sprint 5"}
    }
  },
  {
    "function": {
      "name": "velocity_by_team_for_iteration",
      "arguments": {"iteration": "Sprint 5", "teams": ["Payments"]}
    }
  }
]
```

**Backend executes both:**
```python
for tool_call in tool_calls:
    result = await execute_tool(...)
    # Collect all results
```

**AI generates combined response:**
```
"Here are 3 bugs in Sprint 5: ...

The Payments team completed 20 out of 25 story points (80% completion)."
```

---

## HOW IT TALKS TO AZURE DEVOPS

### Authentication

**Personal Access Token (PAT):**

```python
# Create auth header
token = f":{PAT}"  # Colon + token
encoded = base64.b64encode(token.encode()).decode()

headers = {
    "Authorization": f"Basic {encoded}",
    "Content-Type": "application/json"
}
```

**Example:**
```python
PAT = "abc123xyz"
token = ":abc123xyz"
encoded = "OmFiYzEyM3h5eg=="  # Base64 encoded

headers = {
    "Authorization": "Basic OmFiYzEyM3h5eg==",
    "Content-Type": "application/json"
}
```

### Common API Calls

**1. WIQL Query (Get work item IDs)**

```python
# ado_client.py::wiql
async def wiql(self, project, query):
    url = f"{self.base}/{project}/_apis/wit/wiql?api-version=7.0"

    body = {
        "query": query
    }

    async with httpx.AsyncClient() as http:
        response = await http.post(
            url,
            json=body,
            headers=self.headers
        )
        response.raise_for_status()

    data = response.json()
    return [item["id"] for item in data.get("workItems", [])]
```

**HTTP Request:**
```http
POST https://dev.azure.com/myorg/MyProject/_apis/wit/wiql?api-version=7.0
Authorization: Basic OmFiYzEyM3h5eg==
Content-Type: application/json

{
  "query": "SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project AND [System.WorkItemType] = 'Bug'"
}
```

**Response:**
```json
{
  "queryType": "flat",
  "queryResultType": "workItem",
  "asOf": "2024-01-15T10:30:00Z",
  "workItems": [
    {"id": 123, "url": "..."},
    {"id": 456, "url": "..."},
    {"id": 789, "url": "..."}
  ]
}
```

**2. Get Work Items (Fetch details)**

```python
# ado_client.py::get_workitems
async def get_workitems(self, ids, fields):
    url = f"{self.base}/_apis/wit/workitemsbatch?api-version=7.0"

    body = {
        "ids": ids,
        "fields": fields
    }

    async with httpx.AsyncClient() as http:
        response = await http.post(url, json=body, headers=self.headers)
        response.raise_for_status()

    return response.json().get("value", [])
```

**HTTP Request:**
```http
POST https://dev.azure.com/myorg/_apis/wit/workitemsbatch?api-version=7.0
Authorization: Basic OmFiYzEyM3h5eg==

{
  "ids": [123, 456, 789],
  "fields": [
    "System.Id",
    "System.Title",
    "System.State",
    "System.AssignedTo"
  ]
}
```

**Response:**
```json
{
  "count": 3,
  "value": [
    {
      "id": 123,
      "fields": {
        "System.Id": 123,
        "System.Title": "Login page crashes",
        "System.State": "Doing",
        "System.AssignedTo": {
          "displayName": "John Doe"
        }
      }
    },
    ...
  ]
}
```

---

## HOW DATA GETS CLEANED

### Raw Data from Azure DevOps

```json
{
  "id": 123,
  "rev": 5,
  "fields": {
    "System.Id": 123,
    "System.Title": "Login page crashes on mobile devices",
    "System.WorkItemType": "Bug",
    "System.State": "Doing",
    "System.AssignedTo": {
      "displayName": "John Doe",
      "uniqueName": "john@company.com",
      "id": "abc-123-def",
      "_links": {
        "avatar": {"href": "https://..."}
      }
    },
    "System.AreaPath": "MyProject\\Engineering\\Payments",
    "System.IterationPath": "MyProject\\Release 1\\Sprint 5",
    "System.ChangedDate": "2024-01-15T10:30:00.123Z",
    "Microsoft.VSTS.Common.Priority": 1,
    "Microsoft.VSTS.Scheduling.StoryPoints": 5.0,
    "System.Description": "<div><p>When users try to log in on mobile devices running iOS 16+, the app crashes immediately after entering credentials.</p><p><strong>Steps to reproduce:</strong></p><ol><li>Open app on iOS 16+ device</li><li>Enter valid credentials</li><li>Tap login button</li></ol></div>"
  },
  "_links": {...}
}
```

### Cleaned Data (After Processing)

```python
{
    "id": 123,
    "type": "Bug",
    "title": "Login page crashes on mobile devices",
    "state": "Doing",
    "assignee": "John Doe",
    "area": "Payments",  # Just leaf name
    "iteration": "Sprint 5",  # Just sprint name
    "priority": 1,
    "story_points": 5.0,
    "description": "When users try to log in on mobile devices running iOS 16+, the app crashes immediately after entering credentials.\n\nSteps to reproduce:\n1. Open app on iOS 16+ device\n2. Enter valid credentials\n3. Tap login button"  # HTML stripped
}
```

### Formatted as Markdown Table

```markdown
**Work items**

| id  | type | title                             | state  | assignee  | area     | priority |
|-----|------|-----------------------------------|--------|-----------|----------|----------|
| 123 | Bug  | Login page crashes on mobile...   | Doing  | John Doe  | Payments | 1        |

Showing 1 of 1 items.
```

### Cleaning Functions

**1. Extract nested fields**

```python
def _assignee_name(val):
    """Extract displayName from nested AssignedTo object."""
    if not val:
        return "—"
    if isinstance(val, dict):
        return val.get("displayName") or val.get("uniqueName") or ""
    return str(val)

# Before: {"displayName": "John Doe", "uniqueName": "john@...", ...}
# After: "John Doe"
```

**2. Strip HTML from descriptions**

```python
def _html_to_text(html):
    """Convert ADO HTML to plain text."""
    s = str(html or "")

    # Replace block tags with newlines
    s = re.sub(r"<\s*/?(p|div|br|li)\b[^>]*>", "\n", s)

    # Remove all remaining tags
    s = re.sub(r"<[^>]+>", "", s)

    # Decode HTML entities
    s = html.unescape(s)

    # Clean up whitespace
    s = re.sub(r"\n{3,}", "\n\n", s)

    return s.strip()

# Before: "<div><p>Hello</p><ul><li>Item 1</li></ul></div>"
# After: "Hello\n\nItem 1"
```

**3. Simplify paths**

```python
# Area path: "MyProject\\Engineering\\Payments" → "Payments"
team = area_path.split("\\")[-1]

# Iteration path: "MyProject\\Release 1\\Sprint 5" → "Sprint 5"
sprint = iteration_path.split("\\")[-1]
```

**4. Format dates**

```python
# Before: "2024-01-15T10:30:00.123Z"
# After: "2024-01-15" or "Jan 15, 2024"

from datetime import datetime

dt = datetime.fromisoformat(changed_date.replace("Z", ""))
formatted = dt.strftime("%Y-%m-%d")
```

---

## QUICK REFERENCE

### File Purpose Summary

| File | Lines | Purpose |
|------|-------|---------|
| `streamlit_app.py` | 180 | **Frontend** - User interface |
| `main.py` | 254 | **Backend** - Request orchestration |
| `tool_handlers.py` | 3,059 | **Workers** - 50+ tool implementations |
| `ado_client.py` | 100 | **Connector** - Azure DevOps API wrapper |
| `tool_dispatch.py` | 200 | **Router** - Route tool calls to handlers |
| `tools_schema.py` | 500 | **Menu** - Tool definitions for AI |
| `postprocess.py` | 400 | **Formatter** - Convert data to markdown |
| `heuristics.py` | 300 | **Fast path** - Pattern matching |
| `field_map.py` | 150 | **Translator** - Field name mappings |
| `utils.py` | 200 | **Helpers** - Shared utilities |
| `models.py` | 30 | **Contracts** - Request/response schemas |

### Data Flow Summary

```
User Question
    ↓
Streamlit (HTTP POST)
    ↓
FastAPI /chat
    ↓
Heuristics? → Yes → Execute directly
    ↓ No
OpenAI (pick tool)
    ↓
Tool Dispatch
    ↓
Tool Handler
    ↓
ADO Client
    ↓
Azure DevOps API
    ↓
Raw JSON data
    ↓
Post-process (format)
    ↓
FastAPI (return)
    ↓
Streamlit (display)
    ↓
User sees answer
```

### Common Question Patterns

| User Question | Heuristic/Tool | Azure DevOps Query |
|---------------|----------------|-------------------|
| "Show me bugs in Sprint 5" | list_work_items | WorkItemType='Bug' AND Iteration='Sprint 5' |
| "What's the velocity for Payments team?" | velocity_by_team | Stories in iteration, group by team |
| "Show items tagged security" | Heuristic (tag query) | Tags CONTAINS 'security' |
| "High priority bugs" | high_priority_stories | Priority <= 2 AND Type='Bug' |
| "What's assigned to me?" | assigned_work_items | AssignedTo = current user |

---

## NEXT STEPS

Now that you understand how your project works, you're ready for:

**Part 3**: Detailed File Explanations
- Deep dive into each file
- Important functions
- Code patterns
- How to modify/extend

**Part 4**: End-to-End Flow
- Complete execution trace
- Step-by-step with code
- Visual diagrams
- Debug guide

**Ready to continue? Let me know and I'll create Part 3!**
