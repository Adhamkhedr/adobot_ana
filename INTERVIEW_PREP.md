# ADO ChatBot — Interview Preparation Guide

---

## PART 1: OPENING QUESTION

### "Tell me about this project."

> This is the most important question. Deliver it confidently in 60–90 seconds. Here is a polished answer:

---

"I built an AI-powered chatbot that gives software development teams a natural language interface to their Azure DevOps data. The core problem it solves is that Azure DevOps holds a ton of valuable project information — sprint status, blockers, velocity, backlog health — but getting answers from it normally requires navigating multiple screens, writing WIQL queries, or building custom dashboards. That friction is a real daily cost for scrum masters, product owners, and managers.

My solution is a FastAPI backend that uses a two-layer processing strategy. The first layer is a heuristic pattern-matching engine — 13 functions that handle the most common questions like 'show me blockers by team' or 'what is the status of Sprint 2' without touching an LLM at all. This keeps responses fast and deterministic. The second layer is Azure OpenAI function calling, where GPT selects from 35 pre-defined tool schemas and I execute the corresponding handler — fetching real live data from the ADO REST API.

The frontend is a Streamlit app where users enter their ADO credentials once per session, then ask questions in a chat interface. The bot automatically renders tables, offers interactive sorting, and even detects velocity data to plot line charts.

Some of the more interesting technical challenges were: dealing with an org-specific naming convention where 'User Story' is actually called 'Issue' in ADO — so every query had to translate between what users say and what ADO expects; building smart fuzzy matching to resolve 'Sprint 2' to a full iteration path; detecting blockers across different ADO process templates with different field names; and resolving 'me' queries to the actual PAT token owner via ADO's identity APIs.

Overall, the system covers about 35 distinct query types, from ETA forecasting to carry-over detection to backlog hygiene analysis."

---

## PART 2: ARCHITECTURE & DESIGN QUESTIONS

### Q: Walk me through the system architecture.

**Answer:**

The system has three layers:

1. **Streamlit frontend** — A browser chat UI. Users enter their ADO organization URL, project name, and Personal Access Token in a sidebar. Every message sends a POST /chat request to the backend with the message plus credentials. The UI renders markdown, detects tables (converts to interactive DataFrames), detects velocity tables (renders a line chart), and shows response latency per message.

2. **FastAPI backend** — The main processing engine. The `/chat` endpoint:
   - Resolves credentials (request body overrides environment variable defaults)
   - Normalizes user text (e.g., "user story" → "issue")
   - Runs 13 heuristic functions in sequence — returns on the first match
   - If no heuristic matches, goes to the LLM path (Azure OpenAI function calling)
   - Returns a JSON `{"answer": "..."}` response

3. **Azure DevOps REST API** — The actual data source. All data is fetched live on every request. The system uses WIQL (Work Item Query Language) to query work items, then a batch fetch endpoint to retrieve full field data.

The LLM is Azure OpenAI (GPT). It is used only for intent-to-tool mapping and occasionally for prose generation — never for generating data. All facts come from ADO.

---

### Q: Why did you choose FastAPI for the backend?

**Answer:**

Three reasons:
- **Async-first**: FastAPI is built on ASAP (Starlette/asyncio). All ADO API calls are `await`-able with `httpx`, so the server is never blocking a thread waiting for a response. This matters when a single request makes 3–5 ADO API calls in sequence.
- **Pydantic validation**: Request and response models are automatically validated. If a client sends a malformed request body, FastAPI returns a proper 422 before any code runs.
- **Speed of development**: Auto-generated OpenAPI docs, clean route decorators, and dependency injection made it fast to build and iterate.

---

### Q: Why Streamlit and not React or a more production-grade frontend?

**Answer:**

Streamlit was the right choice here because the primary users are internal — scrum masters, product owners, developers. It runs as a Python script, integrates tightly with pandas DataFrames and charts (which I needed for the velocity visualization), and can be deployed in minutes. For a production customer-facing product, I would use React with a proper API client. For this internal tool, Streamlit gave 90% of the user experience in 10% of the time.

---

### Q: How does credential management work? Is it secure?

**Answer:**

Users enter their ADO Personal Access Token in the Streamlit sidebar. It is stored only in `st.session_state` — in-memory on the Streamlit server, scoped to that browser session. It is never written to disk or logged.

Each POST /chat request sends the PAT in the JSON body. The FastAPI backend uses it for that request only — it is injected via the `override_ado_env()` context manager which sets environment variables scoped to that request and restores previous values when done. This ensures that concurrent requests from different users do not see each other's credentials.

