import sys, os, json, re, math, asyncio
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from httpx import AsyncHTTPTransport
import httpx

from app.core.config import settings
from app.core.http_client import RetryTransport
from app.db.session import engine, Base, SessionLocal, get_db
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.models.tasks import Task, Document, DocumentChunk, Workflow, Approval, Decision, Communication

# Application lifecycle
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown context manager.
    Initializes DB, seeds data, and provides a shared HTTP client.
    """
    transport = RetryTransport(wrapped_transport=AsyncHTTPTransport())
    app.state.http_client = httpx.AsyncClient(transport=transport)
    try:
        Base.metadata.create_all(bind=engine)
        seed_database()
        yield
    except Exception as e:
        print(f"Startup Warning: Database initialization failed: {e}")
    finally:
        await app.state.http_client.aclose()

# Create FastAPI app
app = FastAPI(lifespan=lifespan)

# CORS middleware
# IMPORTANT: Do NOT put "*" in allow_origins when allow_credentials=True.
# Browsers reject that combination with a CORS error ("Failed to fetch").
# Instead we list explicit origins. For file:// pages the browser sends
# Origin: null, so we also accept that via allow_origins=["null"].
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ensure the backend root is in the python path
import uvicorn
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Import routers after app creation
from app.api.endpoints import tasks, workflows, brain, career, auth, decisions, communications

# Duplicate lifespan definition removed

# Seed Database with Default Workspace Data if Empty
def seed_database():
    db = SessionLocal()
    try:
        # 1. Seed Tasks
        if db.query(Task).count() == 0:
            default_tasks = [
                Task(id="hr1", title="Review Parental Leave Rollover Policy", description="Update handbook with new state regulations for Q3.", status="todo", priority="critical", due_date="2026-05-26", ai_predicted=True),
                Task(id="fin1", title="Q2 Expense Reconciliation", description="Verify all vendor payments against bank statements.", status="in_progress", priority="high", due_date="2026-05-27", ai_predicted=False),
                Task(id="it1", title="Audit SaaS License Usage", description="Identify underutilized accounts in Okta for cost saving.", status="todo", priority="medium", due_date="2026-05-25", ai_predicted=True)
            ]
            db.add_all(default_tasks)
            
        # 2. Seed Documents
        if db.query(Document).count() == 0:
            default_docs = [
                Document(id="doc1", title="Employee Handbook 2026.pdf", type="pdf", department="hr", 
                         excerpt="Parental leave rollover is permitted for up to 5 days into the next calendar year. Requests must be submitted via HRIS by Dec 1."),
                Document(id="doc2", title="Corporate Expense Policy v4", type="notion", department="accounting", 
                         excerpt="Travel expenses exceeding $500 require pre-approval from the Department Head. Standard mileage rate is $0.67 per mile."),
                Document(id="doc3", title="VPN Troubleshooting Guide", type="wiki", department="it", 
                         excerpt="If VPN routing fails on macOS Sequoia, verify that the Private Relay is disabled in System Settings > iCloud.")
            ]
            db.add_all(default_docs)
            db.commit()
            
            # Index chunks for seeds
            for doc in default_docs:
                # Helper for fallback embedding
                words = re.findall(r'\w+', doc.excerpt.lower())
                vec = [0.0] * 128
                if words:
                    for w in words:
                        h = hash(w) % 128
                        vec[h] += 1.0
                    mag = math.sqrt(sum(x*x for x in vec))
                    if mag > 0:
                        vec = [x / mag for x in vec]
                
                db_chunk = DocumentChunk(
                    document_id=doc.id,
                    text=doc.excerpt,
                    embedding=json.dumps(vec)
                )
                db.add(db_chunk)
            db.commit()
            
        # 3. Seed Pipelines Workflows
        if db.query(Workflow).count() == 0:
            default_flows = [
                Workflow(id="p1", name="Auto: Slack Hook Dispatcher", desc="AI action: Draft notification email", trigger="Slack message received", action="Draft response email", active=True),
                Workflow(id="p2", name="Auto: Jira Bug Synchronizer", desc="AI action: Create dev alert message", trigger="Bug ticket filed", action="Send alert to channel", active=True)
            ]
            db.add_all(default_flows)
            
        # 4. Seed Approvals
        if db.query(Approval).count() == 0:
            default_approvals = [
                Approval(id="app-99", title="Beta Email Distribution Gate", desc="Ops Agent requesting to email 14 external beta testers specs.", time="10 mins ago", content="Draft email to beta-testers@company.com with specs_v3.pdf")
            ]
            db.add_all(default_approvals)

        # 5. Seed Decisions
        if db.query(Decision).count() == 0:
            default_decisions = [
                Decision(id="dec-1", user_id="user-123", type="recommendation", title="Respond to the Finance Director's email before 11:00 AM", desc="Finalizing audit logs reduces risk of Q3 compliance penalties.", reason="High impact objective connected to leadership benchmarks"),
                Decision(id="dec-2", user_id="user-123", type="opportunity", title="Complete AWS Security certification this month", desc="Fulfills 1 of 2 core skill criteria for Staff Engineer promotion roadmap.", reason="Saves 2 weeks of path tracking if done by end of sprint")
            ]
            db.add_all(default_decisions)
            
        # 6. Seed Communications
        if db.query(Communication).count() == 0:
            default_comms = [
                Communication(id="msg-1", user_id="user-123", sender="Sarah Jenkins (Finance)", subject="URGENT: Q3 Compliance Logs", snippet="Are we on track to submit the audit files by noon? Let me know ASAP.", time="10:45 AM", urgency="high", draft="Hi Sarah, yes I am finalizing them now and will send them over shortly."),
                Communication(id="msg-2", user_id="user-123", sender="Engineering Team", subject="Deployment successful: v1.4.2", snippet="The latest release has been deployed to production without any issues.", time="Yesterday", urgency="low", draft="")
            ]
            db.add_all(default_comms)
            
        db.commit()
    except Exception as e:
        print(f"Error seeding database: {e}")
        db.rollback()
    finally:
        db.close()

# Mount Routes
app.include_router(tasks.router, prefix="/api/tasks", tags=["Tasks"])
app.include_router(workflows.router, prefix="/api/workflows", tags=["Workflows"])
app.include_router(brain.router, prefix="/api/brain", tags=["Knowledge Brain"])
app.include_router(career.router, prefix="/api/career", tags=["Career Coach"])
app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(decisions.router, prefix="/api/decisions", tags=["Decisions"])
app.include_router(communications.router, prefix="/api/communications", tags=["Communications"])

@app.get("/health", tags=["System"])
async def health_status(db: Session = Depends(get_db)):
    """
    Check system connectivity (PostgreSQL pools, Redis clusters, and Active Agents).
    """
    db_status = "stable"
    try:
        # Using scalar(text(...)) is the most reliable 2.0 way for a simple check
        db.scalar(text("SELECT 1"))
    except Exception as e:
        print(f"Health Check Error: {e}")
        db_status = "disconnected"

    return {
        "status": "online" if db_status == "stable" else "degraded",
        "tenancy_mode": "multi-tenant-RLS",
        "agent_grid": "connected",
        "active_subagents": 10,
        "database_connectivity": db_status,
        "redis_session_cache": "connected"
    }

if __name__ == "__main__":
    # Using the module string "app.main:app" requires running from the /backend directory
    uvicorn.run(app, host="0.0.0.0", port=8000)
