from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
from datetime import datetime, timedelta
from jose import JWTError
import httpx # Moved httpx import here as it's used in google_oauth_callback

from sqlalchemy.orm import Session
from app.db.session import get_db
from fastapi import Response
from app.core.config import settings # Assuming settings are defined here
from app.core.security import create_access_token, create_refresh_token, decode_token, verify_password, get_password_hash

# Placeholder for a Profile model, ideally in app.models.users
from sqlalchemy import Column, String, Integer, Boolean, JSON, DateTime, func
from app.db.session import Base

from app.core.seed_data import get_initial_tasks, get_initial_skills, get_initial_communications

router = APIRouter()


bearer_scheme = HTTPBearer(auto_error=False)


# ---------------------------------------------------------------------------
# Dependency: resolve the caller from their Bearer token
# ---------------------------------------------------------------------------

def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
):
    """
    Validates the Authorization: Bearer <access_token> header and returns the user.
    """
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = credentials.credentials
    try:
        payload = decode_token(token) # Use the decode_token from security
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        # In a real app, you might fetch the user from DB here to ensure they exist
        # For now, we just return a mock user object with the ID
        class CurrentUser:
            def __init__(self, id: str, email: str = None):
                self.id = id
                self.email = email
        return CurrentUser(id=user_id, email=payload.get("email"))
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

# Placeholder Profile Model (should be in app.models.users or similar)
class Profile(Base):
    __tablename__ = "profiles"
    id = Column(String, primary_key=True, index=True) # User ID (from Google or internal)
    google_id = Column(String, unique=True, index=True, nullable=True)
    email = Column(String, unique=True, index=True, nullable=False)
    full_name = Column(String, nullable=True)
    current_role = Column(String, nullable=True)
    target_role = Column(String, nullable=True)
    experience = Column(Integer, default=0)
    industry = Column(String, nullable=True)
    password_hash = Column(String, nullable=True) # Added for email/password auth
    onboarding_completed = Column(Boolean, default=False)
    selected_goals = Column(JSON, default=[])
    skills = Column(JSON, default=[])
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)
    full_name: Optional[str] = Field(None, description="Display name stored in the profiles table")

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class UserProfile(BaseModel):
    id: str
    email: Optional[str]
    full_name: Optional[str]
    current_role: Optional[str]
    target_role: Optional[str]
    industry: Optional[str]
    selected_goals: List[str] = []
    skills: List[str] = []
    onboarding_completed: bool = False

class MessageResponse(BaseModel):
    success: bool
    message: Optional[str] = None
    url: Optional[str] = None

class TokenResponse(BaseModel): # Renamed from SessionResponse to avoid confusion with SQLAlchemy Session
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserProfile


class RefreshRequest(BaseModel):
    refresh_token: str

# ---------------------------------------------------------------------------
# Helper: Workspace & Operational Context Initializer
# ---------------------------------------------------------------------------

def _initialize_user_workspace(db: Session, user_id: str, email: str, full_name: Optional[str]) -> None:
    """
    Autonomous Workspace Provisioning:
    Seeds the initial operational context (Profile, Tenant, and Onboarding Tasks)
    to ensure the user has a functional OS environment upon first login.
    """
    try:
        # 1. Provision User Profile
        # Check if profile already exists (e.g., from Google OAuth)
        profile_exists = db.query(Profile).filter(Profile.id == user_id).first()
        if not profile_exists:
            profile = Profile(
                id=user_id,
                email=email,
                full_name=full_name or email.split("@")[0],
                onboarding_completed=False,
            )
            db.add(profile)
            db.commit()
            db.refresh(profile)

        # 2. Seed Initial Operational Backlog (Relational Tasks)
        # This is where you would seed initial data for a new user.
        # For now, we'll leave this commented out to avoid mock data.
        # tasks = get_initial_tasks(user_id)
        # db.add_all([Task(**t) for t in tasks])

        # 3. Initialize Talent Matrix (for immediate Analytics availability)
        # skills = get_initial_skills(user_id)
        # db.add_all([UserSkill(**s) for s in skills])
        
    except Exception as exc:
        print(f"[auth] Warning – Workspace initialization failed for {user_id}: {exc}")


# ---------------------------------------------------------------------------
# POST /signup
# ---------------------------------------------------------------------------

