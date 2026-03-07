# Project Report — ADO ChatBot

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Business Context & Motivation](#2-business-context--motivation)
3. [What the System Can Answer](#3-what-the-system-can-answer)
4. [Azure DevOps Concepts You Need to Know](#4-azure-devops-concepts-you-need-to-know)
5. [Solution Architecture](#5-solution-architecture)
6. [How a Request Flows End-to-End](#6-how-a-request-flows-end-to-end)
7. [The Two Processing Strategies](#7-the-two-processing-strategies)
8. [Key Design Decisions](#8-key-design-decisions)
9. [Implementation Details Worth Knowing](#9-implementation-details-worth-knowing)
10. [Limitations & Honest Assessment](#10-limitations--honest-assessment)
11. [Future Enhancements](#11-future-enhancements)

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

- "What is the velocity for Sprint 1 by team?"
- "Show me the velocity trend across all sprints"
- "What stories were completed in Sprint 1?"
- "How many story points were committed vs completed in Sprint 2?"

Velocity is calculated as the sum of Story Points on Issues in state Done, Closed, or Resolved within the given iteration. "Committed" means the sum of Story Points for all items in the iteration regardless of state.

### Sprint & Feature Status

- "What is the current status of Sprint 2?"
- "What is the status of the 'PayPal SDK' feature?"
- "When will the 'Checkout Revamp' feature be done?"
- "What is the status of issue #42?"

### Blockers & Dependencies

- "Show me all blockers by team in Sprint 2"
- "Which epics have unresolved dependencies?"
- "Which items were carried over from Sprint 1 to Sprint 2?"
- "What items are stuck in QA?"
- "Which stories haven't been updated in 5 days?"

### Backlog Hygiene

- "Which stories have no acceptance criteria?"
- "Which items have no story points?"
- "Show me recent high-priority bugs"
- "Which items are stuck in Code Review?"

### Priority Queries

- "What are the high-priority stories?"
- "Are there any unassigned P1 issues?"

High priority means Priority = 1 in ADO. The system understands "P1", "P2", "priority 1", "priority 2", and "high priority" as equivalent.

### People & Assignments

- "What is assigned to Adham in Sprint 3?"
- "Who owns the 'Checkout Revamp' feature?"
- "How many developers are on the project?"
- "What items are assigned to me?" — resolves "me" to the PAT owner automatically

### Search & Content

- "Show me all items tagged 'backend'"
- "What is the description of issue #7?"
- "Which stories have no description?"
- "Find items where description contains 'authentication'"
- "What changed since 2024-01-01?"

### Organization Structure

- "What projects are available?"
- "What teams exist in this project?"
- "What sprints are defined?"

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

**Why this matters for the chatbot:** The organization this chatbot was built for renamed "User Story" to "Issue" in their ADO process template. So any WIQL query that uses `WorkItemType = 'User Story'` returns zero results — you must use `WorkItemType = 'Issue'`. The entire system is built around this normalization.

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

**Why each type has different fields:** An Epic is too big to estimate in story points — its size is understood by adding up the story points of all its child Issues. A Task doesn't use story points because you track tasks in actual hours. This is why the code defines a separate field list for each type — so when the code fetches a work item it knows exactly which fields to request based on the type.

**Why the long internal names:** ADO stores fields with long reference names like `Microsoft.VSTS.Scheduling.StoryPoints` instead of just "Story Points". When the code writes a WIQL query it must use these exact internal names — you can't just say "StoryPoints". The code maintains a mapping from human-friendly labels to these internal names so handlers always use the right one.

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

A work item's `AreaPath` field tells you which team owns it. When a user asks "show me blockers for the Payments team", the chatbot has to look up the "Payments" team in ADO, find its AreaPath, then filter the WIQL query to only return items under that path.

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

This returns IDs of all unassigned P1 Issues in Sprint 2. WIQL only returns IDs — not the actual data. So if the query matches 5 work items, ADO sends back `[101, 102, 103, 104, 105]`. Nothing else. Then the code makes a second API call saying "give me the full details for items 101, 102, 103, 104, 105" — title, state, assignee, tags etc.

**Every single tool in the system follows this two-step pattern: WIQL query → get IDs → batch fetch → get actual data.** This is not a design choice — it is how ADO's REST API works. The query endpoint only returns IDs, and a separate batch endpoint returns field data.

### Story Points

When a team is about to work on a user story, they estimate how hard it is using **story points** — not hours. So they might say "this feature is a 3" and "this other feature is an 8". The scale is relative — an 8 is roughly twice as hard as a 4. The reason teams use points instead of hours is because hours are unreliable — one developer might do something in 2 hours that takes another 6 hours. Points measure complexity, not time.

### Velocity

**Velocity** is how many story points a team completed in one sprint. If a team had user stories totaling 40 story points and they finished all of them, their velocity is 40. If next sprint they only finish 35 points worth, their velocity is 35. Over time you track this to understand how much work a team can realistically deliver per sprint.

**Why velocity matters:** If a team consistently delivers 40 story points per sprint, and a feature has 120 story points of work remaining, you can forecast it will take roughly 3 more sprints to finish. That's exactly how the feature completion forecast tool works in this chatbot — it divides remaining story points by average velocity to estimate how many sprints remain.

The chatbot calculates velocity by querying: sum of Story Points on Issues in state Done/Closed/Resolved within a given sprint.

### PAT — Personal Access Token

A PAT is a special password that lets code access ADO on your behalf. When you log into ADO normally, you use your username and password in a browser. But when code needs to access ADO, it can't do that — so instead you generate a PAT from your ADO account. It's a long random string that acts as your identity token.

When the code makes an API call to ADO it attaches the PAT using Basic Auth — the PAT is Base64-encoded and sent in the request header. You don't need to memorize this — just know that the PAT is how the code proves to ADO "I am allowed to access this data."

**"They only see data their PAT has permission to access"** — if your PAT only has read access to one project, the chatbot can only return data from that project. The chatbot doesn't bypass any ADO permissions — it operates exactly within what your account is allowed to see.

In the Streamlit UI there is a sidebar where the user pastes their PAT — that credential gets sent with every single ADO API call the chatbot makes.

---

## 5. Solution Architecture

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
                       │ {user_message, ado_base, ado_pat, ado_project, history[]}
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
│    2. Set credentials in scoped context manager                  │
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
    │    - Conversation history (previous turns)  │
    │    - All 37 tool schemas (TOOLS list)       │
    │    - User message (normalized)              │
    │    → GPT returns: tool_name + args          │
    │                                            │
    │  Tool Dispatcher                           │
    │    - Normalizes work item type aliases      │
    │    - Detects and fixes LLM mis-routing      │
    │    - Calls the correct handler function     │
    │                                            │
    │  Post-Processor                            │
    │    - Deterministic markdown formatter       │
    │    - Returns immediately if match found     │
    │    - Covers 34 of 37 tools                  │
    │                                            │
    │  Round 2 (only for 3 tools):               │
    │    POST to Azure OpenAI again              │
    │    - Full conversation + tool results       │
    │    → GPT generates final prose answer       │
    └──────┬────────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────────────────────────┐
│                     Tool Handlers (~37 functions)                │
│                                                                  │
│  Each handler:                                                   │
│    1. Reads credentials from scoped environment                  │
│    2. Resolves fuzzy inputs (team name → AreaPath,               │
│       "Sprint 1" → full IterationPath, "me" → PAT owner)        │
│    3. Builds WIQL query string                                   │
│    4. Sends WIQL to ADO → gets list of IDs                       │
│    5. Batch fetches full work item data by ID                    │
│    6. Extracts and normalizes fields                             │
│    7. Returns structured data (dict or list)                     │
└──────────────────────┬──────────────────────────────────────────┘
                       │ HTTPS + Basic Auth (PAT)
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│              Azure DevOps REST API                               │
│                                                                  │
│  WIQL queries, batch work item fetch, hierarchy/relations,       │
│  projects, teams, sprint tree, area tree, revision history,      │
│  PAT owner info, field probing                                   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 6. How a Request Flows End-to-End

### Example A: Heuristic Path — "Show me all blockers by team in Sprint 2"

**Step 1 — Streamlit sends the question**
The user types the question. Streamlit packages it with their ADO credentials and the full conversation history into a JSON request and sends it to the FastAPI backend.

**Step 2 — FastAPI resolves credentials**
The endpoint takes credentials from the request body. If any are missing, it falls back to environment variable defaults. This means the server works both as a shared team deployment (with preset credentials) and as a personal tool (where each user provides their own PAT).

**Step 3 — Text normalization**
The question goes through a normalization step that replaces any "user story" / "story" phrasing with "issue" so that ADO queries work correctly. In this case no replacements trigger.

**Step 4 — Heuristic matches**
The system checks: does the text contain words like "blocker" or "blocked" AND words like "by team" or "per team"? Yes to both. So the blocker heuristic takes over — it extracts "Sprint 2" from the text, resolves it to the full iteration path, queries ADO for blocked items, groups results by team, and returns a formatted markdown table.

**Total LLM calls: zero.**

---

### Example B: LLM Path — "What epics have unresolved dependencies in Sprint 1?"

**Steps 1–3** same as above. No heuristic matches this phrasing.

**Step 4 — Round 1: GPT selects a tool**
The system sends to Azure OpenAI:
- A system prompt that explains the project context (organization uses "Issue" not "User Story", the work item hierarchy, rules for formatting answers)
- The full conversation history from previous turns (so GPT understands any follow-up context)
- All 37 tool definitions — each one has a name, a description, and a parameter schema
- The user's question

GPT reads all of this and replies not with an answer, but with a decision: "use the epics-with-unresolved-dependencies tool, with iteration = Sprint 1."

**Step 5 — Tool dispatcher routes to handler**
The dispatcher takes GPT's tool choice, cleans up any naming inconsistencies (e.g., GPT might say "user story" in a type argument — dispatcher corrects it to "Issue"), and calls the corresponding handler function.

**Step 6 — Handler queries ADO**
The handler resolves "Sprint 1" to the full iteration path, builds a WIQL query, fetches work items, and returns structured data.

**Step 7 — Post-processor formats the result**
The post-processor detects which tool was called and renders the result as a markdown table immediately — no second LLM call needed. This covers 34 of the 37 tools.

**Total LLM calls: one.**

---

## 7. The Two Processing Strategies

### Strategy 1: Heuristic Fast-Paths

Heuristics are 13 pattern-matching functions that bypass the LLM entirely. They use keyword detection and regex to identify specific question types, then directly call the appropriate handler.

**Why this exists:**
- LLM API calls take 2–10 seconds and cost money per token
- Common operational questions — sprint status, blockers by team, velocity trends, assignments — have predictable, well-understood intent
- Pattern matching is 100% deterministic — the same question always produces the same tool call, every time
- This layer handles the majority of day-to-day questions that teams actually ask

**What the 13 heuristics cover:**
- Tag-based queries ("show me backend items", "items tagged 'blocked'")
- Blockers grouped by team
- Velocity trend across sprints
- Sprint status (committed vs completed)
- Unassigned high-priority stories
- High-priority stories (all assignees)
- Who is assigned to / who owns a specific item
- How many developers are on the project
- Items assigned to a specific person
- Description of a single item by title or ID
- Items with or without a description
- Status of an item by title or ID
- Items where description contains a keyword

**Trade-off of using heuristics:** Adding support for a new question pattern requires writing Python code (a new heuristic function) rather than just improving a prompt. But this gives full control over behavior and makes responses completely predictable for high-frequency queries.

**Important:** Heuristics do not make LLM calls, but they do make ADO API calls. The query still hits Azure DevOps — heuristics just skip the AI step.

### Strategy 2: LLM Tool Calling (Azure OpenAI Function Calling)

For questions that don't match any heuristic, the system uses GPT with OpenAI's function-calling API.

The system defines 37 tool schemas — each describing one specific capability (e.g., "get velocity by team for a sprint", "find items assigned to a person", "forecast when a feature will be done"). GPT reads the question alongside all 37 tool definitions and returns a structured decision: which tool to use, and what arguments to pass based on the user's words.

This is called **function calling** (or tool calling) — GPT doesn't write free text, it returns a structured JSON object identifying the tool name and arguments. The code then executes that function against the real ADO data.

**Why 37 tools instead of one "do everything" function?** GPT is much better at selecting from a well-named list of specific tools than being given a vague single function. Each tool's description is carefully written — the quality of those descriptions directly controls how reliably GPT picks the right one. A poorly described tool leads to wrong tool selection and wrong answers.

**The dispatcher adds a safety layer:** Between GPT's tool choice and the actual handler function sits a dispatcher that applies corrections. For example, if GPT picks a "count items" tool but the question clearly wants a list, the dispatcher silently reroutes to the listing tool. This catches common GPT mistakes without the user ever knowing. It also normalizes work item type names — if GPT passes "User Story" as a type argument, the dispatcher converts it to "Issue" before the handler sees it.

**Post-processing avoids a second LLM call:** After a tool runs, a post-processor checks if it can format the result deterministically as a markdown table. If yes, it returns immediately without calling GPT again. This covers 34 of the 37 tools. Three tools have data that's too variable to format with a fixed template — those fall through to a second GPT call to generate the prose answer.

### How to Explain the Two Strategies in an Interview

"The system has two strategies for answering a question — a fast one and an AI one.

The fast one is called the heuristics layer. Before the system even touches the AI, it runs the question through 13 pattern-matching functions. Each one checks: does this question match my pattern? For example, one checks if the question contains words like 'blocker' or 'blocked' and also 'by team' — if yes, it handles it directly. It builds a WIQL query and sends it to Azure DevOps. Now here's something important about how ADO's API works — the WIQL query doesn't return the actual data, it only returns a list of IDs. So if the query matches 5 work items, ADO just sends back something like [101, 102, 103, 104, 105]. Then the code makes a second API call with those IDs to fetch the full details — title, state, assignee, priority, and so on. Then it formats that data as a markdown table and returns the answer. No AI involved at all. The reason I built this is that the most common questions teams ask — sprint status, blockers, velocity — are predictable. An AI call takes 5 to 10 seconds and costs money per token. Pattern matching is instant, free, and always gives the exact same answer for the same question.

If none of the 13 patterns match, the question goes to the AI layer. I use Azure OpenAI — specifically GPT with function calling. I defined 37 tools, where each tool represents one thing the system can do, like 'get velocity by team' or 'find items assigned to a person'. I send the user's question to GPT along with all 37 tool definitions, and GPT's job is not to answer the question — its job is to decide which tool to use and what arguments to pass. So GPT returns something like 'use this tool, with this sprint, for this team.' Then my code executes that tool — and same as the heuristic path, it does the two ADO API calls: first WIQL to get the IDs, then a batch fetch to get the full data. Once that data comes back, in most cases I format it as a markdown table in Python without calling GPT again. Only for 3 of the 37 tools do I need a second GPT call to generate a prose answer.

The reason I use Azure OpenAI specifically instead of the public OpenAI API is data privacy. The company's Azure DevOps data — team names, sprint details, work item content — is internal business data. If I used the public API it would leave the company's infrastructure and go to OpenAI's servers. Azure OpenAI runs the exact same GPT model but hosted privately inside the company's own Azure environment, so the data never leaves their infrastructure."

---

## 8. Key Design Decisions

### Decision 1: Heuristics Before LLM

**What:** Run 13 pattern-matching functions before any LLM call on every request.

**Why:** Saves latency (2–10 seconds per LLM call) and cost (per-token pricing). The most common operational questions have predictable intent. The LLM is reserved for complex, novel, or multi-step queries that genuinely need natural language understanding. In practice, most day-to-day questions (sprint status, blockers, assignments) are answered without any AI involvement.

### Decision 2: Per-Request ADO Credentials

**What:** ADO credentials (org URL, PAT, project name) are passed in every request body from the Streamlit UI, rather than being hardcoded on the server.

**Why:** A single deployed server can serve multiple users simultaneously. Each user authenticates with their own PAT and only sees data their account has permission to access. If credentials were hardcoded to one person's PAT, all users would share that identity and its permissions — which breaks access control entirely.

**Security note:** The PAT is kept only in the browser's session state and travels over HTTPS. It is never written to disk or a database. When the browser tab closes, it's gone.

### Decision 3: Credential Scoping via Context Manager

**What:** Credentials are temporarily injected as environment variables for the duration of each request, then restored to their previous values afterward.

**Why:** All handler functions read credentials from the environment rather than accepting them as function parameters. This keeps the handler function signatures clean — they don't need to thread credentials through every function call in a chain of 5–10 functions.

**Known trade-off:** Environment variables are process-global in Python. Under concurrent requests, two requests could theoretically overlap and one could briefly see the other's credentials. For a low-traffic internal tool this risk is negligible. For a production multi-tenant system, credentials would need to be passed explicitly through every function call.

### Decision 4: "Issue" Normalization at Three Independent Layers

**What:** The translation from "user story" to "issue" happens at three separate places: text preprocessing before the LLM, the system prompt that instructs GPT directly, and the tool dispatcher that catches it even if GPT ignores the instruction.

**Why:** Defense in depth. GPT is trained on millions of examples using "User Story" and will sometimes revert to it despite explicit instructions. Having three independent normalization layers means the correct term reaches ADO even if one or two layers fail. This single naming mismatch — if not handled — would silently return zero results on the most common query type in the system.

### Decision 5: Azure OpenAI Over Public OpenAI

**What:** The system uses Azure OpenAI (GPT hosted on Microsoft's Azure infrastructure) rather than OpenAI's public API.

**Why:** Data privacy. The company already runs Azure DevOps on Microsoft's Azure infrastructure. If we used the public OpenAI API, every question the user asks would send internal company data — sprint names, team names, work item titles, assignee names — to OpenAI's external servers. This violates enterprise data privacy and compliance requirements. Azure OpenAI runs the exact same GPT models but hosted privately within the company's own Azure subscription. The data never leaves their infrastructure at all.

### Decision 6: Temperature = 0 for All LLM Calls

**What:** All LLM calls use temperature 0 (maximum determinism).

**Why:** This is a data query assistant, not a creative writing tool. The same question must always produce the same tool selection and the same answer. Reliability and consistency are more important than variety. Temperature 0 makes GPT behave like a deterministic function — same input, same output.

### Decision 7: Post-Processing Over a Second LLM Call

**What:** Every tool has a corresponding Python formatter that renders results as markdown tables, avoiding a second GPT call in most cases.

**Why:** Formatting structured data with an LLM is expensive (API cost), slow (adds 2–5 seconds), and inconsistent (column order, capitalization, and table style can vary between calls). A Python formatter is deterministic, instant, and produces identical output every time. The post-processor covers 34 of 37 tools. The 3 remaining tools produce sufficiently complex or variable output that a fixed template can't capture all cases — those fall through to a second LLM call.

### Decision 8: Multi-Turn Conversation History

**What:** Every request includes the full conversation history from previous turns. The Streamlit frontend collects all previous user and assistant messages and sends them alongside the new question. The backend injects this history into the LLM message array before the GPT call.

**Why:** Without history, GPT sees each question in isolation. A user asking "which of those are unassigned?" after a sprint query would get a confused or irrelevant answer. With history, GPT has the full context of what was discussed and can resolve references like "those", "that sprint", or "the same team".

**Why history only affects the LLM path:** Heuristics only pattern-match the current question text — they don't use conversation context. So follow-up questions phrased conversationally (e.g., "and what about the Frontend team?") will typically fall through to the LLM path, where GPT has the context to answer correctly. This is the right behavior.

### Decision 9: Strict-Then-Loose Auto Mode for Carry-Over Detection

**What:** When detecting items that were carried over from one sprint to another, the system tries a precise "strict" mode first, and automatically falls back to a looser mode if strict returns no results.

**Why:** Detecting carry-overs is genuinely hard. ADO doesn't record sprint history directly. The system has to walk the revision history of every item in the destination sprint and check whether it was in the previous sprint and not completed. The strict approach uses exact timestamps (snapshot at sprint end date), which is technically correct but produces empty results when ADO's timestamps are imprecise or revision history is sparse. The loose approach is more lenient and catches more items but may occasionally include false positives. Auto mode gives the best practical result while being transparent in the response about which mode was applied.

---

## 9. Implementation Details Worth Knowing

### Fuzzy Sprint Name Resolution

When a user says "Sprint 2", the system can't just pass that string to ADO. WIQL requires the full path like `Chatbot\Release 1\Sprint 2`. The system fetches the entire sprint tree from ADO and finds the matching node. If multiple sprints are named "Sprint 2" (e.g., one in Release 1 and one in Release 2), the system picks the one that is currently active by date. If none is active, it picks the most recently ended sprint. This matches what a human would mean when they say "Sprint 2" without specifying a release.

### "Me" Resolution — Knowing Who Is Asking

When a user asks "what is assigned to me?", the system needs to know who "me" is. It can't ask — the user is authenticated only by their PAT, not a login session. So the system calls ADO's connection data endpoint with that PAT, which returns the authenticated user's display name and identity information. The handler uses this to filter the WIQL query by the actual person's name. This means "me" always resolves to the PAT owner, regardless of who is physically at the keyboard.

### Blocker Detection — Adapting to Different ADO Configurations

Different ADO process templates handle "blocked" status differently:
- Some organizations use a dedicated boolean field (Agile or CMMI process templates)
- Others (using the Basic template) have no built-in blocked field at all

The blocker handler probes ADO at runtime to check which field exists, then adapts. If a boolean Blocked field is found, it queries on that field — precise and reliable. If no such field exists, it falls back to looking for items tagged "Blocked", "Impediment", or "Blocker", or items with "blocked" in their state or reason. The response includes a note about which detection method was used. This makes the same code work correctly across different organizational ADO configurations without any manual setup.

### Two-Phase Tag Matching

ADO's WIQL `CONTAINS` operator does substring matching. Querying for tag "backend" would also match an item tagged "backend-api" because "backend" is a substring of "backend-api". To avoid these false positives, the system uses two phases: WIQL `CONTAINS` to get a broad candidate set quickly, then client-side exact token matching where the tag string is split on semicolons and compared token-by-token. Only exact matches are kept in the final results.

### HTML Description Stripping

ADO stores work item descriptions as rich HTML — like a Word document embedded in the data. When a user asks "what is the description of issue #7?", the raw ADO response would be full of `<p>`, `<ul>`, `<div>`, and `<table>` tags. The system strips all HTML tags, replaces block-level elements with newlines, decodes HTML entities, and collapses whitespace — producing clean readable plain text. Long descriptions are truncated at a word boundary with an ellipsis appended.

### Iteration Alias Tool Bug (Known)

One tool — `eta_for_feature` — exists in the tool schema definitions (what GPT can see) and has a full implementation in the handler code, but is missing from the routing dictionary that maps tool names to their handler functions. If GPT ever selects this tool, the dispatcher will return an error saying "unknown tool." This is a known bug that has not been fixed. In practice, GPT rarely selects this tool because another more complete forecasting tool (`forecast_feature_completion`) covers the same use case with richer output.

---

## 10. Limitations & Honest Assessment

### Credential Isolation Risk Under Concurrency

The way credentials are scoped per-request (injected as environment variables temporarily) has a theoretical race condition. In Python, environment variables are process-global. Under concurrent requests — which FastAPI supports — two requests could overlap and one might briefly see the other's credentials. For a low-traffic internal deployment this is negligible. For a production multi-tenant system, this would need to be redesigned so credentials are passed explicitly through function parameters.

### Heuristic Coverage Gaps

The heuristics cover specific phrasing patterns. A question phrased differently than expected may fall through to the LLM, which may or may not select the right tool. For example, the velocity trend heuristic requires the words "velocity", "trend", and "across sprints" — a question like "how has our team's speed changed over time?" would not trigger it, even though the intent is the same. The LLM might still answer it correctly by picking the right tool, but it's slower and less guaranteed.

### Acceptance Criteria Field Is Organization-Specific

The "stories missing acceptance criteria" query looks for a custom field called `Custom.AcceptanceCriteria`. This is a custom field that may have a different internal name — or may not exist at all — in a different organization. If it doesn't exist, the query fails. The field name would need to be updated in the codebase to match the actual organization's custom field reference name.

### Large Project Performance

Some queries are inherently slow for large projects. The velocity trend handler makes one API call per sprint — a project with 20 sprints makes 20 sequential calls, which can take 10–30 seconds. The carry-over detection handler fetches revision history for every item in the target sprint — for large sprints with 50+ items, this can be very slow. These are ADO API limitations, not design flaws, but they affect user experience.

### LLM-Generated WIQL Can Fail

For unusual or complex questions, GPT may use the raw WIQL tool to write its own query. If GPT generates syntactically incorrect WIQL or references a field that doesn't exist in the organization, ADO returns a 400 error. There is no WIQL validator. The user receives an error message but no guidance on how to rephrase the question.

### SSL Verification Disabled

The HTTP client has SSL certificate verification disabled. This is a pragmatic choice for enterprise internal networks that use private certificate authorities not trusted by default. It should be replaced with proper certificate configuration before any external or public-facing deployment.

### No Authentication on the FastAPI Server

The FastAPI server itself has no login layer. Anyone who can reach the server's URL can send requests to it — they would still need valid ADO credentials in the request body, so they can only access ADO data they're authorized for. But for production, the server should be placed behind an authenticated gateway.

---

## 11. Future Enhancements

### Write Operations

Currently the system is entirely read-only. Adding the ability to create or update work items would make it a full management interface. For example: "Assign issue #42 to Adham", "Move the Checkout Revamp feature to Sprint 3", "Mark issue #17 as Done." This would require ADO's update API and careful permission scoping so users can't modify things their PAT doesn't allow.

### Proactive Alerts

A scheduled job that runs key queries automatically and pushes results to a communication tool (Teams, Slack, email). For example:
- Every morning: "3 items have been stuck in Code Review for 4+ days"
- Every sprint start: "5 items have no assignee and no estimates"
- Every sprint end: "Sprint completed at 73%. 2 items were carried over."

This turns the chatbot from reactive (you ask, it answers) to proactive (it tells you things before you ask).

### Streaming Responses

Azure OpenAI supports streaming — partial text appearing in real time as GPT generates it, instead of waiting for the full response. This would make the LLM path feel significantly more responsive. The actual response time wouldn't change, but the perceived latency would drop dramatically.

### Proper Credential Isolation

Replace the environment variable approach with explicit credential passing through function parameters. This resolves the concurrency risk and makes the system safe for high-traffic multi-tenant production deployment.

### Pipeline & Repository Integration

Azure DevOps has Pipelines, Repositories (Git), Pull Requests, and Releases alongside Boards. Adding tools for "did the build pass?", "show me open pull requests", "what was deployed last week?" would dramatically expand the system's usefulness for engineering teams beyond project managers and scrum masters.

### Deployment Infrastructure

Current setup is a local development server. A production path would be:
1. Containerize with Docker (FastAPI and Streamlit as separate containers)
2. Host on Azure Container Apps or Azure App Service
3. Front with Azure API Management for authentication and rate limiting
4. Add Application Insights for logging and monitoring
5. CI/CD pipeline via GitHub Actions
