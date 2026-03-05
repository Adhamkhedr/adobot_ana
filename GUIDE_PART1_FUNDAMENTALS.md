# ADO-BOT PROJECT GUIDE - PART 1: FUNDAMENTALS & PREREQUISITES

**Complete Beginner's Guide to Understanding the ADO-Bot Project**

---

## TABLE OF CONTENTS

1. [What is a Backend?](#what-is-a-backend)
2. [What is an API?](#what-is-an-api)
3. [What is FastAPI and Why Use It?](#what-is-fastapi-and-why-use-it)
4. [What is a Frontend?](#what-is-a-frontend)
5. [How Does Frontend Talk to Backend?](#how-does-frontend-talk-to-backend)
6. [What is HTTP?](#what-is-http)
7. [What are Requests and Responses?](#what-are-requests-and-responses)
8. [What is JSON?](#what-is-json)
9. [What is Asynchronous Programming?](#what-is-asynchronous-programming)
10. [What is Azure DevOps?](#what-is-azure-devops)
11. [What is a Work Item?](#what-is-a-work-item)
12. [What is Tool-Calling AI?](#what-is-tool-calling-ai)
13. [Quick Reference](#quick-reference)

---

## WHAT IS A BACKEND?

### Simple Definition
The **backend** is the part of a software application that runs on a server (a computer that serves data). It's the "behind the scenes" part that users don't see directly.

### Restaurant Analogy
Think of a restaurant:
- **The kitchen** = Backend (where food is prepared, hidden from customers)
- **The dining room** = Frontend (where customers sit and interact)
- **The waiter** = API (carries requests and responses between kitchen and customers)

### What Does a Backend Do?
1. **Processes requests** - Takes questions/commands from users
2. **Talks to databases or external services** - Gets data from storage or other systems
3. **Performs calculations** - Does complex logic and data processing
4. **Enforces security** - Checks permissions and validates data
5. **Sends responses** - Returns results to the user

### In Your ADO-Bot Project
Your backend is `main.py` running with FastAPI. It:
- Receives questions from users via Streamlit
- Calls AI (OpenAI GPT-4) to understand the question
- Executes tools that fetch data from Azure DevOps
- Formats the data nicely
- Sends the answer back to Streamlit

### Real-World Example
```
YOU (in browser): "Show me bugs in Sprint 5"
        ↓
BACKEND receives: "Show me bugs in Sprint 5"
        ↓
BACKEND thinks: "I need to query Azure DevOps for bugs in Sprint 5"
        ↓
BACKEND calls: Azure DevOps API
        ↓
BACKEND gets: [Bug #123, Bug #456, Bug #789]
        ↓
BACKEND formats: Nice table with bug details
        ↓
BACKEND sends back: "Here are 3 bugs: ..."
```

### Why Have a Separate Backend?
- **Security**: Keep sensitive logic and credentials on the server
- **Performance**: Heavy processing happens on powerful servers
- **Scalability**: One backend can serve many users at once
- **Flexibility**: Can change frontend without touching backend logic

---

## WHAT IS AN API?

### Simple Definition
**API** stands for **Application Programming Interface**. It's a set of rules that allows different software programs to talk to each other.

### Menu Analogy
An API is like a restaurant menu:
- **The menu** tells you what dishes are available (what functions the API offers)
- **You order** from the menu (you make a request)
- **The kitchen** prepares your dish (the API processes your request)
- **The waiter brings** your food (the API sends a response)

You don't need to know how the kitchen works - you just use the menu!

### How APIs Work
1. **You make a request**: "Give me all bugs in Sprint 5"
2. **API receives request**: Validates it's a valid request
3. **API does the work**: Queries database, processes data, etc.
4. **API sends response**: Returns the data you asked for

### Types of APIs in Your Project

**1. Your own API (FastAPI backend)**
```
Endpoint: http://localhost:8000/chat
Purpose: Answer questions about Azure DevOps data
Request: {"user_message": "Show me bugs"}
Response: {"answer": "Here are 3 bugs: ..."}
```

**2. Azure DevOps REST API**
```
Endpoint: https://dev.azure.com/yourorg/_apis/wit/workitems
Purpose: Get work item data from Azure DevOps
Request: GET with authentication
Response: JSON with work item details
```

**3. OpenAI API**
```
Endpoint: https://api.openai.com/v1/chat/completions
Purpose: Get AI to analyze questions and pick tools
Request: {"messages": [...], "tools": [...]}
Response: Tool calls and answers
```

### Real-World Examples of APIs
- **Weather API**: Ask "What's the weather in New York?" → Get temperature, conditions
- **Payment API** (Stripe): Send payment info → Get confirmation or error
- **Maps API** (Google Maps): Send address → Get coordinates and directions
- **Your ADO-Bot API**: Send question → Get Azure DevOps data

### Why Use APIs?
- **Separation of concerns**: Each system does what it's good at
- **Reusability**: One API can be used by many different apps
- **Security**: Don't expose your database directly
- **Flexibility**: Can change implementation without breaking clients

---

## WHAT IS FASTAPI AND WHY USE IT?

### Simple Definition
**FastAPI** is a modern Python framework (a set of tools) for building APIs quickly and easily.

### Framework Analogy
Think of building a house:
- **Without a framework**: You cut every board, mix every nail, design everything from scratch
- **With a framework**: You get pre-built walls, doors, and blueprints - just assemble and customize

FastAPI provides the "pre-built parts" for creating web APIs.

### What FastAPI Gives You

**1. Automatic Request Handling**
```python
@app.post("/chat")
async def chat(req: ChatRequest):
    # FastAPI automatically:
    # - Receives HTTP request
    # - Parses JSON
    # - Validates data
    # - Calls your function
    # - Sends response back
    return {"answer": "..."}
```

**2. Data Validation**
```python
class ChatRequest(BaseModel):
    user_message: str  # Must be a string
    limit: int = 10    # Must be an integer, defaults to 10

# If someone sends {"user_message": 123}, FastAPI rejects it!
# Returns: "user_message must be a string"
```

**3. Automatic Documentation**
FastAPI generates interactive API docs at `http://localhost:8000/docs`
- See all your endpoints
- Test them in the browser
- See request/response examples

**4. High Performance**
FastAPI is one of the fastest Python frameworks because it uses:
- **Starlette** for web handling
- **Pydantic** for data validation
- **Async/await** for concurrent requests

### Why FastAPI vs Other Frameworks?

| Feature | FastAPI | Flask | Django |
|---------|---------|-------|--------|
| Speed | ⚡⚡⚡ Very fast | 🐢 Slower | 🐢 Slower |
| Auto validation | ✅ Yes | ❌ Manual | ✅ Yes |
| Auto docs | ✅ Yes | ❌ No | ⚠️ Partial |
| Async support | ✅ Native | ⚠️ Limited | ⚠️ Added later |
| Learning curve | 📚 Easy | 📚 Easy | 📚📚📚 Steep |

### FastAPI in Your Project

**1. Creating the API server (main.py)**
```python
from fastapi import FastAPI

app = FastAPI()  # Create the server
```

**2. Defining endpoints**
```python
@app.get("/health")
def health():
    return {"ok": True}

# When you visit http://localhost:8000/health
# FastAPI automatically returns: {"ok": true}
```

**3. Handling POST requests**
```python
@app.post("/chat")
async def chat(req: ChatRequest):
    # Handle the question
    answer = process_question(req.user_message)
    return {"answer": answer}
```

### How to Run FastAPI
```bash
# Start the server
uvicorn main:app --reload

# This means:
# - uvicorn: The web server that runs FastAPI
# - main: The file (main.py)
# - app: The FastAPI instance in that file
# - --reload: Restart automatically when code changes
```

---

## WHAT IS A FRONTEND?

### Simple Definition
The **frontend** is the part of an application that users see and interact with directly. It runs in the user's browser or on their device.

### Store Analogy
- **Frontend** = The store you walk into (displays, cashiers, shopping carts)
- **Backend** = The warehouse and inventory system (hidden from customers)

### What a Frontend Does
1. **Displays information** - Shows data in a visual, user-friendly way
2. **Accepts user input** - Text boxes, buttons, forms
3. **Sends requests to backend** - When user clicks a button or submits a form
4. **Updates the display** - Shows results from backend

### Types of Frontends

**1. Web Frontend (HTML/CSS/JavaScript)**
- Runs in browser (Chrome, Firefox, etc.)
- Examples: Facebook, Gmail, Twitter

**2. Mobile App Frontend**
- Runs on phone (iOS, Android)
- Examples: Instagram app, Uber app

**3. Desktop App Frontend**
- Runs on computer
- Examples: Spotify, VS Code

**4. Streamlit (Your Project)**
- Python-based web framework
- Creates web pages using only Python (no HTML/CSS/JavaScript needed!)
- Perfect for data apps and dashboards

### Streamlit vs Traditional Web Development

**Traditional Web Development:**
```html
<!-- HTML -->
<div id="chat">
  <input type="text" id="message" />
  <button onclick="sendMessage()">Send</button>
</div>

<!-- CSS -->
<style>
  #chat { background: white; padding: 20px; }
</style>

<!-- JavaScript -->
<script>
  function sendMessage() {
    const msg = document.getElementById('message').value;
    fetch('/api/chat', {
      method: 'POST',
      body: JSON.stringify({message: msg})
    })
  }
</script>
```

**Streamlit (Python only!):**
```python
import streamlit as st

# Create text input
user_message = st.text_input("Ask a question")

# Create button
if st.button("Send"):
    # Call backend
    response = requests.post('/chat', json={'message': user_message})
    # Display result
    st.write(response.json()['answer'])
```

Much simpler!

### Streamlit in Your Project (streamlit_app.py)

**1. Page setup**
```python
st.title("📊 Azure DevOps Assistant")
st.markdown("Ask questions about your data")
```

**2. Chat input**
```python
user_message = st.chat_input("Ask about your Azure DevOps data...")
```

**3. Display messages**
```python
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
```

**4. Call backend**
```python
response = requests.post(
    "http://localhost:8000/chat",
    json={"user_message": user_message}
)
```

### Why Use Streamlit?
- **Fast development** - Build UIs in minutes, not days
- **Python only** - No need to learn HTML/CSS/JavaScript
- **Great for data** - Built-in support for charts, tables, dataframes
- **Interactive** - Easy to add sliders, buttons, inputs
- **Free hosting** - Can deploy to Streamlit Cloud for free

---

## HOW DOES FRONTEND TALK TO BACKEND?

### Simple Definition
Frontend and backend communicate by sending **HTTP requests** and **HTTP responses** over the internet (or locally).

### Phone Call Analogy
1. **You dial** a phone number (Frontend makes a request to a URL)
2. **Phone rings** at the other end (Backend receives the request)
3. **Person answers** "Hello, what can I help you with?" (Backend processes request)
4. **You say** "What's the weather today?" (Request contains data)
5. **They reply** "It's sunny, 75°F" (Backend sends response)
6. **You hear** the answer (Frontend receives and displays response)

### The Communication Flow

```
┌─────────────────┐                        ┌─────────────────┐
│    FRONTEND     │                        │     BACKEND     │
│   (Streamlit)   │                        │    (FastAPI)    │
│                 │                        │                 │
│  localhost:8501 │                        │  localhost:8000 │
└────────┬────────┘                        └────────┬────────┘
         │                                          │
         │  1. HTTP POST Request                   │
         │  URL: http://localhost:8000/chat        │
         │  Body: {"user_message": "Show bugs"}    │
         ├────────────────────────────────────────→│
         │                                          │
         │                                          │ 2. Process
         │                                          │    - Validate
         │                                          │    - Call AI
         │                                          │    - Query ADO
         │                                          │    - Format
         │                                          │
         │  3. HTTP Response                        │
         │  Body: {"answer": "Here are 3 bugs..."} │
         │←────────────────────────────────────────┤
         │                                          │
         │ 4. Display answer                        │
         │                                          │
```

### What Gets Sent?

**REQUEST (Frontend → Backend)**
```http
POST http://localhost:8000/chat
Content-Type: application/json

{
  "user_message": "Show me bugs in Sprint 5",
  "ado_base": "https://dev.azure.com/myorg",
  "ado_pat": "secret-token",
  "ado_project": "MyProject"
}
```

**RESPONSE (Backend → Frontend)**
```http
HTTP/1.1 200 OK
Content-Type: application/json

{
  "answer": "**Bugs in Sprint 5**\n\n| id | title | state |\n|---|---|---|\n..."
}
```

### Code Examples

**Frontend Code (Streamlit):**
```python
import requests

# When user types a question
user_message = st.chat_input("Ask a question...")

if user_message:
    # Send request to backend
    response = requests.post(
        "http://localhost:8000/chat",  # Backend URL
        json={                          # Data to send
            "user_message": user_message,
            "ado_base": ado_base,
            "ado_pat": ado_pat
        },
        timeout=120  # Wait up to 2 minutes
    )

    # Get response
    data = response.json()
    answer = data["answer"]

    # Display it
    st.markdown(answer)
```

**Backend Code (FastAPI):**
```python
from fastapi import FastAPI

app = FastAPI()

@app.post("/chat")
async def chat(req: ChatRequest):
    # Receive request (FastAPI does this automatically)
    question = req.user_message

    # Process the question
    answer = process_question(question)

    # Send response (FastAPI converts this to JSON automatically)
    return {"answer": answer}
```

### Why This Separation?

**Benefits:**
1. **Security** - Sensitive credentials stay on the backend
2. **Performance** - Heavy processing on powerful servers
3. **Flexibility** - Can change frontend or backend independently
4. **Multiple frontends** - One backend can serve web, mobile, desktop apps

**Example:**
```
                        ┌──────────────┐
                        │   Backend    │
                        │   (FastAPI)  │
                        └───────┬──────┘
                                │
                ┌───────────────┼───────────────┐
                │               │               │
        ┌───────▼──────┐ ┌─────▼──────┐ ┌─────▼──────┐
        │   Streamlit  │ │ Mobile App │ │ Slack Bot  │
        │  Web Frontend│ │  Frontend  │ │  Frontend  │
        └──────────────┘ └────────────┘ └────────────┘

All three frontends talk to the same backend!
```

---

## WHAT IS HTTP?

### Simple Definition
**HTTP** (HyperText Transfer Protocol) is the language that web browsers and servers use to communicate.

### Letter Analogy
HTTP is like the postal system:
- **Envelope** = HTTP headers (who it's from, where it's going)
- **Letter content** = HTTP body (the actual message)
- **Address** = URL (where to send it)
- **Stamp/tracking** = HTTP method (GET, POST, etc.)

### HTTP Methods (Verbs)

**GET - Retrieve data**
```
Think: "Get me some information"
Example: Visit a website, view an image
No body content, parameters in URL
```

```http
GET http://localhost:8000/health
```

**POST - Send data**
```
Think: "Here's some data, do something with it"
Example: Submit a form, upload a file
Has body content with data
```

```http
POST http://localhost:8000/chat
Body: {"user_message": "Show bugs"}
```

**PUT - Update/replace data**
```
Think: "Replace this entire thing with new data"
Example: Update user profile
```

**PATCH - Partially update data**
```
Think: "Change just this one field"
Example: Change your email address
```

**DELETE - Remove data**
```
Think: "Delete this item"
Example: Delete a comment
```

### HTTP Request Structure

```http
POST /chat HTTP/1.1                          ← Request line (method, path, version)
Host: localhost:8000                         ← Headers start
Content-Type: application/json               ← What format the body is in
Authorization: Bearer abc123                 ← Authentication token
Content-Length: 85                           ← How long the body is
                                             ← Blank line separates headers from body
{                                            ← Body starts
  "user_message": "Show me bugs",
  "ado_base": "https://dev.azure.com/org"
}
```

**Parts:**
1. **Request line**: Method + Path + HTTP version
2. **Headers**: Metadata about the request
3. **Blank line**: Separates headers from body
4. **Body**: The actual data being sent (for POST/PUT)

### HTTP Response Structure

```http
HTTP/1.1 200 OK                              ← Status line (version, status code, status text)
Content-Type: application/json               ← Headers start
Content-Length: 156
Date: Wed, 15 Jan 2025 10:30:00 GMT
                                             ← Blank line
{                                            ← Body starts
  "answer": "Here are 3 bugs in Sprint 5..."
}
```

**Parts:**
1. **Status line**: HTTP version + Status code + Status message
2. **Headers**: Metadata about the response
3. **Blank line**: Separates headers from body
4. **Body**: The actual data being returned

### HTTP Status Codes

**2xx Success**
- `200 OK` - Request succeeded
- `201 Created` - New resource created
- `204 No Content` - Success but no data to return

**3xx Redirection**
- `301 Moved Permanently` - Resource moved to new URL
- `302 Found` - Temporary redirect

**4xx Client Error**
- `400 Bad Request` - Invalid request format
- `401 Unauthorized` - Need to authenticate
- `403 Forbidden` - Authenticated but not allowed
- `404 Not Found` - Resource doesn't exist
- `422 Unprocessable Entity` - Validation error (FastAPI uses this)

**5xx Server Error**
- `500 Internal Server Error` - Something broke on the server
- `502 Bad Gateway` - Server got invalid response from upstream
- `503 Service Unavailable` - Server temporarily down

### In Your Project

**Health check (GET):**
```python
@app.get("/health")
def health():
    return {"ok": True}

# Request:
# GET http://localhost:8000/health

# Response:
# 200 OK
# {"ok": true}
```

**Chat endpoint (POST):**
```python
@app.post("/chat")
async def chat(req: ChatRequest):
    answer = process(req.user_message)
    return {"answer": answer}

# Request:
# POST http://localhost:8000/chat
# {"user_message": "Show bugs"}

# Response:
# 200 OK
# {"answer": "Here are 3 bugs..."}
```

---

## WHAT ARE REQUESTS AND RESPONSES?

### Simple Definition
- **Request**: When you ask for something or send data
- **Response**: When you get an answer back

Like asking a question and getting an answer!

### Real-Life Analogy
**Ordering pizza:**
```
YOU (Request): "I'd like a large pepperoni pizza delivered to 123 Main St"
PIZZA PLACE (Response): "Your pizza will arrive in 30 minutes. Order #456."
```

**In software:**
```
FRONTEND (Request): "Show me bugs in Sprint 5"
BACKEND (Response): "Here are 3 bugs: Bug #123, Bug #456, Bug #789"
```

### Request Components

**1. URL (Where to send it)**
```
http://localhost:8000/chat
│      │         │    │
│      │         │    └── Path (which endpoint)
│      │         └─────── Port (which service on that computer)
│      └───────────────── Host (which computer)
└──────────────────────── Protocol (how to communicate)
```

**2. Method (What kind of request)**
```
GET    - "Give me data"
POST   - "Here's some data to process"
PUT    - "Replace this data"
DELETE - "Remove this data"
```

**3. Headers (Metadata)**
```
Content-Type: application/json       ← "I'm sending JSON"
Authorization: Bearer abc123         ← "Here's my authentication"
Accept: application/json             ← "I want JSON back"
```

**4. Body (The data)**
```json
{
  "user_message": "Show me bugs",
  "ado_project": "MyProject"
}
```

### Response Components

**1. Status Code (Did it work?)**
```
200 - Success!
400 - You sent bad data
401 - You need to log in
404 - Not found
500 - Server error
```

**2. Headers (Metadata about the response)**
```
Content-Type: application/json
Content-Length: 256
Date: Wed, 15 Jan 2025 10:30:00 GMT
```

**3. Body (The answer)**
```json
{
  "answer": "Here are 3 bugs in Sprint 5..."
}
```

### Request/Response Cycle in Your Project

**Step 1: User types question**
```python
# In Streamlit
user_message = "Show me bugs in Sprint 5"
```

**Step 2: Frontend sends request**
```python
response = requests.post(
    "http://localhost:8000/chat",
    json={"user_message": user_message},
    timeout=120
)
```

**Step 3: Backend receives request**
```python
# In FastAPI main.py
@app.post("/chat")
async def chat(req: ChatRequest):
    # req.user_message = "Show me bugs in Sprint 5"
```

**Step 4: Backend processes**
```python
    # Call AI, execute tools, format data
    answer = process_question(req.user_message)
```

**Step 5: Backend sends response**
```python
    return {"answer": answer}
    # FastAPI automatically converts this to JSON response
```

**Step 6: Frontend receives response**
```python
data = response.json()
answer = data["answer"]
```

**Step 7: Frontend displays answer**
```python
st.markdown(answer)
```

### Common Request/Response Patterns

**Pattern 1: Simple GET request**
```python
# Request
response = requests.get("http://localhost:8000/health")

# Response
{"ok": True}
```

**Pattern 2: POST with data**
```python
# Request
response = requests.post(
    "http://localhost:8000/chat",
    json={"user_message": "Show bugs"}
)

# Response
{"answer": "Here are 3 bugs..."}
```

**Pattern 3: POST with headers**
```python
# Request
response = requests.post(
    "http://localhost:8000/chat",
    headers={"Authorization": "Bearer token123"},
    json={"user_message": "Show bugs"}
)

# Response
{"answer": "Here are 3 bugs..."}
```

**Pattern 4: Error response**
```python
# Request
response = requests.post(
    "http://localhost:8000/chat",
    json={"wrong_field": "test"}  # Missing required field
)

# Response (422 status code)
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

---

## WHAT IS JSON?

### Simple Definition
**JSON** (JavaScript Object Notation) is a simple text format for storing and exchanging data. It's easy for both humans and computers to read.

### Dictionary Analogy
JSON is like a dictionary:
- **Keys** (words) on the left
- **Values** (definitions) on the right
- Organized in a predictable structure

### JSON Syntax

**Basic Structure:**
```json
{
  "key": "value",
  "another_key": 123,
  "yes_or_no": true
}
```

**Data Types in JSON:**

**1. Strings (text)**
```json
{
  "name": "John Doe",
  "email": "john@example.com"
}
```

**2. Numbers**
```json
{
  "age": 30,
  "price": 19.99,
  "quantity": 5
}
```

**3. Booleans (true/false)**
```json
{
  "is_active": true,
  "is_admin": false
}
```

**4. Null (empty/nothing)**
```json
{
  "middle_name": null
}
```

**5. Arrays (lists)**
```json
{
  "tags": ["bug", "urgent", "frontend"],
  "ids": [123, 456, 789]
}
```

**6. Objects (nested dictionaries)**
```json
{
  "user": {
    "name": "John",
    "age": 30,
    "email": "john@example.com"
  }
}
```

**7. Arrays of objects**
```json
{
  "bugs": [
    {
      "id": 123,
      "title": "Login broken",
      "priority": 1
    },
    {
      "id": 456,
      "title": "Button missing",
      "priority": 2
    }
  ]
}
```

### JSON in Your Project

**Request to your backend:**
```json
{
  "user_message": "Show me bugs in Sprint 5",
  "ado_base": "https://dev.azure.com/myorg",
  "ado_pat": "secret-token",
  "ado_project": "MyProject"
}
```

**Response from your backend:**
```json
{
  "answer": "**Bugs in Sprint 5**\n\n| id | title | state |\n..."
}
```

**Response from Azure DevOps API:**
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
          "displayName": "John Doe",
          "uniqueName": "john@company.com"
        }
      }
    }
  ]
}
```

### Working with JSON in Python

**1. Converting Python to JSON (serialization)**
```python
import json

# Python dictionary
data = {
    "name": "John",
    "age": 30,
    "tags": ["developer", "python"]
}

# Convert to JSON string
json_string = json.dumps(data)
# Result: '{"name": "John", "age": 30, "tags": ["developer", "python"]}'

# Convert to JSON with nice formatting
json_pretty = json.dumps(data, indent=2)
# Result:
# {
#   "name": "John",
#   "age": 30,
#   "tags": [
#     "developer",
#     "python"
#   ]
# }
```

**2. Converting JSON to Python (deserialization)**
```python
# JSON string
json_string = '{"name": "John", "age": 30}'

# Convert to Python dictionary
data = json.loads(json_string)
# Result: {"name": "John", "age": 30}

# Access values
print(data["name"])  # "John"
print(data["age"])   # 30
```

**3. Reading/writing JSON files**
```python
# Write to file
with open("data.json", "w") as f:
    json.dump(data, f, indent=2)

# Read from file
with open("data.json", "r") as f:
    data = json.load(f)
```

**4. In HTTP requests (using requests library)**
```python
import requests

# Python dict automatically converted to JSON
response = requests.post(
    "http://localhost:8000/chat",
    json={"user_message": "Show bugs"}  # ← Automatically becomes JSON
)

# JSON response automatically converted to Python dict
data = response.json()  # ← Python dictionary
answer = data["answer"]
```

### Python vs JSON

| Python | JSON | Example |
|--------|------|---------|
| Dictionary `{}` | Object `{}` | `{"name": "John"}` |
| List `[]` | Array `[]` | `[1, 2, 3]` |
| String `""` or `''` | String `""` only | `"hello"` |
| `True`/`False` | `true`/`false` | `true` (lowercase!) |
| `None` | `null` | `null` |
| Tuple `()` | No equivalent | Convert to array |
| Set `{}` | No equivalent | Convert to array |

**Important differences:**
```python
# Python
{
    "name": "John",
    "active": True,      # ← Capital T
    "middle": None       # ← Capital N
}

# JSON
{
  "name": "John",
  "active": true,        // ← Lowercase t
  "middle": null         // ← Lowercase n
}
```

### Why JSON?

**1. Human-readable**
```json
{"name": "John", "age": 30}  // Easy to read and understand
```

vs XML (older format):
```xml
<person>
  <name>John</name>
  <age>30</age>
</person>
```

**2. Lightweight**
- Less data to send over the network
- Faster parsing

**3. Universal**
- Every programming language can work with JSON
- Standard format for web APIs

**4. Easy to work with**
```python
# Access nested data easily
data = {
    "user": {
        "name": "John",
        "contact": {
            "email": "john@example.com"
        }
    }
}

email = data["user"]["contact"]["email"]
# "john@example.com"
```

---

## WHAT IS ASYNCHRONOUS PROGRAMMING?

### Simple Definition
**Asynchronous programming** (async) is when your code can start a task and continue doing other things while waiting for that task to finish, instead of blocking and doing nothing.

### Real-Life Analogies

**ANALOGY 1: Making Breakfast**

**Synchronous (blocking) approach:**
```
1. Put bread in toaster
2. STAND THERE STARING at toaster for 3 minutes
3. Bread pops up
4. Boil water for coffee
5. STAND THERE STARING at kettle for 5 minutes
6. Water boils
Total time: 8 minutes
```

**Asynchronous (non-blocking) approach:**
```
1. Put bread in toaster (start task)
2. Start boiling water (start another task)
3. While both are running, set the table
4. Bread pops up → butter it
5. Water boils → make coffee
Total time: 5 minutes (everything happens in parallel!)
```

**ANALOGY 2: Restaurant**

**Synchronous restaurant:**
```
Chef takes order #1
Chef makes dish #1 completely
Chef serves dish #1
Chef takes order #2
Chef makes dish #2
...
Only 1 customer can be served at a time!
```

**Asynchronous restaurant:**
```
Chef takes order #1 → starts cooking
Chef takes order #2 → starts cooking
Chef takes order #3 → starts cooking
While all dishes cook, chef preps ingredients
Dish #1 done → serve it
Dish #2 done → serve it
Dish #3 done → serve it
Many customers served simultaneously!
```

### Why Asynchronous Programming Matters

**Without async (synchronous):**
```python
# This blocks the entire program!
response1 = requests.get("https://api1.com")  # Wait 2 seconds
response2 = requests.get("https://api2.com")  # Wait 2 seconds
response3 = requests.get("https://api3.com")  # Wait 2 seconds
# Total time: 6 seconds
# Server can handle only 1 request at a time!
```

**With async:**
```python
# These run in parallel!
response1 = await http.get("https://api1.com")  # Start it
response2 = await http.get("https://api2.com")  # Start it
response3 = await http.get("https://api3.com")  # Start it
# Total time: 2 seconds (all run simultaneously)
# Server can handle multiple requests at once!
```

### Async/Await in Python

**Keywords:**

**1. `async def` - Defines an async function**
```python
async def get_bugs():
    # This is an async function
    # It can pause and resume
    result = await ado.wiql(query)
    return result
```

**2. `await` - Wait for an async operation**
```python
# Start the operation and wait for it
result = await some_async_function()

# While waiting, other code can run!
```

### Code Examples

**Synchronous (blocking) code:**
```python
import requests
import time

def get_work_items():
    # Call API - BLOCKS for 2 seconds
    response = requests.get("https://dev.azure.com/...")

    # Nothing else can happen during those 2 seconds!
    # Server is frozen, waiting

    return response.json()

# If 10 users call this at once, they queue up:
# User 1: 0-2 seconds
# User 2: 2-4 seconds
# User 3: 4-6 seconds
# ...
# Total time for 10 users: 20 seconds
```

**Asynchronous (non-blocking) code:**
```python
import httpx
import asyncio

async def get_work_items():
    async with httpx.AsyncClient() as client:
        # Start the request but DON'T block
        response = await client.get("https://dev.azure.com/...")

        # While waiting, server can handle other requests!

        return response.json()

# If 10 users call this at once, they all run in parallel:
# All 10 users: 0-2 seconds
# Total time for 10 users: 2 seconds!
```

### In Your Project

**1. Async endpoint (main.py)**
```python
@app.post("/chat")
async def chat(req: ChatRequest):  # ← async function
    # Can handle multiple users at once
    answer = await process_question(req.user_message)  # ← await
    return {"answer": answer}
```

**2. Async tool execution (tool_handlers.py)**
```python
async def list_work_items(...):  # ← async function
    ado = ADOClient()

    # These are I/O operations (network calls)
    # While waiting for Azure DevOps, server can handle other requests
    ids = await ado.wiql(project, wiql)  # ← await
    items = await ado.get_workitems(ids, fields)  # ← await

    return items
```

**3. Async HTTP calls (ado_client.py)**
```python
async def wiql(self, project, query):
    async with httpx.AsyncClient() as http:  # ← async context manager
        # Make HTTP request without blocking
        response = await http.post(url, json=body)  # ← await

        return response.json()
```

### When to Use Async

**✅ Good for async:**
- **Network requests** (HTTP calls, database queries)
- **File I/O** (reading/writing large files)
- **Waiting for external services** (APIs, message queues)

**❌ Not needed for async:**
- **CPU-intensive tasks** (calculations, data processing)
- **Simple, fast operations** (variable assignment, math)

**Example:**
```python
async def process_question(question):
    # ✅ Good: Waiting for external API
    ai_response = await openai.chat.completions.create(...)

    # ✅ Good: Waiting for Azure DevOps
    items = await ado.get_workitems(ids, fields)

    # ❌ Don't need async: Just processing data
    formatted = format_table(items)  # Normal function, not async

    return formatted
```

### Async Benefits in Your Project

**1. Handle multiple users simultaneously**
```
User 1 asks: "Show bugs" → Request to Azure DevOps → Waiting...
User 2 asks: "Show velocity" → Request to Azure DevOps → Waiting...
User 3 asks: "Show blockers" → Request to Azure DevOps → Waiting...

All three requests happen in parallel!
Server doesn't freeze while waiting for Azure DevOps.
```

**2. Better performance**
```
Without async:
- User 1: 0-3 seconds (server busy)
- User 2: 3-6 seconds (waiting for server)
- User 3: 6-9 seconds (waiting for server)
Total: 9 seconds for 3 users

With async:
- User 1: 0-3 seconds (server handles request)
- User 2: 0-3 seconds (server handles request in parallel)
- User 3: 0-3 seconds (server handles request in parallel)
Total: 3 seconds for 3 users!
```

**3. Efficient resource usage**
```
CPU → Processes data
         ↓
Network → Waits for API
         ↓
CPU → Formats response

With async, while waiting for network, CPU can handle other requests!
```

### Common Async Patterns

**Pattern 1: Single await**
```python
async def get_data():
    result = await api_call()
    return result
```

**Pattern 2: Sequential awaits**
```python
async def get_multiple():
    # These happen one after another
    result1 = await api_call_1()
    result2 = await api_call_2()
    return result1, result2
```

**Pattern 3: Parallel awaits**
```python
async def get_parallel():
    # Start all tasks at once
    task1 = api_call_1()
    task2 = api_call_2()
    task3 = api_call_3()

    # Wait for all to complete
    result1 = await task1
    result2 = await task2
    result3 = await task3

    return result1, result2, result3

# Or using asyncio.gather:
async def get_parallel_v2():
    results = await asyncio.gather(
        api_call_1(),
        api_call_2(),
        api_call_3()
    )
    return results
```

**Pattern 4: Async context managers**
```python
async def fetch_data():
    async with httpx.AsyncClient() as client:
        # Client automatically closes when done
        response = await client.get(url)
        return response.json()
```

---

## WHAT IS AZURE DEVOPS?

### Simple Definition
**Azure DevOps** (ADO) is a suite of tools from Microsoft that helps software teams plan, build, and ship software. Think of it as a project management system specifically designed for software development.

### Office Analogy
Azure DevOps is like a digital project management office:
- **Whiteboard** = Boards (visualize work items)
- **Filing cabinets** = Repositories (store code)
- **Project plans** = Backlogs (track tasks)
- **Status meetings** = Dashboards (see progress)
- **Time tracking** = Work item tracking

### What Azure DevOps Includes

**1. Boards** - Project management
- Track work items (tasks, bugs, features)
- Organize into sprints (2-week work periods)
- Assign work to team members
- Track progress

**2. Repos** - Source control
- Store and version control code (like Git)

**3. Pipelines** - CI/CD
- Automatically build and deploy code

**4. Test Plans** - Testing
- Organize test cases
- Track test results

**5. Artifacts** - Package management
- Store libraries and packages

### Key Concepts

**1. Organization**
```
Your company's top-level container
Example: "contoso" in https://dev.azure.com/contoso
```

**2. Project**
```
A collection of work for a specific product/initiative
Example: "Chatbot", "Mobile App", "Website Redesign"
```

**3. Team**
```
A group of people working together
Example: "Payments Team", "Mobile Team", "Backend Team"
```

**4. Area Path**
```
Organizational hierarchy (usually maps to teams)
Example: "Chatbot\Payments", "Chatbot\Mobile"
```

**5. Iteration Path / Sprint**
```
Time-boxed periods (usually 2 weeks)
Example: "Release 1\Sprint 1", "Release 1\Sprint 2"
Organized as: Project\Release\Sprint
```

### Hierarchy Structure

```
Organization: Contoso
│
├── Project: Chatbot
│   │
│   ├── Area Paths (Teams):
│   │   ├── Chatbot\Payments
│   │   ├── Chatbot\Mobile
│   │   └── Chatbot\Backend
│   │
│   ├── Iteration Paths (Sprints):
│   │   ├── Chatbot\Release 1
│   │   │   ├── Sprint 1 (Jan 1-14)
│   │   │   ├── Sprint 2 (Jan 15-28)
│   │   │   └── Sprint 3 (Jan 29-Feb 11)
│   │   └── Chatbot\Release 2
│   │       └── ...
│   │
│   └── Work Items:
│       ├── Epic #100: Payment System
│       │   ├── Feature #101: Credit Card Payment
│       │   │   ├── Story #102: Add payment form
│       │   │   │   ├── Task #103: Design form
│       │   │   │   └── Task #104: Implement validation
│       │   │   └── Story #105: Process payment
│       │   └── Feature #106: Refund System
│       └── Bug #107: Login broken
│
└── Project: Mobile App
    └── ...
```

### Work Item Types

Different Azure DevOps process templates have different work item types:

**Agile Process:**
- Epic → Feature → User Story → Task

**Scrum Process:**
- Epic → Feature → Product Backlog Item (PBI) → Task

**Basic Process:**
- Epic → Issue → Task

**CMMI Process:**
- Epic → Feature → Requirement → Task

### Work Item States

Work items move through states as work progresses:

**Basic/Agile:**
```
To Do → Doing → Done
```

**Expanded:**
```
New → Active/In Progress → Resolved → Closed
```

**With QA:**
```
To Do → Doing → Code Review → QA → Done
```

### Azure DevOps API

Your project uses the **Azure DevOps REST API** to get data:

**Base URL structure:**
```
https://dev.azure.com/{organization}/{project}/_apis/{area}/{resource}?api-version=7.0
```

**Examples:**

**1. Get work items:**
```
POST https://dev.azure.com/contoso/Chatbot/_apis/wit/workitemsbatch?api-version=7.0
Body: {"ids": [123, 456], "fields": ["System.Title", "System.State"]}
```

**2. Run a query (WIQL):**
```
POST https://dev.azure.com/contoso/Chatbot/_apis/wit/wiql?api-version=7.0
Body: {"query": "SELECT [System.Id] FROM WorkItems WHERE [System.State] = 'Doing'"}
```

**3. List teams:**
```
GET https://dev.azure.com/contoso/_apis/projects/Chatbot/teams?api-version=7.1
```

**4. Get iterations:**
```
GET https://dev.azure.com/contoso/Chatbot/_apis/wit/classificationnodes/iterations?api-version=7.0
```

### Authentication

**Personal Access Token (PAT):**
- Like a password for API access
- Created in Azure DevOps settings
- Has specific permissions (read work items, write code, etc.)
- Encoded in Base64 for API calls

```python
# Create auth header
token = f":{pat}"  # Colon + PAT
encoded = base64.b64encode(token.encode()).decode()
headers = {"Authorization": f"Basic {encoded}"}
```

### In Your Project

**Environment variables:**
```python
ADO_BASE = "https://dev.azure.com/yourorg"
ADO_PROJECT = "Chatbot"
ADO_PAT = "your-secret-token"
```

**Common operations:**

**1. Query for bugs:**
```python
wiql = """
SELECT [System.Id] FROM WorkItems
WHERE [System.TeamProject] = @project
  AND [System.WorkItemType] = 'Bug'
  AND [System.State] = 'Doing'
"""
ids = await ado.wiql(project, wiql)
```

**2. Get work item details:**
```python
items = await ado.get_workitems(
    ids=[123, 456],
    fields=["System.Title", "System.State", "System.AssignedTo"]
)
```

**3. Resolve iteration:**
```python
# Convert "Sprint 5" to "Chatbot\Release 1\Sprint 5"
full_path = await _resolve_iteration("Sprint 5")
```

---

## WHAT IS A WORK ITEM?

### Simple Definition
A **work item** is a database record in Azure DevOps that represents a piece of work to be done. It's like a task card or sticky note, but digital and with lots of metadata.

### Index Card Analogy
Imagine a physical index card on a kanban board:
- **Front**: Title, description
- **Back**: Who's doing it, when it's due, priority
- **Position on board**: Status (To Do, Doing, Done)
- **Color**: Type (blue=task, red=bug, yellow=story)

A work item is the digital version of this!

### Work Item Hierarchy

Work items are organized in a hierarchy from big to small:

```
Epic                    (Months of work)
  │
  ├─ Feature           (Weeks of work)
  │    │
  │    ├─ User Story   (Days of work)
  │    │    │
  │    │    ├─ Task   (Hours of work)
  │    │    ├─ Task
  │    │    └─ Task
  │    │
  │    └─ User Story
  │         └─ Task
  │
  └─ Feature
       └─ ...

Bug (Standalone - can be anywhere)
```

**Real example:**

```
Epic #100: "Build Payment System"
  │
  ├─ Feature #101: "Credit Card Payments"
  │    │
  │    ├─ Story #102: "Add payment form UI"
  │    │    ├─ Task #103: "Design form layout"
  │    │    ├─ Task #104: "Implement validation"
  │    │    └─ Task #105: "Add error handling"
  │    │
  │    └─ Story #106: "Process credit card"
  │         ├─ Task #107: "Integrate with Stripe"
  │         └─ Task #108: "Handle payment errors"
  │
  └─ Feature #109: "Refund System"
       └─ ...

Bug #200: "Login page crashes on mobile" (standalone)
```

### Work Item Types Explained

**1. EPIC**
- **Size**: Very large (months)
- **Example**: "Build mobile app", "Implement payment system"
- **Contains**: Multiple features
- **Estimated in**: Not usually estimated directly

**2. FEATURE**
- **Size**: Large (weeks)
- **Example**: "Credit card payments", "User profile page"
- **Contains**: Multiple user stories
- **Estimated in**: Story points or effort

**3. USER STORY / ISSUE**
- **Size**: Medium (days)
- **Example**: "As a user, I can reset my password"
- **Contains**: Multiple tasks
- **Estimated in**: Story points (1, 2, 3, 5, 8, 13)
- **Note**: "Issue" in Basic process = "User Story" in Agile process

**4. TASK**
- **Size**: Small (hours)
- **Example**: "Write unit test for login function"
- **Contains**: Nothing (smallest unit)
- **Estimated in**: Hours or remaining work

**5. BUG**
- **Size**: Varies
- **Example**: "Login page crashes on mobile devices"
- **Special**: Can exist at any level (not strictly hierarchical)
- **Has**: Priority, severity, reproduction steps

### Work Item Fields

Every work item has fields (properties):

**System Fields (built-in):**

```python
{
    "System.Id": 123,                    # Unique number
    "System.Title": "Fix login bug",     # Short description
    "System.WorkItemType": "Bug",        # Type
    "System.State": "Doing",             # Current status
    "System.Reason": "Work started",     # Why in this state
    "System.AssignedTo": {               # Who's working on it
        "displayName": "John Doe",
        "uniqueName": "john@contoso.com"
    },
    "System.CreatedDate": "2024-01-01",  # When created
    "System.ChangedDate": "2024-01-15",  # Last modified
    "System.AreaPath": "Chatbot\\Payments",      # Team
    "System.IterationPath": "Chatbot\\Sprint 5", # Sprint
    "System.Tags": "security; urgent",   # Tags
    "System.Description": "<div>...</div>",  # Long description (HTML)
    "System.Parent": 100,                # Parent work item ID
}
```

**Microsoft Fields (process-specific):**

```python
{
    "Microsoft.VSTS.Common.Priority": 1,           # 1=highest, 4=lowest
    "Microsoft.VSTS.Common.Severity": "1 - Critical",
    "Microsoft.VSTS.Scheduling.StoryPoints": 5.0,  # Estimate
    "Microsoft.VSTS.Scheduling.RemainingWork": 8,  # Hours left
    "Microsoft.VSTS.Scheduling.OriginalEstimate": 16,
    "Microsoft.VSTS.Common.AcceptanceCriteria": "...",
}
```

**Custom Fields (your organization):**

```python
{
    "Custom.AcceptanceCriteria": "Login should work on mobile",
    "Custom.BusinessValue": "High",
    "Custom.Department": "Engineering"
}
```

### Work Item States

States represent where the work is in the workflow:

**Common states:**

**To Do / New**
```
Work hasn't started yet
Nobody assigned, or assigned but not begun
```

**Doing / In Progress / Active**
```
Work is currently happening
Someone is actively working on it
```

**Done / Closed / Resolved**
```
Work is complete
Verified and ready to ship
```

**Additional states (if using advanced workflows):**

**Code Review**
```
Code written, waiting for review
```

**QA / Testing**
```
Development done, being tested
```

**Blocked**
```
Can't proceed due to dependency or issue
```

### Work Item Relationships

Work items can be linked to each other:

**1. Parent-Child (Hierarchy)**
```
Epic
  └─ Feature (child of Epic)
      └─ Story (child of Feature)
          └─ Task (child of Story)
```

**2. Related**
```
Story #123 ←→ Bug #456
(This bug is related to implementing this story)
```

**3. Dependency (Predecessor/Successor)**
```
Story #123 → Story #456
(Story 456 depends on Story 123 being done first)
```

**4. Duplicate**
```
Bug #123 ←→ Bug #456
(These are the same bug reported twice)
```

### In Your Project

**1. Fetching work items:**
```python
# Step 1: Query for IDs
wiql = """
SELECT [System.Id] FROM WorkItems
WHERE [System.WorkItemType] = 'Bug'
  AND [System.State] = 'Doing'
"""
ids = await ado.wiql(project, wiql)
# Returns: [123, 456, 789]

# Step 2: Get full details
items = await ado.get_workitems(
    ids=ids,
    fields=[
        "System.Id",
        "System.Title",
        "System.State",
        "System.AssignedTo",
        "Microsoft.VSTS.Common.Priority"
    ]
)
```

**2. Returned data structure:**
```python
{
    "count": 3,
    "value": [
        {
            "id": 123,
            "rev": 5,
            "fields": {
                "System.Id": 123,
                "System.Title": "Login page crashes",
                "System.State": "Doing",
                "System.AssignedTo": {
                    "displayName": "John Doe",
                    "uniqueName": "john@contoso.com"
                },
                "Microsoft.VSTS.Common.Priority": 1
            },
            "_links": {...}
        },
        ...
    ]
}
```

**3. Common queries in your project:**

**High-priority bugs:**
```python
async def recent_high_priority_bugs(days=7):
    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.WorkItemType] = 'Bug'
      AND [Microsoft.VSTS.Common.Priority] <= 2
      AND [System.CreatedDate] >= '{cutoff_date}'
    """
```

**Work assigned to someone:**
```python
async def assigned_work_items(assignee="John Doe"):
    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.AssignedTo] CONTAINS '{assignee}'
      AND [System.State] IN ('To Do', 'Doing')
    """
```

**Items in a sprint:**
```python
async def list_work_items(iteration="Sprint 5"):
    wiql = f"""
    SELECT [System.Id] FROM WorkItems
    WHERE [System.IterationPath] UNDER '{iteration_path}'
    """
```

---

## WHAT IS TOOL-CALLING AI?

### Simple Definition
**Tool-calling AI** (also called "function calling") is when an AI model can decide to use external tools/functions to get information or perform actions, instead of just generating text from its training knowledge.

### Librarian Analogy

**Traditional AI (Knowledge-based):**
```
You: "What's the weather in New York today?"
AI: "I don't have access to real-time weather data. When I was trained
     in 2023, New York typically has..."

Problem: AI only knows what it learned during training!
```

**Tool-calling AI:**
```
You: "What's the weather in New York today?"
AI: "Let me check the weather API for you..."
AI: [Calls weather_api("New York")]
API: {temp: 72, condition: "sunny"}
AI: "It's currently 72°F and sunny in New York."

Success: AI can get fresh, real-time data!
```

### How It Works

**Step-by-step process:**

**1. You give the AI a question + a list of available tools**
```python
Question: "Show me bugs in Sprint 5"

Tools: [
    {
        "name": "list_work_items",
        "description": "List work items with filters",
        "parameters": {
            "work_item_type": "Type: Bug, Task, Issue, etc.",
            "iteration": "Sprint/iteration name"
        }
    },
    {
        "name": "get_velocity",
        "description": "Get team velocity for a sprint",
        ...
    },
    # ... 50 more tools
]
```

**2. AI analyzes the question**
```
AI thinks:
- User wants "bugs" → work_item_type = "Bug"
- User wants "Sprint 5" → iteration = "Sprint 5"
- I should use "list_work_items" tool
```

**3. AI returns a tool call (not text!)**
```python
{
    "tool_calls": [{
        "id": "call_123",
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

**4. Your code executes the tool**
```python
# You run the function the AI requested
result = await list_work_items(
    work_item_type="Bug",
    iteration="Sprint 5"
)
# Returns: [{"id": 123, "title": "Login broken"}, ...]
```

**5. You send the result back to the AI**
```python
messages = [
    {"role": "user", "content": "Show me bugs in Sprint 5"},
    {"role": "assistant", "tool_calls": [...]},  # AI's decision
    {"role": "tool", "content": json.dumps(result)}  # Tool result
]

# Call AI again
final_answer = await openai.chat.completions.create(messages=messages)
```

**6. AI generates a natural language response**
```
"I found 3 bugs in Sprint 5:

1. Bug #123: Login page crashes
2. Bug #456: Button styling broken
3. Bug #789: Memory leak in payment flow"
```

### Why Tool-Calling AI is Powerful

**1. Access to real-time data**
```
Without tools: "I don't know your Azure DevOps data"
With tools: "Here are your current bugs..."
```

**2. Perform actions**
```
Without tools: Can only give advice
With tools: Can actually create tickets, send emails, update databases
```

**3. Natural language interface**
```
Without tools: Need to learn query syntax
With tools: Just ask in plain English
```

**4. Intelligent routing**
```
AI automatically picks the right tool for the question
No need for complex if/else logic
```

### Tool Definition Format

Tools are defined in a specific JSON schema that the AI understands:

```python
{
    "type": "function",
    "function": {
        "name": "recent_high_priority_bugs",  # Function name

        "description": """
        List high-priority bugs (Priority 1 or 2)
        created in the last N days.
        Use this when user asks about recent bugs,
        urgent bugs, or high-priority items.
        """,  # Helps AI decide when to use this

        "parameters": {
            "type": "object",
            "properties": {
                "days": {
                    "type": "integer",
                    "description": "Number of days to look back",
                    "default": 7
                },
                "team": {
                    "type": "string",
                    "description": "Optional team/area filter"
                }
            },
            "required": []  # All parameters are optional
        }
    }
}
```

### In Your Project

**1. Tools are defined in `tools_schema.py`:**
```python
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_work_items",
            "description": "List work items with filters...",
            "parameters": {...}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "velocity_by_team_for_iteration",
            "description": "Get velocity for teams in a sprint...",
            "parameters": {...}
        }
    },
    # ... 50+ more tools
]
```

**2. Tools are sent to OpenAI in `main.py`:**
```python
response = await openai.chat.completions.create(
    model="gpt-4",
    messages=[
        {"role": "system", "content": "You are an Azure DevOps assistant..."},
        {"role": "user", "content": user_question}
    ],
    tools=TOOLS,  # ← All 50+ tools sent here
    tool_choice="auto"  # Let AI pick which one(s) to use
)
```

**3. AI picks a tool:**
```python
tool_calls = response.choices[0].message.tool_calls

if tool_calls:
    for tool_call in tool_calls:
        name = tool_call.function.name
        args = json.loads(tool_call.function.arguments)

        # Execute the tool
        result = await execute_tool(name, args, ...)
```

**4. Tool is executed in `tool_dispatch.py`:**
```python
async def execute_tool(name, args, ...):
    if name == "list_work_items":
        return await list_work_items(**args)
    elif name == "velocity_by_team_for_iteration":
        return await velocity_by_team_for_iteration(**args)
    # ... 50+ more mappings
```

**5. Actual tool function in `tool_handlers.py`:**
```python
async def list_work_items(
    work_item_type=None,
    iteration=None,
    state=None,
    limit=50
):
    # Build query
    wiql = "SELECT [System.Id] FROM WorkItems WHERE ..."

    # Execute query
    ids = await ado.wiql(project, wiql)
    items = await ado.get_workitems(ids, fields)

    # Return data
    return {"items": items, "meta": {...}}
```

### Multiple Tool Calls

AI can call multiple tools in sequence:

```
User: "Show me bugs in Sprint 5 and the velocity for the Payments team"

AI thinks:
- Need to call TWO tools:
  1. list_work_items (for bugs)
  2. velocity_by_team_for_iteration (for velocity)

AI returns:
{
    "tool_calls": [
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
}

Your code executes both tools and sends both results back.

AI generates: "Here are 3 bugs in Sprint 5: ...
              The Payments team completed 25 story points in Sprint 5..."
```

### Tool-Calling Best Practices

**1. Clear descriptions**
```python
# ❌ Bad
"description": "Gets bugs"

# ✅ Good
"description": "List high-priority bugs (Priority 1-2) created in the last N days. Use this when user asks about recent bugs, urgent issues, or critical items."
```

**2. Descriptive parameter names**
```python
# ❌ Bad
"parameters": {
    "n": {"type": "integer"}  # What's n?
}

# ✅ Good
"parameters": {
    "days": {
        "type": "integer",
        "description": "Number of days to look back (default: 7)"
    }
}
```

**3. Include examples in descriptions**
```python
"description": """
Get velocity for teams in a sprint.

Example use cases:
- "What's the velocity for the Payments team?"
- "Show me sprint velocity by team"
- "How many points did each team complete in Sprint 5?"
"""
```

### Tool-Calling vs Traditional Approaches

**Traditional approach (hardcoded):**
```python
if "bugs" in question and "sprint" in question:
    sprint = extract_sprint_number(question)
    return get_bugs_in_sprint(sprint)
elif "velocity" in question:
    team = extract_team_name(question)
    return get_velocity(team)
# ... hundreds of if/else statements
```

**Tool-calling approach:**
```python
# Just send question + tools to AI
# AI figures out which tool to call
# Much more flexible!
response = await openai.chat.completions.create(
    messages=[{"role": "user", "content": question}],
    tools=TOOLS,
    tool_choice="auto"
)
```

**Benefits:**
- **Flexible**: Can handle variations ("bugs", "issues", "defects")
- **Intelligent**: AI understands intent, not just keywords
- **Maintainable**: Add new tools without complex routing logic
- **Natural**: Users ask questions naturally

---

## QUICK REFERENCE

### Key Terms Cheat Sheet

| Term | Simple Definition | Analogy |
|------|------------------|---------|
| **Backend** | Server-side code that processes requests | Restaurant kitchen |
| **Frontend** | User interface (what you see/interact with) | Restaurant dining room |
| **API** | Set of rules for software to communicate | Restaurant menu |
| **FastAPI** | Python framework for building APIs | Restaurant management system |
| **HTTP** | Protocol for web communication | Postal system |
| **Request** | Asking for something | Ordering food |
| **Response** | Getting an answer back | Receiving food |
| **JSON** | Text format for data | Organized dictionary |
| **Async** | Do multiple things at once | Multi-tasking chef |
| **Azure DevOps** | Project management for software teams | Digital project office |
| **Work Item** | A task/bug/feature in Azure DevOps | Digital index card |
| **Tool-calling AI** | AI that can use external tools | Librarian with database access |

### HTTP Status Codes

| Code | Meaning | When It Happens |
|------|---------|----------------|
| 200 | OK | Request succeeded |
| 400 | Bad Request | You sent invalid data |
| 401 | Unauthorized | Need to authenticate |
| 404 | Not Found | Resource doesn't exist |
| 422 | Validation Error | Data doesn't match expected format |
| 500 | Server Error | Something broke on server |

### Common Python Async Patterns

```python
# Define async function
async def my_function():
    result = await some_async_call()
    return result

# Call async function
result = await my_function()

# Multiple parallel calls
results = await asyncio.gather(
    call1(),
    call2(),
    call3()
)
```

### JSON Basics

```python
# Python to JSON
import json
data = {"name": "John", "age": 30}
json_string = json.dumps(data)

# JSON to Python
data = json.loads(json_string)

# HTTP requests with JSON
response = requests.post(url, json=data)
result = response.json()
```

### Azure DevOps Hierarchy

```
Organization
  └─ Project
      ├─ Teams (Area Paths)
      ├─ Sprints (Iteration Paths)
      └─ Work Items
          ├─ Epic
          │   └─ Feature
          │       └─ User Story / Issue
          │           └─ Task
          └─ Bug (standalone)
```

---

## NEXT STEPS

Now that you understand the fundamentals, you're ready to learn about:

**Part 2**: How Your Specific Project Works
- Architecture overview
- Data flow
- File structure
- How all the pieces fit together

**Part 3**: Detailed File Explanations
- What each file does
- Important functions
- How files connect

**Part 4**: End-to-End Flow
- Complete journey of a question
- Step-by-step code execution
- Visual diagrams

---

**Ready to continue? Let me know and I'll create Part 2!**
