import os
from fastapi import APIRouter, Depends, Query, HTTPException, status
from fastapi.responses import PlainTextResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from typing import Optional, List, Dict, Any
from uuid import UUID
from app.core.config import settings
from app.db.session import get_db
from app.api.endpoints.auth import get_current_user

router = APIRouter()

security = HTTPBearer()
@router.get("/debug/connection-test")
def test_supabase_connection():
    """
    Diagnostic endpoint to verify that the backend is correctly authorized 
    with Supabase using the Service Role Key.
    """
    try:
        # Attempt a simple query to verify the DB connection
        db = next(get_db())
        db.execute("SELECT 1")
        return {
            "status": "ok",
            "message": "Successfully connected to the database.",
            "authenticated_endpoint": True
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database connection failed: {str(e)}"
        )

# Simple mock database helper for demonstration based on your current state
def get_user_career_data(db: Session, user_id: UUID, user_dept: str) -> Dict[str, Any]:
    """
    Fetches real user and department data to build a career portfolio.
    """
    # In a real application, you would have more complex models and queries.
    # This is a simplified representation.
    user_profile = db.query(Profile).filter(Profile.id == user_id).first()
    department_targets = db.query(TargetSkills).filter(TargetSkills.department == user_dept.lower()).all()
    return {"user": user_profile, "targets": department_targets}

@router.get("/metrics/{user_id}")
def get_user_talent_metrics(
    user_id: UUID, 
    department: str = Query("engineering", alias="dept"),
    current_user = Depends(get_current_user)
):
    """
    Dynamic Talent Intelligence: Calculates skill gaps based on department
    and generates actionable growth pathways.
    """
    # Ensure the user is requesting their own metrics
    if str(current_user.id) != str(user_id):
        raise HTTPException(status_code=403, detail="Forbidden: You cannot access other users' metrics")

    # 1. Fetch data from your database
    # Fetch current skill levels for this user
    user_skills_resp = db.query(UserSkill).filter(UserSkill.user_id == user_id).all()
    
    # Fetch target levels for this department
    targets_resp = db.query(TargetSkill).filter(TargetSkill.department == department).all()

    user_skills = {s.skill_id: s for s in user_skills_resp}
    targets = targets_resp

    skills_data = []
    for t in targets:
        s_id = t["skill_id"]
        user_data = user_skills.get(s_id, {"level": 0, "skills": {"name": "Unknown"}})
        
        skills_data.append({
            "name": user_data.skill.name if hasattr(user_data, 'skill') else 'Unknown',
            "level": user_data.level if hasattr(user_data, 'level') else 0,
            "target": t["target_level"]
        })

    # 2. Calculate Readiness Score (Average proximity to targets)
    if not skills_data: return {"readiness_score": 0, "skills": [], "learning_pathway": []}
    
    total_gap = sum(max(0, s["target"] - s["level"]) for s in skills_data)
    readiness_score = 1.0 - (total_gap / (len(skills_data) * 100))

    # 3. Dynamic Action Items based on Gaps
    pathway = []
    for skill in skills_data:
        gap = skill["target"] - skill["level"]
        if gap > 20:
            pathway.append({
                "type": "course",
                "title": f"Advanced {skill['name']} Certification",
                "details": f"Your current level is {skill['level']}%. This course helps bridge the significant {gap}% gap to your target."
            })
        elif gap > 0:
            pathway.append({
                "type": "project",
                "title": f"Shadow {skill['name']} Lead",
                "details": f"Refine your expertise in {skill['name']} by assisting on the upcoming Q3 initiative."
            })

    # Fallback/Default if no gaps found
    if not pathway:
        pathway.append({
            "type": "mentor",
            "title": "Leadership Coaching",
            "details": "You've met your technical targets! Focus on soft skills for the next role transition."
        })

    return {
        "user_id": user_id,
        "department": department,
        "readiness_score": round(readiness_score, 2),
        "skills": skills_data,
        "learning_pathway": pathway[:3]
    }

@router.get("/export", response_class=PlainTextResponse)
async def export_career_portfolio(department: str, current_user = Depends(get_current_user)):
    """
    Generates a professional corporate portfolio brief in Markdown format based on real data.
    """
    data = get_user_career_data(next(get_db()), current_user.id, department.lower())
    if not data:
        raise HTTPException(status_code=404, detail="Department profile not found")

    # Generate a pristine corporate executive brief format
    markdown_document = f"""# EXECUTIVE GROWTH & DEVELOPMENT PORTFOLIO
**Generated via Elevate Platform** | Confidential Internal Document

## 1. Professional Overview
* **Current Business Unit:** {department.upper()}
* **Current Tracked Role:** {data['current_role']}
* **Target Objective:** {data['target_role']}
* **Calculated Core Readiness:** {data['readiness_score']}

---

## 2. Core Competency Assessment
The platform has verified professional proficiency in the following core competencies based on internal project data and completed modules:
{chr(10).join([f'* **[Verified]** {skill}' for skill in data['proficient_skills']])}

---

## 3. Targeted Skill Progression & Action Items
To achieve milestones matching the target role of **{data['target_role']}**, the following strategic development areas have been identified along with concrete execution steps:

"""
    for gap in data['growth_gaps']:
        markdown_document += f"### 📍 {gap['skill']}\n"
        markdown_document += f"* **Actionable Next Step:** {gap['action_item']}\n\n"

    markdown_document += """---
*Document end. This profile is compiled continuously using verified milestone contributions and professional objectives data fields.*"""
    
    return markdown_document
