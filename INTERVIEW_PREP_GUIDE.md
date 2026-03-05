# ADO-BOT PROJECT - INTERVIEW PREPARATION GUIDE

**Complete Q&A Guide for Technical Interviews**

---

## YOUR ELEVATOR PITCH

### When asked: "Can you tell me about your project?"

**Say this:**

"I built an AI-powered chatbot that provides a natural language interface to Azure DevOps data. The problem I was solving is that accessing Azure DevOps information typically requires navigating through multiple menus, learning WIQL query syntax, and manually formatting results – which is time-consuming and creates a barrier for non-technical stakeholders. My solution uses a FastAPI backend integrated with OpenAI's GPT-4 API for intelligent tool selection, where the AI analyzes natural language questions and automatically routes them to over 50 specialized tools I implemented that query Azure DevOps via their REST API. The frontend is built with Streamlit for rapid prototyping and provides a clean chat interface. What makes this architecture interesting is the heuristics layer I added – pattern-matching logic that bypasses the AI for common queries, reducing API costs by about 40% and improving response time. The system handles everything from simple queries like 'show me bugs in Sprint 5' to complex multi-step questions like forecasting feature completion based on velocity trends and dependency analysis. It's currently being used by our engineering managers and scrum masters, reducing the time spent on sprint reporting from about 6 minutes per query to under 10 seconds."

---

## INTERVIEW QUESTIONS & ANSWERS

### SECTION 1: HIGH-LEVEL OVERVIEW

#### Q1: What problem does your project solve?

**Answer:**
"Azure DevOps is a powerful project management tool, but accessing its data is cumbersome. Users need to:
- Navigate through multiple UI screens
- Learn WIQL (Work Item Query Language), which is similar to SQL but specific to Azure DevOps
- Export data to Excel for formatting
- Repeat this process for every question they have

This creates a significant barrier for managers and stakeholders who just want quick answers. My project eliminates this friction by allowing users to ask questions in plain English and get instant, formatted responses. For example, instead of writing a complex WIQL query, they can just type 'Show me high priority bugs in Sprint 5' and get a nicely formatted table."

---

#### Q2: Who are the users of this system?

**Answer:**
"The primary users are:
1. **Engineering Managers** - for sprint health checks, velocity tracking, and identifying blockers
2. **Scrum Masters** - for standup preparation, sprint planning, and carryover analysis
3. **Product Owners** - for backlog health monitoring and feature progress tracking
4. **Developers** - for quick queries about their assigned work or items in code review
5. **Leadership** - for high-level metrics and cross-team visibility

The common thread is that these users need frequent, ad-hoc access to Azure DevOps data but don't want to spend time navigating the UI or writing queries."

---

#### Q3: What was your role in this project?

**Answer:**
"I was the sole developer on this project, responsible for the entire stack:
- **Architecture design** - deciding on the FastAPI + Streamlit + OpenAI architecture
- **Backend development** - implementing 50+ tools, the orchestration layer, and Azure DevOps integration
- **Frontend development** - building the Streamlit chat interface
- **Optimization** - adding the heuristics layer to reduce API costs
- **Deployment** - setting up the local development environment and documentation

I also worked directly with stakeholders to understand their pain points and iteratively added features based on their feedback."

---

#### Q4: How long did it take to build?

**Answer:**
"The initial MVP with about 10 basic tools took approximately 2 weeks of full-time work. This included:
- Setting up the FastAPI backend
- Integrating with OpenAI's API
- Building the Streamlit frontend
- Implementing core tools like list_work_items and velocity queries
- Azure DevOps authentication and API integration

I then iteratively added features over the next 4-6 weeks, bringing the tool count to 50+ and adding optimizations like the heuristics layer. The project is currently at about 5,400 lines of code across 11 Python files."

---

### SECTION 2: TECHNICAL ARCHITECTURE

#### Q5: Why did you choose FastAPI over Flask or Django?

**Answer:**
"I chose FastAPI for several specific reasons:

1. **Native async/await support** - Since this application makes many I/O-bound operations (calling OpenAI API, querying Azure DevOps), async is crucial. FastAPI is built on Starlette/ASGI, making it async-native. Flask has limited async support, and Django added it later but it's not as mature.

2. **Automatic request validation** - FastAPI uses Pydantic models to automatically validate incoming requests. If someone sends invalid data, FastAPI returns a 422 with detailed error messages before my code even runs. This saves a lot of boilerplate validation code.

3. **Auto-generated documentation** - FastAPI automatically generates interactive API docs at /docs using OpenAPI spec. This is incredibly useful during development and for API consumers.

4. **Performance** - FastAPI is one of the fastest Python frameworks, comparable to Node.js and Go in benchmarks. For this use case where response time matters, that's important.

5. **Modern Python features** - FastAPI leverages Python 3.6+ type hints, which provides better IDE support and catches errors earlier.

The main tradeoff is that FastAPI is relatively newer (2018) compared to Flask/Django, so it has a smaller ecosystem. But for API-centric applications like this, it's the best choice."

---

#### Q6: Why Streamlit for the frontend instead of React or Vue?

**Answer:**
"Streamlit was the right choice for this project for several reasons:

1. **Rapid prototyping** - Streamlit lets you build UIs with pure Python, no HTML/CSS/JavaScript needed. For a data-focused application like this, I could build the UI in a fraction of the time it would take with React.

2. **Python-only stack** - Since the backend is Python, keeping the frontend in Python meant one language, one deployment process, and no need for a separate build system.

3. **Built-in components** - Streamlit has native support for markdown rendering, chat interfaces, and data tables - exactly what I needed for displaying Azure DevOps data.

4. **Good enough UX** - While it doesn't offer the fine-grained control of React, the UX is perfectly adequate for this internal tool where functionality matters more than pixel-perfect design.

The tradeoff is less flexibility in UI customization, but for this use case, the development speed advantage far outweighed that limitation. If this were to become a customer-facing product, I might reconsider and use React for more control."

---

#### Q7: Walk me through your system architecture.

**Answer:**
"The architecture follows a three-layer pattern:

**Layer 1 - Presentation (Frontend):**
- Streamlit app running on port 8501
- Provides chat interface for user input
- Sends HTTP POST requests to the backend
- Renders markdown responses as formatted tables

**Layer 2 - Application (Backend):**
- FastAPI server on port 8000
- Receives questions via /chat endpoint
- First checks heuristics for pattern matches (fast path)
- If no match, calls OpenAI API with the question and a list of 50+ available tools
- OpenAI returns which tool(s) to call with what parameters
- Executes the tools via tool_dispatch layer
- Formats results via postprocess layer
- Returns JSON response with formatted markdown

**Layer 3 - Data & External Services:**
- Azure DevOps REST API for work item data
- OpenAI GPT-4 API for intelligent tool selection
- Environment variables for credentials

The key design decision here is the **tool-calling pattern**. Instead of trying to parse natural language myself, I define each capability as a 'tool' with a clear description and parameter schema. The AI handles the NLU (natural language understanding) and parameter extraction, and my code just executes the tools. This separation of concerns makes the system much more maintainable and extensible."

---

#### Q8: How does the AI decide which tool to call?

**Answer:**
"This uses OpenAI's function calling feature, which works like this:

1. **I send the AI:**
   - The user's question: 'Show me bugs in Sprint 5'
   - A list of all available tools with descriptions and parameter schemas
   - A system message explaining the AI's role

2. **The AI analyzes the question and tool descriptions:**
   - It sees 'bugs' in the question
   - It finds a tool called 'list_work_items' with a 'work_item_type' parameter
   - The tool description says it's for listing work items with filters
   - It identifies 'Sprint 5' as an iteration filter

3. **The AI returns a structured response:**
   ```json
   {
     "tool_calls": [{
       "function": {
         "name": "list_work_items",
         "arguments": {
           "work_item_type": "Bug",
           "iteration": "Sprint 5"
         }
       }
     }]
   }
   ```

4. **My code executes the tool:**
   - Extract the function name and arguments from the AI's response
   - Route to the appropriate handler function
   - Execute the tool and get results

5. **Send results back to AI:**
   - I add the tool's output to the conversation
   - The AI generates a natural language summary

The key advantage of this approach is that I don't need to write complex NLP code. The AI handles intent recognition and parameter extraction, and my code just implements the actual business logic. It's also very extensible - adding a new capability just means adding a new tool definition and handler function."

---

#### Q9: What's the purpose of the heuristics layer?

**Answer:**
"The heuristics layer is an optimization I added after noticing that certain query patterns appeared frequently. It uses regex pattern matching to detect common questions and bypass the AI entirely.

**Why I added it:**

1. **Cost reduction** - Each OpenAI API call costs money. If I can answer common queries without AI, I save on API costs. This reduced costs by approximately 40%.