The PAT is never stored in a database. Once the browser session ends, it is gone.

One known limitation: the PAT is transmitted in plain text in the HTTP body, so HTTPS is required in production. For local development over localhost, this is acceptable.

---

### Q: How does the two-layer processing work? Why have both heuristics and LLM?

**Answer:**

The heuristic layer is pattern matching — 13 regex/keyword functions that handle predictable, high-frequency questions. Examples: "show me blockers by team in Sprint 2", "what is the velocity trend", "what is assigned to Ahmed".

The LLM layer handles everything else — arbitrary phrasing, novel question types, combinations of filters.

**Why have heuristics at all?** Three reasons:
1. **Speed**: LLM API calls take 2–10 seconds. Heuristics take milliseconds.
2. **Cost**: Every LLM call costs money. Common questions handled by heuristics cost nothing.
3. **Determinism**: The same heuristic question always produces the same result. LLMs can occasionally pick a different tool or generate different arguments for the exact same input.

In practice, the heuristic layer handles the majority of day-to-day operational questions because those questions tend to follow predictable patterns.

---

### Q: What is the LLM's role exactly? Is it generating the answers?

**Answer:**

No. The LLM has two narrow, specific roles:

1. **Tool selection (Round 1)**: Given the user's question and 35 tool schemas, pick which tool to call and fill in the arguments. GPT returns `{"tool_calls": [{"function": {"name": "...", "arguments": "{...}"}}]}` — structured JSON, not prose.

2. **Prose synthesis (Round 2, optional)**: After the tool runs and returns data, optionally synthesize a natural language summary. But in practice, over 90% of responses skip Round 2 entirely because `maybe_postprocess()` formats the tool result into a markdown table deterministically.

All data — sprint names, item counts, story points, assignees, states — comes from ADO. The LLM never invents numbers or facts.

---

## PART 3: TECHNICAL DEEP DIVE QUESTIONS

### Q: What is WIQL and how does the system use it?

**Answer:**

WIQL (Work Item Query Language) is ADO's SQL-like query language for work items. Example:

```sql
SELECT [System.Id]
FROM WorkItems
WHERE [System.TeamProject] = @project
  AND [System.WorkItemType] = 'Issue'
  AND [Microsoft.VSTS.Common.Priority] = 1
  AND [System.AssignedTo] = ''
ORDER BY [System.Id]
```

Every data query in the system goes through WIQL. The pattern is always two-step:
1. POST to `/_apis/wit/wiql` with the WIQL query → get a list of work item IDs
2. POST to `/_apis/wit/workitemsbatch` with those IDs and a list of fields → get the actual data

ADO's WIQL endpoint only returns IDs, not field values. The batch endpoint is required to get the actual item data.

Key behaviors I had to account for:
- `@project` is a macro for the current project — used in every query
- `UNDER 'path'` matches a path OR any descendant (used for IterationPath and AreaPath)
- Tags are stored as a semicolon-delimited string, so `CONTAINS 'backend'` could match 'backend-api'. I do a second client-side exact token match after the WIQL fetch.
- Single quotes in values must be escaped as `''` — handled by a `_q()` helper function.

---

### Q: How does the "Issue" vs "User Story" problem work?

**Answer:**

This is the most critical org-specific detail. In a standard ADO setup, the work item hierarchy is Epic → Feature → User Story → Task. But in the organization this was built for, the process template renamed "User Story" to "Issue".

The problem: People still call them "user stories" in conversation. If I let GPT generate a WIQL query with `WorkItemType = 'User Story'`, it returns zero results — ADO doesn't know what a User Story is.

The solution is three-layered:
1. **System prompt instruction**: "CRITICAL: In this organization, the work item type called 'User Story' is actually named 'Issue'. When writing WIQL, use WorkItemType = 'Issue' not 'User Story'."
2. **Text normalization**: `normalize_terms()` replaces "user story", "story", "PBI", "requirement" with "issue" in the user's query text before sending to GPT.
3. **TYPE_ALIASES dict**: In `tool_dispatch.py`, before calling any handler, the work item type argument from GPT is normalized through a lookup: `{"user story": "Issue", "story": "Issue", "pbi": "Issue", ...}`.

This triple-layer approach ensures the correct type name reaches ADO regardless of what the user or GPT said.

---

### Q: How does the sprint name resolution work?

**Answer:**

When a user says "Sprint 2", WIQL needs the full path like `Chatbot\Release 1\Sprint 2`. The `_resolve_iteration()` function handles this:

