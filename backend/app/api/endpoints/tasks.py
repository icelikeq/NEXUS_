from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from uuid import UUID
from app.db.session import get_db
from app.models.tasks import Task
from app.schemas.tasks import TaskCreate, TaskUpdate
from app.agents.orchestrator import AgentMeshOrchestrator
from app.api.endpoints.brain import get_http_client
import httpx

router = APIRouter()
orchestrator = AgentMeshOrchestrator()

@router.get("/")
def get_prioritized_tasks(
    status_filter: Optional[str] = Query(None, alias="status"),
    db: Session = Depends(get_db)
):
    """
    Fetch prioritized task board list. In local development, tenancy checks are optional.
    """
    query = db.query(Task)
    if status_filter:
        query = query.filter(Task.status == status_filter)
        
    # Optimization: Move sorting to the database level.
    # This reduces memory overhead and prepares the endpoint for future pagination.
    priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    tasks_list = query.order_by(
        case(priority_order, value=Task.priority, else_=4),
        Task.created_at.desc()
    ).all()
    
    return tasks_list

@router.post("/", status_code=status.HTTP_201_CREATED)
def register_task(task_in: TaskCreate, db: Session = Depends(get_db)):
    """
    Add a task node to the active workspace.
    """
    db_task = Task(
        tenant_id=str(task_in.tenant_id),
        user_id=str(task_in.user_id),
        title=task_in.title,
        description=task_in.description,
        priority=task_in.priority,
        status=task_in.status,
        due_date=task_in.due_date.isoformat() if task_in.due_date else None,
        ai_predicted=False
    )
    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    return db_task

@router.patch("/{task_id}")
def modify_task(task_id: str, task_in: TaskUpdate, db: Session = Depends(get_db)):
    """
    Update a task's status details or completion mark.
    """
    db_task = db.query(Task).filter(Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")
        
    update_data = task_in.model_dump(exclude_unset=True)
    for key, val in update_data.items():
        if isinstance(val, (datetime, UUID)):
            val = str(val)
        setattr(db_task, key, val)
        
    db.commit()
    db.refresh(db_task)
    return db_task

@router.post("/re-prioritize")
async def ai_auto_prioritize(
    db: Session = Depends(get_db),
    http_client: httpx.AsyncClient = Depends(get_http_client)
):
    """
    Autonomous Backlog Refinement: Triggers the Agent Mesh to intelligently 
    re-weight task priorities based on workspace context.
    """
    db_tasks = db.query(Task).filter(Task.status != "completed").all()
    
    for task in db_tasks:
        # Delegate reasoning to AgentMesh for true autonomous prioritization
        await orchestrator.route_task(
            query=f"Assess and update priority for: {task.title}",
            context={"description": task.description, "status": task.status},
            db=db,
            http_client=http_client
        )
            
    db.commit()
    return db_tasks
