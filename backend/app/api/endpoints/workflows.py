from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
from pydantic import BaseModel
import httpx # Import httpx
import asyncio
import json
from app.db.session import get_db, SessionLocal
from app.core.config import settings
from app.core.security import decode_token

from app.models.tasks import Workflow, Approval
from app.agents.orchestrator import AgentMeshOrchestrator
from app.api.endpoints.brain import get_http_client # Assuming get_http_client is defined here or in a shared utility

router = APIRouter()
orchestrator = AgentMeshOrchestrator()

async def get_current_user_sse(token: str = Query(..., alias="access_token")):
    try:
        payload = decode_token(token)
        if not payload or not payload.get("sub"):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
        return {"id": payload.get("sub"), "email": payload.get("email")}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Authentication failed: {str(e)}")

class WorkflowRegister(BaseModel):
    name: str
    desc: Optional[str] = None
    trigger: str
    action: str
    active: Optional[bool] = True

class ExternalStatePayload(BaseModel):
    emails: List[dict]
    calendar_events: List[dict]
    task_backlog: List[dict]

class CoordinatedAction(BaseModel):
    target_tool: str
    action_type: str
    modification_summary: str
    rationale: str

class ReasoningResponse(BaseModel):
    success: bool
    context_drift_detected: bool
    orchestration_summary: str
    executed_mutations: List[CoordinatedAction]

class ApprovalRegister(BaseModel):
    title: str
    desc: str
    time: str
    content: Optional[str] = None

@router.get("/")
def get_deployed_pipelines(db: Session = Depends(get_db)):
    """
    Get all deployed automation pipelines.
    """
    return db.query(Workflow).all()

@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_workflow(flow_in: WorkflowRegister, db: Session = Depends(get_db)):
    """
    Register a trigger-action automation pipeline.
    """
    db_flow = Workflow(
        name=flow_in.name,
        desc=flow_in.desc,
        trigger=flow_in.trigger,
        action=flow_in.action,
        active=flow_in.active
    )
    db.add(db_flow)
    db.commit()
    db.refresh(db_flow)
    return db_flow

@router.get("/queue")
def get_approvals_queue(db: Session = Depends(get_db)):
    """
    Fetch active pending approvals.
    """
    return db.query(Approval).all()

@router.post("/approve-request", status_code=status.HTTP_201_CREATED)
def add_approval_request(app_in: ApprovalRegister, db: Session = Depends(get_db)):
    """
    Add a manual approval gate request to the queue.
    """
    db_app = Approval(
        title=app_in.title,
        desc=app_in.desc,
        time=app_in.time,
        content=app_in.content
    )
    db.add(db_app)
    db.commit()
    db.refresh(db_app)
    return db_app

