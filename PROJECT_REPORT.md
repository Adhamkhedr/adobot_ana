# Project Report — ADO ChatBot

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Business Context & Motivation](#2-business-context--motivation)
3. [What the System Can Answer](#3-what-the-system-can-answer)
4. [Azure DevOps Concepts You Need to Know](#4-azure-devops-concepts-you-need-to-know)
5. [Solution Architecture](#5-solution-architecture)
6. [How a Request Flows End-to-End](#6-how-a-request-flows-end-to-end)
7. [The Two Processing Layers](#7-the-two-processing-layers)
8. [Azure DevOps Integration Deep Dive](#8-azure-devops-integration-deep-dive)
9. [LLM Integration & Tool Calling](#9-llm-integration--tool-calling)
10. [Every Tool Explained](#10-every-tool-explained)
11. [Key Technical Decisions](#11-key-technical-decisions)
12. [File-by-File Breakdown](#12-file-by-file-breakdown)
13. [Limitations & Honest Assessment](#13-limitations--honest-assessment)
14. [Future Enhancements](#14-future-enhancements)

---

## 1. Executive Summary

This project is an AI-powered chatbot that gives development teams a natural language interface to their Azure DevOps (ADO) data. Instead of navigating ADO's UI, writing WIQL queries, or digging through boards manually, anyone can type a plain English question and receive a formatted, structured answer.

The system is built as a **FastAPI backend** that combines two processing strategies: a fast pattern-matching layer (heuristics) for common questions, and an **Azure OpenAI GPT model** (function calling) for everything else. Both strategies fetch real live data from the **Azure DevOps REST API**. A **Streamlit frontend** provides the chat interface.

The chatbot supports **37 distinct query types** spanning sprint health, velocity tracking, blocker detection, feature forecasting, backlog hygiene, assignments, descriptions, and more. Every answer is backed by real ADO data — nothing is fabricated.

---

## 2. Business Context & Motivation

### The Problem

Azure DevOps is a powerful project management platform, but getting quick answers from it is painful:

- Finding blocked items requires navigating to specific board views or writing WIQL
- Getting velocity data requires the Analytics extension (often not available on Basic tier)
- Checking who owns a specific item requires clicking through multiple screens
- Generating a sprint status summary requires manually aggregating data across multiple teams

For scrum masters running standups, product owners checking backlog health, or managers preparing status updates, this friction is a real daily cost.

### Who This Is Built For

| Role | Pain Point | Questions They Ask |
|---|---|---|
| **Scrum Master** | Stale boards, items not updated | "Which items haven't been updated in 3 days?" "What's in QA?" "What was carried over from last sprint?" |
| **Product Owner** | Backlog quality | "Which stories have no acceptance criteria?" "Which P1 items have no assignee?" "What stories have no estimates?" |
| **Project Manager** | Sprint health & delivery | "What is the status of Sprint 2?" "Show me velocity trend across sprints." "When will the PayPal feature be done?" |
| **Developer** | Personal assignments | "What is assigned to me?" "What is the status of issue #42?" |
| **Team Lead** | Team visibility | "Who are the developers on this project?" "Show me all blockers by team." |

### Why a Chat Interface

A chat interface has zero learning curve. A marketing manager or scrum master can ask questions the same way they would ask a colleague. They do not need to know what WIQL is, what field names ADO uses, or how to navigate between views. This dramatically lowers the adoption barrier compared to dashboards, scripts, or direct API access.

### Organizational Context — The "Issue" vs "User Story" Naming Convention

This is the single most important organizational detail to understand. In a standard Azure DevOps setup, the work item hierarchy is:

```
Epic → Feature → User Story → Task
                             → Bug
```

But in the organization this chatbot was built for, the process template uses **"Issue"** instead of **"User Story"**:

```
Epic → Feature → Issue → Task
                        → Bug
```

This is not obvious from the UI — people still call them "user stories" in conversation. But any WIQL query that uses `WorkItemType = 'User Story'` returns **zero results**. The correct query is `WorkItemType = 'Issue'`.

The entire system is built around this normalization: any time a user says "story", "user story", "PBI", or "requirement", the system translates it to "Issue" before touching ADO.

---

## 3. What the System Can Answer

### Velocity & Sprint Delivery

| Question | Tool Used |
|---|---|
| "What is the velocity for Sprint 1 by team?" | `velocity_by_team_for_iteration` |
| "Show me the velocity trend across all sprints" | `velocity_trend_by_team` |
| "What stories were completed in Sprint 1?" | `velocity_items_for_iteration` |
| "How many story points were committed vs completed in Sprint 2?" | `commit_vs_completed_for_iteration` |

**How velocity is calculated:** Velocity = sum of Story Points on Issues/User Stories in state Done, Closed, or Resolved within the given iteration. "Committed" = sum of Story Points for all items in the iteration regardless of state.

### Sprint & Feature Status

| Question | Tool Used |
|---|---|
| "What is the current status of Sprint 2?" | `commit_vs_completed_for_iteration` (via heuristic) |
| "What is the status of the 'PayPal SDK' feature?" | `feature_or_epic_status_by_title` |
| "When will the 'Checkout Revamp' feature be done?" | `forecast_feature_completion_by_title` |
| "What is the status of issue #42?" | `feature_or_epic_status` or `wiql_query` (via heuristic) |

### Blockers & Dependencies

| Question | Tool Used |
|---|---|
| "Show me all blockers by team in Sprint 2" | `top_blockers_in_iteration` (via heuristic) |
| "Which epics have unresolved dependencies?" | `epics_with_unresolved_dependencies` |
| "Show me all unresolved work item dependencies" | `unresolved_dependencies` |
| "Which items were carried over from Sprint 1 to Sprint 2?" | `carried_over_between_sprints` |
| "What items are stuck in QA?" | `items_in_qa_or_code_review` |
| "Which stories haven't been updated in 5 days?" | `stories_not_updated_since` |

### Backlog Hygiene

| Question | Tool Used |
|---|---|
| "Which stories have no acceptance criteria?" | `stories_missing_acceptance_criteria` |
| "Which items have no story points?" | `stories_without_estimates` |
| "Show me recent high-priority bugs" | `recent_high_priority_bugs` |
| "Which items are stuck in Code Review?" | `items_stuck_in_phase` |

### Priority Queries

| Question | Tool Used |
|---|---|
| "What are the high-priority stories?" | `high_priority_stories` (via heuristic) |
| "Are there any unassigned P1 issues?" | `unassigned_high_priority_stories` (via heuristic) |

High priority means `Microsoft.VSTS.Common.Priority = 1` in ADO. The system understands "P1", "P2", "priority 1", "priority 2", and "high priority" as equivalent.

### People & Assignments

| Question | Tool Used |
|---|---|
| "What is assigned to Adham in Sprint 3?" | `assigned_work_items` (via heuristic) |
| "Who owns the 'Checkout Revamp' feature?" | `find_work_items_by_title` (via heuristic) |
| "How many developers are on the project?" | `list_work_items` (via heuristic) |
| "How many stories does each developer have in Sprint 1?" | `stories_per_developer_in_iteration` |
| "What items are assigned to me?" | `assigned_work_items` — resolves "me" to the PAT owner |

### Search & Content

| Question | Tool Used |
|---|---|
| "Show me all items tagged 'backend'" | `find_items_by_tag` (via heuristic) |
| "Show me blocked items" | `find_items_by_tag` (via implicit tag heuristic) |
| "Find the 'Payment Gateway' feature" | `find_work_items_by_title` |
| "What is the description of issue #7?" | `work_item_description_by_id` (via heuristic) |
| "What is the description of 'Checkout Revamp'?" | `work_item_description_by_title` (via heuristic) |
| "Which stories have no description?" | `list_work_items` with description filter (via heuristic) |
| "Find items where description contains 'authentication'" | `find_items_by_description` (via heuristic) |
| "What changed since 2024-01-01?" | `what_changed_since` |

### Organization Structure

| Question | Tool Used |
|---|---|
| "What projects are available?" | `list_projects` |
| "What teams exist in this project?" | `list_teams` |
| "What sprints are defined?" | `list_iterations` |
| "What area paths exist?" | `list_areas` |
| "How many open issues are there in Sprint 2?" | `count_work_items` |

---

## 4. Azure DevOps Concepts You Need to Know

Before understanding how the chatbot works, you need to understand what Azure DevOps is and how it organizes data — because everything the chatbot queries comes from these concepts.

### What Is Azure DevOps?

Azure DevOps (ADO) is Microsoft's project management platform — think of it as Microsoft's version of Jira. Teams use it to plan work, track progress, and manage sprints. It stores all work as **work items** (tasks, bugs, stories, etc.) and exposes everything through a REST API.

### Work Item Types — The Hierarchy

ADO organizes work into a hierarchy. In this project's organization specifically:

```
Epic
  └── Feature
        └── Issue  (called "User Story" in standard ADO, but renamed "Issue" here)
              └── Task
              └── Bug
```

- **Epic** — a large, long-term goal (e.g., "Build Payment System")
- **Feature** — a chunk of an Epic (e.g., "PayPal Integration")
- **Issue** — a single user-facing piece of work, what most people call a "User Story". A user story is a requirement written from the user's perspective using the format "As a user, I can [do something]" — for example "As a user, I can pay with PayPal at checkout." The reason it's written this way is to keep the focus on what the user actually needs rather than the technical implementation. One Feature is made up of multiple Issues/User Stories.
- **Task** — a technical sub-task under an Issue (e.g., "Write PayPal API integration")
- **Bug** — a defect, sits at the same level as Issue

**Why work items are organized this way:** Software projects are too big to manage as one flat list of tasks. You need levels so different people can look at the right level of detail for their role. Top management looks at Epics — big goals, are we on track for the quarter? Product owners look at Features — which features are done, which are in progress? Scrum masters and developers look at Issues and Tasks — what are we building this sprint, who owns what? If everything was just a flat list of thousands of tasks, a manager trying to understand delivery progress would be completely lost. The hierarchy lets each person zoom in to the level they care about.

**Why this matters:** The organization this chatbot was built for renamed "User Story" to "Issue" in their ADO process template. So any WIQL query that uses `WorkItemType = 'User Story'` returns zero results — you must use `WorkItemType = 'Issue'`. The entire system is built around this normalization.

### Work Item Fields

Every work item in ADO is like a form with multiple fields — think of it like a Jira ticket that has a name, a status, who it's assigned to, etc. Not every type shares the same fields — each type has its own set, some shared and some unique.

**Fields shared across all types:**

| Field | What it means | ADO internal name |
|---|---|---|
| Title | Just the name of the work item — e.g. "Fix login bug" or "Build PayPal integration" | `System.Title` |
| State | Where this item is in the workflow — To Do = not started, Doing = in progress, Done = finished | `System.State` |
| Assigned To | Which developer owns this item | `System.AssignedTo` |
| Priority | How urgent this item is — 1 = most urgent, 4 = least urgent | `Microsoft.VSTS.Common.Priority` |
| Iteration Path | Which sprint this item belongs to | `System.IterationPath` |
| Area Path | Which team this item belongs to | `System.AreaPath` |
| Tags | Free labels you stick on items like hashtags — e.g. "blocked", "backend", "urgent". Stored as a semicolon-separated string | `System.Tags` |
| Description | A detailed explanation of the work, stored as rich HTML (like a Word document with formatting) | `System.Description` |

**Fields unique to specific types:**

| Field | What it means | Only on |
|---|---|---|
| Story Points | A number representing how much effort this item takes. Not hours — it's a relative scale: 1 = tiny, 5 = medium, 13 = very large. Teams use this to measure velocity | Issue/User Story only |
| Original Estimate / Remaining Work / Completed Work | Actual hours tracking — how long was planned, how much is left, how much is done | Task only |
| Effort | Similar to story points but at the Feature level | Feature only |

**Why each type has different fields:** An Epic is too big to estimate in story points — its size is understood by adding up the story points of all its child Issues. A Task doesn't use story points because you track tasks in actual hours. This is why `field_map.py` in the code defines a separate field list for each type (`EPIC_ATTR`, `FEATURE_ATTR`, `USER_STORY_ATTR`, `TASK_ATTR`, `BUG_ATTR`) — so when the code fetches a work item it knows exactly which fields to request based on the type.

**Why the long internal names:** ADO stores fields with long reference names like `Microsoft.VSTS.Scheduling.StoryPoints` instead of just "Story Points". When the code writes a WIQL query it must use these exact internal names — you can't just say "StoryPoints". That's what `field_map.py` does — it maps the human-friendly label to the internal name so the code always uses the right one.

### Sprints (Iterations)

A **sprint** is a fixed period of time — usually 2 weeks — where a team says "in these 2 weeks we will finish these specific tasks." At the end of the sprint you check what got done and what didn't, then you start a new sprint. It's how Agile teams organize their work into manageable chunks instead of working on everything at once with no deadline. In ADO, sprints are called **iterations** and are organized in a tree:

```
Chatbot
  └── Release 1
        └── Sprint 1
        └── Sprint 2
        └── Sprint 3
  └── Release 2
        └── Sprint 4
```

The full path of a sprint is called its **IterationPath** (e.g., `Chatbot\Release 1\Sprint 2`). When a user says "Sprint 2", the chatbot has to resolve that to the full path because WIQL requires the full path.

### Teams and Area Paths

ADO organizes teams using **Area Paths** — a tree structure that maps work items to teams. For example:

```
Chatbot
  └── Payments Team
  └── Frontend Team
  └── Backend Team
```

A work item's `AreaPath` field tells you which team owns it. When a user asks "show me blockers for the Payments team", the chatbot has to:
1. Look up the "Payments" team in ADO
2. Find its AreaPath (e.g., `Chatbot\Payments Team`)
3. Filter WIQL with `AreaPath UNDER 'Chatbot\Payments Team'`

### WIQL — Work Item Query Language

WIQL is SQL for Azure DevOps. Every query in this chatbot goes through WIQL. Example:

```sql
SELECT [System.Id]
FROM WorkItems
WHERE [System.TeamProject] = @project
  AND [System.WorkItemType] = 'Issue'
  AND [Microsoft.VSTS.Common.Priority] = 1
  AND [System.AssignedTo] = ''
  AND [System.IterationPath] UNDER 'Chatbot\Release 1\Sprint 2'
ORDER BY [System.Id] ASC
```

This returns IDs of all unassigned P1 Issues in Sprint 2. WIQL only returns IDs — not the actual data. So if the query matches 5 work items, ADO sends back `[101, 102, 103, 104, 105]`. Nothing else. Then the code makes a second API call saying "give me the full details for items 101, 102, 103, 104, 105" — title, state, assignee, tags etc. Every single tool in `tool_handlers.py` follows this same two-step pattern: WIQL query → get IDs → batch fetch → get actual data.

### Story Points

When a team is about to work on a user story, they estimate how hard it is using **story points** — not hours. So they might say "this feature is a 3" and "this other feature is an 8". The scale is relative — an 8 is roughly twice as hard as a 4. The reason teams use points instead of hours is because hours are unreliable — one developer might do something in 2 hours that takes another 6 hours. Points measure complexity, not time.

### Velocity

**Velocity** is how many story points a team completed in one sprint. If a team had user stories totaling 40 story points and they finished all of them, their velocity is 40. If next sprint they only finish 35 points worth, their velocity is 35. Over time you track this to understand how much work a team can realistically deliver per sprint.

**Why velocity matters:** If a team consistently delivers 40 story points per sprint, and a feature has 120 story points of work remaining, you can forecast it will take roughly 3 more sprints to finish. That's exactly how the `forecast_feature_completion` tool works in this chatbot.

The chatbot calculates velocity by querying: *sum of Story Points on Issues in state Done/Closed/Resolved within a given sprint*.

### PAT — Personal Access Token

A PAT is a special password that lets code access ADO on your behalf. When you log into ADO normally, you use your username and password in a browser. But when code needs to access ADO, it can't do that — so instead you generate a PAT from your ADO account. It's a long random string that acts as your identity token.

When the code makes an API call to ADO it has to attach the PAT in a specific format ADO requires — take an empty username + the PAT joined with a colon, encode that in Base64 (a way of converting text to a safe format for HTTP headers), and send it in the request header. This is called Basic Auth. You don't need to memorize this — just know that the PAT is how the code proves to ADO "I am allowed to access this data."

**"They only see data their PAT has permission to access"** — if your PAT only has read access to one project, the chatbot can only return data from that project. The chatbot doesn't bypass any ADO permissions — it operates exactly within what your account is allowed to see.

In the Streamlit UI there is a sidebar where the user pastes their PAT — that credential gets sent with every single ADO API call the chatbot makes.

---

## 4. Solution Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                          USER (Browser)                          │
│              Streamlit Chat Interface                            │
│   - Sidebar: ADO org URL, Project name, PAT token               │
│   - Chat window with response latency badges                     │
│   - Auto-renders markdown tables as interactive DataFrames       │
│   - Auto-detects velocity data → line chart                      │
│   - Transcript download button                                   │
└──────────────────────┬──────────────────────────────────────────┘
                       │ POST /chat (JSON)
                       │ {user_message, ado_base, ado_pat, ado_project}
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│                     FastAPI Backend (main.py)                    │
│                                                                  │
│  Endpoints:                                                      │
│    POST /chat     ← main conversation endpoint                   │
│    GET  /health   ← liveness probe                               │
│    GET  /projects ← list ADO projects                            │
│                                                                  │
│  On every /chat request:                                         │
│    1. Resolve credentials (request body overrides env vars)      │
│    2. Set env vars in scoped context manager                     │
│    3. Normalize user text ("story" → "issue", etc.)              │
│    4. Run all 13 heuristics in sequence → return on first match  │
│    5. If no heuristic matched → LLM path                         │
└──────────┬───────────────────────────────────────────────────────┘
           │ no heuristic matched
    ┌──────┴────────────────────────────────────┐
    │           LLM Path                         │
    │                                            │
    │  Round 1: POST to Azure OpenAI             │
    │    - System prompt (project context)        │
    │    - All 37 tool schemas (TOOLS list)       │
    │    - User message (normalized)              │
    │    → GPT returns: tool_name + args          │
    │                                            │
    │  execute_tool() in tool_dispatch.py        │
    │    - Normalizes work item type aliases      │
    │    - Infers include_closed from phrasing   │
    │    - Detects and fixes LLM mis-routing      │
    │    - Calls the correct handler function     │
    │                                            │
    │  maybe_postprocess() in postprocess.py     │
    │    - Deterministic markdown formatter       │
    │    - Returns immediately if match found     │
    │                                            │
    │  Round 2 (if no post-processor matched):   │
    │    POST to Azure OpenAI again              │
    │    - Conversation + tool results            │
    │    → GPT generates final prose answer       │
    └──────┬────────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────────────────────────┐
│              tool_handlers.py (~37 handler functions)           │
│                                                                  │
│  Each handler:                                                   │
│    1. Reads credentials from os.environ                         │
│    2. Resolves fuzzy inputs (team name → AreaPath,               │
│       "Sprint 1" → full IterationPath, "me" → PAT owner)        │
│    3. Builds WIQL query string                                   │
│    4. Calls ADOClient.wiql() → list of IDs                      │
│    5. Calls ADOClient.get_workitems() → full field data          │
│    6. Normalizes/extracts fields                                 │
│    7. Returns Python dict or list                                │
└──────────────────────┬──────────────────────────────────────────┘
                       │ HTTPS + Basic Auth (PAT)
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│              Azure DevOps REST API                               │
│                                                                  │
│  /_apis/wit/wiql?api-version=7.0              (WIQL queries)     │
│  /_apis/wit/workitemsbatch?api-version=7.0    (batch field fetch)│
│  /_apis/wit/workitems?$expand=relations       (hierarchy/deps)   │
│  /_apis/projects                              (list projects)    │
│  /_apis/projects/{proj}/teams                 (list teams)       │
│  /{proj}/{team}/_apis/work/teamsettings/...   (team settings)    │
│  /_apis/wit/classificationnodes/iterations    (sprint tree)      │
│  /_apis/wit/classificationnodes/areas         (area tree)        │
│  /_apis/wit/workitems/{id}/revisions          (revision history) │
│  /_apis/connectionData                        (PAT owner info)   │
│  /_apis/wit/fields/{name}                     (field probing)    │
└─────────────────────────────────────────────────────────────────┘
```

---

## 5. How a Request Flows End-to-End

### Example A: Heuristic Path — "Show me all blockers by team in Sprint 2"

**Step 1 — Streamlit sends POST /chat**
```json
{
  "user_message": "Show me all blockers by team in Sprint 2",
  "ado_base": "https://dev.azure.com/my-org",
  "ado_pat": "<token>",
  "ado_project": "Chatbot"
}
```

**Step 2 — FastAPI resolves credentials**
The endpoint merges request-level credentials with environment variable defaults using the `override_ado_env()` context manager. This sets `ADO_BASE`, `ADO_PAT`, and `ADO_PROJECT` as environment variables for the duration of this request.

**Step 3 — Text normalization**
`normalize_terms()` processes the text. No replacements trigger here (no "story" / "user story" words). The result is the same string, lowercased for comparison.

**Step 4 — Heuristic `try_blockers_by_team()` matches**
The function checks: does the text contain "blocker" or "blocked"? AND does it contain "by team" or "per team"? Yes to both. So it:
- Calls `extract_iteration("Show me all blockers by team in Sprint 2")` → extracts "Sprint 2"
- Calls `top_blockers_in_iteration(iteration="Sprint 2", ado_base=..., project=..., headers=...)`

**Step 5 — `top_blockers_in_iteration()` executes**
1. Calls `_resolve_iteration("Sprint 2")` → fetches the full iteration tree from ADO → finds `"Chatbot\Release 1\Sprint 2"` as the full path (prefers currently active sprint if ambiguous)
2. Probes ADO to check if `Microsoft.VSTS.Common.Blocked` or `Microsoft.VSTS.CMMI.Blocked` fields exist (cascade detection: Agile/Scrum vs CMMI vs Basic)
3. Builds WIQL. If a boolean Blocked field exists: `WHERE [Microsoft.VSTS.Common.Blocked] = True AND [System.IterationPath] UNDER 'Chatbot\Release 1\Sprint 2'`. If not: falls back to tag/state text matching
4. Calls `ADOClient.wiql()` → sends POST to `/_apis/wit/wiql` → gets list of IDs
5. Calls `ADOClient.get_workitems(ids, fields)` → sends POST to `/_apis/wit/workitemsbatch` → gets full data
6. Returns list of dicts with id, title, state, assignee, team, area, reason, tags, blocked_signal

**Step 6 — Heuristic formats the result**
`format_blockers_by_team_md()` groups the rows by team (AreaPath leaf) and renders a markdown table per team.

**Step 7 — FastAPI returns the answer**
```json
{"answer": "**Sprint 2 – Current Blockers by Team**\n\n**Payments**\n\n| ID | Title | ..."}
```

**Step 8 — Streamlit renders**
Streamlit renders the markdown. It detects a table, offers "View as table" expander with `st.dataframe` for interactive sorting.

Total LLM calls: **zero**.

---

### Example B: LLM Path — "What epics have unresolved dependencies in Sprint 1?"

Steps 1–3 same as above. No heuristic matches.

**Step 4 — Round 1: GPT selects a tool**
The system sends to Azure OpenAI:
- System prompt (context: organization uses "Issue" not "User Story", work item hierarchy, etc.)
- All 37 tool schemas
- User message: "What epics have unresolved dependencies in Sprint 1?"

GPT responds:
```json
{
  "tool_calls": [{
    "function": {
      "name": "epics_with_unresolved_dependencies",
      "arguments": "{\"iteration\": \"Sprint 1\"}"
    }
  }]
}
```

**Step 5 — `execute_tool()` routes to handler**
`tool_dispatch.py`'s `execute_tool()` receives `name="epics_with_unresolved_dependencies"`, `args={"iteration": "Sprint 1"}`. It looks this up in `_DISPATCH` and calls `epics_with_unresolved_dependencies(iteration="Sprint 1")`.

**Step 6 — Handler executes**
Fetches Epics/Features tagged "dependency", "blocked", or "depends" that are NOT done, filtered to Sprint 1.

**Step 7 — `maybe_postprocess()` formats**
`postprocess.py` detects `tool_name == "epics_with_unresolved_dependencies"` and renders a markdown table with columns: ID, Title, Type, State, Area, Iteration. Returns immediately — no second LLM call.

**Step 8 — Answer returned**

Total LLM calls: **one**.

---

## 6. The Two Processing Layers

### Layer 1: Heuristic Fast-Paths (13 functions in heuristics.py)

Heuristics are pattern-matching functions that bypass the LLM entirely. They use regex and keyword detection to identify specific question types, then directly call the appropriate handler.

**Why this exists:**
- LLM API calls take 2–10 seconds and cost money per token
- Common questions (sprint status, blockers by team) have predictable intent
- Pattern matching is 100% deterministic — same question always gives same tool call
- The heuristic layer handles the majority of day-to-day operational questions

**The 13 fast-paths:**

| Function | Trigger Condition | What It Does |
|---|---|---|
| `try_tag_query` | Query mentions a known tag word (implicit: "blocked", "backend", "frontend", "qa", "design", "security", "accessibility", "perf") OR explicit syntax ("tagged 'X'", "#X", "with tag X") | Calls `find_items_by_tag()` for each detected tag. Optional iteration scope if "in Sprint X" or "this sprint" is mentioned |
| `try_blockers_by_team` | Contains ("blocker" OR "blocked") AND ("by team" OR "per team") | Calls `top_blockers_in_iteration()`, formats grouped-by-team table |
| `try_velocity_trend` | Contains "velocity" AND "trend" AND ("across sprints" / "across all sprints") | Calls `velocity_trend_by_team()`, aggregates SP by sprint, renders line-chart-compatible table |
| `try_sprint_status` | Matches pattern "status of Sprint X" | Calls `commit_vs_completed_for_iteration()`, renders commit vs completed table with insights |
| `try_unassigned_high_priority_stories` | High-priority words AND story-type words AND ("unassigned" / "no owner" / "without assignee") | Calls `unassigned_high_priority_stories()` |
| `try_high_priority_stories` | High-priority words AND story-type words (no unassigned filter) | Calls `high_priority_stories()` |
| `try_assignee_of_title` | "who is assigned to X" / "who owns X" / "owner of X" / "assignee of X" | Calls `find_work_items_by_title()`, shows assignee(s) |
| `try_developer_count` | Role words ("developer", "engineer") AND intent words ("how many", "list", "show", "who") | Calls `list_work_items()` with all types, extracts unique assignees with item counts |
| `try_assigned_items_to_person` | "items assigned to X" / "what is assigned to X" / "show items for X" | Calls `assigned_work_items()` — project-wide unless sprint explicitly mentioned |
| `try_description_of_single` | "description of 'Title'" OR "description of #ID" (quoted title or numeric ID after description keyword) | Calls `work_item_description_by_title()` or `work_item_description_by_id()` |
| `try_items_with_or_without_description` | "with description" / "missing description" / "no description" / "empty description" | Calls `list_work_items()` with `has_description=True` or `missing_description=True` |
| `try_status_by_title_or_id` | "status of X" / "info about X" / "tell me about #ID" | If Feature/Epic → `feature_or_epic_status_by_title()`; if generic → `find_work_items_by_title()` or `wiql_query()` by ID |
| `try_search_in_description` | "description contains X" / "in the description X" / "search description for X" | Calls `find_items_by_description()` |

**Tag detection detail:** The system has two tag modes:
- **Implicit tags**: Configured via `CHATBOT_TAG_HINTS` environment variable (default: `blocked,backend,frontend,qa,design,security,accessibility,perf,performance`). Any of these words appearing in the query trigger a tag search automatically. A user saying "show me backend items" implicitly triggers a search for tag "backend".
- **Explicit tags**: Syntax like `tagged 'security'`, `tag security`, `#backend`, `tagged as 'qa'` always triggers tag search regardless of the hints list.

**Current sprint detection:** Several heuristics support "current sprint" or "this sprint" phrasing. When detected, `_guess_current_iteration_path()` fetches all iterations with start/end dates and finds which one is active today. If no iteration is currently active, it picks the most recently past sprint (nearest to today), then the nearest future sprint as a last resort.

### Layer 2: LLM Tool Calling (Azure OpenAI Function Calling)

For queries that don't match any heuristic, the system uses GPT with the OpenAI function-calling API.

The `TOOLS` list in `tools_schema.py` contains 37 OpenAI-compatible function definitions. Each definition has:
- A name (maps directly to a Python function)
- A description (GPT reads this to decide which tool to pick)
- A parameters schema (GPT fills these in from the user's question)

GPT reads the question and the tool list, then returns a structured tool call — a function name and arguments — rather than free text. The dispatcher then executes that function.

**The dispatcher adds intelligence on top:** `execute_tool()` in `tool_dispatch.py` does not blindly forward LLM tool selections. It applies several corrections:

- If LLM picked `list_teams` but the question clearly mentions "items", it reroutes to `list_work_items`
- If LLM picked `count_work_items` but the question asks about items in a specific state, it reroutes to `list_work_items` with a state filter
- For `list_work_items`, it infers `include_closed` from phrasing like "include done", "with completed", "only open"
- For `carried_over_between_sprints`, it tries strict mode first (ASOF snapshot), then falls back to loose mode automatically
- All work item type arguments are normalized through `TYPE_ALIASES` before reaching handlers

**Post-processing avoids the second LLM call:** After tool execution, `maybe_postprocess()` checks if a deterministic formatter exists for the called tool. If yes, it renders the result directly as a markdown table — no second API call. This covers 34 of the 37 tools. Three tools have no postprocessor and always fall through to the second LLM call: `get_sprint_velocity_by_team` (the alias), `items_stuck_in_phase`, and `find_work_items_by_title`.

---

## 7. Azure DevOps Integration Deep Dive

### Authentication

All ADO API calls use HTTP Basic Authentication with a Personal Access Token (PAT). The token is formatted as `:PAT` (empty username, PAT as password), Base64-encoded, and sent as the `Authorization` header.

```python
token = ":" + pat
headers = {"Authorization": "Basic " + base64.b64encode(token.encode()).decode()}
```

The `ADOClient` class validates the PAT at construction time — it fails immediately if the PAT is empty or contains spaces, rather than making a failed API call and getting a confusing error.

### ADOClient — The Core Data Access Class

`ado_client.py` contains a minimal client with exactly two methods:

**`wiql(project, query) → List[int]`**
Sends a POST to `/{project}/_apis/wit/wiql?api-version=7.0` with the WIQL query. ADO returns a list of work item IDs only (not the item data). Raises `RuntimeError` with the actual ADO error message if the request fails.

**`get_workitems(ids, fields) → List[dict]`**
Sends a POST to `/_apis/wit/workitemsbatch?api-version=7.0` with the ID list and requested field names. Returns full item data with fields. Uses `errorPolicy: "Omit"` — if some IDs no longer exist, they are silently skipped rather than causing an error. Timeout is 60 seconds (batch calls can be slow for large sets).

The two-step pattern is required because ADO's WIQL endpoint only returns IDs, not field data. All handlers follow the same pattern: WIQL → IDs → batch fetch → extract fields.

### WIQL — Work Item Query Language

WIQL is a SQL-like query language specific to Azure DevOps. Every data query in this system goes through WIQL. Example:

```sql
SELECT [System.Id]
FROM WorkItems
WHERE [System.TeamProject] = @project
  AND [System.WorkItemType] IN ('Issue', 'User Story')
  AND [Microsoft.VSTS.Common.Priority] = 1
  AND [System.AssignedTo] = ''
  AND [System.IterationPath] UNDER 'Chatbot\Release 1\Sprint 2'
ORDER BY [System.IterationPath] ASC, [System.Id] ASC
```

Key WIQL behaviors the system accounts for:
- `@project` is a built-in macro for the current project — used everywhere
- `CONTAINS` does substring matching on text fields (used for title search and tag search)
- Tags are stored as a semicolon-delimited string (`"UI; Design; backend"`), so WIQL `CONTAINS 'backend'` would also match "backend-api". The system does client-side exact token matching after the WIQL fetch to fix this
- `UNDER 'path'` means the field value equals path OR is any descendant of path — used for both IterationPath and AreaPath filtering
- Single quotes in values must be escaped as `''` — the `_q()` helper does this: `def _q(val): return (val or "").replace("'", "''")`

### Field Names — ADO's Internal Naming System

ADO fields use Microsoft's internal reference name format. The `field_map.py` file maps these to human-readable labels:

| Human Label | ADO Field Reference | Used For |
|---|---|---|
| Title | `System.Title` | All types |
| State | `System.State` | All types |
| Assigned To | `System.AssignedTo` | All types |
| Area | `System.AreaPath` | All types |
| Iteration | `System.IterationPath` | All types |
| Tags | `System.Tags` | All types |
| Priority | `Microsoft.VSTS.Common.Priority` | All types |
| Story Points | `Microsoft.VSTS.Scheduling.StoryPoints` | Issue/User Story |
| Original Estimate | `Microsoft.VSTS.Scheduling.OriginalEstimate` | Task |
| Remaining Work | `Microsoft.VSTS.Scheduling.RemainingWork` | Task |
| Effort | `Microsoft.VSTS.Scheduling.Effort` | Feature |
| Description | `System.Description` | All types |

The `_safe_fields()` function filters any field list to only include `System.*` and `Microsoft.VSTS.*` fields. This prevents `400 Bad Request` errors when a handler accidentally requests a `Custom.*` field that doesn't exist in the organization.

The `AssignedTo` field is special: ADO returns it as an **IdentityRef object** (a dict with keys like `displayName`, `uniqueName`, `name`), not a plain string. The `_assignee_name()` function extracts the display name from this object.

### Iteration Path Resolution — Smart Fuzzy Matching

When a user says "Sprint 2", that needs to resolve to a full path like `Chatbot\Release 1\Sprint 2` for WIQL queries. This is handled by `_resolve_iteration()`:

1. Fetches the full iteration tree from ADO's classification nodes API (depth 12)
2. If the input contains backslashes, tries exact path match, then suffix match
3. If it's a short name like "Sprint 2", collects all nodes with that name
4. **Among multiple matches, picks the best one:** active now (startDate ≤ today ≤ finishDate) → most recently finished → first by path order
5. Falls back to cleaning up the input path if nothing matches

This means if the project has both `Release 1\Sprint 2` and `Release 2\Sprint 2`, and the user says "Sprint 2", the system automatically picks whichever is currently active. This is the correct behavior for "what is the status of Sprint 2?" asked during an active sprint.

### Area Path & Team Resolution

ADO uses AreaPath to assign work items to teams. A query for "the Payments team" needs to resolve to an AreaPath like `Chatbot\Payments`. This is handled in two ways:

**Via Team Settings API** (`_resolve_team_to_area()`):
1. Fetches all teams in the project via `/_apis/projects/{proj}/teams`
2. Case-insensitive fuzzy matches the user's team name (strips "team" suffix, normalizes path separators)
3. Calls `/{proj}/{team_id}/_apis/work/teamsettings/teamfieldvalues` to get the team's AreaPath scope
4. Returns the `defaultValue` if present, else the first value with `includeChildren=True`

**Via Area Tree** (`_resolve_area_prefix()`):
If the Team Settings lookup fails, fetches the full area tree from `/_apis/wit/classificationnodes/areas` and fuzzy-matches by leaf name.

### Blocker Detection — Three-Cascade Approach

Different ADO process templates use different fields for blocked status:
- **Agile process**: `Microsoft.VSTS.Common.Blocked` (boolean field)
- **CMMI process**: `Microsoft.VSTS.CMMI.Blocked` (boolean field)
- **Basic process**: No built-in blocked field

The `top_blockers_in_iteration()` handler probes the ADO fields API to determine which (if any) boolean Blocked field exists:
1. **If boolean Blocked field found**: Uses `WHERE [Microsoft.VSTS.Common.Blocked] = True` — precise
2. **If no boolean field**: Falls back to tag/state matching: `([System.Tags] CONTAINS 'Blocked' OR [System.Tags] CONTAINS 'Impediment' OR [System.Tags] CONTAINS 'Blocker') OR ([System.Reason] CONTAINS 'block' OR [System.State] = 'Blocked')`

The handler records which detection method was used (`blocker_condition: "boolean"` or `"tags/text"`) and includes it in the output for transparency.

### HTML Description Stripping

ADO stores descriptions as rich HTML. When a description is returned to the user, it goes through `_html_to_text()` which:
1. Replaces block-level HTML tags (`<p>`, `<div>`, `<ul>`, `<li>`, `<br>`, `<h1>`–`<h6>`, `<table>`, `<tr>`, `<pre>`) with newlines
2. Separates table cells with ` | ` so they don't run together
3. Strips all remaining HTML tags
4. Decodes HTML entities (`&amp;` → `&`, `&nbsp;` → space)
5. Collapses multiple spaces and newlines

Long descriptions are truncated using `_ellipsize()` which cuts at a word boundary (not mid-word) and appends `…`.

### "Me" Resolution — Identifying the PAT Owner

When a user asks "what is assigned to me?", the system needs to know who "me" is. `_pat_identity_for_filter()` resolves this:
1. Calls `/_apis/connectionData?connectOptions=IncludeServices` → extracts `authenticatedUser.providerDisplayName` and user ID
2. Uses the user ID to call `/_apis/graph/users/{uid}` → gets the email address
3. Returns both display name and email; the handler uses whichever is available for the WIQL `AssignedTo CONTAINS` filter

### Carry-Over Detection — Strict vs Loose Mode

`carried_over_between_sprints()` detects items that were in Sprint A but not completed, and are now in Sprint B. This is tricky because ADO doesn't record sprint history directly — you have to look at revision history.

**Strict mode**: For each item currently in Sprint B, fetches all its revisions via `/_apis/wit/workitems/{id}/revisions`. Filters to revisions saved on or before the end date of Sprint A. If any such revision shows `IterationPath = Sprint A` AND `State NOT IN (Done, Closed, Resolved)` → the item was in Sprint A and not done → it's a carry-over.

**Loose mode**: Same revision walk, but without the date filter. If the item was ever in Sprint A at any point in history AND is now in Sprint B → it's a carry-over.

**Auto mode** (default): Tries strict first. If strict returns zero results, falls back to loose. This handles cases where ADO timestamps make strict matching imprecise.

A debug mode (`ADO_DEBUG_CARRYOVER=1`) attaches diagnostic information (ASOF timestamp, counts at each stage) to the response.

---

## 8. LLM Integration & Tool Calling

### Azure OpenAI Configuration

The system uses Azure OpenAI rather than the public OpenAI API. The reason is data privacy — e& (the client) already runs Azure DevOps on Microsoft Azure infrastructure. If we used the public OpenAI API, every question the user asks would send internal company data (sprint names, team names, work item details) to OpenAI's external servers, which violates enterprise data privacy and compliance requirements. Azure OpenAI runs the exact same GPT models but hosted privately within the company's own Azure environment, meaning the data never leaves their infrastructure at all. Everything stays within Azure — ADO data goes to Azure OpenAI, the answer comes back, nothing touches OpenAI's public servers.

Four environment variables configure the LLM:
- `OPENAI_ENDPOINT` — the Azure resource URL (e.g., `https://my-openai.openai.azure.com`)
- `OPENAI_DEPLOYMENT_NAME` — the deployed model (e.g., `gpt-4o`, `gpt-35-turbo`)
- `OPENAI_API_VERSION` — API version (default `2024-10-21`)
- `OPENAI_API_KEY` — authentication key

### The System Prompt

Every conversation starts with a system prompt that sets the context:

```
You are an Azure DevOps (ADO) insights assistant.
Environment: ADO Basic access level (no Test Plans/Advanced Analytics).
Project: {project}.

CRITICAL: In this organization, the work item type commonly called
"User Story" is actually named "Issue".
• When writing WIQL or filtering, use WorkItemType = 'Issue' (not 'User Story').
• Be tolerant to phrasing: treat "user story", "story", "PBI", "requirement" as Issue.
• Keep hierarchy: Epic → Feature → Issue → Task (Bug is parallel).

Output rules:
• Keep answers compact (small tables + 1–3 insights).
• Only include the fields we support for Epic/Feature/Issue/Task/Bug.
• If a REQUIRED parameter is missing, ask one concise clarification.
• For tag-based queries, default to project-wide scope and return results immediately.
• Teams are OPTIONAL — if not provided, proceed with ALL teams and group by team.
```

The most critical instruction is the "Issue" override. Without it, GPT would generate `WorkItemType = 'User Story'` in WIQL, which returns zero results in this organization.

A second system message reinforces the canonical type names: `"Canonical work item types for WIQL: Epic, Feature, Issue, Task, Bug."` This redundancy is intentional — GPT occasionally ignores single instructions for common knowledge it was pre-trained on.

### Why Temperature = 0

All LLM calls use `temperature=0, top_p=1, presence_penalty=0, frequency_penalty=0`. This makes the model maximally deterministic. The same question will always produce the same tool selection. For a data query assistant, reliability and consistency are more important than variety.

### Tool Schema Quality

The quality of tool descriptions in `tools_schema.py` directly controls how reliably GPT selects tools. Ambiguous descriptions cause wrong tool selection and wrong answers. Some notable schema design decisions:

- `assigned_work_items` explicitly states: "If 'iteration' is omitted, return items across ALL iterations (project-wide)" — this prevents GPT from defaulting to the current sprint when the user asks about all of someone's items
- `count_work_items` describes the grouping behavior: "if no team is specified, returns per-team grouping" — so GPT knows to omit the team parameter when the user wants a breakdown
- `list_work_items` documents its state synonyms: "Accepts friendly synonyms: 'Done' (~ Done/Closed/Resolved)" — this tells GPT it doesn't need to enumerate all possible state values
- `carried_over_between_sprints` documents its three modes (strict/loose/auto) so GPT can pass the right mode when the user specifies one

---

## 9. Every Tool Explained

### Velocity & Delivery

**`velocity_by_team_for_iteration(iteration, teams=None)`**
Two WIQL queries: one for all Issues/User Stories in the sprint (any state) → planned SP, one for Done/Closed/Resolved only → completed SP. Groups by AreaPath, calculates completion percentage. Teams with 0 completed SP still appear. Optional `teams` parameter filters by substring match on AreaPath.

**`velocity_items_for_iteration(iteration)`**
Lists every individual completed Issue/User Story in a sprint with its story points. No team filter — full list.

**`velocity_trend_by_team(iteration_prefix, last_n, teams)`**
Loops through all iterations (optionally filtered by prefix or limited to last N). For each iteration, runs a "done stories" WIQL and buckets completed SP by AreaPath. Returns rows of (iteration_leaf_name, team_area_path, velocity_sp). The heuristic in `main.py` uses this and aggregates across teams to produce the sprint-by-sprint trend table.

**`commit_vs_completed_for_iteration(iteration, teams)`**
Identical logic to `velocity_by_team_for_iteration` but named for the "commit vs delivered" framing. Returns committed_sp, completed_sp, and completion_pct per team.

**`get_sprint_velocity_by_team(iteration, teams)`**
A back-compatibility alias that calls `velocity_by_team_for_iteration`. Exists because the original tool had this name and some LLM tool schemas reference it.

### Blockers & Risk

**`top_blockers_in_iteration(iteration, team, ado_base, project, headers)`**
Detects blocked items using the 3-cascade approach (boolean field → tags → state/text). Returns items with blocked_signal field indicating which detection method was used.

**`epics_with_unresolved_dependencies(area_prefix, iteration)`**
Finds Epics and Features tagged with "dependency", "blocked", or "depends" that are NOT in Done/Closed/Resolved. Smart: if the area_prefix parameter looks like an iteration (contains "sprint" or "release"), it's auto-moved to the iteration parameter.

**`unresolved_dependencies(iteration, area_prefix)`**
The most complex handler. Uses the ADO relations API (`$expand=relations`):
1. Fetches a seed set of items via WIQL (scoped to iteration/area)
2. For each seed item, fetches its Predecessor/Successor relations
3. Walks all dependency links (System.LinkTypes.Dependency-Forward/Reverse)
4. Keeps only pairs where both the predecessor AND successor are open (not Done/Closed/Resolved)
5. If iteration provided, keeps only pairs where at least one side is in that iteration
6. Deduplicates pairs (same pair can appear from both sides' relation lists)

**`items_stuck_in_phase(state, older_than_days, team, iteration)`**
Finds items in a specific state where ChangedDate is more than N days ago. Useful for finding stale "In Progress" or "Code Review" items.

**`items_in_qa_or_code_review(iteration, team)`**
Queries for items in states "QA", "Code Review", or "Review", OR items tagged with "QA", "Code Review", or "Review". Handles both Agile orgs (with these state names) and Basic orgs (that might use tags instead).

**`carried_over_items(iteration, team)`**
A simpler heuristic for carry-overs: items currently in the given sprint that were created more than 14 days ago. Less accurate than `carried_over_between_sprints` but doesn't require two sprint names.

**`carried_over_between_sprints(iteration_from, iteration_to, team, mode)`**
Full carry-over detection using revision history. Documented in detail in section 7. Auto mode tries strict first, falls back to loose.

### Forecasting & Status

**`feature_or_epic_status(work_item_id, include_children, include_parents)`**
Fetches a single work item's full data. If include_children=True, fetches all child items via hierarchy links (or System.Parent WIQL fallback), calculates total SP, done SP, and completion_pct. If include_parents=True, fetches parent items in the hierarchy. Converts description HTML to plain text.

**`feature_or_epic_status_by_title(title, include_children, include_parents)`**
Resolves a title to a work item ID using `_resolve_single_by_title()`, then delegates to `feature_or_epic_status()`. Title resolution: finds all items with title CONTAINS the input, prefers exact case-insensitive match, otherwise takes most recently changed.

**`forecast_feature_completion(feature_like)`**
Rich ETA forecast:
1. Resolves to a work item ID (accepts int or title string)
2. Fetches hierarchy (children) and dependency (predecessor) links via `$expand=relations`
3. For each child, resolves its sprint's end date via the classification nodes API
4. Takes the latest end date across all children as the forecast target date
5. Classifies risk: "blocked" (any open predecessor) → "at risk" (any open child) → "on track" (all done)
6. Returns structured result with forecast date, target sprint, risk level, reason, child list, and open predecessors

**`forecast_feature_completion_by_title(title)`**
Alias that calls `forecast_feature_completion()` with a title string.

**`eta_for_feature(feature_id, iteration_velocity_hint)`**
Simple SP-based calculation: fetches feature and its children, sums total SP and done SP, divides remaining SP by the provided velocity hint. Returns sprints_needed estimate. Less rich than `forecast_feature_completion`. **Known bug: this tool exists in the schema and has an implementation in `tool_handlers.py`, but is missing from `tool_dispatch.py`'s `_DISPATCH` dict — if the LLM picks it, it will fail with "Unknown tool" error.**

### People & Teams

**`assigned_work_items(iteration, assignee, include_types)`**
Lists items assigned to a person. Default types: Issue, Task, Bug. Iteration is optional — if omitted, searches project-wide (all iterations). If assignee is "me", resolves to the PAT owner's display name/email. If iteration is "current"/"this sprint", resolves to the active sprint via team settings.

**`assigned_stories(iteration, assignee)`**
Alias for `assigned_work_items` with `include_types=["Issue"]` only.

**`stories_per_developer_in_iteration(iteration, team)`**
Groups all Issues/User Stories in the sprint by AssignedTo, returns count per developer sorted by count (descending).

### Backlog Hygiene

**`stories_missing_acceptance_criteria(area_prefix, iteration)`**
Queries for Issues/User Stories where `Custom.AcceptanceCriteria` is empty or null. Note: this field name is org-specific — if the organization uses a different custom field name, this would need to be updated in `field_map.py`.

**`stories_without_estimates(area_prefix, iteration)`**
Queries for Issues/User Stories where `Microsoft.VSTS.Scheduling.StoryPoints` is 0 or empty.

**`unassigned_high_priority_stories(iteration, area_prefix)`**
Queries for Issues/User Stories with Priority=1 and AssignedTo=''. Uses `_area_predicate()` which auto-prefixes the project name if the area path doesn't already include it.

**`high_priority_stories(iteration, area_prefix, assignee)`**
Same as above but includes all assignees. Optional `assignee` filter does CONTAINS match.

**`recent_high_priority_bugs(days, team)`**
Bugs with Priority ≤ 2 created in the last N days. Uses CreatedDate ≥ cutoff.

### Search & Discovery

**`find_work_items_by_title(title, types)`**
WIQL `Title CONTAINS 'input'` search. Normalizes type aliases (User Story → Issue) before filtering. Returns id, type, title, state, assignee, area, iteration.

**`find_items_by_tag(tag, area_prefix, iteration, limit)`**
Two-phase: WIQL `Tags CONTAINS 'tag'` for fast candidate fetch, then client-side exact token match via `_has_tag()`. ADO's CONTAINS is substring-based, so "backend" would match "backend-api". The `_has_tag()` function splits the semicolon-delimited tag string and does exact token comparison.

**`find_items_by_description(text, team, iteration, work_item_type, limit)`**
Broad WIQL fetch (no description filter in WIQL — ADO can't reliably index long text fields), then client-side substring match on the description after HTML→text conversion. Returns snippet of the matching description.

**`work_item_description_by_title(title, preferred_types, max_chars)`**
Resolves title to ID (preferring Feature/Epic/Issue/Task/Bug in that order), fetches description, converts HTML to text, truncates to max_chars (default 600). Returns id, title, type, description, truncated flag.

**`work_item_description_by_id(id, max_chars)`**
Same as above but by numeric ID directly.

### Listing & Counting

**`list_work_items(team, iteration, work_item_type, state, limit, include_closed, has_description, missing_description, description_contains, snippet_chars)`**
The most flexible listing tool. State handling:
- If `state` provided: maps through synonym dict ("done" → ["Done","Closed","Resolved"], "doing" → ["In Progress","Doing"], etc.) and filters WIQL accordingly
- If `state` omitted and `include_closed=False` (default): adds `State NOT IN ('Done','Closed','Resolved')` to WIQL and includes a note in the response
- Description filtering: fetches `System.Description` only when needed (has/missing/contains filter in use), does client-side filtering after HTML conversion
Returns structured dict with `items` list, `meta` object (total, returned, note, filters applied).

**`count_work_items(work_item_type, state, iteration, area_prefix, team, include_closed)`**
Counts items with optional filters. If `team` not provided, groups results by AreaPath leaf name and returns per-team breakdown. Same state synonym expansion as `list_work_items`.

**`what_changed_since(since_yyyy_mm_dd, area_prefix, iteration)`**
Items where ChangedDate >= the given date. Simple and broad.

**`wiql_query(wiql, fields)`**
Executes arbitrary WIQL directly. All fields are filtered through `_safe_fields()` to prevent custom field 400 errors. Used by the LLM for complex custom queries it constructs itself.

### Organization

**`list_projects()`**
`/_apis/projects?api-version=7.1` — all projects visible to the PAT.

**`list_teams(project)`**
`/_apis/projects/{proj}/teams?api-version=7.1` — all teams in the project.

**`list_iterations(iteration_prefix, include_dates)`**
Fetches the classification node tree and returns leaf iteration paths. If `include_dates=True`, enriches each entry with startDate and finishDate from the tree attributes.

**`list_areas(area_prefix, depth)`**
Fetches the area classification node tree and returns leaf area paths, optionally filtered by prefix.

---

## 10. Key Technical Decisions

### Decision 1: Heuristics Before LLM

**What**: Run 13 pattern-matching functions before any LLM call on every request.
**Why**: Saves latency (2–10 seconds per LLM call) and cost (per-token pricing). The most common operational questions — sprint status, blockers by team, velocity trends, assignments — are well-understood and can be answered deterministically. The LLM is reserved for complex, novel, or multi-step queries that genuinely benefit from natural language understanding.
**Trade-off**: Adding new question patterns requires writing Python code (a heuristic function) rather than just improving a prompt. But this gives full control over behavior and makes the system's responses predictable for high-frequency queries.

### Decision 2: Per-Request ADO Credentials

**What**: ADO credentials (org URL, PAT, project name) can be passed in every request body, overriding environment variable defaults.
**Why**: A single deployed server can serve multiple teams or organizations simultaneously. A developer can configure their own PAT in the Streamlit sidebar and use the chatbot with their own access permissions — they only see what their PAT allows them to see.
**Trade-off**: PATs travel in request bodies. The Streamlit UI stores them in browser session state. HTTPS is assumed for production. The credentials should never be logged.

### Decision 3: Context Manager for Credential Scoping

**What**: `override_ado_env()` temporarily sets `ADO_BASE`, `ADO_PAT`, `ADO_PROJECT` as environment variables for a request, restores originals after.
**Why**: All tool handlers read credentials from `os.environ` rather than accepting them as parameters. This keeps handler function signatures clean — they don't need to pass credentials through every call chain.
**Trade-off**: Under concurrent requests, environment variables are process-global. If two requests overlap, one's credentials could theoretically be visible to the other's handlers. For a low-traffic internal tool, this is acceptable. For high-concurrency production, credentials should be passed explicitly via parameters.

### Decision 4: "Issue" vs "User Story" Normalization at Multiple Layers

**What**: The normalization from "user story" to "issue" happens at three independent layers: (1) `normalize_terms()` in the text preprocessing before the LLM, (2) the system prompt instructs the LLM explicitly, (3) `TYPE_ALIASES` in `tool_dispatch.py` catches it even if the LLM ignores the instruction.
**Why**: Defense in depth. The LLM is trained on millions of examples using "User Story" and occasionally reverts to it despite instructions. With three independent layers, the normalization is nearly guaranteed to happen correctly.

### Decision 5: `_safe_fields()` to Prevent 400 Errors

**What**: All field requests are filtered to only `System.*` and `Microsoft.VSTS.*` fields before being sent to ADO.
**Why**: Some handlers use `FIELD_MAP` which was designed to potentially include `Custom.*` fields (they're commented out in the current code). If a custom field is ever added and the org doesn't actually have it, ADO returns a 400 error for the entire batch request. Stripping custom fields ensures only standard fields are requested.

### Decision 6: Two-Phase Tag Matching

**What**: WIQL `Tags CONTAINS 'tag'` for the initial fetch, then client-side exact token matching via `_has_tag()`.
**Why**: ADO's CONTAINS operator does substring matching. `CONTAINS 'backend'` would match "backend-api" as a tag. The `_has_tag()` function splits the tag string on semicolons and compares exact, case-insensitive tokens. This prevents false positives.

### Decision 7: Post-Processing Over Second LLM Call

**What**: Every tool has a corresponding Python formatter in `postprocess.py` that renders results as markdown tables.
**Why**: Formatting data with an LLM is expensive (API call), slow (2–5 seconds), and inconsistent (column order, capitalization, and table style can vary). A Python formatter is deterministic, instant, and produces identical output every time.

### Decision 8: Carried-Over Items — Strict Then Loose Auto Mode

**What**: The `carried_over_between_sprints()` function has three modes: strict (ASOF snapshot at sprint end), loose (revision history any time), and auto (try strict, fall back to loose if empty).
**Why**: Strict mode is technically correct but produces empty results when ADO timestamps are imprecise or when revision history is sparse. Loose mode catches more items but may include false positives (items that were briefly in the old sprint). Auto mode gives the best practical result while being transparent about which mode was applied.

### Decision 9: Iteration Resolution Prefers Active Sprint

**What**: When "Sprint 2" matches multiple iterations (e.g., `Release 1\Sprint 2` and `Release 2\Sprint 2`), the system picks the one currently active by date, then the most recently ended.
**Why**: When a user asks about "Sprint 2" without specifying a release, they almost certainly mean the one happening right now (or the most recent one). This matches human intent without requiring the user to specify full paths.

---

## 11. File-by-File Breakdown

### `main.py` (225 lines) — Entry Point & Orchestrator

The FastAPI application. Three endpoints:
- `GET /health` → `{"ok": true}` — liveness probe
- `GET /projects` → lists ADO projects from the org URL and PAT in env vars
- `POST /chat` → the full pipeline: credential resolution → normalization → heuristics → LLM round 1 → tool execution → post-processing → LLM round 2

The system prompt is defined here as a template string with a `{project}` placeholder filled at runtime.

LLM API calls use `httpx` directly (not an OpenAI SDK) — same HTTP client used for ADO calls.

### `heuristics.py` (896 lines) — Pattern-Matching Fast-Paths

13 async functions implementing specific query patterns. Each returns a formatted string or None.

Key internal helpers:
- `_guess_current_iteration_path()` — date-based current sprint detection
- `_extract_team_like()` — extracts team name from natural language with multiple pattern attempts
- `_md_table()` — generates markdown tables from list of dicts
- `_quoted_or_after()` — extracts quoted title after a keyword
- `_id_after()` — extracts numeric ID after a keyword

Tag configuration via environment variables:
- `CHATBOT_TAG_HINTS` — comma-separated list of tag words to implicitly recognize (default: blocked,backend,frontend,qa,design,security,accessibility,perf,performance)
- `CHATBOT_IMPLICIT_TAG_HINTS` — "true"/"false" to enable/disable implicit tag detection (default: true)
- `CHATBOT_TAG_MAX` — max number of tags to process per query (default: 3)

### `tool_dispatch.py` (416 lines) — Smart Routing Layer

The `_DISPATCH` dict maps tool name strings to their handler functions. Note: `eta_for_feature` is defined in `tools_schema.py` and implemented in `tool_handlers.py` but is **missing from `_DISPATCH`** — if the LLM picks it, `execute_tool()` returns `{"error": "Unknown tool: eta_for_feature"}`. This is a known bug.

The `execute_tool()` function is the main entry point. It handles:
- `count_work_items` → if user clearly wants items, reroutes to `list_work_items`
- `list_teams` → if user wants items, reroutes to `list_work_items`
- `list_work_items` → infers `state` and `include_closed` from query phrasing
- `carried_over_between_sprints` → auto mode (strict → loose fallback)
- `velocity_trend_by_team` → sets sensible defaults when LLM omits prefix/last_n
- `epics_with_unresolved_dependencies` → fixes area_prefix accidentally set to iteration value
- `stories_not_updated_since` and `top_blockers_in_iteration` → passes ado_base/project/headers (these handlers need them explicitly)

Intent helper functions:
- `_mentions_items(text)` → True if text contains work item type words
- `_extract_team(text)` → regex-based team extraction
- `_extract_iteration(text)` → regex-based iteration extraction
- `_wants_including_closed(text)` → detects "include done/closed/resolved" phrasing
- `_wants_excluding_closed(text)` → detects "exclude done/open only" phrasing
- `_wants_only_state(text)` → detects "only done/doing/to do" phrasing
- `_mentions_description(text)` → detects description-related queries

### `tool_handlers.py` (~3060 lines) — ADO API Layer

The largest file. Contains every handler function plus a large set of internal helpers.

**Internal helpers (not exported):**
- `_ado_auth()` — reads env, builds auth headers
- `_html_to_text()` — converts ADO HTML descriptions to clean plain text
- `_ellipsize()` — trims to word boundary + appends ellipsis
- `_snippet()` — short excerpt from text
- `_q()` — WIQL single-quote escaping
- `_has_tag()` — exact token matching in semicolon-delimited tag string
- `_truthy()` — converts various truthy-ish values to bool
- `_float()` — safe float extraction
- `_rename_fields()` — applies FIELD_MAP labels to raw ADO field dict
- `_assignee_name()` — extracts display name from ADO IdentityRef object
- `_safe_fields()` — strips Custom.* from field lists
- `_clean_iter_path()` — normalizes iteration path strings (slashes, duplicates)
- `_iter_filter()` — generates WIQL IterationPath filter (exact OR UNDER)
- `_area_predicate()` — generates WIQL AreaPath UNDER filter with project prefix
- `_state_list()` — expands state synonyms to list of ADO state names
- `_norm_team()` — normalizes team name (lowercase, strip "team" suffix, leaf path)
- `_find_team_in_project()` — fuzzy-matches team name in ADO teams list
- `_resolve_team_to_area()` — full team → AreaPath resolution via Team Settings API
- `_normalize_team_to_area_prefix()` — comprehensive resolution trying multiple fallback strategies
- `_resolve_area_prefix()` — area name → full AreaPath via area tree
- `_list_iterations()` — walks iteration tree, returns all leaf paths
- `_resolve_iteration()` — full fuzzy iteration name → canonical path with date-based priority
- `_get_iteration_node_by_path()` — gets a classification node with its attributes
- `_iteration_finish_date()` — resolves iteration → end date datetime
- `_resolve_current_iteration_path()` — gets current sprint for a team via `$timeframe=current` API
- `_looks_like_current()` — detects "current"/"this sprint"/"@current" phrasing
- `_pat_identity_for_filter()` — resolves "me" to PAT owner display name/email
- `_parse_iso_utc()` / `_parse_iso_maybe_z()` — ISO datetime parsing with Z suffix handling
- `_resolve_single_by_title()` — finds ONE work item by title (exact match preferred)
- `fetch_with_rel()` — fetches work items with `$expand=relations` in chunks of 160

### `tools_schema.py` (653 lines) — LLM Function Definitions

The `TOOLS` list: 37 OpenAI-compatible function schema objects. Each is a JSON Schema definition that tells GPT what the function does and what parameters it accepts. GPT reads these descriptions to decide which tool to call.

### `postprocess.py` (483 lines) — Formatting Layer

`maybe_postprocess(tool_calls, messages, q_raw, q_norm)` pattern-matches on the last tool name and formats the tool's output as markdown. Covers 34 of 37 tools — `get_sprint_velocity_by_team`, `items_stuck_in_phase`, and `find_work_items_by_title` have no formatter and fall through to the second LLM call.

`_md_table(headers, rows)` — generates GitHub-style markdown tables from list of dicts.

`_latest_tool_payload(messages)` — extracts the last tool result from the messages list.

`_last_tool_args(tool_calls)` — extracts the arguments of the last tool call (used to pull the actual assignee/sprint from tool args rather than parsing the user's text).

### `utils.py` (389 lines) — Shared Utilities

**HTTP:**
- `http_request()` — async HTTP wrapper using httpx with SSL verification disabled

**ADO auth:**
- `ado_auth_header()` — builds Basic Auth header
- `override_ado_env()` — context manager for per-request credential scoping

**Text processing:**
- `normalize_terms()` — replaces story-type words with "issue", quote-aware (does not replace words inside quoted strings)
- `_extract_iteration()` / `extract_iteration` (public alias) — regex extracts sprint references

**Markdown formatters (all exported as public aliases):**
- `format_velocity_items_md()` — completed items list with totals
- `format_assigned_md()` — assigned items table with header count
- `format_blockers_by_team_md()` — blockers grouped by team with sections
- `format_sprint_status_md()` — sprint status table with best/needs-attention insight
- `format_unresolved_deps_md()` — predecessor/successor pairs table
- `format_eta_forecast_md()` — ETA forecast with children and open predecessors
- `format_feature_status_md()` — feature/epic status with parents, children, completion pct
- `render_tag_items()` — tag search results table with hint
- `render_multi_tag_results()` — multiple tag searches combined

### `models.py` (57 lines) — Data Transfer Objects

Pydantic models for request/response validation:
- `ChatRequest` — `user_message`, optional `ado_base`, `ado_pat`, `ado_project`
- `ChatResponse` — `answer: str`
- `HealthResponse` — `ok: bool`
- `Project`, `ProjectsResponse` — for /projects endpoint
- `ToolResult` — structured tool response schema (debugging/logging)
- `ErrorResponse` — `detail: str`

### `ado_client.py` (48 lines) — Core ADO API Client

Minimal class with two methods: `wiql()` and `get_workitems()`. Validates PAT and project at construction. Uses `httpx.AsyncClient` with appropriate timeouts (45s for WIQL, 60s for batch). Uses `errorPolicy: "Omit"` in batch requests.

### `field_map.py` (125 lines) — ADO Field Reference Map

Defines five dictionaries (EPIC_ATTR, FEATURE_ATTR, USER_STORY_ATTR, TASK_ATTR, BUG_ATTR) mapping human-readable labels to ADO internal field reference names. Only includes built-in `System.*` and `Microsoft.VSTS.*` fields — custom fields are commented out with instructions.

`labels_for(wi_type)` → returns the appropriate attribute dict. "Issue" and "User Story" both map to USER_STORY_ATTR.

`fields_for(wi_type)` → returns just the field reference names (for requesting from ADO).

`FIELD_MAP` — dict keyed by type name, values are field reference lists. "Issue" is aliased to "User Story"'s field list.

### `streamlit_app.py` (283 lines) — Frontend Chat Interface

Single-file Streamlit application. Key features:
- **Sidebar**: API base URL, ADO org URL, project name, PAT (password field — hidden)
- **Credential status indicator**: green checkmark if both URL and PAT are filled
- **Chat display**: Role-colored bubbles, latency badge per response, timestamp
- **Table enhancement**: Parses markdown tables into interactive `st.dataframe`
- **Velocity chart**: Detects "Sprint | Velocity" pattern and renders a `st.line_chart`
- **Footer**: Clear chat, last latency metric, transcript download

Credentials stored only in `st.session_state` — browser session only, never persisted.

Each request includes ADO credentials in the request body, allowing multiple users with different organizations to use the same server simultaneously.

---

## 12. Limitations & Honest Assessment

### No Conversation Memory

Each `/chat` request is stateless. There is no session tracking between messages. A follow-up like "now filter to just the Frontend team" does not work because the server has forgotten the previous question. Every message must be a complete, self-contained question.

This is the most significant UX limitation. Adding session state would require a session ID in the request and a server-side store (Redis, database, or in-memory dict).

### Credential Isolation Risk Under Concurrency

`override_ado_env()` sets environment variables for the duration of a request. In Python, environment variables are process-global. Under concurrent requests — which FastAPI supports with async — two requests could overlap and one might see the other's credentials for a brief moment. For a low-traffic internal deployment, this is low risk. For a production multi-tenant system, credentials should be passed as explicit function parameters instead.

### Acceptance Criteria Field Is Organization-Specific

`stories_missing_acceptance_criteria()` queries `Custom.AcceptanceCriteria`. This is a custom field that may have a different internal name or may not exist in some organizations. If it doesn't exist, the WIQL query will fail. The field name would need to be updated in `field_map.py` to match the organization's actual custom field reference name.

### LLM WIQL Generation Can Fail

When the LLM generates WIQL for the `wiql_query` tool (for complex custom queries), it may generate syntactically incorrect WIQL or reference fields that don't exist. There is no WIQL validator. Failed queries result in ADO 400 errors, which are caught and returned as error messages, but the user receives no helpful guidance on how to rephrase.

### Heuristic Coverage Gaps

The heuristics cover specific phrasing patterns. A question phrased differently than expected may fall through to the LLM, which may or may not select the right tool. For example, `try_velocity_trend` requires "velocity" AND "trend" AND "across sprints" — a question like "how has our speed changed over time?" would not trigger the heuristic.

### Large Project Performance

The `velocity_trend_by_team()` handler makes one WIQL query per iteration. For a project with 20 sprints, that's 20 sequential API calls. This can take 10–30 seconds. Similarly, `carried_over_between_sprints()` fetches revision history for every item in the target sprint — for large sprints this can be very slow.

### SSL Verification Disabled

`httpx.AsyncClient(verify=False)` in `utils.py` disables SSL certificate verification. This is a pragmatic choice for enterprise environments with internal CA certificates. It should be replaced with proper certificate configuration before external/public deployment.

### No Authentication on the FastAPI API

The FastAPI server itself has no authentication layer. Anyone who can reach the server can query any ADO organization by providing credentials in the request body. In production, the server should be behind an authenticated gateway or have its own auth mechanism.

---

## 13. Future Enhancements

### Multi-Turn Conversation Memory

The highest-value enhancement. Add a session ID to requests, maintain conversation history per session (in Redis or a dict), and pass the history to the LLM with each request. This would allow natural follow-up questions: "Now show only the Frontend team", "What about last sprint?", "Can you filter to only open items?".

### Proactive Alerts

A scheduled job (daily or configurable) that runs key queries and pushes results to communication tools. For example:
- Every morning at 9am: "3 items have been stuck in Code Review for 4+ days: [list]"
- Every sprint start: "5 items have no assignee and no estimates: [list]"
- Every sprint end: "Sprint completed at 73%. 2 items were carried over."

This turns the chatbot from reactive to proactive.

### Write Operations

Currently read-only. Adding the ability to create/update work items would make the chatbot a full management interface. For example: "Assign issue #42 to Adham", "Move the 'Checkout Revamp' feature to Sprint 3", "Mark issue #17 as Done". Would require `PATCH /_apis/wit/workitems/{id}` calls and careful permission scoping.

### Streaming Responses

Azure OpenAI supports streaming responses. Instead of waiting for the full answer before displaying it, partial text could appear in real time. This would make the LLM path feel significantly more responsive without changing the actual response time.

### Proper Session Credential Isolation

Replace `override_ado_env()` with explicit credential passing through handler function parameters. This removes the concurrency risk for production multi-tenant deployments.

### Pipeline & Repository Integration

Azure DevOps has Pipelines, Repositories (Git), Pull Requests, and Releases alongside Boards. Adding tools for "did the build pass?", "show me open pull requests", "what was deployed last week?" would dramatically expand the system's usefulness for development teams.

### Batch Endpoints

A `/batch-query` endpoint that accepts multiple questions or a list of team names and returns answers for all in parallel. Useful for generating standup reports or sprint retrospective summaries for multiple teams at once.

### Deployment Infrastructure

Current setup: local development server. Production deployment path:
1. Containerize with Docker (FastAPI + Streamlit as separate containers)
2. Host on Azure Container Apps or Azure App Service
3. Front with Azure API Management for auth and rate limiting
4. Add Application Insights for logging and monitoring
5. CI/CD pipeline via GitHub Actions with the existing git repository