2. **Performance** - Heuristic matching is near-instant (milliseconds), while an OpenAI API call takes 1-3 seconds. For common queries, users get immediate responses.

3. **Reliability** - Pattern matching is deterministic. There's no risk of the AI misinterpreting a common query.

**How it works:**

```python
async def try_tag_query(q_raw, q_norm, ...):
    # Pattern matching
    patterns = [
        r"show items tagged? (.+)",
        r"items? with tag (.+)",
    ]

    for pattern in patterns:
        match = re.search(pattern, q_norm)
        if match:
            tag = match.group(1)
            # Execute directly, skip AI
            result = await find_items_by_tag(tag)
            return format_result(result)

    return None  # No match, need AI
```

**Examples of heuristic patterns:**
- Tag queries: 'show items tagged security'
- Velocity trends: 'show velocity trend'
- Blockers by team: 'show blockers by team'
- Carryover: 'carryover from Sprint 4 to Sprint 5'

The tradeoff is maintenance - I need to manually define these patterns. But for frequently-used queries, the benefits outweigh the cost."

---

#### Q10: How do you handle authentication with Azure DevOps?

**Answer:**
"Azure DevOps uses **Personal Access Tokens (PATs)** for API authentication. Here's how I handle it:

**Token Creation:**
- Users create a PAT in Azure DevOps settings
- They grant it specific permissions (read work items, read projects, etc.)
- The token is a long string like 'abc123xyz...'

**Encoding:**
- Azure DevOps expects Basic authentication with the PAT
- Format: 'username:password', but username is empty, so it's ':token'
- This is Base64 encoded

```python
token = f":{PAT}"  # Colon + token
encoded = base64.b64encode(token.encode()).decode()

headers = {
    "Authorization": f"Basic {encoded}",
    "Content-Type": "application/json"
}
```

**Storage:**
- PATs are stored in environment variables or Streamlit secrets
- Never hardcoded in the source code
- Users can input their PAT in the Streamlit sidebar

**Security considerations:**
- PATs are sensitive - I treat them like passwords
- They're passed via environment variables, not in URLs
- HTTPS is always used for API calls
- PATs have expiration dates, so users need to refresh them periodically

**Per-request credentials:**
- Users can override environment variables by passing credentials in the request
- This allows multi-tenant use where different users have different PATs"

---

### SECTION 3: IMPLEMENTATION DETAILS

#### Q11: How does the WIQL query system work?

**Answer:**
"WIQL (Work Item Query Language) is Azure DevOps' SQL-like query language for finding work items.

**Basic structure:**
```sql
SELECT [System.Id]
FROM WorkItems
WHERE [System.TeamProject] = @project
  AND [System.WorkItemType] = 'Bug'
  AND [System.State] = 'Doing'
```

**My implementation uses a two-step process:**

**Step 1: Get IDs**
```python
async def wiql(self, project, query):
    # Send WIQL query
    response = await http.post(
        f"{base_url}/_apis/wit/wiql",
        json={"query": query}
    )

    # Returns just IDs: [123, 456, 789]
    return [item["id"] for item in response.json()["workItems"]]
```

**Step 2: Batch fetch details**
```python
async def get_workitems(self, ids, fields):
    # Fetch full details for multiple IDs
    response = await http.post(
        f"{base_url}/_apis/wit/workitemsbatch",
        json={
            "ids": ids,
            "fields": fields
        }
    )

    return response.json()["value"]
```

**Why two steps?**
1. WIQL can query millions of items efficiently (returns just IDs)
2. Fetching full details is expensive, so we only get what we need
3. Allows applying limit after query (e.g., get top 50)

**Key optimizations:**
- Only fetch required fields (not all 100+ available fields)
- Use batch endpoint instead of individual requests
- Filter in WIQL when possible (faster than client-side filtering)

**Iteration resolution:**
A tricky part is resolving user-friendly names to full paths:
- User says: 'Sprint 5'
- Need to resolve to: 'MyProject\\Release 1\\Sprint 5'
- I implemented `_resolve_iteration()` that queries the classification tree and handles multiple sprints with the same name by preferring the currently active one."

---

#### Q12: Explain the tool_handlers.py file structure.

**Answer:**
"tool_handlers.py is the largest file (3,059 lines) containing all 50+ tool implementations. It's organized into sections:

**1. Helper functions (lines 1-400):**
- Private functions prefixed with underscore
- `_resolve_iteration()` - Convert 'Sprint 5' to full path
- `_html_to_text()` - Strip HTML from descriptions
- `_assignee_name()` - Extract display name from nested object
- `_normalize_team()` - Handle team name variations

**2. Core query tools (400-1000):**
- `list_work_items()` - Main listing tool with filters
- `find_items_by_tag()` - Tag-based search
- `find_items_by_description()` - Search in descriptions
- `assigned_work_items()` - Items assigned to someone

**3. Velocity & metrics tools (1000-1700):**
- `velocity_by_team_for_iteration()` - Team velocity calculation
- `velocity_trend_by_team()` - Historical velocity
- `commit_vs_completed_for_iteration()` - Planning accuracy

**4. Blocker & dependency tools (1700-2100):**
- `top_blockers_in_iteration()` - Blocked items detection
- `unresolved_dependencies()` - Dependency chain analysis
- `epics_with_unresolved_dependencies()` - High-level blockers

**5. Forecasting tools (2100-2400):**
- `forecast_feature_completion()` - Predict completion date
- `eta_for_feature()` - Estimate time to delivery

**6. Hygiene & quality tools (2400-3059):**
- `stories_missing_acceptance_criteria()` - Quality checks
- `stories_without_estimates()` - Backlog health
- `unassigned_high_priority_stories()` - Priority management

**Common pattern in all tools:**
1. Build WIQL query based on parameters
2. Execute via ADOClient
3. Process and format results
4. Return structured dictionary

**Example:**
```python
async def list_work_items(work_item_type, iteration, limit=50):
    # 1. Build query
    wiql = f'SELECT [System.Id] WHERE ...'

    # 2. Execute
    ids = await ado.wiql(project, wiql)
    items = await ado.get_workitems(ids[:limit], fields)

    # 3. Format
    rows = [{"id": f["System.Id"], ...} for f in items]

    # 4. Return
    return {"items": rows, "meta": {...}}
```"

---

#### Q13: How does data flow from a user question to a formatted answer?

**Answer:**
"Let me walk through a complete example: 'Show me bugs in Sprint 5'

**Phase 1 - Frontend (Streamlit):**
- User types question in chat input
- Streamlit captures input
- Creates HTTP POST request with question + credentials
- Sends to `http://localhost:8000/chat`

**Phase 2 - Backend Reception (main.py):**
- FastAPI validates request against ChatRequest model
- Extracts question: 'Show me bugs in Sprint 5'
- Sets environment variables (ADO credentials)
- Normalizes: 'sprint' → 'iteration'

**Phase 3 - Heuristic Check:**
- Runs regex patterns to detect common queries
- No match found for this question
- Continues to AI

**Phase 4 - AI Request:**
- Sends to OpenAI:
  - Question
  - System message (role explanation)
  - 50+ tools with descriptions
- Waits for response

**Phase 5 - AI Response:**
- OpenAI returns:
  ```json
  {
    "tool_calls": [{
      "function": {
        "name": "list_work_items",
        "arguments": {"work_item_type": "Bug", "iteration": "Sprint 5"}
      }
    }]
  }
  ```

**Phase 6 - Tool Dispatch:**
- Extract tool name and arguments
- Route to tool_handlers.list_work_items()
- Pass parameters

**Phase 7 - Tool Execution:**
- Resolve 'Sprint 5' to 'MyProject\\Release 1\\Sprint 5'
- Build WIQL: `SELECT [System.Id] WHERE WorkItemType='Bug' AND IterationPath=...`
- Call Azure DevOps via ADOClient.wiql()
- Get IDs: [123, 456, 789]
- Fetch full details via ADOClient.get_workitems()
- Format as list of dictionaries

**Phase 8 - Azure DevOps Response:**
- Returns raw JSON with nested objects
- Contains all work item fields

**Phase 9 - Data Cleaning (tool_handlers):**
- Extract assignee display name from nested object
- Simplify area path to just team name
- Convert to simple dictionary

**Phase 10 - Post-processing (postprocess.py):**
- Detect tool type: list_work_items
- Apply markdown table formatter
- Add summary: 'Showing 3 of 3 items'

**Phase 11 - Backend Response:**
- Returns JSON: `{"answer": "**Work items**\n\n| id | ..."}`
- HTTP 200 OK

**Phase 12 - Frontend Display:**
- Streamlit receives response
- Extracts answer field
- Renders markdown as table
- Adds to chat history

**Total time: ~3 seconds**
- Heuristic check: <1ms
- OpenAI call: 1-2s
- Azure DevOps query: 500ms
- Formatting: <100ms
- Network overhead: ~500ms"