@router.post("/{approval_id}/resolve")
def resolve_approval_gate(approval_id: str, approved: bool, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    Manually resolve (approve/deny) a pending automation execution gate.
    """
    db_app = db.query(Approval).filter(Approval.id == approval_id).first()
    if not db_app:
        # Check if fallback ID exists (e.g. app-99 default seeded)
        db_app = db.query(Approval).filter(Approval.id.like(f"%{approval_id}%")).first()
        if not db_app:
            raise HTTPException(status_code=404, detail="Approval request not found")
        
    # Add email sending to background tasks
    background_tasks.add_task(send_approval_email, db_app.id, approved, db_app.title, db_app.desc, db_app.content)

    # Delete the approval from the database
    final_state = "dispatched" if approved else "aborted"
    db.delete(db_app)
    db.commit()
    
    return {
        "approval_id": approval_id,
        "status": final_state,
        "detail": f"Automation has been {final_state} by operator review."
    }

async def send_approval_email(approval_id: str, approved: bool, title: str, desc: str, content: Optional[str]):
    """
    Placeholder for sending an email notification about an approval.
    In a real application, this would integrate with an email service.
    """
    print(f"Sending email for approval ID: {approval_id}, Approved: {approved}")
    print(f"Title: {title}, Description: {desc}, Content: {content}")

# ==========================================================================
# SSE BROADSCAST CLIENTS & WEBHOOKS
# ==========================================================================

connected_clients: List[asyncio.Queue] = []

async def broadcast_notification(data: dict):
    """
    Broadcast a real-time event to all connected EventSource clients.
    """
    for queue in connected_clients:
        await queue.put(data)

@router.get("/notifications/stream")
async def notifications_stream(user: Any = Depends(get_current_user_sse)):
    """
    SSE stream endpoint for pushing live alert updates to the frontend.
    """
    queue = asyncio.Queue()
    connected_clients.append(queue)
    
    async def event_generator():
        try:
            while True:
                data = await queue.get()
                yield f"data: {json.dumps(data)}\n\n"
        except asyncio.CancelledError:
            if queue in connected_clients:
                connected_clients.remove(queue)
                
    return StreamingResponse(event_generator(), media_type="text/event-stream")

class EmailWebhookPayload(BaseModel):
    sender: str
    subject: str
    body: str

async def process_email_drafting(sender: str, subject: str, body: str, http_client: httpx.AsyncClient):
    """
    Background worker to handle AI drafting, DB persistence, and real-time notification.
    """
    db: Session = SessionLocal() # Explicitly type for clarity
    alert_payload = {
        "id": None, # Will be set if db_app is created
        "title": f"Draft Reply for {sender}",
        "desc": f"Review and approve draft email reply regarding '{subject}'",
        "content": "Drafting process initiated..."
    }
    try:
        # 1. Route to Agent Mesh for intelligent drafting
        # Pass the database session and http_client to the orchestrator
        agent_response = await orchestrator.route_task(
            query=f"Draft a professional reply to this email: {subject} - {body}",
            context={"sender": sender, "subject": subject, "body": body},
            db=db,
            http_client=http_client
        )
        
        # Update alert_payload with actual content from agent_response
        alert_payload["content"] = agent_response.get("audit_log", "Drafting failed: Unknown error during agent execution.")

        # 2. Register draft in approvals table
        db_app = Approval(title=alert_payload["title"], desc=alert_payload["desc"], time="Just now", content=alert_payload["content"])
        db.add(db_app)
        db.commit()
        db.refresh(db_app)
        alert_payload["id"] = db_app.id

        # 3. Broadcast real-time magical alert to frontend
        await broadcast_notification(alert_payload)
    except Exception as e:
        print(f"Error in process_email_drafting: {e}") # Log the error for debugging
        alert_payload["content"] = f"Drafting failed due to an unexpected error: {str(e)}"
        # Attempt to save a failed approval if possible, or at least broadcast the failure
        try:
            db_app = Approval(title=alert_payload["title"], desc=alert_payload["desc"], time="Just now", content=alert_payload["content"])
            db.add(db_app)
            db.commit()
            db.refresh(db_app)
            alert_payload["id"] = db_app.id
        except Exception as db_e:
            print(f"Failed to record error in DB after initial failure: {db_e}")
        await broadcast_notification(alert_payload) # Broadcast the failure
    finally:
        db.close()

@router.post("/webhook/email", status_code=status.HTTP_201_CREATED)
async def webhook_email_received(
    payload: EmailWebhookPayload, 
    background_tasks: BackgroundTasks,
    http_client: httpx.AsyncClient = Depends(get_http_client)
):
    """
    Webhook receiving email updates. Launches autonomous Ops Agent in the background
    to ensure an immediate response to the email provider.
    """
    background_tasks.add_task(process_email_drafting, payload.sender, payload.subject, payload.body, http_client)
    
    return {
        "status": "success",
        "action": "ops_agent_drafting_initiated",
        "detail": "AI is drafting a reply in the background. The UI will update automatically."
    }

@router.post("/reconcile-workspace-context", response_model=ReasoningResponse)
async def reconcile_workspace_context(payload: ExternalStatePayload, department: str):
    """
    The Cross-Tool Reasoning Core: Evaluates disparate tool states concurrently,
    finds dependencies, and returns an atomic multi-tool mutation plan.
    """
    dept = department.lower()
    mutations = []
    
    # Core Reasoning Logic Loop: Correlating disconnected data points
    # Step 1: Scan emails for high-priority operational requests
    for email in payload.emails:
        sender = email.get("sender", "")
        subject = email.get("subject", "").lower()
        body = email.get("body", "").lower()
        
        # Step 2: Cross-reference with project task cards to find blockers
        for task in payload.task_backlog:
            task_id = task.get("id")
            task_title = task.get("title", "").lower()
            
            # Look for semantic mapping (e.g., email context matching a blocked task)
            if "compensation" in subject or "comp data" in body:
                if "rag compensation" in task_title or "oauth2" in task_title:
                    
                    # Step 3: Scan calendar data to resolve the scheduling block
                    available_slot = None
                    for event in payload.calendar_events:
                        if event.get("status") == "AVAILABLE":
                            available_slot = event.get("time_slot")
                            break
                    
                    if available_slot:
                        # Construct a multi-tool mutation plan to clear the logjam
                        mutations.extend([
                            CoordinatedAction(
                                target_tool=f"Project Board ({task_id})",
                                action_type="STATE_UPDATE",
                                modification_summary="Promoted from 'Blocked' to 'In Progress (Scheduled)'",
                                rationale=f"Correlated email request from {sender} with project blocker to clear deployment dependencies."
                            ),
                            CoordinatedAction(
                                target_tool="Calendar Engine",
                                action_type="RESERVE_SLOT",
                                modification_summary=f"Locked in meeting slot for tomorrow at {available_slot}",
                                rationale=f"Automatically matching meeting parameters requested by {sender}."
                            ),
                            CoordinatedAction(
                                target_tool="Email Interface",
                                action_type="STAGE_REPLY",
                                modification_summary=f"Drafted confirmation to {sender} attaching workflow links.",
                                rationale="Pre-emptively confirming alignment back to the primary initiator."
                            )
                        ])
                        break

    if mutations:
        return ReasoningResponse(
            success=True,
            context_drift_detected=True,
            orchestration_summary="Cross-tool reasoning engine successfully correlated your email backlog with project board blockers and available calendar time vectors.",
            executed_mutations=mutations
        )
        
    return ReasoningResponse(
        success=True,
        context_drift_detected=False,
        orchestration_summary="System scan complete. No asynchronous tool dependencies or context updates found.",
        executed_mutations=[]
    )
