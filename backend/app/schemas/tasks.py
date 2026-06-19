from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from uuid import UUID

# Shared Base Fields
class TaskBase(BaseModel):
    title: str = Field(..., max_length=255, description="Brief title of the task")
    description: Optional[str] = Field(None, description="Detailed instructions or specifications")
    status: Optional[str] = Field("todo", description="Status code: todo, in_progress, blocked, completed")
    priority: Optional[str] = Field("medium", description="Priority level: low, medium, high, critical")
    due_date: Optional[datetime] = None

# Input schemas for Creation
class TaskCreate(TaskBase):
    tenant_id: UUID
    user_id: UUID

# Input schemas for Updates
class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    due_date: Optional[datetime] = None
    completed_at: Optional[datetime] = None

# Database Serialization Response Schema
class TaskResponse(TaskBase):
    id: UUID
    tenant_id: UUID
    user_id: UUID
    ai_predicted: bool
    ai_confidence_score: Optional[float] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
class TenantCreate(BaseModel):
    name: str
    domain: str

class TenantResponse(BaseModel):
    id: UUID
    name: str
    domain: str
    status: str
    created_at: datetime

    class Config:
        from_attributes = True
