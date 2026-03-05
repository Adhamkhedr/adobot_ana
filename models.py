# models.py
from pydantic import BaseModel
from typing import Optional, Any, Dict, Union, List  # <-- Add List

# ----------- Chat endpoint DTOs -----------

class ChatRequest(BaseModel):
    """
    Request body for /chat
    """
    user_message: str
    ado_base: Optional[str] = None
    ado_pat: Optional[str] = None
    ado_project: Optional[str] = None


class ChatResponse(BaseModel):
    """
    Response body for /chat
    """
    answer: str


# ----------- Health/Projects DTOs (optional) -----------

class HealthResponse(BaseModel):
    ok: bool = True


class Project(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    state: Optional[str] = None


class ProjectsResponse(BaseModel):
    count: int
    value: List[Project]  # <-- Changed


# ----------- Tool execution result DTO (optional) -----------

class ToolResult(BaseModel):
    """
    Standard schema for tool responses (e.g. WIQL queries).
    Keeps structure consistent for debugging/logging.
    """
    success: bool
    data: Optional[Any] = None  # <-- Changed
    error: Optional[str] = None


# ----------- Error schema -----------

class ErrorResponse(BaseModel):
    detail: str