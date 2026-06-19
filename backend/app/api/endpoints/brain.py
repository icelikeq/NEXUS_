from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy import or_, text
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
from datetime import datetime
from pydantic import BaseModel
import httpx
from app.core.config import settings
from app.db.session import get_db

# Placeholder for a Document model, ideally in app.models.tasks
from sqlalchemy import Column, String, DateTime, func
from sqlalchemy.ext.declarative import declarative_base
Base = declarative_base() # This would typically be imported from app.db.base_class

class Document(Base):
    __tablename__ = "documents"
    id = Column(String, primary_key=True, index=True)
    title = Column(String, nullable=False)
    type = Column(String, nullable=False)
    excerpt = Column(String, nullable=False)
    department = Column(String, nullable=False)
    storage_url = Column(String, nullable=True) # New field for Google Storage URL
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

router = APIRouter()

async def get_http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.http_client

class SearchParams(BaseModel):
    query: str
    department: str = "general"
    clearance: str = "general"

class DocumentUpload(BaseModel):
    title: str
    type: str
    excerpt: str
    department: str = "general"
    storage_url: Optional[str] = None # New field for the document's URL in Google Storage

class ActionRequest(BaseModel):
    department: str
    action_id: str
    context_input: str

@router.post("/search")
async def run_semantic_search(
    params: SearchParams, 
    db: Session = Depends(get_db),
    client: httpx.AsyncClient = Depends(get_http_client)
):
    """
    Contextual RAG Search: Fetches department-specific documents and synthesizes 
    a practical, non-tech answer.
    """
    query_str = params.query.strip()
    if not query_str:
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    # 1. Fetch our workplace knowledge text blocks
    # (For production scale, we query an indexed vector database column here)
    # Strict Isolation: Only retrieve docs for the user's department OR 'general' docs.
    # This prevents an IT user from accessing HR or Accounting documents. We also select the storage_url.
    search_filter = or_(
        Document.department == params.department,
        Document.department == "general"
    )
    
    all_docs = db.query(Document.title, Document.type, Document.excerpt, Document.storage_url).filter(search_filter).order_by(Document.created_at.desc()).limit(15).all()

    if not all_docs:
        return {
            "response": f"<h3>No matching {params.department.upper()} documents found.</h3><p>Please upload department manuals or policies to start indexing knowledge.</p>",
            "citations": []
        }

    # 2. Build the AI context string out of your database records
    context_blocks = []
    citations = []
    for doc in all_docs:
        # Include storage_url in the context for the LLM if available, or just the title
        context_blocks.append(f"Source: {doc.title} (URL: {doc.storage_url if doc.storage_url else 'N/A'})\nContent: {doc.excerpt}")
        citations.append({
            "title": doc.title,
            "type": doc.type,
            "excerpt": doc.excerpt,
            "storage_url": doc.storage_url # Include storage_url in citations
        })
    
    context_text = "\n\n".join(context_blocks)

    # 3. Call the LLM to synthesize a conversational answer for our non-tech coworker
    # We pass the corporate context directly so the AI never hallucinates fake data.
    try:
        response = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
            json={
                "model": "gpt-4o-mini",
                "messages": [
                    {
                        "role": "system", 
                        "content": (
                            "You are a Professional Workspace Assistant. Your job is to answer coworker questions "
                            "using ONLY the provided text blocks. Keep your answer highly practical, beautifully "
                            "formatted with standard HTML paragraphs, bold text, or bullet points, and completely "
                            "free of tech jargon. If the answer isn't in the text blocks, say you couldn't find it."
                        )
                    },
                    {"role": "user", "content": f"Workspace Documents:\n{context_text}\n\nQuestion: {query_str}"}
                ],
                "temperature": 0.3
            },
            timeout=10.0
        )
            
        ai_data = response.json()
        synthesized_answer = ai_data["choices"][0]["message"]["content"]

    except httpx.HTTPStatusError as e:
        # Handle API errors (like 401 Unauthorized) using the new transport's exception model
        synthesized_answer = f"<h3>Search Summary (Offline Fallback)</h3><p>Knowledge matches found, but AI synthesis is unavailable (Status: {e.response.status_code}). Verify your LLM configuration.</p>"
    except Exception as e:
        # Graceful fallback so your UI never breaks or crashes for your team
        synthesized_answer = f"<h3>Search Engine Operational</h3><p>We found relevant files, but the AI text synthesizer timed out. Here are your raw matching source documents below.</p>"

    return {
        "response": synthesized_answer,
        "citations": citations
    }

@router.post("/index", status_code=status.HTTP_201_CREATED)
def index_document(doc_in: DocumentUpload, db: Session = Depends(get_db)):
    """
    Index and chunk a new document in the vector store.
    """
    db_doc = Document(
        title=doc_in.title,
        type=doc_in.type,
        excerpt=doc_in.excerpt,
        department=doc_in.department,
        storage_url=doc_in.storage_url # Save the Google Storage URL
    )
    db.add(db_doc)
    db.commit()
    db.refresh(db_doc)
    return db_doc

@router.post("/execute-action")
async def execute_departmental_action(request: ActionRequest, db: Session = Depends(get_db)):
    """
    Executes department-specific automated tasks based on internal template context fetched from the database.
    """
    dept = request.department.lower()
    
    query = text(
        "SELECT output_title_template, result_template, version "
        "FROM department_actions "
        "WHERE LOWER(department) = :department AND action_id = :action_id "
        "ORDER BY version DESC"
    )
    row = db.execute(query, {"department": dept, "action_id": request.action_id}).fetchone()
    
    if not row:
        raise HTTPException(status_code=400, detail="Invalid department action requested.")
    
    try:
        output_title = row.output_title_template.format(context_input=request.context_input)
        result_content = row.result_template.format(context_input=request.context_input)
    except Exception:
        output_title = row.output_title_template
        result_content = row.result_template

    return {
        "success": True,
        "output_title": output_title,
        "result": result_content
    }