---

#### Q14: How do you handle errors and edge cases?

**Answer:**
"Error handling happens at multiple levels:

**1. Request Validation (FastAPI/Pydantic):**
```python
class ChatRequest(BaseModel):
    user_message: str  # Required
    limit: int = 50    # Optional with default

# FastAPI automatically returns 422 if validation fails
```

**2. Azure DevOps API Errors:**
```python
try:
    response = await http.post(url, ...)
    response.raise_for_status()  # Raises on 4xx/5xx
except httpx.HTTPStatusError as e:
    if e.response.status_code == 401:
        return {"error": "Invalid PAT token"}
    elif e.response.status_code == 404:
        return {"error": "Project not found"}
    else:
        return {"error": f"Azure DevOps error: {e}"}
```

**3. OpenAI API Errors:**
```python
try:
    response = await openai.chat.completions.create(...)
except openai.APIError as e:
    return {"answer": "Sorry, AI service is unavailable"}
except openai.RateLimitError:
    return {"answer": "Too many requests, please wait"}
```

**4. Edge Cases:**

**Empty Results:**
```python
if not ids:
    return {
        "items": [],
        "meta": {"note": "No items match your filters"}
    }
```

**Invalid Iteration Name:**
```python
async def _resolve_iteration(iteration):
    # Try to find exact match
    if not found:
        # Fall back to partial match
        if not found:
            # Return user input as-is (let WIQL fail gracefully)
            return iteration
```

**Nested Field Extraction:**
```python
def _assignee_name(val):
    if not val:
        return "—"  # Show em-dash instead of null
    if isinstance(val, dict):
        return val.get("displayName") or val.get("uniqueName") or "—"
    return str(val)  # Fallback to string conversion
```

**HTML in Descriptions:**
```python
def _html_to_text(html):
    # Handle None
    s = str(html or "")
    if not s:
        return ""

    # Strip tags
    s = re.sub(r"<[^>]+>", "", s)
    # Decode entities
    s = html.unescape(s)
    return s.strip()
```

**5. User-Friendly Error Messages:**
Instead of technical errors, I return helpful messages:
- 'No work item found with a title like "XYZ"'
- 'Team "ABC" could not be resolved to an Area Path'
- 'No items currently in Sprint 5'

**6. Timeout Protection:**
```python
response = requests.post(
    url,
    timeout=120  # 2-minute max
)
```

**7. Logging:**
For debugging, I log errors but don't expose stack traces to users."

---

### SECTION 4: TECHNOLOGY & DESIGN DECISIONS

#### Q15: Why did you use async/await throughout the backend?

**Answer:**
"Async/await is crucial for this application because it's I/O-bound, not CPU-bound.

**The problem with synchronous code:**
```python
# Synchronous (blocking)
def get_bugs():
    response = requests.get(azure_url)  # Waits 2 seconds
    # Server is FROZEN during these 2 seconds
    # Can't handle other requests
    return response.json()

# If 10 users request at once:
# User 1: 0-2 seconds
# User 2: 2-4 seconds (waiting!)
# User 3: 4-6 seconds (waiting!)
# ...
# Total: 20 seconds for 10 users
```

**With async:**
```python
# Asynchronous (non-blocking)
async def get_bugs():
    response = await http.get(azure_url)  # Starts request
    # While waiting, server handles other requests
    return response.json()

# If 10 users request at once:
# All 10 requests start simultaneously
# All 10 complete in ~2 seconds
```

**Where async matters in this project:**

1. **OpenAI API calls** - 1-3 second response time
2. **Azure DevOps API calls** - 500ms-2 seconds
3. **Multiple tool calls** - Can run in parallel

**Example with multiple API calls:**
```python
# Without async: 5 seconds total
result1 = openai_api_call()  # 2s
result2 = azure_devops_call()  # 2s
result3 = another_call()  # 1s

# With async: 2 seconds total (parallel!)
result1, result2, result3 = await asyncio.gather(
    openai_api_call(),
    azure_devops_call(),
    another_call()
)
```

**Tradeoffs:**
- More complex code (need to use `async/await` everywhere)
- Harder to debug (stack traces can be confusing)
- But worth it for this use case where network I/O dominates

FastAPI makes this easy because it's built on Starlette/ASGI which natively supports async."

---

#### Q16: How do you manage environment variables and secrets?

**Answer:**
"I use a multi-layer approach for managing configuration:

**1. Environment Variables (.env file):**
```python
# .env (not committed to git)
ADO_BASE=https://dev.azure.com/myorg
ADO_PAT=abc123xyz...
ADO_PROJECT=MyProject
OPENAI_API_KEY=sk-...
```

**Loading with python-dotenv:**
```python
from dotenv import load_dotenv
load_dotenv()

# Access in code
ado_base = os.environ.get("ADO_BASE")
```

**2. Streamlit Secrets:**
For the frontend, Streamlit has a built-in secrets management:
```toml
# .streamlit/secrets.toml (not committed)
ADO_BASE = "https://dev.azure.com/myorg"
ADO_PAT = "abc123xyz..."
ADO_PROJECT = "MyProject"
```

```python
# Access in Streamlit
import streamlit as st
ado_base = st.secrets.get("ADO_BASE", "")
```

**3. Request-Level Overrides:**
Users can override environment variables per request:
```python
class ChatRequest(BaseModel):
    user_message: str
    ado_base: Optional[str] = None  # Override if provided
    ado_pat: Optional[str] = None
    # ...

# In endpoint
if req.ado_base:
    os.environ["ADO_BASE"] = req.ado_base  # Use provided value
```

**4. .gitignore:**
Critical files are excluded from version control:
```
.env
.streamlit/secrets.toml
*.pyc
__pycache__/
```

**5. Security considerations:**
- Never hardcode secrets in source code
- Never log secrets
- Use HTTPS for all API calls
- Secrets passed in request body (not URL parameters)
- PAT tokens have minimal required permissions

**In production (if deployed):**
I'd use proper secrets management:
- AWS Secrets Manager
- Azure Key Vault
- Environment variables in container orchestration"

---

#### Q17: How would you scale this system for 1000 concurrent users?

**Answer:**
"Current architecture handles ~10 concurrent users well. For 1000 users, I'd need several changes:

**1. Caching Layer:**
```python
from functools import lru_cache
import redis

# Cache Azure DevOps queries
redis_client = redis.Redis()

async def list_work_items(iteration, ...):
    cache_key = f"bugs:{iteration}"

    # Check cache first
    cached = redis_client.get(cache_key)
    if cached:
        return json.loads(cached)

    # Fetch from ADO
    result = await fetch_from_ado(...)

    # Cache for 5 minutes
    redis_client.setex(cache_key, 300, json.dumps(result))

    return result
```

**2. Rate Limiting:**
```python
from slowapi import Limiter

limiter = Limiter(key_func=get_remote_address)

@app.post("/chat")
@limiter.limit("10/minute")  # 10 requests per minute per user
async def chat(req: ChatRequest):
    ...
```

**3. Async Queue for Long Operations:**
```python
# Use Celery or similar for background jobs
from celery import Celery

app = Celery('tasks', broker='redis://localhost')

@app.task
def process_large_query(query):
    # Process in background
    result = heavy_computation(query)
    return result

# API returns immediately with job ID
@app.post("/chat")
async def chat(req: ChatRequest):
    job = process_large_query.delay(req.user_message)
    return {"job_id": job.id, "status": "processing"}
```

**4. Database for Query History:**
Currently, query history is in-memory (Streamlit session state). For scale:
```python
# PostgreSQL for persistent storage
from sqlalchemy import create_engine

db = create_engine('postgresql://...')

# Store queries
db.execute(
    "INSERT INTO queries (user_id, question, answer, timestamp) VALUES (%s, %s, %s, %s)",
    (user_id, question, answer, datetime.now())
)
```

**5. Load Balancer:**
```
              Load Balancer
                   │
       ┌───────────┼───────────┐
       │           │           │
   Backend 1   Backend 2   Backend 3
   (FastAPI)   (FastAPI)   (FastAPI)
```

**6. OpenAI API Optimization:**
- Batch similar queries
- Use GPT-3.5-turbo for simple queries (cheaper)
- Implement more aggressive heuristics (reduce AI calls by 70%)

**7. Connection Pooling:**
```python
# Reuse HTTP connections
from httpx import AsyncClient

# Single client for all requests (connection pooling)
http_client = AsyncClient(
    timeout=30,
    limits=httpx.Limits(max_connections=100)
)
```

**8. Monitoring & Metrics:**
```python
from prometheus_client import Counter, Histogram

request_count = Counter('requests_total', 'Total requests')
request_duration = Histogram('request_duration_seconds', 'Request duration')

@app.post("/chat")
async def chat(req: ChatRequest):
    request_count.inc()
    with request_duration.time():
        # Process request
        ...
```

