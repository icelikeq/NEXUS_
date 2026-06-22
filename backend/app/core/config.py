from typing import List
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # Core App Settings
    PROJECT_NAME: str = "NEXUS OS Core API"
    ENV: str = "development"
    
    # CORS Configurations
    # "null" is required when the frontend is served from a file:// URL (no HTTP server).
    # NOTE: Do NOT include "*" (wildcard) here — it is incompatible with
    # allow_credentials=True in FastAPI's CORSMiddleware and causes browsers to
    # block all requests with "Failed to fetch".
    CORS_ORIGINS: List[str] = [
        "null",
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:8000",
        "http://localhost:5500",
        "http://127.0.0.1:5500",
    ]
    
    # SQLite database (local file, no server needed)
    DATABASE_URL: str = "sqlite:///./nexus_os.db"

    # Vector Database credentials
    PINECONE_API_KEY: str = "default_api_key"
    PINECONE_INDEX_NAME: str = "nexus-memory"
    
    # LLM Settings
    OPENAI_API_KEY: str = "sk-..."
    GEMINI_API_KEY: str = "AIza..."

    # Google OAuth
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/auth/google/callback"

    # Session Keys
    JWT_SECRET_KEY: str = "nexus-local-dev-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    
    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()


