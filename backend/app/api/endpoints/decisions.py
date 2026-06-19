"""
Decisions endpoints.

Routes
------
GET /api/decisions/ – return the authenticated user's decisions
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from typing import List, Optional
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.tasks import Decision as DecisionModel
from app.api.endpoints.auth import get_current_user

# ---------------------------------------------------------------------------
# Router initialization
# ---------------------------------------------------------------------------

router = APIRouter()

# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class Decision(BaseModel):
    id: str
    type: str
    title: str
    desc: str
    reason: str
    # Add any other fields your 'decisions' table might have

# ---------------------------------------------------------------------------
# GET /decisions/
# ---------------------------------------------------------------------------

@router.get(
    "/",
    response_model=List[Decision],
    summary="Retrieve all decisions for the authenticated user",
)
async def get_user_decisions(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Fetches all decision items associated with the authenticated user.
    """
    try:
        decisions_data = db.query(DecisionModel).filter(DecisionModel.user_id == current_user.id).all()
        return [
            Decision(
                id=d.id,
                type=d.type,
                title=d.title,
                desc=d.desc,
                reason=d.reason
            ) for d in decisions_data
        ]
    except Exception as exc:
        print(f"[decisions] Error fetching decisions for user {current_user.id}: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve decisions: {str(exc)}",
        )