**9. Containerization:**
```dockerfile
# Docker for consistent deployment
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**10. Auto-scaling (Kubernetes):**
```yaml
apiVersion: apps/v1
kind: Deployment
spec:
  replicas: 3  # Start with 3 instances
  template:
    spec:
      containers:
      - name: ado-bot
        image: ado-bot:latest
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
spec:
  minReplicas: 3
  maxReplicas: 100  # Scale up to 100 instances
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
```

**Estimated capacity with these changes:**
- Current: ~10 concurrent users
- With caching + multiple instances: ~500 concurrent users
- With full optimization: 1000+ concurrent users"

---

#### Q18: What are the biggest technical challenges you faced?

**Answer:**
"Several significant challenges:

**1. Iteration Path Ambiguity:**
Problem: Multiple sprints can have the same name (e.g., three teams each have a 'Sprint 5').

Solution:
```python
async def _resolve_iteration(iteration):
    # Get all iterations with this name
    candidates = find_iterations_matching(iteration)

    # Prefer currently active sprint
    active = [s for s in candidates if is_active(s)]
    if active:
        return active[0]

    # Else prefer most recent by finish date
    candidates.sort(key=lambda s: s.finish_date, reverse=True)
    return candidates[0]
```

**2. HTML in Work Item Descriptions:**
Problem: Azure DevOps stores descriptions as rich HTML, making them hard to display and search.

Solution:
```python
def _html_to_text(html):
    # Convert block tags to newlines
    s = re.sub(r'<\s*/?(p|div|br|li)\b[^>]*>', '\n', html)

    # Strip remaining tags
    s = re.sub(r'<[^>]+>', '', s)

    # Decode entities (&nbsp; → space)
    s = html.unescape(s)

    # Clean up whitespace
    s = re.sub(r'\n{3,}', '\n\n', s)

    return s.strip()
```

**3. Nested AssignedTo Objects:**
Problem: AssignedTo field can be a string, a dict, or null.

Solution:
```python
def _assignee_name(val):
    if not val:
        return "—"
    if isinstance(val, dict):
        return (val.get("displayName") or
                val.get("uniqueName") or
                val.get("name") or "—")
    return str(val)  # String format: "John Doe <john@..."
```

**4. Process Template Differences:**
Problem: Different Azure DevOps process templates use different work item types:
- Agile: User Story
- Scrum: Product Backlog Item
- Basic: Issue

Solution: Normalize terminology in both the query and the tool definitions:
```python
def normalize_terms(question):
    q = question.lower()
    # Convert all variations to "issue"
    q = q.replace("user story", "issue")
    q = q.replace("pbi", "issue")
    q = q.replace("product backlog item", "issue")
    return q
```

**5. OpenAI Token Limits:**
Problem: Sending 50+ tool definitions uses ~4,000 tokens, leaving less room for conversation.

Solution:
- Use concise tool descriptions
- Implement heuristics to bypass AI for common queries
- For future: Use semantic search to send only relevant tools

**6. State Synonym Mapping:**
Problem: Users say "done" but Azure DevOps has Done, Closed, Resolved, Completed.

Solution:
```python
state_synonyms = {
    "done": ["Done", "Closed", "Resolved"],
    "doing": ["In Progress", "Doing", "Active"],
    "todo": ["To Do", "New", "Proposed"]
}
```

**7. Async Debugging:**
Problem: Async stack traces are harder to read.

Solution:
- Add extensive logging
- Use try/except at async boundaries
- Test with small examples first"

---

### SECTION 5: TESTING & QUALITY

#### Q19: How did you test this application?

**Answer:**
"I used a multi-layered testing approach:

**1. Manual Testing (Primary approach for MVP):**
- Created a test spreadsheet with 50+ example questions
- Verified each returned correct results
- Tested edge cases (empty results, invalid inputs)

**Example test cases:**
```
| Question | Expected Result | Pass/Fail |
|----------|----------------|-----------|
| "Show me bugs in Sprint 5" | List of bugs in Sprint 5 | ✓ |
| "Show me bugs in Sprint 99" | Empty result with message | ✓ |
| "Show me xyz" | Error or clarification | ✓ |
```

**2. Integration Testing with Real API:**
```python
# Test Azure DevOps connection
async def test_ado_connection():
    ado = ADOClient()

    # Test WIQL
    ids = await ado.wiql("MyProject", "SELECT [System.Id] FROM WorkItems")
    assert len(ids) > 0

    # Test work item fetch
    items = await ado.get_workitems(ids[:5], ["System.Id", "System.Title"])
    assert len(items) == 5
    assert all("System.Title" in item["fields"] for item in items)
```

**3. Unit Testing for Utilities:**
```python
import pytest

def test_normalize_terms():
    assert "issue" in normalize_terms("user story")
    assert "issue" in normalize_terms("User Story")
    assert "issue" in normalize_terms("pbi")
    assert "iteration" in normalize_terms("sprint")

def test_html_to_text():
    html = "<div><p>Hello</p><ul><li>Item 1</li></ul></div>"
    text = _html_to_text(html)
    assert text == "Hello\n\nItem 1"
    assert "<" not in text
```

**4. Error Case Testing:**
```python
async def test_invalid_pat():
    os.environ["ADO_PAT"] = "invalid"
    response = requests.post(
        "http://localhost:8000/chat",
        json={"user_message": "show bugs"}
    )
    assert "error" in response.json()
```

**5. Load Testing (Basic):**
```python
# Test concurrent requests
import asyncio

async def test_concurrent_requests():
    tasks = [
        requests.post("/chat", json={"user_message": f"Query {i}"})
        for i in range(10)
    ]

    results = await asyncio.gather(*tasks)
    assert all(r.status_code == 200 for r in results)
```

**6. Validation Testing:**
```python
# Test Pydantic validation
def test_request_validation():
    # Missing required field
    response = requests.post("/chat", json={})
    assert response.status_code == 422

    # Valid request
    response = requests.post("/chat", json={"user_message": "test"})
    assert response.status_code == 200
```

**7. User Acceptance Testing:**
- Gave early access to 3 engineering managers
- Collected feedback on accuracy and usefulness
- Iterated based on their requests

**What I'd add for production:**
- Automated regression tests
- CI/CD pipeline with pytest
- End-to-end tests with Selenium
- Mocking for Azure DevOps API (faster tests)
- Code coverage reports (targeting 80%+)"

---

#### Q20: How do you ensure data accuracy?

**Answer:**
"Data accuracy is critical since this is used for decision-making. Here's my approach:

**1. Direct API Usage (No Data Transformation):**
- I query Azure DevOps API directly
- Don't maintain my own database (no stale data)
- Always fetch fresh data for each query

**2. Field Mapping Validation:**
```python
# field_map.py defines which fields exist
FIELD_MAP = {
    "Bug": [
        "System.Id",
        "System.Title",
        "Microsoft.VSTS.Common.Priority",
        # ... verified fields
    ]
}

# Only request fields I know exist
items = await ado.get_workitems(ids, FIELD_MAP["Bug"])
```

**3. WIQL Query Validation:**
- Test queries manually in Azure DevOps query editor first
- Verify results match expected output
- Compare counts between my tool and Azure DevOps UI

**4. Cross-Verification:**
For critical tools like velocity calculation:
```python
# My calculation
velocity = sum(sp for item in done_items)

# Manual verification in Azure DevOps
# 1. Go to Boards → Queries
# 2. Create query for done items
# 3. Sum story points manually
# 4. Verify numbers match
```

**5. Handling Data Quality Issues:**
```python
# Azure DevOps data can be inconsistent
def safe_float(val):
    try:
        return float(val or 0)
    except ValueError:
        # Log warning but don't crash
        logger.warning(f"Invalid float value: {val}")
        return 0.0
```

**6. State Normalization:**
```python
# Handle case variations
state = (item["System.State"] or "").strip().lower()
if state in {"done", "closed", "resolved"}:
    # Treat as complete
```

**7. Validation in Post-Processing:**
```python
def format_velocity_table(data):
    for row in data:
        # Validate data makes sense
        if row["completed_sp"] > row["planned_sp"]:
            # Flag this - might indicate data issue
            logger.warning(f"Completed > Planned for {row['team']}")
```

**8. User Feedback Loop:**
- Include metadata in responses: 'Showing 25 of 100 items'
- Show data freshness: 'As of 2024-01-15 10:30 AM'
- Encourage users to verify critical numbers

**9. Audit Trail (for future):**
```python
# Log all queries for debugging
@app.post("/chat")
async def chat(req: ChatRequest):
    # Log request
    logger.info(f"Query: {req.user_message}")

    # Process...

    # Log response
    logger.info(f"Result count: {len(result)}")
