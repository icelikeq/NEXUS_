from typing import Dict, Any
from app.agents.agents import BaseAgent, EmailDraftingAgent, TaskManagementAgent, KnowledgeRetrievalAgent
import httpx
from app.db.session import Session

class AgentMeshOrchestrator:
    """
    The central orchestrator for the Agent Mesh.
    It manages the registration of agents and routes tasks to the most appropriate agent.
    """
    def __init__(self):
        self.agents: Dict[str, BaseAgent] = {
            "email_drafting": EmailDraftingAgent(),
            "task_management": TaskManagementAgent(),
            "knowledge_retrieval": KnowledgeRetrievalAgent(),
            # Add more agents here as they are developed
        }
    async def route_task(self, query: str, context: Dict[str, Any], db: Session, http_client: httpx.AsyncClient) -> Dict[str, Any]:
        """
        Dynamically selects and executes the most appropriate agent(s) based on the query and context.
        
        This is a simplified rule-based router. In a more advanced system, this could involve:
        - A small LLM call to determine the best agent based on query and available agent descriptions.
        - More sophisticated keyword extraction and matching.
        - User preferences or historical routing data.
        """
        query_lower = query.lower()

        if "draft email" in query_lower or "reply to email" in query_lower:
            agent = self.agents["email_drafting"]
            print(f"Routing to {agent.name} for query: '{query}'")
            return await agent.execute(query, context, db, http_client)
        elif "create task" in query_lower or "add to backlog" in query_lower or "new task" in query_lower:
            agent = self.agents["task_management"]
            print(f"Routing to {agent.name} for query: '{query}'")
            return await agent.execute(query, context, db, http_client)
        elif any(keyword in query_lower for keyword in ["find", "search", "how to", "policy", "what is", "who is", "lookup"]):
            agent = self.agents["knowledge_retrieval"]
            print(f"Routing to {agent.name} for query: '{query}'")
            return await agent.execute(query, context, db, http_client)
        else:
            print(f"No specific agent found for query: '{query}'. Defaulting to EmailDraftingAgent (or a more general agent).")
            agent = self.agents["email_drafting"] # Example fallback
            return await agent.execute(query, context, db, http_client)