# ADO Bot

## Overview
ADO Bot is a project that integrates a FastAPI application with a Streamlit chat interface, allowing users to interact with Azure DevOps services. The FastAPI application provides endpoints for checking the health of the service and listing projects, while the Streamlit app offers a user-friendly web interface for these functionalities.

## Project Structure
```
ado-bot
├── src
│   ├── main.py            # FastAPI application with endpoints for Azure DevOps
│   ├── streamlit_app.py   # Streamlit interface for interacting with the FastAPI app
│   └── types
│       └── index.py       # Custom types or data models (to be defined)
├── run_all.py             # Script to run both FastAPI and Streamlit simultaneously
├── requirements.txt        # Project dependencies
├── .env                    # Environment variables for configuration
└── README.md               # Project documentation
```

## Setup Instructions
1. **Clone the repository**:
   ```
   git clone <repository-url>
   cd ado-bot
   ```

2. **Create a virtual environment** (optional but recommended):
   ```
   python -m venv venv
   source venv/bin/activate  # On Windows use `venv\Scripts\activate`
   ```

3. **Install dependencies**:
   ```
   pip install -r requirements.txt
   ```

4. **Configure environment variables**:
   Create a `.env` file in the project root with the following content:
   ```
   ADO_BASE=<your_azure_devops_base_url>
   ADO_PAT=<your_personal_access_token>
   ```

## Running the Application
To run both the FastAPI server and the Streamlit app, execute the following command:
```
python run_all.py
```

## Usage
- Access the FastAPI application at `http://localhost:8000/health` to check the service status.
- Access the Streamlit app at `http://localhost:8501` to interact with the Azure DevOps endpoints through a chat interface.

## Contributing
Contributions are welcome! Please open an issue or submit a pull request for any enhancements or bug fixes.