1. Fetches the full iteration tree from ADO's classification nodes API with depth=12 — this gives every sprint in the project tree
2. If the input contains backslashes, tries exact match then suffix match
3. For short names like "Sprint 2", collects all nodes whose leaf name matches
4. Among multiple matches (if both Release 1\Sprint 2 and Release 2\Sprint 2 exist), picks the best:
   - Active right now (startDate ≤ today ≤ finishDate) wins
   - Most recently finished is next
   - First by path order as fallback

This is important because asking "status of Sprint 2" during an active Sprint 2 should give you that sprint, not a historical one.

---

### Q: How does blocker detection work? What if the ADO instance doesn't have a Blocked field?

**Answer:**

Different ADO process templates have different fields for blocking status:
- **Agile/Scrum process**: Has `Microsoft.VSTS.Common.Blocked` — a boolean field
- **CMMI process**: Has `Microsoft.VSTS.CMMI.Blocked` — a slightly different boolean field
- **Basic process**: No built-in blocked field at all

The `top_blockers_in_iteration()` handler uses a three-cascade approach:

1. Probes the ADO fields API: tries to GET `/_apis/wit/fields/Microsoft.VSTS.Common.Blocked`
2. If it gets a 200 → that field exists → use `WHERE [Microsoft.VSTS.Common.Blocked] = True`
3. If 404 → try `Microsoft.VSTS.CMMI.Blocked`
4. If both fail → fall back to tag/state text matching:
   `WHERE [System.Tags] CONTAINS 'Blocked' OR [System.Tags] CONTAINS 'Impediment' OR [System.Reason] CONTAINS 'block' OR [System.State] = 'Blocked'`

The response includes a `blocker_condition` field indicating which method was used, so the caller knows how the data was detected.

---

### Q: How does "what is assigned to me" work? How do you know who "me" is?

**Answer:**

The PAT token identifies a specific user, but "me" in a WIQL query needs a display name or email. The `_pat_identity_for_filter()` function resolves this:

1. Calls `/_apis/connectionData?connectOptions=IncludeServices` — this endpoint returns information about the authenticated user, including `authenticatedUser.providerDisplayName` and a user ID
2. Uses the user ID to call `/_apis/graph/users/{uid}` — gets the email/UPN
3. Returns both display name and email; the WIQL filter uses whichever is available: `[System.AssignedTo] CONTAINS 'DisplayName'`

This means "what is assigned to me" returns the work items actually assigned to the person whose PAT is in use — not some default user.

---

### Q: Explain the carry-over detection logic.

**Answer:**

Carry-over detection identifies items that were in Sprint A but not completed, and ended up in Sprint B. ADO doesn't record sprint history directly — it only shows the current iteration path. To detect history, I walk the revision log.

**Strict mode**:
- For each item currently in Sprint B, fetch all its revisions via `/_apis/wit/workitems/{id}/revisions`
- Filter to revisions saved on or before Sprint A's end date
- If any such revision shows `IterationPath = Sprint A` AND `State NOT IN (Done, Closed, Resolved)` → it was in Sprint A and not done → carry-over

**Loose mode**:
- Same logic, but without the date filter
- If the item was ever in Sprint A at any point in history AND is now in Sprint B → carry-over

**Auto mode** (default): Tries strict first, falls back to loose if strict returns zero results. This handles edge cases where ADO's revision timestamps have inconsistencies.

---

### Q: How does the system handle Custom fields and avoid 400 errors?

**Answer:**

ADO organizations can define custom fields (e.g., `Custom.SomeField`). If a handler requests a custom field that doesn't exist in a particular organization, the batch API returns a `400 Bad Request` for the entire batch — not just that field.

The `_safe_fields()` function filters field lists to only include `System.*` and `Microsoft.VSTS.*` fields. Any `Custom.*` fields are stripped before the batch request. This makes all handlers portable across different ADO organizations without any configuration.

---

### Q: How does the tag matching work? Why isn't WIQL CONTAINS sufficient?

**Answer:**

ADO stores tags as a semicolon-delimited string: `"UI; Design; backend"`. WIQL's `CONTAINS` is a substring search — so `[System.Tags] CONTAINS 'back'` would match items tagged "backend" even though the tag is not "back".

To get exact tag matching, the system does two steps:
1. WIQL: `WHERE [System.Tags] CONTAINS 'backend'` — this gets all items where the tag string contains the word (might include false positives)
2. Client-side: `_has_tag(item, 'backend')` — splits the tags string on semicolons, strips whitespace, and checks for exact token equality