@router.post(
    "/signup",
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
async def signup_user(request: SignupRequest, db: Session = Depends(get_db)):
    """
    Registers a new user with email and password, and seeds their workspace.
    """
    # In a full Google OAuth transition, this endpoint might be removed or
    # adapted for users who prefer email/password over Google.
    # For now, it's a simplified version.
    existing_user = db.query(Profile).filter(Profile.email == request.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="User with this email already exists.")

    # Create a new user profile in your database
    new_user_id = f"user_{len(db.query(Profile).all()) + 1}" # Simple mock ID
    new_profile = Profile(
        id=new_user_id,
        email=request.email,
        full_name=request.full_name,
        password_hash=get_password_hash(request.password), # Hash the password
        onboarding_completed=False
    )
    db.add(new_profile)
    db.commit()
    db.refresh(new_profile)

    # Generate application-specific JWTs
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    refresh_token_expires = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    access_token = create_access_token(data={"sub": new_user_id, "email": request.email}, expires_delta=access_token_expires)
    refresh_token = create_refresh_token(data={"sub": new_user_id, "email": request.email}, expires_delta=refresh_token_expires)

    # Fully provision the Nexus OS workspace context
    _initialize_user_workspace(db, new_user_id, request.email, request.full_name)

    # For a simplified custom auth, we assume immediate login after signup
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=int(access_token_expires.total_seconds()),
        user=UserProfile(
            id=new_user_id,
            email=request.email,
            full_name=request.full_name,
            current_role=new_profile.current_role,
            target_role=new_profile.target_role,
            industry=new_profile.industry,
            selected_goals=new_profile.selected_goals,
            skills=new_profile.skills,
            onboarding_completed=new_profile.onboarding_completed,
        )
    )


# ---------------------------------------------------------------------------
# POST /login
# ---------------------------------------------------------------------------

@router.post(
    "/login",
    summary="Sign in with email and password",
)
async def login_user(request: LoginRequest, db: Session = Depends(get_db)):
    """
    Authenticates a user with email and password, returning an application JWT.
    """
    # In a full Google OAuth transition, this endpoint might be removed or
    # adapted for users who prefer email/password over Google.
    # For now, it's a simplified version.
    
    # Authenticate user (check email and password)
    user_profile = db.query(Profile).filter(Profile.email == request.email).first()
    if not user_profile:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Verify password (using placeholder for now)
    if not user_profile.password_hash or not verify_password(request.password, user_profile.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    # Generate application-specific JWTs
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    refresh_token_expires = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    access_token = create_access_token(data={"sub": user_profile.id, "email": user_profile.email}, expires_delta=access_token_expires)
    refresh_token = create_refresh_token(data={"sub": user_profile.id, "email": user_profile.email}, expires_delta=refresh_token_expires)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=int(access_token_expires.total_seconds()),
        user=UserProfile(
            id=user_profile.id,
            email=user_profile.email,
            full_name=user_profile.full_name,
            current_role=user_profile.current_role,
            target_role=user_profile.target_role,
            industry=user_profile.industry,
            selected_goals=user_profile.selected_goals,
            skills=user_profile.skills,
            onboarding_completed=user_profile.onboarding_completed,
        )
    )


# ---------------------------------------------------------------------------
# POST /logout
# ---------------------------------------------------------------------------

@router.post(
    "/logout",
    summary="Sign out and invalidate the current session",
)
async def logout_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
):
    """
    Client-side logout. For stateless JWTs, the primary action is for the
    client to discard its locally stored tokens.
    """
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="No token provided.",
        )

    return MessageResponse(success=True, message="Logged out successfully.")