```

**Accuracy verification I performed:**
- Spot-checked 50+ queries against Azure DevOps UI
- Compared velocity calculations to manual Excel spreadsheets
- Had users validate critical metrics (sprint velocity, bug counts)"

---

### SECTION 6: PERFORMANCE & OPTIMIZATION

#### Q21: What performance optimizations did you implement?

**Answer:**
"Several key optimizations:

**1. Heuristics Layer (40% cost reduction, 80% latency reduction):**
```python
# Fast path for common queries
if matches_tag_pattern(question):
    # 10ms vs 2000ms for AI call
    return execute_directly(find_items_by_tag, ...)
```

**2. Async/Await for Parallelism:**
```python
# Sequential: 4 seconds
ids = await ado.wiql(query)  # 2s
items = await ado.get_workitems(ids)  # 2s

# Parallel where possible
results = await asyncio.gather(
    fetch_bugs(),
    fetch_velocity(),
    fetch_blockers()
)  # All run simultaneously
```

**3. Field Selection (Reduce payload size):**
```python
# Bad: Fetch all 100+ fields (slow, large payload)
items = await ado.get_workitems(ids, fields=None)

# Good: Only fetch what we need (faster, smaller)
items = await ado.get_workitems(ids, [
    "System.Id",
    "System.Title",
    "System.State"
])
```

**4. WIQL Optimization:**
```python
# Bad: Fetch all, filter client-side
wiql = "SELECT [System.Id] FROM WorkItems"
ids = await ado.wiql(project, wiql)
bugs = [i for i in items if i["type"] == "Bug"]  # Client-side filter

# Good: Filter in WIQL (server-side)
wiql = "SELECT [System.Id] FROM WorkItems WHERE [System.WorkItemType] = 'Bug'"
ids = await ado.wiql(project, wiql)
```

**5. Limit Results Early:**
```python
# Get IDs
ids = await ado.wiql(project, wiql)  # Might return 1000 IDs

# Apply limit before fetching details
ids = ids[:50]  # Only fetch details for 50 items

items = await ado.get_workitems(ids, fields)  # Much faster
```

**6. Connection Reuse:**
```python
# Bad: New connection per request
async def wiql(query):
    async with httpx.AsyncClient() as client:  # New connection
        response = await client.post(...)

# Good: Reuse client (connection pooling)
class ADOClient:
    def __init__(self):
        self.client = httpx.AsyncClient()  # Reuse
```

**7. Caching Iteration Resolution:**
```python
# Iterations don't change often
@lru_cache(maxsize=100)
async def _resolve_iteration(iteration):
    # Expensive: Fetches full classification tree
    # But cached for subsequent calls
    return full_path
```

**Performance Metrics:**

Before optimizations:
- Average response: 5-8 seconds
- OpenAI cost: $0.05 per query
- Concurrent users: 5

After optimizations:
- Average response: 2-3 seconds (heuristics: <1s)
- OpenAI cost: $0.03 per query (40% reduction)
- Concurrent users: 10+

**Future optimizations:**
- Redis caching for Azure DevOps queries
- Pre-computed velocity trends (daily batch job)
- GraphQL-style field selection
- HTTP/2 for multiplexed connections"

---

#### Q22: How does the system handle rate limits?

**Answer:**
"Rate limiting happens at three layers:

**1. Azure DevOps Rate Limits:**
Azure DevOps has rate limits:
- ~200 requests per minute per user
- ~3000 requests per hour per user

My approach:
```python
# Batch requests when possible
# Instead of 100 individual requests for work items:
items = await ado.get_workitems([id1, id2, ..., id100])

# Use WIQL for filtering (server-side, counts as 1 request)
# Instead of fetching all and filtering client-side
```

**2. OpenAI Rate Limits:**
OpenAI has token-per-minute limits based on tier.

My approach:
- Heuristics reduce AI calls by 40%
- Use shorter system messages
- Compress tool descriptions
- For high-usage scenarios, implement exponential backoff:

```python
from tenacity import retry, wait_exponential

@retry(wait=wait_exponential(multiplier=1, min=1, max=10))
async def call_openai(messages):
    return await openai.chat.completions.create(...)
```

**3. Application-Level Rate Limiting:**
To prevent abuse, I could add:

```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

@app.post("/chat")
@limiter.limit("30/minute")  # 30 requests per minute per IP
async def chat(req: ChatRequest):
    ...
```

**Monitoring:**
```python
# Track API usage
import time

request_times = []

@app.middleware("http")
async def track_requests(request, call_next):
    start = time.time()
    response = await call_next(request)
    duration = time.time() - start

    request_times.append({
        "endpoint": request.url.path,
        "duration": duration,
        "timestamp": time.time()
    })

    # Alert if rate is too high
    recent = [t for t in request_times if t["timestamp"] > time.time() - 60]
    if len(recent) > 100:
        logger.warning("High request rate detected")

    return response
```

**Graceful degradation:**
```python
try:
    result = await call_openai(...)
except openai.RateLimitError:
    # Fall back to simpler heuristic
    return {"answer": "System is busy, please try a simpler query"}
```"

---

### SECTION 7: SECURITY & BEST PRACTICES

#### Q23: What security considerations did you implement?

**Answer:**
"Security was important since this handles sensitive work item data:

**1. Credential Management:**
```python
# Never hardcode secrets
# ❌ Bad
PAT = "abc123xyz"

# ✅ Good
PAT = os.environ.get("ADO_PAT")
```

**2. HTTPS Only:**
```python
# All API calls use HTTPS
ADO_BASE = "https://dev.azure.com/org"  # Not http://

# Verify SSL certificates
async with httpx.AsyncClient(verify=True) as client:
    ...
```

**3. Input Validation:**
```python
# Pydantic validates all inputs
class ChatRequest(BaseModel):
    user_message: str  # Must be string
    limit: int = Field(default=50, ge=1, le=1000)  # 1-1000 only
```

**4. No SQL Injection (Using Parameterized WIQL):**
```python
# WIQL is built with f-strings, but we escape user input
def _q(val):
    """Escape single quotes for WIQL"""
    return (val or "").replace("'", "''")

# Safe
wiql = f"WHERE [System.Title] = '{_q(user_input)}'"
```

**5. No Secret Logging:**
```python
# Never log PATs or API keys
logger.info(f"Querying project: {project}")  # OK
# logger.info(f"Using PAT: {PAT}")  # ❌ NEVER
```

**6. CORS Configuration:**
```python
# Restrict origins in production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501"],  # Specific origin
    # NOT allow_origins=["*"] in production
)
```

**7. Rate Limiting (Prevent abuse):**
```python
@limiter.limit("30/minute")
async def chat(req: ChatRequest):
    ...
```

**8. Error Handling (No info leakage):**
```python
try:
    result = await execute_tool(...)
except Exception as e:
    # Don't expose internal details
    # ❌ Bad
    # return {"error": str(e)}  # Might leak paths, config

    # ✅ Good
    logger.error(f"Tool execution failed: {e}", exc_info=True)
    return {"answer": "Sorry, an error occurred. Please try again."}
```

**9. Least Privilege (PAT Permissions):**
PATs should have minimal permissions:
- ✅ Read work items
- ✅ Read projects
- ❌ Write work items (not needed)
- ❌ Delete (definitely not needed)

**10. Session Security:**
```python
# Streamlit session state is server-side
# User A cannot access User B's history
if "messages" not in st.session_state:
    st.session_state.messages = []  # Unique per session
```

**Security vulnerabilities I avoided:**
- XSS (Streamlit auto-escapes markdown)
- CSRF (Streamlit handles this)
- SQL Injection (WIQL uses parameterization)
- Credential exposure (environment variables)
- Man-in-the-middle (HTTPS only)

**What I'd add for production:**
- OAuth instead of PAT
- Audit logging of all queries
- Encryption at rest for any stored data
- Penetration testing
- Security headers (CSP, HSTS)"

---

#### Q24: How do you handle user permissions and multi-tenancy?

**Answer:**
"Currently, this is a single-tenant application (one organization's Azure DevOps). However, the architecture supports multi-tenancy:

**Current Approach (Single User/Team):**
- One set of credentials (ADO_PAT) shared by all users
- All users see the same data
- Suitable for small teams where everyone has same permissions

**Multi-Tenant Design (If Scaling):**

**1. Per-User Credentials:**
```python
class ChatRequest(BaseModel):
    user_message: str
    user_id: str  # Identify the user
    ado_pat: str  # User's personal PAT

# Each user authenticates with their own PAT
# Inherits their Azure DevOps permissions
```

**2. Permission Inheritance:**
```python
# Azure DevOps API respects PAT permissions
# If user doesn't have access to a project,
# API returns 403 Forbidden