This combination ensures that a search for tag "back" does not match items only tagged "backend".

---

### Q: What is the AssignedTo field gotcha you handled?

**Answer:**

In ADO's REST API, the `System.AssignedTo` field is not returned as a plain string. It comes back as an **IdentityRef object** — a dictionary with keys like `displayName`, `uniqueName`, and `name`.

If you do `fields["System.AssignedTo"]` and then try to display it as a string, you'd get something like `{'displayName': 'Ahmed Ali', 'uniqueName': 'ahmed@org.com', ...}`.

The `_assignee_name()` helper function handles this: it checks if the value is a dict, and if so, returns `value.get("displayName") or value.get("uniqueName") or value.get("name") or ""`. This produces a clean human-readable name in all responses.

---

### Q: Why is SSL verification disabled in http_request()?

**Answer:**

The `utils.py` `http_request()` function passes `verify=False` to httpx. This is intentional for the development/internal deployment context where the team was running against a corporate Azure DevOps instance behind a proxy with custom SSL certificates that weren't in the default cert store.

This is a known trade-off: disabling SSL verification makes the system work in environments with custom cert chains, but it removes protection against MITM attacks. In a production external deployment, this should be replaced with proper cert bundle configuration via the `certifi` library (which is listed in requirements.txt, suggesting that was the intended direction).

---

### Q: How does the ETA / forecast feature work?

**Answer:**

`forecast_feature_completion_by_title()` estimates when a feature will be done based on current velocity and remaining work.

The logic:
1. Find the feature by title fuzzy-match
2. Fetch all child Issues (User Stories) under that feature
3. Separate into `done_items` (state: Done/Closed/Resolved) and `remaining_items`
4. Calculate `done_sp` (story points completed) and `remaining_sp` (story points left)
5. If all done: "Already complete"
6. If no done items: "Cannot estimate — no velocity data yet"
7. Otherwise: look at the last 2 completed sprints to calculate `avg_velocity` (SP/sprint)
8. `sprints_needed = ceil(remaining_sp / avg_velocity)`
9. Find the current sprint's end date, project forward by `sprints_needed` sprints
10. Classify risk: Low (< 1 sprint behind), Medium (1–2 sprints), High (> 2 sprints or velocity too low)

---

### Q: What does the post-processing layer do and why does it exist?

**Answer:**

After a tool runs and returns raw data (a list of dicts), there are two options to produce the final answer:
1. Send the data to GPT and ask it to format a nice response (Round 2 LLM call)
2. Format it deterministically using a Python formatter

`maybe_postprocess()` in `postprocess.py` implements option 2. It checks the tool name and calls a corresponding formatter that produces markdown tables with specific columns and headings.

**Why this exists:**
- Saves a second LLM API call (cost + latency)
- Deterministic: the same data always produces the same formatted output
- More control: you can guarantee column order, column names, and which fields appear

Every one of the 35 tools has a post-processor. The second LLM call is a fallback for edge cases where no post-processor matches — but in practice, every normal query hits the post-processor.

---

## PART 4: ADO & DOMAIN KNOWLEDGE QUESTIONS

### Q: What is Azure DevOps and why would a team use a chatbot on top of it?

**Answer:**

Azure DevOps (ADO) is Microsoft's project management and CI/CD platform. Teams use it to track work items (epics, features, user stories, tasks, bugs), manage sprints, run pipelines, and store repositories.

The problem with ADO for quick answers: its UI is powerful but navigational. Getting the answer to "what are our blockers this sprint?" requires going to the right board view, filtering by sprint and state, and reading through items. Getting velocity data requires the Analytics extension (which requires a higher license tier). Generating a status summary requires aggregating data from multiple places manually.

A chat interface removes this friction. Anyone on the team can ask natural language questions and get immediate structured answers without knowing how to use ADO's query editor or understanding what WIQL is.

---

### Q: What are the different work item types and how do they relate?

**Answer:**

The ADO work item hierarchy in this organization:

- **Epic**: The largest unit of work — a major business initiative or product area (e.g., "Payment System", "User Authentication")
- **Feature**: A deliverable capability within an Epic (e.g., "PayPal Integration", "Two-Factor Auth")
- **Issue** (called "User Story" in standard ADO): A specific user-facing requirement within a Feature, typically sized in story points (e.g., "As a user, I can pay via PayPal")
- **Task**: A technical sub-task within an Issue, sized in hours (Original Estimate / Remaining Work)
- **Bug**: A defect, parallel to Issue in the hierarchy — can be under Features or standalone