@router.get(
    "/me",
    summary="Return the authenticated user's profile",
)
async def get_me(current_user=Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Returns the authenticated user's profile from the database.
    Requires a valid `Authorization: Bearer <access_token>` header.
    """
    user_profile = db.query(Profile).filter(Profile.id == current_user.id).first()
    if not user_profile:
        raise HTTPException(status_code=404, detail="User profile not found.")
    return UserProfile(
        id=user_profile.id,
        email=user_profile.email,
        full_name=user_profile.full_name,
        current_role=user_profile.current_role,
        target_role=user_profile.target_role,
        industry=user_profile.industry,
        selected_goals=user_profile.selected_goals,
        skills=user_profile.skills,
        onboarding_completed=user_profile.onboarding_completed,
    )


# ---------------------------------------------------------------------------
# POST /refresh
# ---------------------------------------------------------------------------

@router.post(
    "/refresh",
    summary="Refresh an expired access token",
    response_model=TokenResponse
)
async def refresh_session(request: RefreshRequest, db: Session = Depends(get_db)):
    """
    Exchanges a valid `refresh_token` for a new access/refresh token pair.
    """
    payload = decode_token(request.refresh_token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    user_email = payload.get("email")
    if not user_id or not user_email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token payload.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Fetch the full user profile for the TokenResponse
    user_profile = db.query(Profile).filter(Profile.id == user_id).first()
    if not user_profile:
        raise HTTPException(status_code=404, detail="User profile not found for refresh.")

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    refresh_token_expires = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    new_access_token = create_access_token(data={"sub": user_id, "email": user_email}, expires_delta=access_token_expires)
    new_refresh_token = create_refresh_token(data={"sub": user_id, "email": user_email}, expires_delta=refresh_token_expires)

    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
        expires_in=int(access_token_expires.total_seconds()),
        user=UserProfile(
            id=user_profile.id,
            email=user_profile.email,
            full_name=user_profile.full_name,
            current_role=user_profile.current_role,
            target_role=user_profile.target_role,
            industry=user_profile.industry,
            selected_goals=user_profile.selected_goals,
            skills=user_profile.skills,
            onboarding_completed=user_profile.onboarding_completed,
        )
    )

@router.get("/authorize/google")
async def authorize_google():
    """
    Generates the Google OAuth URL for the frontend to redirect to for sign-in.
    """
    google_auth_url = (
        "https://accounts.google.com/o/oauth2/v2/auth?"
        f"client_id={settings.GOOGLE_CLIENT_ID}&"
        f"redirect_uri={settings.GOOGLE_REDIRECT_URI}&"
        "response_type=code&"
        "scope=openid%20email%20profile%20https://www.googleapis.com/auth/gmail.modify&" # Add required scopes
        "access_type=offline" # To get a refresh token
    )
    return MessageResponse(success=True, url=google_auth_url)

@router.get("/google/callback", response_model=TokenResponse) # Ensure response_model is set
async def google_oauth_callback(code: str, db: Session = Depends(get_db)):
    """
    Handles the Google OAuth callback, exchanges the authorization code for tokens,
    and creates/logs in the user.
    """
    try:
        async with httpx.AsyncClient() as client:
            # Exchange authorization code for tokens
            token_url = "https://oauth2.googleapis.com/token"
            token_payload = {
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            }
            try:
                token_response = await client.post(token_url, data=token_payload)
            except httpx.RequestError as exc:
                raise HTTPException(status_code=502, detail=f"Network error contacting Google token endpoint: {exc}")
            token_data = token_response.json()

            if "error" in token_data:
                raise HTTPException(status_code=400, detail=token_data.get("error_description", "Google token exchange failed"))

            id_token = token_data["id_token"]
            access_token_google = token_data["access_token"]
            refresh_token_google = token_data.get("refresh_token") # May not be present on subsequent calls

            # Verify ID token and get user info
            userinfo_url = "https://www.googleapis.com/oauth2/v3/userinfo"
            try:
                userinfo_response = await client.get(userinfo_url, headers={"Authorization": f"Bearer {access_token_google}"})
            except httpx.RequestError as exc:
                raise HTTPException(status_code=502, detail=f"Network error contacting Google userinfo endpoint: {exc}")
            user_info = userinfo_response.json()

            google_id = user_info["sub"]
            email = user_info["email"]
            full_name = user_info.get("name")

            # Find or create user in your database
            user_profile = db.query(Profile).filter(Profile.google_id == google_id).first()

            if not user_profile:
                # New user, create profile
                user_profile = Profile(
                    id=f"google_{google_id}", # Use a unique ID for your system
                    google_id=google_id,
                    email=email,
                    full_name=full_name,
                    onboarding_completed=False
                )
                db.add(user_profile)
                db.commit()
                db.refresh(user_profile)
                _initialize_user_workspace(db, user_profile.id, email, full_name)

            # Generate application-specific JWTs
            access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
            refresh_token_expires = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
            app_access_token = create_access_token(data={"sub": user_profile.id, "email": user_profile.email}, expires_delta=access_token_expires)
            app_refresh_token = create_refresh_token(data={"sub": user_profile.id, "email": user_profile.email}, expires_delta=refresh_token_expires)

            return TokenResponse(
                access_token=app_access_token,
                refresh_token=app_refresh_token,
                token_type="bearer",
                expires_in=int(access_token_expires.total_seconds()),
                user=UserProfile(
                    id=user_profile.id,
                    email=user_profile.email,
                    full_name=user_profile.full_name,
                    current_role=user_profile.current_role,
                    target_role=user_profile.target_role,
                    industry=user_profile.industry,
                    selected_goals=user_profile.selected_goals,
                    skills=user_profile.skills,
                    onboarding_completed=user_profile.onboarding_completed,
                )
            )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OAuth initiation failed: {str(e)}")