try:
    items = await ado.get_workitems(ids)
except httpx.HTTPStatusError as e:
    if e.response.status_code == 403:
        return {"error": "You don't have permission to access this data"}
```

**3. Row-Level Security:**
```python
# Azure DevOps handles this automatically
# Each user sees only what their PAT allows

# User A (PAT has access to Project1):
ado = ADOClient(pat=user_a_pat)
items = await ado.wiql("Project1", query)  # ✅ Works

items = await ado.wiql("Project2", query)  # ❌ 403 Forbidden
```

**4. Multi-Organization Support:**
```python
class ChatRequest(BaseModel):
    user_message: str
    organization: str  # "contoso" or "fabrikam"
    ado_pat: str

# Route to correct org
ado_base = f"https://dev.azure.com/{organization}"
```

**5. User Context in Queries:**
```python
# "Show me MY assigned work"
async def assigned_work_items(assignee=None):
    if assignee is None or assignee.lower() == "me":
        # Get user identity from PAT
        user_email = await get_pat_owner_email()
        assignee = user_email

    wiql = f"WHERE [System.AssignedTo] CONTAINS '{assignee}'"
```

**6. Audit Logging:**
```python
# Track who queries what
@app.post("/chat")
async def chat(req: ChatRequest):
    log_query(
        user_id=req.user_id,
        question=req.user_message,
        timestamp=datetime.now()
    )
```

**Benefits of Current Design:**
- Azure DevOps handles all permission logic
- No need to replicate permission models
- Users automatically see only their data
- Scales to any permission structure

**Limitations:**
- Can't enforce permissions stricter than Azure DevOps
- Need to trust Azure DevOps permission model"

---

### SECTION 8: CHALLENGES & LEARNINGS

#### Q25: What would you do differently if you rebuilt this from scratch?

**Answer:**
"Several things I'd improve:

**1. Use Vector Database for Tool Selection:**
Current approach sends all 50+ tools to OpenAI (expensive, token-heavy).

Better approach:
```python
from pinecone import Index

# Store tool embeddings in vector DB
tool_embeddings = Index("tools")

# When query comes in, find relevant tools
query_embedding = embed(question)
relevant_tools = tool_embeddings.query(query_embedding, top_k=5)

# Send only top 5 relevant tools to OpenAI (cheaper!)
response = await openai.create(
    messages=messages,
    tools=relevant_tools  # Just 5 instead of 50
)
```

**2. Implement Proper Caching:**
```python
import redis

cache = redis.Redis()

async def list_work_items(iteration, ...):
    cache_key = f"bugs:{iteration}:{datetime.now().hour}"

    cached = cache.get(cache_key)
    if cached:
        return json.loads(cached)

    result = await fetch_from_ado(...)
    cache.setex(cache_key, 3600, json.dumps(result))  # 1 hour TTL
    return result
```

**3. Better Error Handling:**
```python
# Create custom exceptions
class ADOConnectionError(Exception):
    pass

class InvalidIterationError(Exception):
    pass

# Use specific error types
try:
    result = await ado.wiql(query)
except httpx.HTTPStatusError as e:
    if e.status_code == 401:
        raise ADOConnectionError("Invalid PAT token")
    elif e.status_code == 404:
        raise InvalidIterationError(f"Iteration '{iteration}' not found")
```

**4. Structured Logging:**
```python
import structlog

logger = structlog.get_logger()

logger.info(
    "query_executed",
    question=question,
    tool_name=tool_name,
    duration_ms=duration,
    result_count=len(results)
)

# Allows querying logs: "Show me slow queries"
```

**5. Automated Testing:**
```python
# Mock Azure DevOps API for tests
import pytest
from unittest.mock import patch

@pytest.fixture
def mock_ado_client():
    with patch('ado_client.ADOClient') as mock:
        mock.wiql.return_value = [123, 456]
        mock.get_workitems.return_value = [...]
        yield mock

def test_list_work_items(mock_ado_client):
    result = await list_work_items(work_item_type="Bug")
    assert len(result["items"]) == 2
```

**6. Configuration Management:**
```python
# Use Pydantic for config
from pydantic import BaseSettings

class Settings(BaseSettings):
    ado_base: str
    ado_pat: SecretStr
    ado_project: str
    openai_api_key: SecretStr

    class Config:
        env_file = ".env"

settings = Settings()
```

**7. Better Tool Organization:**
Instead of one 3000-line file, organize by category:
```
tools/
  ├── __init__.py
  ├── query_tools.py
  ├── velocity_tools.py
  ├── blocker_tools.py
  ├── forecast_tools.py
  └── hygiene_tools.py
```

**8. Streaming Responses:**
```python
# For long-running queries, stream progress
@app.post("/chat")
async def chat(req: ChatRequest):
    async def generate():
        yield "Analyzing question...\n"
        tool = await select_tool(question)

        yield f"Querying Azure DevOps for {tool}...\n"
        result = await execute_tool(tool)

        yield f"Formatting {len(result)} items...\n"
        formatted = format(result)

        yield formatted

    return StreamingResponse(generate())
```

**9. Database for Analytics:**
```python
# Track usage patterns
from sqlalchemy import Column, Integer, String, DateTime

class QueryLog(Base):
    __tablename__ = "query_logs"

    id = Column(Integer, primary_key=True)
    question = Column(String)
    tool_used = Column(String)
    duration_ms = Column(Integer)
    timestamp = Column(DateTime)

# Analyze: "Which tools are most used?"
```

**10. API Versioning:**
```python
@app.post("/v1/chat")
async def chat_v1(req: ChatRequest):
    # Old behavior

@app.post("/v2/chat")
async def chat_v2(req: ChatRequestV2):
    # New behavior with breaking changes
```"

---

#### Q26: What did you learn from this project?

**Answer:**
"Several valuable lessons:

**1. AI Tool-Calling is Powerful but Requires Discipline:**
- Clear tool descriptions are crucial
- The AI is only as good as your tool definitions
- Need to handle edge cases where AI picks wrong tool
- Learned: Invest time in tool descriptions, not just implementation

**2. Async/Await is Complex but Necessary:**
- Initially tried synchronous code - too slow
- Learning curve for async/await was steep
- But the performance improvement was worth it (3x faster)
- Learned: For I/O-bound apps, async is essential

**3. The Importance of Quick Iterations:**
- Started with 10 tools, got user feedback
- Users requested specific features I hadn't thought of
- Iteratively added 40+ more tools based on real needs
- Learned: Real user feedback > assumptions

**4. Optimization Matters:**
- Initial version cost $5/day in OpenAI calls
- Heuristics reduced this to $3/day (40% savings)
- At scale, this becomes significant
- Learned: Profile before optimizing, but do optimize

**5. Documentation is Critical:**
- Spent time writing clear tool descriptions
- This helped both the AI and future maintenance
- Good descriptions = fewer bugs
- Learned: Documentation is not overhead, it's essential

**6. Error Handling Makes or Breaks UX:**
- Early version crashed on invalid input
- Added validation, error messages, fallbacks
- User satisfaction improved dramatically
- Learned: Handle errors gracefully, not just correctly

**7. FastAPI's Auto-Validation is Amazing:**
- Pydantic models caught so many bugs early
- Request validation happens automatically
- Saved hours of manual validation code
- Learned: Type hints + validation = fewer bugs

**8. Azure DevOps API Quirks:**
- Iteration paths are inconsistent
- HTML in descriptions needs cleaning
- State names vary by process template
- Learned: Real-world APIs are messy, plan for it

**9. The Value of Simple UIs:**
- Streamlit let me focus on backend logic
- Users don't care about fancy UI for internal tools
- Simple chat interface was perfect
- Learned: Match UI complexity to use case

**10. Testing in Production (Carefully):**
- Started with just myself, then 3 managers, then whole team
- Caught edge cases I'd never have thought of
- But had rollback plan
- Learned: Real users find bugs tests miss"

---

### SECTION 9: FUTURE ENHANCEMENTS

#### Q27: What features would you add next?

**Answer:**
"Several directions for enhancement:

**1. Conversational Memory:**
Currently, each query is independent. Add context:
```python
# Remember previous queries
if "them" in question:  # "Show me them in Sprint 6"
    # Refer to previous query result
    previous_type = session.get("last_work_item_type")
    # Assume "them" = previous type
```

**2. Scheduled Reports:**
```python
# "Send me velocity report every Monday"
from apscheduler.schedulers.asyncio import AsyncIOScheduler

scheduler = AsyncIOScheduler()

@scheduler.scheduled_job('cron', day_of_week='mon', hour=9)
async def send_velocity_report():
    result = await velocity_by_team(iteration="current")
    send_email(to="manager@company.com", body=result)
```

**3. Data Visualization:**
```python
import plotly.graph_objects as go