The important org-specific detail: this organization uses **"Issue"** instead of "User Story". This is a process template customization. All WIQL queries must use `WorkItemType = 'Issue'`.

---

### Q: What is a PAT and how does ADO authentication work?

**Answer:**

A Personal Access Token (PAT) is ADO's primary way to authenticate API access. It is a long random string that acts as a password for a specific user. PATs can be scoped to specific permissions (read-only, read+write, etc.) and have expiry dates.

For API calls, ADO uses HTTP Basic Authentication where the PAT is used as the password with an empty username. In practice:
1. Concatenate `:PAT` (colon + token)
2. Base64-encode it
3. Send as `Authorization: Basic <encoded>` header

The chatbot takes the PAT from the user's session and uses it for all ADO API calls during that session. Every API call is made as that user — respecting their ADO permissions. If a user's PAT doesn't have access to certain work items, they won't see them in chatbot responses.

---

### Q: What is velocity and how is it measured in this system?

**Answer:**

Velocity is a scrum metric that measures how much work (in story points) a team completes in a sprint. It answers: "how fast is this team actually working?"

In this system, velocity is calculated as:
- **Velocity** = sum of Story Points on Issues/User Stories in state Done, Closed, or Resolved within the given iteration
- **Committed** = sum of Story Points for all items in that iteration regardless of state
- **Completion rate** = velocity / committed × 100%

The `velocity_by_team_for_iteration()` tool breaks this down by team. The `velocity_trend_by_team()` tool calculates this across all sprints and returns a time series, which the Streamlit frontend renders as a line chart.

---

## PART 5: CHALLENGES & PROBLEM-SOLVING QUESTIONS

### Q: What was the hardest technical challenge you faced?

**Answer:**

The hardest challenge was the **"Issue" vs "User Story" naming problem**. It looks simple — just rename the work item type — but the failure mode is silent and confusing. A query for "User Stories" returns zero results with no error message. Early in development, I spent time debugging why queries returned nothing before realizing the root cause.

The fix required three separate layers: text normalization before GPT sees the input, an explicit instruction in the system prompt (with redundancy in a second system message because GPT was trained on "User Story" so strongly), and a TYPE_ALIASES dict that normalizes the type argument before any handler receives it. Any single layer could be bypassed — having all three made it robust.

---

### Q: How did you handle the case where GPT picks the wrong tool?

**Answer:**

The `execute_tool()` dispatcher in `tool_dispatch.py` adds a correction layer between GPT's tool selection and actual execution.

Examples of corrections it makes:
- If GPT called `list_teams` but the question text mentions "items", "issues", or "tasks" → reroute to `list_work_items`
- If GPT called `count_work_items` but the question asks for items filtered by a specific state → reroute to `list_work_items` with a state filter (because `count_work_items` only returns counts, not item details)
- For `list_work_items`, infer `include_closed` from phrasing: "including done", "with completed", "all items" → include_closed=True; "only open", "active" → include_closed=False

This rerouting logic was built iteratively — each time I observed GPT making a systematic routing mistake, I added a correction for it.

---

### Q: How does the system handle requests for "current sprint" vs a named sprint?

**Answer:**

Several heuristics and handlers support "current sprint" or "this sprint" phrasing. When detected, `_guess_current_iteration_path()` is called:

1. Fetches all iterations in the project via the classification nodes API
2. For each iteration, checks if today falls within its `startDate` to `finishDate` range
3. If exactly one is active today → use it
4. If none are active → find the most recently completed sprint (closest past end date)
5. If still nothing → find the nearest upcoming sprint

This handles the common real-world cases: asking "current sprint" during an active sprint, asking between sprints, or asking when sprint dates aren't perfectly configured.

---

### Q: What happens if ADO is slow or times out?

**Answer:**

The system uses `httpx` with explicit timeouts at different levels:
- WIQL queries: 30 seconds
- Batch fetch: 60 seconds (can be slow for large item sets)
- Revision history: 60 seconds
- Azure OpenAI calls: 120 seconds

If a request times out, `http_request()` raises an exception. The handler catches this and returns an error dict. The dispatcher catches handler exceptions and returns `{"error": "Tool 'X' failed: <message>"}`. The main chat endpoint detects tool errors and returns them as the answer — so the user sees a message like "Failed to fetch data from ADO: timed out" rather than a silent failure or crash.

---

### Q: This system disables SSL verification — isn't that a security issue?

**Answer:**

