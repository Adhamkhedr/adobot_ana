# ADO ChatBot - Interview Talking Points

## 1. The Elevator Pitch (30 seconds)

> "I built an AI-powered conversational assistant for Azure DevOps. It lets users query their project data using natural language instead of writing complex WIQL queries. You can ask things like 'show me all blockers in Sprint 3' or 'what's the velocity trend for the Payments team' and get formatted results instantly. It uses GPT-4 for understanding intent, but I implemented a heuristics layer that handles common queries without calling the LLM, which significantly reduces costs and latency."

---

## 2. Technical Architecture

When asked "Walk me through the architecture":

> "The system has three main layers:
>
> 1. **Frontend**: A Streamlit web app that provides the chat interface
> 2. **Backend**: A FastAPI REST API that orchestrates everything
> 3. **AI Layer**: Azure OpenAI GPT-4 with function calling
>
> The request flow is:
> 1. User sends a natural language query
> 2. First, I try pattern-based heuristics to answer without LLM
> 3. If no match, GPT-4 selects from 40+ available tools
> 4. Tool handlers execute WIQL queries against the ADO REST API
> 5. Post-processor formats results into Markdown tables
> 6. GPT-4 synthesizes a final natural language response"

---

## 3. Key Design Decisions

### Heuristics-First Approach
> "I implemented a heuristics layer that handles ~15 common query patterns using regex matching. This was a deliberate optimization - calling GPT-4 costs money and adds 1-2 seconds of latency. For simple queries like 'show blockers by team' or 'velocity trend', the heuristics return results instantly with zero LLM cost. This reduced our API costs by roughly 40% while improving response times."

### Function Calling Over Prompt Engineering
> "Instead of trying to get GPT-4 to output structured queries through prompting, I used OpenAI's function calling feature. I defined 40+ tools with JSON schemas - things like `velocity_by_team_for_iteration`, `top_blockers_in_iteration`, `find_work_items_by_title`. The LLM picks which tool to use and provides the arguments. This is more reliable than parsing free-form text."

### Separation of Tool Execution and Formatting
> "I kept tool handlers and post-processing completely separate. Tool handlers return raw data dictionaries, and a dedicated post-processor converts them to Markdown. This separation means the same tool output always produces the same formatted result - it's deterministic and easier to test."

---

## 4. Challenges & Solutions

### Challenge 1: Team Name Extraction
> "Users reference teams in many different ways - 'the Payments team', 'under Payments', 'for the Payments group'. I wrote a sophisticated regex-based extractor that handles these variations while avoiding false positives like sprint names. It maps team names to ADO AreaPaths for accurate query scoping."

### Challenge 2: Multi-Tenant Support
> "The app needed to support multiple ADO organizations. I implemented per-request credential overrides using Python context managers. Each request can specify its own `ado_base`, `ado_pat`, and `ado_project`, with environment variables as fallbacks. The context manager ensures proper cleanup."

### Challenge 3: Terminology Differences
> "ADO has different work item types depending on the process template. Some orgs use 'User Story', others use 'Issue'. I normalize terminology in the system prompt and have a utility that converts terms while preserving quoted text (so literal titles aren't modified)."

### Challenge 4: LLM Tool Selection Errors
> "Sometimes GPT-4 would pick the wrong tool - like selecting `count_work_items` when the user said 'show me all items'. I built smart rerouting logic in the dispatcher that detects user intent and corrects the tool selection before execution."

---

## 5. Technologies Used

| Technology | Purpose |
|------------|---------|
| **Python 3.11** | Core language |
| **FastAPI** | Async REST API framework |
| **Streamlit** | Real-time chat UI |
| **Azure OpenAI** | GPT-4 with function calling |
| **httpx** | Async HTTP client for ADO API |
| **Pydantic** | Request/response validation |
| **WIQL** | Azure DevOps query language |

---

## 6. Metrics & Impact (Adapt to your actual numbers)

> "The heuristics layer handles about 40% of queries without needing GPT-4, which directly reduces API costs. Response times for heuristic-matched queries are under 500ms compared to 2-3 seconds for LLM-routed queries. The system supports 40+ different query types covering velocity, blockers, assignments, sprint status, and more."

---

## 7. What I Learned

> "This project taught me a lot about:
> - **Prompt engineering and function calling** - how to define clear tool schemas so the LLM makes better choices
> - **Cost optimization with AI** - the importance of fast-paths to avoid unnecessary LLM calls
> - **Async Python** - using httpx and FastAPI for high-concurrency workloads
> - **API design** - building a clean interface between natural language and structured queries"

---

## 8. Future Improvements (Shows forward thinking)

> "If I were to continue this project, I'd add:
> - **Caching layer** - sprint data doesn't change often, could cache for 5-10 minutes
> - **Conversation memory** - let users ask follow-up questions like 'now show just the bugs'
> - **Fine-tuned model** - train a smaller model on successful queries to reduce costs further
> - **Analytics dashboard** - track which queries are most common to optimize heuristics"

---

## 9. Code Walkthrough Points

If asked to explain specific code:

### main.py (Entry Point)
> "This is the FastAPI app with three endpoints: health check, list projects, and the main chat endpoint. The chat endpoint orchestrates the entire flow - it first tries heuristics, then falls back to LLM with function calling."

### heuristics.py (~900 lines)
> "This contains 15+ pattern-matching functions that handle common queries without LLM. Each function uses regex to detect if a query matches its pattern, then directly calls ADO APIs. Functions like `try_velocity_trend`, `try_blockers_by_team`, `try_sprint_status`."

### tool_handlers.py (~2000 lines)
> "This is where all 40+ tool implementations live. Each handler takes arguments from the LLM, constructs a WIQL query, calls the ADO REST API, and returns structured data. For example, `velocity_by_team_for_iteration` sums completed story points per team for a sprint."

### tool_dispatch.py
> "This routes LLM tool calls to the right handler. It also has smart rerouting - if the LLM picked the wrong tool based on user intent, it corrects it before execution."

---

## 10. Sample Questions & Answers

**Q: Why FastAPI instead of Flask?**
> "FastAPI is async-native, which is important since we're making multiple external API calls (ADO API, OpenAI API). It also has built-in Pydantic validation and auto-generated OpenAPI docs."

**Q: How do you handle errors?**
> "Tool failures are captured and included in the LLM context so it can explain what went wrong. HTTP errors return clear status codes. Invalid credentials fail fast with descriptive messages."

**Q: How do you test this?**
> "The separation between tool execution and post-processing makes testing easier. I can unit test handlers with mock ADO responses, and test post-processors with known inputs. The heuristics are purely pattern-based so they're deterministic and testable."

**Q: What's the most complex part?**
> "Probably the team name extraction and iteration detection. Users reference these in so many ways, and getting false positives wrong (like treating a sprint name as a team name) breaks queries. I spent a lot of time refining those regex patterns."

---

## Quick Stats to Memorize

- **~5000 lines** of core logic
- **40+ tools** available to the LLM
- **15+ heuristics** for common patterns
- **3-tier architecture**: UI → API → AI/ADO
- **2 LLM calls max** per query (tool selection + synthesis)
- **0 LLM calls** for heuristic-matched queries
