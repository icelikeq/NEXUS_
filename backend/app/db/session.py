from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from app.core.config import settings

# SQLite Database URL Configuration for zero-config local operations
# Falls back to PostgreSQL if explicitly set in environment
if settings.DATABASE_URL and (settings.DATABASE_URL.startswith("postgresql") or settings.DATABASE_URL.startswith("postgres")):
    DATABASE_URL = settings.DATABASE_URL
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=20, max_overflow=10)
else:
    DATABASE_URL = "sqlite:///./nexus_os.db"
    # SQLite requires check_same_thread=False for multi-threaded FastAPI execution
    connect_args = {"check_same_thread": False}
    engine = create_engine(DATABASE_URL, connect_args=connect_args)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()

def get_db():
    """
    FastAPI dependency injection helper to create and close SQL sessions.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