# Generate burndown chart
fig = go.Figure(data=[
    go.Scatter(x=dates, y=remaining_work, name="Remaining")
])

# Return as image
return {"answer": fig.to_image(format="png")}
```

**4. Export to PDF/Excel:**
```python
from fpdf import FPDF

# "Export this to PDF"
pdf = FPDF()
pdf.add_page()
pdf.set_font("Arial", size=12)
pdf.cell(200, 10, txt="Sprint 5 Report", ln=True)
# ... add table data
pdf.output("report.pdf")
```

**5. Bulk Operations:**
```python
# "Assign all high-priority unassigned bugs to John"
async def bulk_assign(work_item_type, assignee, filters):
    items = await find_items(work_item_type, **filters)

    for item in items:
        await update_work_item(
            item["id"],
            {"System.AssignedTo": assignee}
        )
```

**6. Predictive Analytics:**
```python
# "Will we finish Sprint 5 on time?"
async def predict_sprint_completion(iteration):
    # Historical velocity
    past_velocity = await get_historical_velocity()

    # Current burndown rate
    current_rate = await get_burndown_rate(iteration)

    # ML model prediction
    prediction = model.predict(past_velocity, current_rate)

    return {
        "will_complete": prediction > 0.8,
        "confidence": prediction,
        "recommendation": "Add 2 more people" if prediction < 0.5 else None
    }
```

**7. Slack/Teams Integration:**
```python
from slack_sdk.web.async_client import AsyncWebClient

@slack.command("/ado-bot")
async def handle_command(ack, command, client):
    await ack()

    question = command["text"]
    answer = await process_question(question)

    await client.chat_postMessage(
        channel=command["channel_id"],
        text=answer
    )
```

**8. Custom Dashboards:**
```python
# "Create a dashboard for the Payments team"
dashboard_config = {
    "team": "Payments",
    "widgets": [
        {"type": "velocity", "iterations": 5},
        {"type": "bug_count", "priority": "high"},
        {"type": "carryover", "from": "Sprint 4", "to": "Sprint 5"}
    ]
}

# Auto-refresh every hour
```

**9. Natural Language Updates:**
```python
# "Change bug #123 to Done"
async def update_work_item(item_id, state):
    # Update via Azure DevOps API
    await ado.patch_workitem(
        item_id,
        [{"op": "add", "path": "/fields/System.State", "value": state}]
    )
```

**10. Advanced NLP:**
```python
# Understand complex queries
# "Show me bugs that were in Sprint 4 but got moved to Sprint 5 and are now blocked"

# Multi-step reasoning:
# 1. Find items in Sprint 5
# 2. Check revision history for previous Sprint 4
# 3. Filter for blocked
```"

---

### SECTION 10: COLLABORATION & COMMUNICATION

#### Q28: How did you gather requirements for this project?

**Answer:**
"I used an iterative, user-driven approach:

**Phase 1 - Problem Discovery:**
- Observed engineering managers spending 30+ minutes preparing for sprint reviews
- Asked: 'What's the most time-consuming part?'
- Common answer: 'Getting data out of Azure DevOps'

**Phase 2 - Interview Key Users:**
Interviewed 5 stakeholders:
- 2 Engineering Managers
- 2 Scrum Masters
- 1 Product Owner

Questions asked:
1. What questions do you ask about Azure DevOps data most often?
2. How long does it take you to get answers?
3. What's frustrating about the current process?
4. What would an ideal solution look like?

**Key Insights:**
- 'Show me bugs in Sprint X' - asked 10+ times per day
- 'What's our velocity?' - asked every sprint retrospective
- 'Who has the most work?' - asked during sprint planning
- Learning WIQL syntax was a barrier
- Exporting to Excel was tedious

**Phase 3 - Prioritization:**
Created a simple priority matrix:
```
High Impact, Easy:
- List bugs/tasks with filters
- Velocity by team
- Assigned work items

High Impact, Hard:
- Forecasting completion dates
- Dependency analysis
- Trend analysis

Low Impact:
- Customizable dashboards
- PDF export
```

Started with high-impact, easy items.

**Phase 4 - MVP Development:**
Built 10 core tools:
- list_work_items
- velocity_by_team
- assigned_work_items
- high_priority_stories
- recent_bugs

**Phase 5 - User Testing:**
- Gave access to 3 early adopters
- Asked them to try their real questions
- Watched them use it (very revealing!)

**Feedback received:**
- 'Can it handle "Show me items tagged security"?' → Added tag queries
- 'I need to see carryover from Sprint 4 to 5' → Added carryover tool
- 'Sometimes it's slow' → Added heuristics layer

**Phase 6 - Iteration:**
- Released to wider team (20 users)
- Monitored usage patterns
- Added 40+ more tools based on common queries
- Refined tool descriptions based on AI failures

**Phase 7 - Feedback Loop:**
Created a feedback channel in Slack:
```
User: 'The bot didn't understand "show me blockers"'
Me: Reviewed logs, found AI picked wrong tool
Me: Improved tool description
Me: Tested with similar queries
Me: Deployed fix
```

**Key learnings:**
- Don't assume you know what users need
- Real usage reveals edge cases
- Quick iterations beat perfect planning
- Users care about solving their problem, not the tech"

---

#### Q29: How would you explain this project to a non-technical stakeholder?

**Answer:**
"I'd use this explanation:

'Imagine you're a manager who needs to answer questions like:
- How many bugs do we have in the current sprint?
- Is my team on track to finish on time?
- Who's working on what?

Currently, to get these answers, you need to:
1. Log into Azure DevOps
2. Navigate through multiple screens
3. Learn a special query language (like SQL)
4. Export data to Excel
5. Format it yourself

This takes 5-10 minutes per question.

What I built is like having a personal assistant who knows Azure DevOps inside and out. You just type your question in plain English:

**You:** Show me bugs in Sprint 5
**Assistant:** Here are 12 bugs in Sprint 5... [displays table]

**You:** Which ones are high priority?
**Assistant:** Here are 3 high-priority bugs... [displays filtered table]

**You:** Who's working on the most bugs?
**Assistant:** John has 5 bugs, Jane has 4, Bob has 3...

Under the hood, the assistant:
1. Understands your question using AI
2. Queries Azure DevOps automatically
3. Formats the data nicely
4. Returns the answer in seconds

Benefits:
- **Time savings:** 6 minutes → 10 seconds per query
- **Accessibility:** No training needed, just ask questions
- **Accuracy:** Direct from Azure DevOps, always up-to-date

It's currently used by our engineering managers and scrum masters, saving about 2 hours per week per person.'"

---

### SECTION 11: COMPARISON QUESTIONS

#### Q30: How does your solution compare to Azure DevOps' built-in Analytics?

**Answer:**
"Azure DevOps has Analytics Views and Power BI integration. Here's how my solution differs:

**Azure DevOps Analytics:**

Strengths:
- Native integration
- Pre-built widgets
- No development needed
- Secure (same auth as ADO)

Weaknesses:
- Static dashboards (not conversational)
- Requires Power BI license for advanced features
- Steep learning curve (OData queries)
- Can't answer ad-hoc questions easily
- Limited to predefined visualizations

**My Solution:**

Strengths:
- Natural language queries (no learning curve)
- Ad-hoc questions (not just dashboards)
- Customizable (add any tool you need)
- Fast iteration (add features quickly)
- Free (except OpenAI costs ~$3/day)

Weaknesses:
- Requires development time
- Dependent on OpenAI API
- No built-in visualizations (yet)
- Need to maintain code

**Use Case Comparison:**

| Scenario | ADO Analytics | My Solution |
|----------|--------------|-------------|
| 'What's our velocity trend?' | ✅ Dashboard | ✅ Ask directly |
| 'Show me bugs in Sprint 5' | ✅ Create query | ✅ Ask directly |
| 'When will Feature #123 be done?' | ❌ Complex | ✅ Ask directly |
| 'Show me carryover from Sprint 4 to 5' | ❌ Very complex | ✅ Ask directly |
| 'Create a custom burndown chart' | ✅ Easy | ❌ (not yet) |
| 'Share dashboard with executives' | ✅ Easy | ⚠️ Harder |

**When to use each:**

**Use ADO Analytics when:**
- You want executive dashboards
- You need visualizations (charts, graphs)
- You want zero development time
- You want Microsoft support

**Use my solution when:**
- You want conversational access
- You need ad-hoc queries
- You want custom logic (forecasting, carryover analysis)
- You want to integrate with other tools (Slack, Teams)

**Ideal scenario:** Use both together
- ADO Analytics for executive dashboards
- My bot for day-to-day queries and custom analysis"

---

## BEHAVIORAL QUESTIONS

### Q31: Describe a time when you had to debug a difficult issue.

**Answer:**
"One of the trickiest bugs involved iteration path resolution:

**Problem:**
Users would ask 'Show me bugs in Sprint 5' and get empty results, even though bugs existed.

**Investigation:**
1. Added logging to see what WIQL query was generated
2. Found query was looking for 'Sprint 5' but Azure DevOps had 'MyProject\\Release 1\\Sprint 5'
3. Realized I needed to resolve short names to full paths

**First Solution:**
```python
# Naive: Just prepend project name
full_path = f"{project}\\{iteration}"
# Worked sometimes, but failed for nested paths
```

**Issue with First Solution:**
Multiple teams had different sprint hierarchies:
- Team A: 'MyProject\\Sprint 5'
- Team B: 'MyProject\\Release 1\\Sprint 5'
- Team C: 'MyProject\\Mobile\\Sprint 5'

**Second Solution:**
```python
# Fetch all iterations, find match
async def _resolve_iteration(iteration):
    all_iterations = await fetch_iteration_tree()
    matches = [i for i in all_iterations if i.endswith(iteration)]
    return matches[0] if matches else iteration
