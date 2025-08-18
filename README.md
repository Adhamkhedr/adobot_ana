# ADO ChatBot

A chatbot that connects to Azure DevOps (ADO) and answers natural language questions about your projects.  
Built with FastAPI and integrates GPT to perform function calling and query ADO data.

---

## Features

- Natural language queries (e.g., “Show me all blocked issues”)  
- Fetches data directly from Azure DevOps Boards  
- Uses FastAPI backend  
- Function calling for dynamic queries  
- Can be extended into a Streamlit UI  

---

## Tech Stack

- Python 3.10+  
- FastAPI  
- httpx (for ADO API calls)  
- dotenv (manage secrets like PAT, org URL)  
- OpenAI / Azure OpenAI (for GPT-based query understanding)  

---

## Project Structure
```
ado-bot/
│── main.py # FastAPI entrypoint
│── tool_handlers.py # Functions mapped to GPT tool calls
│── tools_schema.py # Schema for supported tools/endpoints
│── field_map.py # Maps ADO fields to readable labels
│── ado_client.py # Client wrapper for ADO API requests
│── requirements.txt # Dependencies
│── .gitignore # Git ignore rules
│── README.md # Project documentation
```


---

## Setup & Installation

Clone the repo:
```
git clone https://github.com/<your-username>/ADO-ChatBot.git
cd ADO-ChatBot
Create a virtual environment & install dependencies:


python -m venv venv
source venv/bin/activate   # on macOS/Linux
venv\Scripts\activate      # on Windows
pip install -r requirements.txt
Create a .env file:


ADO_BASE=https://dev.azure.com/<your-org>
ADO_PAT=<your-personal-access-token>
Run the FastAPI server:


uvicorn main:app --reload
Usage
Start the API at:
http://localhost:8000/docs

Ask natural language questions using the API.
```
---

##  Sample Questions to Try
### Velocity & Progress
- What is the current velocity in Sprint 1 for each team?
- What is the current velocity in Sprint 2 for each team?
- Show me the velocity trend across sprints
- How many story points have been completed vs committed for Sprint 1?

### Sprint & Feature Status
- What is the current status of Sprint 1?
- What is the current status of Sprint 2?
- When is feature *Integrate PayPal SDK* expected to be completed?

### Issues & Assignments
- Show me all blocked issues
- Show me all issues tagged **UI**
- Who is assigned to the issues tagged **backend**?
- How many work items are assigned to **Adhamkhedr** in Sprint 1?

### Priorities
- What are the high priority stories?
- Are there any unassigned high-priority stories?

```
---
##  Next Steps
- Add a Streamlit frontend for interactive UI  
- Integrate more ADO endpoints (commits, pipelines, etc.)  
- Deploy on Azure App Service / Docker  

---

##  Contributors
- **Adham Khedr** — Developer, integration  
- **Mentor:** Bassel Mahrousseh 
