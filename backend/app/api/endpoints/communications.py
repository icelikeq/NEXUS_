from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.tasks import Communication
from app.api.endpoints.auth import get_current_user

router = APIRouter()

class EmailMessage(BaseModel):
    id: str
    sender: str
    subject: str
    snippet: str
    time: str
    urgency: str
    draft: str

@router.get("/", response_model=List[EmailMessage])
async def get_emails(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Fetches communication items (emails/alerts) for the authenticated user.
    """
    try:
        communications = db.query(Communication).filter(
            Communication.user_id == current_user.id
        ).order_by(Communication.created_at.desc()).all()
            
        return [
            EmailMessage(
                id=item.id,
                sender=item.sender,
                subject=item.subject,
                snippet=item.snippet,
                time=item.time,
                urgency=item.urgency,
                draft=item.draft or ""
            ) for item in communications
        ]
    except Exception as e:
        print(f"[communications] Error: {e}")
        return []