```

**New Problem:**
Multiple sprints named 'Sprint 5' existed! Which one to pick?

**Final Solution:**
```python
async def _resolve_iteration(iteration):
    # Get all matches
    matches = find_iterations_matching(iteration)

    # Prefer currently active sprint
    now = datetime.utcnow()
    active = [s for s in matches
              if s.start_date <= now <= s.finish_date]
    if active:
        return active[0]

    # Else prefer most recent by finish date
    matches.sort(key=lambda s: s.finish_date, reverse=True)
    return matches[0]
```

**Lessons learned:**
1. Real-world data is messy - test with actual data, not assumptions
2. Add logging early - saved hours of debugging
3. Iterative refinement - first solution doesn't have to be perfect
4. Edge cases matter - always ask 'what if there are multiple?'"

---

### Q32: Tell me about a time you had to make a technical tradeoff.

**Answer:**
"**Situation:** Deciding between using GPT-3.5-turbo (cheap, fast) vs GPT-4 (expensive, accurate) for tool selection.

**Tradeoff Analysis:**

GPT-3.5-turbo:
- Cost: $0.002 per request
- Response time: 500ms
- Accuracy: 85% correct tool selection

GPT-4:
- Cost: $0.02 per request (10x more expensive)
- Response time: 1.5 seconds (3x slower)
- Accuracy: 98% correct tool selection

**My Decision:** Use GPT-4 with optimizations

**Reasoning:**

1. **Accuracy matters more than cost for this use case**
   - Wrong tool = frustrated user, wasted time
   - Cost difference: $0.018 per query = negligible for internal tool
   - At 100 queries/day: $1.80/day difference = ~$600/year
   - Engineer time saved: ~2 hours/week = much more valuable

2. **Mitigate cost with heuristics:**
   - Added pattern matching for common queries
   - Bypass AI for 40% of queries
   - Effective cost: $0.012 per query (between 3.5 and 4)

3. **Mitigate latency:**
   - Async implementation
   - Heuristics provide instant responses
   - For complex queries, 1.5s is acceptable

**Alternative considered:**
- Hybrid: Use GPT-3.5 first, fall back to GPT-4 if uncertain
- Decided against: Added complexity, hard to determine 'uncertainty'

**Result:**
- User satisfaction high (accuracy matters)
- Cost acceptable (~$3/day for 100 queries)
- Performance acceptable (heuristics handle speed-critical queries)

**Lesson:** Optimize for user value, not just cost or performance."

---

### Q33: How do you stay current with technology?

**Answer:**
"I use a multi-channel approach:

**1. Hands-on Projects:**
- This ADO-Bot project taught me:
  - FastAPI (new to me)
  - OpenAI function calling (cutting edge)
  - Async/await patterns
- Best learning: Build something real

**2. Technical Reading:**
- Daily:
  - Hacker News (technology discussions)
  - Dev.to (practical tutorials)
- Weekly:
  - FastAPI documentation (official docs)
  - OpenAI cookbook (best practices)

**3. Community:**
- Follow FastAPI creator (Sebastián Ramírez) on Twitter
- Python Discord servers
- r/Python subreddit

**4. Experimentation:**
- Try new tools on side projects
- Example: Tried LangChain, decided it was overkill for this project
- Failed experiments teach as much as successes

**5. Documentation Deep-Dives:**
- Read FastAPI docs cover-to-cover
- Discovered features I wouldn't have found otherwise
- Example: Automatic OpenAPI docs generation

**6. Code Review:**
- Read others' code on GitHub
- Searched for 'FastAPI OpenAI' projects
- Learned patterns and anti-patterns

**7. Changelog Monitoring:**
- Subscribe to release notes for tools I use
- OpenAI, FastAPI, Streamlit
- Stay aware of new features and deprecations

**Recent example:**
- OpenAI deprecated `functions` parameter
- Migrated to `tools` parameter before deprecation
- No breaking changes for users

**Philosophy:**
- Learn by doing > passive reading
- Focus on fundamentals over trends
- Master one thing deeply before moving on"

---

## SAMPLE ANSWERS FOR COMMON QUESTIONS

### "Why should we hire you?"

"I bring a combination of technical depth and practical problem-solving. This ADO-Bot project demonstrates that:

**Technical Skills:**
- Full-stack development (FastAPI backend, Streamlit frontend)
- AI integration (OpenAI function calling)
- API integration (Azure DevOps REST API)
- Async programming for performance
- Cloud services and modern Python

**Problem-Solving:**
- Identified a real pain point (time-consuming queries)
- Built a solution that saves 2+ hours per week per user
- Iterated based on feedback (started with 10 tools, grew to 50+)
- Optimized for cost and performance (heuristics layer)

**Impact:**
- Measurable time savings (6 minutes → 10 seconds per query)
- High user satisfaction (used daily by 20+ team members)
- Scalable architecture (can add tools easily)

**Initiative:**
- Self-taught FastAPI and OpenAI integration
- Drove the project from concept to deployment
- Continuously improved based on real usage

I'm excited to bring this same combination of technical skill and user-focused problem-solving to your team."

---

### "What's your biggest weakness?"

"I sometimes focus too much on technical elegance at the expense of shipping quickly.

For example, in this project, I initially spent time designing a complex caching system before I had real usage data. I realized I was over-engineering.

**How I'm addressing this:**
1. **Ship MVP first, optimize later:** Now I build the simplest thing that works, gather data, then optimize
2. **Set deadlines:** I give myself 2-week sprints to force prioritization
3. **User feedback:** I involve users early to validate I'm solving the real problem

**Example from this project:**
Instead of building a perfect iteration resolution algorithm upfront, I:
- Shipped a simple version
- Collected edge cases from real usage
- Iteratively improved it

This approach got the tool in users' hands faster and the final solution was better because it addressed real problems, not hypothetical ones."

---

### "Where do you see yourself in 5 years?"

"In 5 years, I see myself as a senior engineer or tech lead working on systems that combine AI with traditional software engineering - exactly what this project represents.

**Specific goals:**

**Technically:**
- Deep expertise in AI integration patterns
- Strong foundation in distributed systems
- Experience with large-scale production systems

**Leadership:**
- Mentoring junior developers
- Architecting solutions for complex problems
- Making technical decisions that balance innovation and stability

**Why this aligns with your company:**
[Research the company and tailor this part]

**What I'm doing now:**
- Building projects like ADO-Bot that combine AI with practical applications
- Learning from users and iterating quickly
- Studying system design and scalability

This project taught me that the most impactful work combines cutting-edge tech (like GPT-4) with solving real user problems. That's the kind of work I want to do long-term."

---

## FINAL TIPS FOR THE INTERVIEW

### DO:
✅ Start with the problem you solved, not the tech
✅ Use specific numbers (2-3 seconds, 50+ tools, 40% cost reduction)
✅ Explain tradeoffs you made
✅ Show you learned from mistakes
✅ Mention user feedback and iteration
✅ Demonstrate you understand production concerns (security, scalability)
✅ Have 2-3 code examples ready to discuss in detail
✅ Show enthusiasm for the technology

### DON'T:
❌ Start with "I used FastAPI" (start with the problem!)
❌ Only talk about what you did (explain WHY)
❌ Claim everything worked perfectly (show learning)
❌ Use jargon without explaining it
❌ Ignore non-technical aspects (users, requirements, feedback)
❌ Say "I don't know" without trying to reason through it
❌ Badmouth other technologies

### PREPARING FOR THE INTERVIEW:
1. Review this document
2. Run the project locally before the interview
3. Be ready to demo it or share screen
4. Prepare 2-3 specific code examples to discuss
5. Have your GitHub repo link ready
6. Know the exact numbers (lines of code, tools count, performance metrics)

---

**Good luck with your interview! You've built something impressive - now go show them!**
