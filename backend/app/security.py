import hashlib
import hmac
import secrets
from datetime import datetime, timedelta

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import delete
from sqlalchemy.orm import Session

from .db import get_db
from .models import AuthToken, User

bearer = HTTPBearer(auto_error=False)
ITERATIONS = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = stored.split("$")
    actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ITERATIONS)
    return hmac.compare_digest(actual.hex(), digest)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(db: Session, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.add(AuthToken(token_hash=hash_token(token), user_id=user.id,
                     expires_at=datetime.now() + timedelta(hours=12)))
    db.commit()
    return token


def revoke_tokens(db: Session, user_id: int, keep: str | None = None) -> None:
    """비밀번호가 바뀌면 기존 로그인을 끊는다. keep은 남길 토큰."""
    query = delete(AuthToken).where(AuthToken.user_id == user_id)
    if keep:
        query = query.where(AuthToken.token_hash != hash_token(keep))
    db.execute(query)


def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)) -> User:
    row = db.get(AuthToken, hash_token(cred.credentials)) if cred else None
    user = db.get(User, row.user_id) if row and row.expires_at > datetime.now() else None
    if not user or not user.active:
        raise HTTPException(401, "로그인이 필요합니다.")
    return user


def require(*roles: str):
    def dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "권한이 없습니다.")
        return user
    return dependency
