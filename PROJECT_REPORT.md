# Project Report — ADO ChatBot

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Business Context & Motivation](#2-business-context--motivation)
3. [What the System Can Answer](#3-what-the-system-can-answer)
4. [Solution Architecture](#4-solution-architecture)
5. [How a Request Flows End-to-End](#5-how-a-request-flows-end-to-end)
6. [The Two Processing Layers](#6-the-two-processing-layers)
7. [Azure DevOps Integration](#7-azure-devops-integration)
8. [LLM Integration & Tool Calling](#8-llm-integration--tool-calling)
9. [Key Technical Decisions](#9-key-technical-decisions)
10. [File-by-File Breakdown](#10-file-by-file-breakdown)
11. [Limitations & Honest Assessment](#11-limitations--honest-assessment)
12. [Future Enhancements](#12-future-enhancements)

---

## 1. Executive Summary

This project is an AI-powered chatbot that gives teams a natural language interface to their Azure DevOps (ADO) project data. Instead of navigating the ADO UI, writing WIQL queries, or digging through boards manually, users can type questions in plain English and receive formatted, structured answers.

**Example questions the system answers:**

- "What is the current status of Sprint 2?"
- "Show me all blocked issues by team"
- "How many story points have been completed vs committed for Sprint 1?"
- "What are the high-priority unassigned stories?"
- "Who is assigned to the 'Integrate PayPal SDK' feature?"
- "Show me the velocity trend across sprints"
- "What items are assigned to Adham in Sprint 3?"

The system combines a **FastAPI backend**, an **Azure OpenAI GPT model** (for function/tool calling), and the **Azure DevOps REST API** (as the data source), with a **Streamlit frontend** for the chat interface. It supports ~35 distinct query types across velocity tracking, sprint status, blocker detection, backlog hygiene, assignments, feature forecasting, and more.

---

## 2. Business Context & Motivation

### The Problem with ADO for Daily Questions

Azure DevOps is a powerful project management platform, but getting quick answers from it requires:

- Navigating multiple boards and views
- Writing WIQL (Work Item Query Language) — a SQL-like query language specific to ADO
- Knowing exact field names, iteration paths, and area paths
- Manually aggregating data across teams and sprints

For scrum masters, product owners, project managers, and developers who need fast answers during standups, planning sessions, or executive updates, this friction is a real productivity drain.

### Who This Is Built For

The chatbot serves different roles with different information needs:

| Role | Typical Questions |
|---|---|
| **Scrum Master** | What items are stale? What's in QA or Code Review? Which items were carried over from last sprint? |
| **Product Owner** | What stories are missing acceptance criteria? Which high-priority items have no assignee? What is the backlog health? |
| **Project Manager** | What is the sprint completion rate by team? What is the velocity trend? When will Feature X be done? |
| **Developer** | What items are assigned to me? What is the status of Issue Y? |
| **Team Lead** | Who are the developers working on this sprint? What are the current blockers? |

### Why a Chatbot Interface

Requiring non-technical users to write WIQL queries or learn ADO's filter syntax creates friction and limits adoption. A chat interface:

- Requires zero knowledge of WIQL, ADO API, or data structures
- Works with natural phrasing (e.g., "show me blocked items" not `[System.Tags] Contains 'blocked'`)
- Can be extended with new capabilities without changing the user experience
- Returns formatted tables and insights, not raw JSON

### Organizational Context

The ADO organization this was built for uses a non-standard work item type naming convention. What is typically called a "User Story" in Agile is named **"Issue"** in this organization's ADO setup. The hierarchy is:

```
Epic → Feature → Issue (= User Story) → Task
                                       → Bug (parallel to Task)
```

This is a critical detail: any WIQL query that uses `WorkItemType = 'User Story'` would return zero results. The system normalizes all user-facing "story" / "user story" / "PBI" language to the internal "Issue" type before querying ADO.

---

## 3. What the System Can Answer

The system supports approximately 35 distinct query types organized into categories:

### Velocity & Sprint Delivery

| Query Type | Example |
|---|---|
| Velocity per team for a sprint | "What is the velocity for Sprint 1 by team?" |
| Velocity trend across sprints | "Show me the velocity trend across all sprints" |
| Committed vs completed story points | "How many story points were committed vs completed in Sprint 2?" |
| List completed items (velocity breakdown) | "What stories were completed in Sprint 1?" |

### Sprint & Feature Status

| Query Type | Example |
|---|---|
| Sprint status with completion % | "What is the current status of Sprint 2?" |
| Feature/Epic status with children | "What is the status of the 'Integrate PayPal SDK' feature?" |
| Feature completion forecast / ETA | "When is the PayPal feature expected to be completed?" |
| Work item status by title or ID | "What is the status of issue #42?" |

### Blockers & Risks

| Query Type | Example |
|---|---|
| Blocked items grouped by team | "Show me all blockers by team" |
| Epics/Features with dependency issues | "Which epics have unresolved dependencies?" |
| Unresolved dependency pairs | "Show me all unresolved work item dependencies" |
| Stale in-progress items | "Which stories haven't been updated in 5 days?" |

### Backlog Hygiene (PO / Scrum Master)

| Query Type | Example |
|---|---|
| Stories missing acceptance criteria | "Which stories have no acceptance criteria?" |
| Stories without estimates | "Which items have no story points?" |
| Items in QA or Code Review | "What is currently in QA?" |
| Carried-over items | "Which items were carried over from last sprint?" |

### Priority Queries

| Query Type | Example |
|---|---|
| High-priority stories | "What are the high-priority stories?" |
| Unassigned high-priority stories | "Are there any unassigned P1 stories?" |
| Recent high-priority bugs | "Show me recent high-priority bugs" |

### Assignments & People

| Query Type | Example |
|---|---|
| Items assigned to a person | "What is assigned to Adham in Sprint 3?" |
| Assignee of a specific item | "Who is assigned to the 'Checkout Revamp' feature?" |
| Developer count and names | "How many developers are on the project?" |
| Stories per developer in a sprint | "How many stories does each developer have in Sprint 1?" |

### Search & Discovery

| Query Type | Example |
|---|---|
| Find by tag | "Show me all items tagged 'backend'" or "Show me blocked items" |
| Find by title | "Find the 'Payment Gateway' feature" |
| Description of a specific item | "What is the description of issue #7?" |
| Items with / without descriptions | "Which stories have no description?" |
| Search within descriptions | "Find items where the description contains 'authentication'" |

### Organization & Structure

| Query Type | Example |
|---|---|
| List all projects | "What projects are in this organization?" |
| List all teams | "What teams exist?" |
| List all iterations/sprints | "What sprints are defined?" |
| List all areas | "What area paths exist?" |

### Generic / Raw

| Query Type | Example |
|---|---|
| Raw WIQL query | "Find all open bugs in Sprint 1" (LLM writes the WIQL) |
| Count work items | "How many open issues are there in Sprint 2?" |
| Recent changes | "What changed in the last 3 days?" |

---

## 4. Solution Architecture

The system has four main components:

```
┌─────────────────────────────────────────────────────────────────┐
│                          USER                                    │
│              Streamlit Chat Interface (Browser)                  │
│         Sidebar: ADO credentials + API endpoint setting          │
└──────────────────────┬──────────────────────────────────────────┘
                       │ HTTP POST /chat
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│                     FastAPI Backend                              │
│                                                                  │
│  Endpoints:                                                      │
│    POST /chat     — main conversation endpoint                   │
│    GET  /health   — liveness probe                               │
│    GET  /projects — list ADO projects                            │
│                                                                  │
│  Per-request credential resolution (env or request body)         │
└──────────────────────┬──────────────────────────────────────────┘
                       │
               ┌───────┴──────────────────┐
               │                          │
               ▼                          ▼
┌──────────────────────┐     ┌────────────────────────────────────┐
│  Heuristic Fast-Path │     │     LLM Tool Calling Path          │
│  (Pattern Matching)  │     │                                    │
│                      │     │  Round 1: GPT picks tool(s)        │
│  ~13 fast-paths for  │     │  Execute: tool_dispatch routes     │
│  common patterns     │     │  Round 2: GPT formats final prose  │
│                      │     │                                    │
│  No LLM call needed  │     │  Or: postprocess() formats table   │
└──────────┬───────────┘     └───────────────┬────────────────────┘
           │                                 │
           └───────────────┬─────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                  Tool Handlers (~35 functions)                   │
│                                                                  │
│  Each handler:                                                   │
│    1. Builds a WIQL query or ADO REST API call                   │
│    2. Handles authentication (Basic Auth with PAT)               │
│    3. Normalizes team → area path                                │
│    4. Returns structured Python dicts/lists                      │
└──────────────────────┬──────────────────────────────────────────┘
                       │ HTTPS + Basic Auth (PAT)
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│              Azure DevOps REST API                               │
│                                                                  │
│  APIs used:                                                      │
│    WIQL endpoint: /_apis/wit/wiql                                │
│    Work item batch: /_apis/wit/workitemsbatch                    │
│    Teams: /_apis/projects/{proj}/teams                           │
│    Iterations: /{proj}/{team}/_apis/work/teamsettings/iterations │
│    Areas: /_apis/wit/classificationnodes/areas                   │
│    Team settings: /{proj}/{team}/_apis/work/teamsettings         │
└─────────────────────────────────────────────────────────────────┘
```

### Component Summary

| Component | File(s) | Role |
|---|---|---|
| Frontend | `streamlit_app.py` | Chat UI, credential input, table/chart rendering |
| API Gateway | `main.py` | FastAPI app, request routing, credential resolution |
| Heuristics | `heuristics.py` | Pattern-matching fast-paths (no LLM needed) |
| LLM Dispatch | `tool_dispatch.py` | Routes LLM tool selections to handlers |
| Tool Handlers | `tool_handlers.py` | All ADO API calls (~35 distinct tools) |
| Tool Schema | `tools_schema.py` | OpenAI-compatible function definitions sent to GPT |
| Post-processing | `postprocess.py` | Formats raw tool results into markdown tables |
| Utilities | `utils.py` | HTTP client, ADO auth, markdown helpers, text normalization |
| Data Models | `models.py` | Pydantic request/response DTOs |
| ADO Client | `ado_client.py` | Low-level ADO API client wrapper |
| Field Map | `field_map.py` | Maps ADO internal field names to human-readable labels |

---

## 5. How a Request Flows End-to-End

Using "Show me all blockers by team in Sprint 2" as an example:

**Step 1 — User types in Streamlit**

The Streamlit frontend captures the message and sends a POST request to the FastAPI server:
```json
{
  "user_message": "Show me all blockers by team in Sprint 2",
  "ado_base": "https://dev.azure.com/my-org",
  "ado_pat": "<personal-access-token>",
  "ado_project": "MyProject"
}
```

**Step 2 — FastAPI resolves credentials**

`main.py` merges request-level credentials with environment variable defaults. This allows the same server to serve multiple teams with different ADO organizations.

**Step 3 — Text normalization**

The raw query goes through `normalize_terms()` which replaces "user story" → "issue", "story" → "issue", etc., before the text is used anywhere. This ensures WIQL queries use the correct internal type names.

**Step 4 — Heuristic fast-path check**

`main.py` runs the query through ~13 heuristic functions in sequence. The `try_blockers_by_team()` heuristic checks if the query contains both a blocker word ("blocker" / "blocked") and a grouping word ("by team" / "per team"). Since our example matches, it:

1. Extracts "Sprint 2" from the query text
2. Calls `top_blockers_in_iteration(iteration="Sprint 2", ado_base=..., project=..., headers=...)`
3. The tool handler runs a WIQL query against ADO looking for items tagged "blocked" or in a "Blocked" state
4. Formats the result as a markdown table grouped by team using `format_blockers_by_team_md()`
5. Returns immediately — **no LLM call made**

**Step 5 — Result formatting**

The formatted markdown string (a table with blockers grouped by team) is returned as the `answer` field in the response.

**Step 6 — Streamlit renders the answer**

Streamlit renders the markdown table, detects if it's parseable as a DataFrame, and optionally shows an "View as table" expander with a sortable/filterable `st.dataframe` widget.

---

For a query that does NOT match any heuristic (e.g., "What epics are associated with the authentication feature?"), the flow continues to the LLM path:

**Step 5 (LLM path) — Round 1: Tool selection**

The query goes to Azure OpenAI (GPT) along with the full list of available tool schemas (`TOOLS` list from `tools_schema.py`). GPT acts as a dispatcher: it reads the question and decides which tool function(s) to call and with what arguments. Temperature is set to 0 for deterministic behavior.

**Step 6 (LLM path) — Tool execution**

`tool_dispatch.py`'s `execute_tool()` function receives the tool name and arguments GPT selected, applies additional intent inference (e.g., should closed items be included? what state filter applies?), and calls the corresponding handler from `tool_handlers.py`.

**Step 7 (LLM path) — Post-processing check**

Before passing results back to the LLM, `maybe_postprocess()` in `postprocess.py` checks if a deterministic formatter exists for the tool that was called. If yes, it renders the result directly as a formatted markdown table without a second LLM call. This is faster and more consistent than asking GPT to format data.

**Step 8 (LLM path) — Round 2: Final prose (if needed)**

If no post-processor matched, the tool results are added to the conversation and GPT is called again to synthesize the final answer in natural language. This is used for complex questions where the answer requires reasoning across multiple data points, not just table rendering.

---

## 6. The Two Processing Layers

The system has two tiers of query processing. This is one of the most important architectural decisions in the project.

### Tier 1: Heuristic Fast-Paths

Heuristics are hard-coded pattern matchers in `heuristics.py`. They use regular expressions to detect specific query intents and directly call the appropriate tool handler — bypassing the LLM entirely.

**Why heuristics exist:**

1. **Speed**: An LLM API call takes 2–10 seconds. A heuristic returns in milliseconds.
2. **Cost**: Every LLM call costs money. Common queries (sprint status, blockers by team) can be answered deterministically.
3. **Reliability**: LLMs can misinterpret queries or pick the wrong tool. Pattern matching for well-understood intents is 100% predictable.
4. **Consistency**: The LLM may format the same data differently each time. A deterministic formatter always produces the same structure.

**The 13 heuristic fast-paths:**

| Heuristic | Trigger Pattern | What It Does |
|---|---|---|
| `try_tag_query` | Query mentions a tag word (explicit: "tagged 'backend'", or implicit: word matches known tags like "blocked", "frontend", etc.) | Searches items by tag, optionally filtered by iteration |
| `try_blockers_by_team` | "blocker"/"blocked" AND ("by team"/"per team") | Fetches blocked items grouped by team |
| `try_velocity_trend` | "velocity" AND "trend" AND "across sprints" | Aggregates completed story points per sprint |
| `try_sprint_status` | "status of Sprint X" | Returns commit vs completed SP per team for a sprint |
| `try_unassigned_high_priority_stories` | High priority words AND story-type words AND "unassigned"/"no owner" | Lists P1/P2 stories with no assignee |
| `try_high_priority_stories` | High priority words AND story-type words (no unassigned filter) | Lists all P1/P2 stories |
| `try_assignee_of_title` | "who is assigned to", "who owns", "owner of", "assignee of" | Finds assignee(s) for a named item |
| `try_developer_count` | Role words ("developer", "engineer") AND intent words ("how many", "list", "show") | Lists unique assignees with item counts |
| `try_assigned_items_to_person` | "items assigned to X", "what is assigned to X" | Lists all items assigned to a named person |
| `try_description_of_single` | "description of 'Title'" or "description of #ID" | Returns the description of a specific item |
| `try_items_with_or_without_description` | "with description" / "missing description" / "no description" | Filters items by description presence |
| `try_status_by_title_or_id` | "status of X" / "info about X" / "tell me about #ID" | Returns status summary of a specific item |
| `try_search_in_description` | "description contains X" / "in the description X" | Full-text search within item descriptions |

**Tag detection detail:** The tag heuristic is configurable via environment variable `CHATBOT_TAG_HINTS` (default: "blocked,backend,frontend,qa,design,security,accessibility,perf,performance"). Any of these words appearing in a query automatically triggers a tag search. This means a user can say "show me backend items" without having to explicitly say "tagged backend."

### Tier 2: LLM Tool Calling (GPT Function Calling)

For queries that don't match any heuristic, the system delegates to an Azure OpenAI GPT model using the OpenAI function-calling API.

**How it works:**

The `TOOLS` list in `tools_schema.py` is a JSON Schema definition of every available function, its parameters, and their descriptions. This is sent to GPT along with the user's question. GPT responds not with text, but with a tool call: a function name and argument values it determined from the question.

The quality of this process depends heavily on how the tool descriptions are written. Good descriptions make GPT choose the right tool reliably. Poor descriptions cause wrong tool selection and wrong answers.

**Example tool schema entry:**
```json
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
        }
      },
      "required": ["iteration"]
    }
  }
}
```

The dispatcher in `tool_dispatch.py` adds a layer of intelligence on top of raw LLM tool calls. For example, if the LLM calls `list_teams` but the question clearly asks about items, the dispatcher detects this mismatch and reroutes to `list_work_items` instead.

---

## 7. Azure DevOps Integration

### Authentication

All ADO API calls use **HTTP Basic Authentication** with a Personal Access Token (PAT). The PAT is Base64-encoded with the format `:PAT` (empty username, PAT as password) and sent in the `Authorization` header.

This is the standard ADO authentication method for programmatic access. The PAT must have "Read" permissions on Work Items and "Read" permissions on the Project and Team data.

### The WIQL Query Language

Most of the tool handlers generate queries using WIQL (Work Item Query Language), a SQL-like query language specific to Azure DevOps. Example:

```sql
SELECT [System.Id], [System.WorkItemType], [System.Title], [System.State],
       [System.AssignedTo], [System.AreaPath], [System.IterationPath],
       [System.ChangedDate], [Microsoft.VSTS.Common.Priority]
FROM WorkItems
WHERE [System.TeamProject] = 'MyProject'
  AND [System.WorkItemType] IN ('Issue', 'Bug')
  AND [Microsoft.VSTS.Common.Priority] <= 2
  AND [System.IterationPath] UNDER 'MyProject\Sprint 1'
ORDER BY [Microsoft.VSTS.Common.Priority] ASC
```

The two-step ADO query pattern used throughout the system:

1. **WIQL query** → returns a list of work item IDs only
2. **Batch fetch** → send IDs to `/_apis/wit/workitemsbatch` to get full field data

This is necessary because WIQL returns IDs, not full item data. The batch endpoint is limited to 200 items per call, so large results are paginated.

### Team → Area Path Resolution

ADO uses "Area Paths" to assign work items to teams, not "teams" directly. A query like "show me items for the Payments team" requires translating "Payments" into the corresponding AreaPath (e.g., `MyProject\Payments`).

The system resolves this dynamically using the ADO Team Settings API:

1. Fetches all teams in the project
2. Fuzzy-matches the user-provided team name (case-insensitive, suffix-stripped)
3. Calls the Team Field Values API to get the team's AreaPath scope
4. Uses that AreaPath in subsequent WIQL queries

This means the system works without any hardcoded area path mappings — it discovers them from ADO at query time.

### Iteration Path Resolution

Similarly, "Sprint 1" needs to resolve to a full iteration path like `MyProject\Release 1\Sprint 1`. The system:

1. Calls the Iterations API to fetch all defined iterations with their start/end dates
2. Matches user input against iteration names
3. Can automatically detect the "current sprint" by comparing today's date against iteration date ranges

The current sprint detection falls back gracefully: if no iteration is exactly active today, it picks the most recent past sprint.

### SSL Verification

The HTTP client (`httpx`) is configured with `verify=False` to disable SSL certificate verification. This is a pragmatic choice for enterprise environments where ADO instances may use internal/self-signed certificates. In a production deployment, this should be configured to use the correct CA certificate.

---

## 8. LLM Integration & Tool Calling

### The Azure OpenAI Setup

The system uses **Azure OpenAI** rather than the public OpenAI API. Azure OpenAI provides the same GPT models but through a private Azure endpoint, which satisfies enterprise data residency and compliance requirements.

Configuration is via environment variables:
- `OPENAI_ENDPOINT` — the Azure OpenAI resource endpoint
- `OPENAI_DEPLOYMENT_NAME` — the deployed model name (e.g., `gpt-4o`)
- `OPENAI_API_VERSION` — API version (default: `2024-10-21`)
- `OPENAI_API_KEY` — the Azure OpenAI API key

### The System Prompt

The system prompt sets the context for every conversation:

```
You are an Azure DevOps (ADO) insights assistant.
Environment: ADO Basic access level (no Test Plans/Advanced Analytics). Project: {project}.
CRITICAL: In this organization, the work item type commonly called "User Story" is actually named "Issue".
• When writing WIQL or filtering, use WorkItemType = 'Issue' (not 'User Story').
• Be tolerant to phrasing: treat "user story", "story", "PBI", "requirement" as Issue.
• Keep hierarchy: Epic → Feature → Issue → Task (Bug is parallel).
Output rules:
• Keep answers compact (small tables + 1–3 insights).
• Only include the fields we support for Epic/Feature/Issue/Task/Bug.
• If a REQUIRED parameter is missing, ask one concise clarification.
...
```

The most critical line is the "User Story" → "Issue" instruction. Without this, GPT would generate incorrect WIQL queries using `WorkItemType = 'User Story'` which would return no results.

### Why Temperature = 0

All LLM calls use `temperature=0, top_p=1`. This makes the model deterministic — the same question always produces the same tool selection and same response. For a data query assistant, consistency is more important than creativity.

### Post-Processing: Avoiding a Second LLM Call

After a tool executes, the system first checks `maybe_postprocess()` before calling the LLM a second time. For every known tool, there is a deterministic markdown formatter in `postprocess.py` that converts the tool's structured output into a formatted table.

For example, `velocity_by_team_for_iteration` returns a list like:
```python
[
  {"team": "Payments", "planned_sp": 30, "completed_sp": 24, "completion_pct": 80.0},
  {"team": "Frontend", "planned_sp": 20, "completed_sp": 18, "completion_pct": 90.0},
]
```

The post-processor converts this to:
```
**Velocity by team**

| Team     | Planned SP | Completed SP | Completion % |
|----------|-----------|-------------|-------------|
| Payments | 30        | 24          | 80.0%       |
| Frontend | 20        | 18          | 90.0%       |
```

This eliminates the second LLM call for the majority of queries, saving cost and latency.

---

## 9. Key Technical Decisions

### Decision 1: Heuristics Before LLM

**What**: Run pattern-matching code before invoking the LLM for every request.

**Why**: For common, well-understood query patterns (sprint status, blockers, velocity trend), regex-based extraction is faster, cheaper, and more reliable than LLM dispatch. The heuristic layer catches most day-to-day questions. The LLM is reserved for complex, novel, or multi-step queries.

**Trade-off**: Adding new question patterns requires writing Python code, not just describing them in natural language. But this is intentional — code is more predictable than LLM behavior for high-frequency queries.

### Decision 2: Per-Request ADO Credentials

**What**: ADO credentials (base URL, PAT, project name) can be passed in each request body, overriding environment variable defaults.

**Why**: This allows a single deployed server to serve multiple ADO organizations and projects without redeployment. Teams with different ADO instances or different access levels can each use their own PAT.

**Trade-off**: PATs are sent in request bodies. The Streamlit frontend stores them in browser session state. They never persist to disk, but they do travel over the network with each request. HTTPS is assumed for production deployments.

### Decision 3: "Issue" vs "User Story" Normalization

**What**: All user-facing mentions of "user story", "story", "PBI", "requirement" are programmatically replaced with "issue" before any WIQL query is generated.

**Why**: This organization's ADO instance uses "Issue" as the work item type. Any WIQL using `WorkItemType = 'User Story'` returns zero results. The normalization happens in `normalize_terms()` and is applied to both user queries and LLM inputs.

**Implementation detail**: The normalization is careful not to replace words inside quoted strings. If a user says `show me the description of "Test story for velocity"`, the word "story" inside the quotes is a literal title and must not be modified.

### Decision 4: Deterministic Post-Processing Over LLM Formatting

**What**: For every tool, a dedicated Python formatter converts the structured data into markdown tables rather than asking the LLM to format it.

**Why**: LLMs can produce inconsistent formatting. A table rendered by code is always identical in structure, column order, and markdown syntax. It's also faster (no API call) and cheaper.

**Trade-off**: Every new tool requires a corresponding formatter in `postprocess.py`. This is extra code, but it's straightforward and the benefit in consistency and speed is worth it.

### Decision 5: Async Throughout

**What**: All tool handlers, HTTP calls, and the FastAPI endpoint are async (`async def`, `await`).

**Why**: ADO API calls have network latency (50–300ms typically). Making them synchronous would block the server's thread pool. With async, the server can handle other requests while waiting for ADO to respond.

### Decision 6: Inline Credential Resolution via Context Manager

**What**: The `override_ado_env()` context manager temporarily sets `ADO_BASE`, `ADO_PAT`, and `ADO_PROJECT` as environment variables for the duration of a request, then restores the originals.

**Why**: Tool handlers read credentials from environment variables via `os.environ["ADO_BASE"]` etc. Rather than pass credentials as parameters through every function call, the context manager makes them available globally for the duration of the request. This is simple but has a concurrency risk if the server handles requests in parallel — each request needs its own credential scope.

### Decision 7: Work Item Type Alias Normalization in the Dispatcher

**What**: The `TYPE_ALIASES` dict in `tool_dispatch.py` maps many variants to canonical ADO type names: `"user story" → "Issue"`, `"story" → "Issue"`, `"pbi" → "Issue"`, `"bug" → "Bug"`, etc.

**Why**: The LLM may pass `work_item_type: "user story"` even after the system prompt's instructions. The dispatcher catches this and normalizes before the handler receives it. Defense in depth.

---

## 10. File-by-File Breakdown

### `main.py` — Entry Point & Orchestrator

The FastAPI application. Defines three endpoints:

- `GET /health` — returns `{"ok": true}`, used for liveness checks
- `GET /projects` — lists ADO projects (simple passthrough to ADO API)
- `POST /chat` — the main endpoint; orchestrates the full request pipeline

The `/chat` endpoint flow:
1. Resolves effective credentials (request overrides env)
2. Normalizes the user message
3. Runs all heuristic fast-paths in sequence (returns on first match)
4. If no heuristic matched: calls Azure OpenAI Round 1 (tool selection)
5. Executes selected tools via `execute_tool()`
6. Checks post-processors in `maybe_postprocess()`
7. If no post-processor matched: calls Azure OpenAI Round 2 (final prose)

### `heuristics.py` — Pattern-Matching Fast-Paths

Contains 13 `async` functions, each implementing a specific query pattern. Each returns either a formatted markdown string (query handled) or `None` (no match, try the next one).

Key helpers inside:
- `_guess_current_iteration_path()` — auto-detects the active sprint by comparing dates
- `_extract_team_like()` — extracts a team name from natural language ("for the Payments team", "under Payments", etc.)
- Tag configuration via `CHATBOT_TAG_HINTS` and `CHATBOT_IMPLICIT_TAG_HINTS` environment variables

### `tool_dispatch.py` — Smart Routing Layer

The bridge between LLM tool selections and actual handler functions. Contains:

- `_DISPATCH` dict — maps tool name strings to handler functions
- `execute_tool()` — the main entry point; adds intelligence on top of raw LLM selections
  - Infers `include_closed` from query phrasing ("include done", "excluding closed", etc.)
  - Detects and fixes LLM misrouting (e.g., LLM called `list_teams` but user wants items)
  - Handles `list_work_items` state filtering from query phrasing
  - Special handling for `carried_over_between_sprints` (tries strict mode first, then loose)
  - Normalizes velocity trend defaults

### `tool_handlers.py` — ADO API Layer (~35 functions)

The largest file in the project. Each function corresponds to one query type and directly calls the ADO REST API. Pattern:

1. Build WIQL query string
2. POST to `/_apis/wit/wiql` endpoint → get list of IDs
3. POST IDs to `/_apis/wit/workitemsbatch` → get full field data
4. Extract and normalize fields (assignee display name, iteration leaf, area path, etc.)
5. Return a list of dicts or a structured dict

Key helper functions:
- `_ado_auth()` — reads credentials from env, builds auth headers
- `_normalize_team_to_area_prefix()` — resolves team name to area path
- `_find_team_in_project()` / `_resolve_team_to_area()` — uses Team Settings API
- `_assignee_name()` — extracts display name from ADO's nested assignee object
- `_snippet()` — truncates description text for display

### `tools_schema.py` — LLM Tool Definitions

An array of OpenAI-compatible function schema objects. Each entry tells GPT:
- The function name
- What it does (description — GPT reads this to decide when to call it)
- What parameters it accepts, their types, and descriptions
- Which parameters are required

The quality of these descriptions directly determines how well GPT selects tools. Ambiguous or overlapping descriptions cause GPT to pick the wrong tool.

### `postprocess.py` — Formatting Layer

A single function `maybe_postprocess()` that pattern-matches on the last tool name and formats the tool's output. Every supported tool has a corresponding renderer here.

Each renderer:
- Receives the raw Python payload from the tool
- Returns a formatted markdown string with a table
- Handles edge cases (empty results, missing fields, etc.)

Also contains `_md_table()` — a helper that generates GitHub-style markdown tables from a list of dicts.

### `utils.py` — Shared Utilities

- `http_request()` — async HTTP wrapper using `httpx`, raises `HTTPException` on 4xx/5xx
- `ado_auth_header()` — generates Basic Auth header from PAT
- `override_ado_env()` — context manager for per-request credential scoping
- `normalize_terms()` — text normalization with quote-awareness
- `extract_iteration()` — regex-based extraction of sprint references from text
- All markdown formatters (velocity, assignee, blockers, sprint status, ETA, feature status, etc.)

### `streamlit_app.py` — Frontend UI

A single-file Streamlit application:

- **Sidebar**: API base URL input; ADO credentials (organization URL, project name, PAT token)
- **Chat area**: Renders conversation history with role-colored bubbles, per-message latency badge, and timestamp
- **Table enhancement**: Parses markdown tables from bot responses into `st.dataframe` for interactive sorting/filtering
- **Velocity chart**: Detects "Sprint | Velocity" tables and renders a line chart automatically
- **Footer utilities**: Clear chat button, last response latency metric, transcript download button

Credentials are kept in `st.session_state` — they exist only in the browser session and are never persisted.

### `models.py` — Data Transfer Objects

Pydantic models for API request/response validation:

- `ChatRequest` — `user_message`, optional `ado_base`, `ado_pat`, `ado_project`
- `ChatResponse` — single `answer` string
- `HealthResponse` — `ok: bool`
- `ToolResult` — structured schema for tool responses (for debugging/logging)

### `ado_client.py` — ADO Client Wrapper

A low-level client class that wraps common ADO REST API patterns. Used by some handlers for structured access patterns.

### `field_map.py` — Field Name Mapping

Maps ADO internal field reference names (e.g., `Microsoft.VSTS.Common.Priority`) to human-readable labels (e.g., `Priority`). Used to normalize field names when displaying data.

---

## 11. Limitations & Honest Assessment

### ADO Access Level

The system is designed for **ADO Basic access level**. It does not use Test Plans, Advanced Analytics (Power BI connector), or any features that require higher access tiers. This is both a constraint (no analytics-level queries) and a feature (works with the most common access level).

### No Conversation Memory

Each request to `/chat` is stateless. The system does not maintain conversation history between messages. If a user asks "show me blockers" and then asks "now filter to just the Frontend team", the second question does not have context from the first. Each message must be a complete, self-contained question.

This is a significant UX limitation for a chatbot. Multi-turn conversations would require session management and conversation history passed with each request.

### Concurrent Request Credential Isolation

The `override_ado_env()` context manager sets environment variables, which are process-global in Python. Under concurrent load (multiple simultaneous requests), one request's credentials could theoretically leak into another request's handlers if they overlap. For low-traffic internal use this is acceptable; for production multi-tenant deployment, credentials should be passed explicitly through function parameters instead.

### LLM Hallucination in WIQL Generation

When the LLM generates WIQL queries for the `wiql_query` tool, it may produce syntactically incorrect WIQL or reference fields that don't exist. The system has no WIQL validator. Incorrect queries result in ADO API errors, which are caught and returned as error messages.

### Heuristic Brittleness

The heuristic fast-paths use regex patterns that may fail on slightly different phrasings. For example, `try_velocity_trend` requires the words "velocity", "trend", and ("across sprints" / "across all sprints") all to appear. A question like "how has our speed changed over time?" would not trigger the heuristic and might not be handled correctly by the LLM either. Coverage gaps exist.

### Performance on Large Projects

ADO WIQL queries with WIQL `ASOF` or complex date filters can be slow. The `workitemsbatch` endpoint is capped at 200 items per call. For projects with thousands of work items, some queries may time out (default timeout is 120 seconds) or return truncated results.

### No Authentication on the API

The FastAPI server itself has no authentication. Anyone who can reach the `/chat` endpoint can query ADO using whatever credentials they provide in the request. In production, the API should be placed behind an API gateway, reverse proxy with auth, or Azure App Service with Active Directory protection.

---

## 12. Future Enhancements

### Multi-Turn Conversation

Add session state to the `/chat` endpoint. Store conversation history per session ID and pass the history to GPT with each request. This would allow follow-up questions like "now show only the Frontend team" to work correctly.

### Proactive Alerts

Move beyond reactive query answering to proactive notifications. A scheduled job could run key queries daily (high-priority unassigned items, stale blockers, sprint completion risk) and push results to Slack or Microsoft Teams.

### Write Operations

Currently the system is read-only. Adding write capabilities would allow creating work items, updating states, adding comments, or assigning owners directly from the chat interface. This would require more careful permission scoping.

### Dashboard Mode (Streamlit)

In addition to the chat interface, add a dashboard view that auto-renders key metrics on a schedule: sprint status, velocity trend chart, blocker count, and backlog health score. This would serve as a "passive" view alongside the interactive chat.

### Streaming Responses

Currently the entire response is generated before being returned. Azure OpenAI supports streaming, which would allow partial answers to appear in the UI progressively, improving perceived responsiveness for slow queries.

### Better Coverage of ADO Features

The system currently covers Work Items and Boards. Azure DevOps also has Pipelines, Repositories (Git), Test Plans, Wikis, and Artifacts. Integrating pipeline status ("did the build pass?"), pull request information, or release deployment status would significantly expand the system's usefulness.

### Explicit Conversation History / Memory

Add the ability for users to say "remember that Sprint 3 is our current sprint" and have that context persist across questions within a session or even across sessions.

### Feedback Loop

Allow users to flag incorrect answers. Collect flagged questions and their queries to identify heuristic gaps or tool schema issues. Use this to improve tool descriptions and add new heuristics.

### Deployment & Infrastructure

The system currently runs as a local development server. Production deployment would involve:
- Containerizing with Docker
- Hosting on Azure App Service or Azure Container Apps
- Fronting with Azure API Management for auth and rate limiting
- CI/CD pipeline for automated deployments
- Logging and monitoring (Application Insights)