Yes, it is a trade-off. In the development and internal deployment context, the team was behind a corporate network with proxy SSL inspection that broke certificate validation using the default cert store. Disabling verification was the pragmatic choice to keep moving.

The right production fix is to provide a custom CA bundle via `certifi` (which is already in requirements.txt, hinting at that intention). You would pass `verify=certifi.where()` or point to your corporate CA chain.

In terms of actual risk: the ADO PAT is already sent in the HTTP body, so if the connection is intercepted by someone on the corporate network, disabling SSL verification doesn't add much additional exposure beyond what was already there. But for a public-facing deployment, this must be fixed.

---

## PART 6: DESIGN DECISION QUESTIONS

### Q: Why Azure OpenAI instead of the standard OpenAI API?

**Answer:**

Enterprise data residency and compliance. Azure OpenAI runs the same GPT models but through a private Azure-hosted endpoint. Data sent to Azure OpenAI does not leave the organization's Azure tenant and is not used to train future models. For an application that processes work item titles, descriptions, and project information — potentially including sensitive roadmap details — this is an important boundary.

It also integrates cleanly with Azure Active Directory and existing corporate billing.

---

### Q: Why not store conversation history? Why is every request stateless?

**Answer:**

The current design is fully stateless — each `/chat` request is independent with no memory of previous turns. The conversation history shown in the Streamlit UI is stored in `st.session_state` (browser memory only) and not sent to the backend.

This was a deliberate design choice:
- **Simplicity**: No database, no session management, no cleanup needed
- **Scalability**: The backend can be deployed as multiple instances with no shared state
- **Privacy**: Work item data is not persisted anywhere

The trade-off: the chatbot cannot follow up on a previous answer. If you ask "show me Sprint 2 blockers" and then "who owns the first one?", the second question has no context about the first. Every question must be self-contained.

For a more advanced version, conversation history would be stored server-side with a session ID, and the message history would be included in LLM calls.

---

### Q: Why are there 35 tools? Isn't that too many for GPT to reliably choose from?

**Answer:**

35 is a deliberate balance. Each tool maps to a specific, well-scoped query type. If you had fewer tools, each tool would need more parameters to cover more cases, which makes parameter filling harder. If you had more tools, the descriptions become harder to distinguish and GPT selection accuracy drops.

In practice, GPT selection accuracy with clear, distinct descriptions is high even at 35 tools. The key is that each tool description is specific enough that there is little overlap. For example, `velocity_by_team_for_iteration` (SP in one sprint) and `velocity_trend_by_team` (SP across all sprints) are separate tools with descriptions that make the distinction unambiguous.

The heuristic layer also reduces the effective selection problem: about half the common queries are handled by heuristics before GPT is involved, so GPT only needs to handle the more varied/edge-case queries.

---

### Q: Why use a post-processor (deterministic formatting) instead of just letting GPT format the output?

**Answer:**

Three reasons:

1. **Cost**: Every extra LLM call costs money. With 35 post-processors, the second LLM round is eliminated for most queries.
2. **Latency**: A second LLM call adds 2–5 seconds. For a chat interface, this is noticeable.
3. **Consistency**: GPT can vary its output formatting. The same data might come back as a table in one call and a bullet list in another. Deterministic formatters guarantee consistent output format — always a markdown table with the same columns in the same order.

The only case where Round 2 LLM happens is for queries where the tool output is inherently unstructured (e.g., a free-form WIQL query result where the columns are dynamic) or where no post-processor has been written yet.

---

## PART 7: CODING & IMPLEMENTATION QUESTIONS

### Q: How does the context manager for credentials work?

**Answer:**

`override_ado_env()` is a `contextlib.contextmanager` in `utils.py`. It:
1. Saves the current values of `ADO_BASE`, `ADO_PAT`, `ADO_PROJECT` from `os.environ`
2. Sets the new values from the request
3. Yields (the request handling code runs here)
4. Restores the original values in the `finally` block

```python
with override_ado_env(eff_base, eff_pat, eff_project):
    # All code here reads from os.environ and gets the right values
    answer = await try_blockers_by_team(...)
```

This is important for the multi-user case: if two users make requests simultaneously, each request runs within its own `with` block, so their credentials don't interfere. Well — almost. Because Python's `os.environ` is process-global, this pattern is actually not thread-safe under true concurrency. In the current deployment (single-process uvicorn with async/await), it works because only one coroutine is executing at any given scheduler step. For a true multi-threaded deployment, per-request credential passing through function parameters would be safer.

---

### Q: How does the tool dispatcher detect "include closed" items?

**Answer:**

