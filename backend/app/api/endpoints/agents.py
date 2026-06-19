from abc import ABC, abstractmethod
from typing import Dict, Any, List
import httpx
from app.core.config import settings
from app.db.session import Session
from app.models.tasks import Document, Task # Assuming Document and Task models are available
from sqlalchemy import or_

class BaseAgent(ABC):
    """
    Base class for all agents in the Agent Mesh.
    Defines the common interface for agents.
    """
    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description

    @abstractmethod
    async def execute(self, query: str, context: Dict[str, Any], db: Session, http_client: httpx.AsyncClient) -> Dict[str, Any]:
        """
        Executes the agent's specific task based on the query and context.
        Returns a dictionary containing the result of the execution.
        """
        pass

class EmailDraftingAgent(BaseAgent):
    """
    Agent responsible for drafting professional email replies using an LLM.
    """
    def __init__(self):
        super().__init__("EmailDraftingAgent", "Drafts professional email replies based on given context.")

    async def execute(self, query: str, context: Dict[str, Any], db: Session, http_client: httpx.AsyncClient) -> Dict[str, Any]:
        sender = context.get("sender", "unknown sender")
        subject = context.get("subject", "no subject")
        body = context.get("body", "no body")

        try:
            response = await http_client.post(
                f"{settings.LLM_API_BASE_URL}/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                json={
                    "model": settings.LLM_MODEL_NAME,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are a professional email assistant. Draft a concise and polite email reply "
                                "based on the user's query and the provided email context. "
                                "Keep it professional and to the point."
                            )
                        },
                        {"role": "user", "content": f"Original Email from {sender}:\nSubject: {subject}\nBody: {body}\n\nUser's request: {query}"}
                    ],
                    "temperature": 0.7
                },
                timeout=10.0
            )
            response.raise_for_status()
            ai_data = response.json()
            drafted_content = ai_data["choices"][0]["message"]["content"]
            return {
                "status": "success",
                "draft": drafted_content,
                "audit_log": f"Email drafted by LLM for subject: '{subject}'"
            }
        except httpx.HTTPStatusError as e:
            return {
                "status": "error",
                "message": f"LLM API error: {e.response.status_code} - {e.response.text}",
                "audit_log": "LLM call failed."
            }
        except Exception as e:
            return {
                "status": "error",
                "message": f"Failed to draft email: {str(e)}",
                "audit_log": "Email drafting agent encountered an error."
            }

class TaskManagementAgent(BaseAgent):
    """
    Agent responsible for managing tasks (creation, updates, etc.).
    """
    def __init__(self):
        super().__init__("TaskManagementAgent", "Manages tasks, including creation, updates, and prioritization.")

    async def execute(self, query: str, context: Dict[str, Any], db: Session, http_client: httpx.AsyncClient) -> Dict[str, Any]:
        task_title = context.get("task_title", query)
        task_description = context.get("task_description", f"Task generated from query: {query}")
        user_id = context.get("user_id")
        tenant_id = context.get("tenant_id")

        if not user_id or not tenant_id:
            return {
                "status": "error",
                "message": "User ID and Tenant ID are required for task management.",
                "audit_log": "Missing user/tenant ID for task creation."
            }

        try:
            new_task = Task(
                tenant_id=str(tenant_id),
                user_id=str(user_id),
                title=task_title,
                description=task_description,
                priority="medium", # Default priority
                status="pending",
                ai_predicted=True,
                ai_confidence_score=0.85
            )
            db.add(new_task)
            db.commit()
            db.refresh(new_task)
            return {
                "status": "success",
                "task_id": str(new_task.id),
                "message": f"Task '{new_task.title}' created successfully.",
                "audit_log": f"Task '{new_task.title}' (ID: {new_task.id}) created."
            }
        except Exception as e:
            db.rollback()
            return {
                "status": "error",
                "message": f"Failed to create task: {str(e)}",
                "audit_log": "Task creation agent encountered an error."
            }

class KnowledgeRetrievalAgent(BaseAgent):
    """
    Agent responsible for searching the internal knowledge base.
    Leverages the /brain/search endpoint for RAG-based retrieval.
    """
    def __init__(self):
        super().__init__("KnowledgeRetrievalAgent", "Finds information and answers questions using internal documentation.")

    async def execute(self, query: str, context: Dict[str, Any], db: Session, http_client: httpx.AsyncClient) -> Dict[str, Any]:
        department = context.get("department", "general")
        
        try:
            # Construct the payload for the search endpoint
            search_payload = {
                "query": query,
                "department": department
            }
            
            # Leveraging the existing /brain/search endpoint as requested
            # Using centralized internal API URL from settings
            search_url = f"{settings.INTERNAL_API_BASE_URL}/api/brain/search"
            response = await http_client.post(
                search_url,
                json=search_payload,
                timeout=15.0
            )
            response.raise_for_status()
            search_data = response.json()
            
            return {
                "status": "success",
                "answer": search_data.get("response"),
                "citations": search_data.get("citations"),
                "audit_log": f"Knowledge retrieval successful for: '{query}'"
            }
        except httpx.HTTPError as e:
            return {
                "status": "error",
                "message": f"Connection to Knowledge Brain failed: {str(e)}",
                "audit_log": "KnowledgeRetrievalAgent encountered a network error."
            }
        except Exception as e:
            return {
                "status": "error",
                "message": f"Search execution error: {str(e)}",
                "audit_log": "KnowledgeRetrievalAgent failed unexpectedly."
            }