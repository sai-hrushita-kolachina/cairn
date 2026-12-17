"""Email/password and Google Identity Services authentication endpoints."""
import base64
import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from ..db.database import get_db
from .store import User, get_user_by_email

# ── in-memory rate limiter (5 requests per 60 seconds per IP per endpoint) ──
_RATE_LIMIT_WINDOW = 60
_RATE_LIMIT_MAX = 5
_rate_records: dict[tuple[str, str], list[float]] = defaultdict(list)


def _rate_limit(request: Request, endpoint: str):
    client_ip = request.client.host if request.client else "unknown"
    key = (client_ip, endpoint)
    now = time.time()
    records = [t for t in _rate_records[key] if now - t < _RATE_LIMIT_WINDOW]
    if len(records) >= _RATE_LIMIT_MAX:
        raise HTTPException(429, "Too many requests. Try again later.")
    records.append(now)
    _rate_records[key] = records

router = APIRouter(prefix='/api/auth', tags=['authentication'])
bearer = HTTPBearer(auto_error=False)
JWT_SECRET = os.getenv('JWT_SECRET')
if not JWT_SECRET:
    raise RuntimeError('JWT_SECRET environment variable is required')
JWT_ALGORITHM = 'HS256'
TOKEN_HOURS = int(os.getenv('ACCESS_TOKEN_HOURS', '24'))
GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID', '')

class RegisterBody(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class LoginBody(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class GoogleBody(BaseModel):
    credential: str = Field(min_length=20)

class SetPasswordBody(BaseModel):
    password: str = Field(min_length=8, max_length=128)

db_session = get_db


def _secret():
    if len(JWT_SECRET) < 32:
        raise HTTPException(
            503,
            "Authentication is not configured. Set a strong JWT_SECRET on the server.",
        )
    if JWT_SECRET.startswith("cairn-local-") and os.getenv("ENVIRONMENT", "development").lower() == "production":
        raise HTTPException(503, "Set a unique JWT_SECRET before deploying to production.")
    return JWT_SECRET

def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return 'scrypt$' + base64.urlsafe_b64encode(salt).decode() + '$' + base64.urlsafe_b64encode(digest).decode()

def _verify_password(password: str, encoded: str | None) -> bool:
    if not encoded:
        return False
    try:
        scheme, salt, expected = encoded.split('$', 2)
        if scheme != 'scrypt':
            return False
        actual = hashlib.scrypt(password.encode(), salt=base64.urlsafe_b64decode(salt), n=2**14, r=8, p=1)
        return hmac.compare_digest(base64.urlsafe_b64encode(actual).decode(), expected)
    except (ValueError, TypeError):
        return False

def _public(user: User):
    return {'id': user.id, 'name': user.name, 'email': user.email}

def _session(user: User):
    now = datetime.now(timezone.utc)
    token = jwt.encode({'sub': str(user.id), 'iat': now, 'exp': now + timedelta(hours=TOKEN_HOURS)}, _secret(), algorithm=JWT_ALGORITHM)
    return {'access_token': token, 'token_type': 'bearer', 'user': _public(user)}

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(db_session)):
    if not credentials: raise HTTPException(401, 'Sign in to continue.')
    try:
        payload = jwt.decode(credentials.credentials, _secret(), algorithms=[JWT_ALGORITHM])
        user_id = int(payload['sub'])
    except (jwt.PyJWTError, KeyError, ValueError): raise HTTPException(401, 'Your session has expired. Sign in again.')
    user = db.get(User, user_id)
    if not user: raise HTTPException(401, 'Your account is unavailable.')
    return user

@router.post('/register', status_code=201)
def register(body: RegisterBody, request: Request, db: Session = Depends(db_session)):
    _rate_limit(request, '/register')
    email = body.email.lower().strip()
    if get_user_by_email(db, email): raise HTTPException(409, 'An account with this email already exists. Sign in instead.')
    user = User(name=body.name.strip(), email=email, password_hash=_hash_password(body.password))
    db.add(user)
    try: db.commit(); db.refresh(user)
    except Exception:
        db.rollback(); raise HTTPException(409, 'Could not create this account. The email may already be registered.')
    return _session(user)

@router.post('/login', status_code=200)
def login(body: LoginBody, request: Request, db: Session = Depends(db_session)):
    _rate_limit(request, '/login')
    user = get_user_by_email(db, body.email.lower().strip())
    if not user or not _verify_password(body.password, user.password_hash):
        raise HTTPException(401, 'Email or password is incorrect.')
    return _session(user)

@router.post('/google')
def google_login(body: GoogleBody, request: Request, db: Session = Depends(db_session)):
    _rate_limit(request, '/google')
    if not GOOGLE_CLIENT_ID: raise HTTPException(503, 'Google sign-in is not configured on the server.')
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token
    except ImportError: raise HTTPException(503, 'Install google-auth to enable Google sign-in.')
    try:
        claims = id_token.verify_oauth2_token(body.credential, google_requests.Request(), GOOGLE_CLIENT_ID)
    except ValueError: raise HTTPException(401, 'Google credential is invalid or expired.')
    if not claims.get('email_verified') or not claims.get('email') or not claims.get('sub'):
        raise HTTPException(401, 'A verified Google email is required.')
    email = claims['email'].lower().strip()
    user = get_user_by_email(db, email)
    if user:
        if user.google_sub and user.google_sub != claims['sub']: raise HTTPException(409, 'This email is linked to a different Google account.')
        user.google_sub = claims['sub']
        user.email_verified = True
        if claims.get('picture'): user.picture = claims['picture']
        if not user.name: user.name = claims.get('name') or email.split('@')[0]
    else:
        user = User(name=claims.get('name') or email.split('@')[0], email=email, google_sub=claims['sub'], email_verified=True, picture=claims.get('picture'))
        db.add(user)
    db.commit(); db.refresh(user)
    return _session(user)

@router.post('/set-password')
def set_password(
    body: SetPasswordBody,
    user: User = Depends(current_user),
    db: Session = Depends(db_session),
):
    """Set or update password for the authenticated user. Allows Google users to log in with password."""
    user.password_hash = _hash_password(body.password)
    db.add(user)
    db.commit()
    db.refresh(user)
    return {'message': 'Password set successfully', 'user': _public(user)}

@router.get('/me')
def me(user: User = Depends(current_user)):
    return {'user': _public(user)}