In `tool_dispatch.py`, three helper functions inspect the user's raw query text:

- `_wants_including_closed(q)`: returns True if q contains phrases like "include done", "including closed", "all items", "with completed", "including resolved", "show all", "both open and"
- `_wants_excluding_closed(q)`: returns True if q contains "only open", "only active", "not done", "exclude closed", "open items only"
- `_wants_only_state(q)`: returns True if q specifies a concrete state like "in review", "in progress", "active", "resolved"

When `list_work_items` is called, the dispatcher reads these signals from the original question text and sets `include_closed` accordingly. This means the user can say "show me all items including done ones" and the right filter is applied without GPT needing to extract this flag — which it sometimes misses.

---

### Q: How are ADO descriptions stored and how do you display them?

**Answer:**

ADO stores descriptions as rich HTML — full HTML with `<p>`, `<ul>`, `<li>`, `<br>`, `<table>`, etc. tags. This is because ADO's description editor is a rich text editor that outputs HTML.

To display descriptions in the chatbot, the `_html_to_text()` function converts HTML to readable plain text:
1. Replace block-level tags (`<p>`, `<div>`, `<br>`, `<li>`, headings, table rows) with newlines
2. Replace `<td>` and `<th>` with ` | ` separators
3. Strip all remaining HTML tags with a regex
4. Decode HTML entities (`&amp;` → `&`, `&lt;` → `<`, `&nbsp;` → space)
5. Collapse multiple blank lines and leading/trailing whitespace

Long descriptions are truncated at a word boundary using `_ellipsize()` so they don't overwhelm the chat response.

---

### Q: How are story points handled across different work item types?

**Answer:**

Different work item types use different ADO fields for effort/sizing:
- **Issues (User Stories)**: `Microsoft.VSTS.Scheduling.StoryPoints` — the classic story point field
- **Features**: `Microsoft.VSTS.Scheduling.Effort` — features are sized in effort (same scale, different field name)
- **Tasks**: `Microsoft.VSTS.Scheduling.OriginalEstimate` + `Microsoft.VSTS.Scheduling.RemainingWork` — tasks are sized in hours

Velocity calculations use `StoryPoints` on Issues. Feature forecasting uses `Effort` on Features and child Issue story points. Task-level work remaining uses `RemainingWork`.

The `field_map.py` file centralizes this mapping — `fields_for(work_item_type)` returns the correct field list for each type, and `labels_for(work_item_type)` returns human-readable column headers.

---

## PART 8: BEHAVIORAL & PROJECT PROCESS QUESTIONS

### Q: How did you test this? What testing approach did you use?

**Answer:**

The primary testing approach was live integration testing against a real ADO project. Given that the system is fundamentally an integration layer (ADO API → LLM → user), unit tests with mocked ADO responses would not have caught the majority of real issues — field naming differences, WIQL syntax quirks, encoding edge cases, and LLM routing errors only show up with real data.

The heuristic functions are the most testable in isolation because they have clear input/output contracts (regex matching + function dispatch). The LLM path is inherently probabilistic, so I tested it by running representative queries across each of the 35 tool types and verifying outputs.

For future work, a proper test suite would include:
- Unit tests for heuristics (regex pattern coverage)
- Integration tests with a test ADO project and a small set of seeded work items
- LLM evaluation tests that track tool selection accuracy across a golden question set

---

### Q: What would you do differently if you were building this from scratch today?

**Answer:**

Several things:

1. **Proper thread-safe credential scoping**: Instead of `os.environ` manipulation, pass credentials explicitly through function parameters or use Python `contextvars.ContextVar` which is async-safe.

2. **Streaming responses**: Long ADO queries (large backlogs) take several seconds. Streaming the response token-by-token while data is fetched would improve perceived responsiveness significantly.

3. **Conversation history**: Store the last N messages server-side and include them in LLM calls. This enables follow-up questions and multi-turn workflows.

4. **Caching**: Many queries (team list, iteration list, area tree) are asked repeatedly and change infrequently. A short TTL (1–5 minute) cache would cut ADO API traffic significantly.

5. **Better error messages**: Right now, ADO errors bubble up as raw error strings. A mapping layer that converts ADO error codes to user-friendly messages ("Your PAT may have expired", "You don't have access to this project") would improve the user experience.

6. **Re-enable SSL verification**: Fix the cert chain rather than disabling verification.

---

### Q: How would you scale this to serve hundreds of concurrent users?

**Answer:**

The current architecture is actually well-suited for scaling because it is stateless:

1. **Horizontal scale the FastAPI backend**: Deploy multiple instances behind a load balancer. No shared state means any instance can handle any request.

2. **Rate limiting per user**: Each user's PAT identifies them. Add a token bucket rate limiter per PAT hash to prevent any single user from overwhelming the ADO API.

3. **Cache the slow ADO lookups**: Team list, iteration tree, and area tree rarely change. Caching these with a 5-minute TTL in Redis would dramatically reduce ADO API calls.

4. **ADO API rate limits**: ADO enforces rate limits (typically 200 requests per second per org). Under high concurrent usage, requests could hit this limit. A per-org request queue with backpressure would handle this gracefully.

5. **LLM cost management**: Azure OpenAI is billed per token. High usage means real costs. The heuristic layer already reduces LLM calls for common queries. Adding usage tracking per user and budget alerts would be important.

---

## PART 9: QUICK-FIRE TECHNICAL QUESTIONS

**Q: What HTTP library does the backend use for ADO calls?**
A: `httpx` — async HTTP client that works with Python's asyncio. Used for all ADO API calls and LLM API calls.

**Q: What is the default LLM API version?**
A: `2024-10-21` (Azure OpenAI API version, set in `OPENAI_API_VERSION` env var).

**Q: What Streamlit version is pinned?**
A: `1.36.0` — pinned to avoid breaking changes in the table rendering and chat message APIs.

**Q: What does `errorPolicy: "Omit"` in the batch fetch request do?**
A: If some work item IDs in a batch don't exist (deleted items, access-restricted items), ADO silently skips them instead of returning an error for the entire batch.

**Q: How many heuristic functions are there?**
A: 13.

**Q: How many tools (tool schemas) are there?**
A: 35.

**Q: How does the Streamlit frontend detect velocity data to show a chart?**
A: `parse_velocity_trend_markdown()` scans the response for a markdown table that has both "Sprint" and "Velocity" in the header row, extracts (sprint_name, value) pairs, and builds a line chart using `st.line_chart()`.

**Q: What fields does the `AssignedTo` IdentityRef object contain?**
A: `displayName`, `uniqueName` (usually the email), `name`, `id`, `descriptor`. The system uses `displayName` as the primary label.

**Q: What does `normalize_terms()` replace?**
A: "user story" → "issue", "user stories" → "issues", "story" → "issue", "stories" → "issues", "pbi" → "issue", "requirement" → "issue". Also quotes user-provided terms when needed for WIQL.

**Q: What is the `_q()` helper function?**
A: Escapes single quotes in values for WIQL: replaces `'` with `''`. Prevents WIQL injection and syntax errors when item titles or names contain apostrophes.

**Q: Where is the OpenAI system prompt defined?**
A: In `main.py` as `SYSTEM_PROMPT_TEMPLATE` — a string with `{project}` placeholder that gets filled with the actual project name per request.

**Q: Why are there two system messages sent to the LLM?**
A: Redundancy for the "Issue" vs "User Story" rule. GPT was trained on "User Story" so strongly that a single instruction sometimes gets ignored. The second message reinforces: "Canonical work item types for WIQL: Epic, Feature, Issue, Task, Bug."

**Q: What Pydantic models are defined?**
A: `ChatRequest` (user_message, ado_base, ado_pat, ado_project), `ChatResponse` (answer), `HealthResponse` (ok), `ToolResult` (structured tool output), `ErrorResponse` (error message).

**Q: What does the `/health` endpoint return?**
A: `{"ok": true}` — a simple liveness probe for monitoring/load balancer health checks.

---

## PART 10: CLOSING QUESTION

### Q: What are you most proud of about this project?

**Answer:**

I am most proud of the **two-layer processing architecture** and how cleanly the layers fit together. Building a system that is simultaneously fast (heuristics skip the LLM entirely for common questions), accurate (LLM handles arbitrary phrasing for everything else), and deterministic (post-processors format results without a second LLM call) required thinking carefully about where each concern belongs.

The heuristic layer is probably the most underrated part. It looks like a simple collection of if-statements, but it dramatically improves the user experience — responses for the most common daily questions come back in under a second, feel instant, and always produce the same output for the same question. That reliability builds user trust in the tool.

The other thing I am proud of is how thoroughly the system accounts for ADO's quirks: the IdentityRef object, the Custom field 400 errors, the blocker field variations across process templates, the two-step WIQL → batch fetch pattern, the tag exact-matching workaround. These are not things you find in documentation — they come from actually building against the ADO API and debugging failures. The system handles all of them gracefully.

---

*End of Interview Preparation Guide*
