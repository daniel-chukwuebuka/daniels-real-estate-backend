from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import decode_token
from app.models.models import Role, User

bearer = HTTPBearer()
ADMIN_ROLES = {Role.SUPER_ADMIN, Role.ADMIN}
MANAGER_ROLES = {Role.SUPER_ADMIN, Role.ADMIN, Role.PROPERTY_MANAGER, Role.LANDLORD, Role.AGENT}

def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)) -> User:
    try:
        payload = decode_token(credentials.credentials)
        if payload.get("type") != "access":
            raise ValueError("wrong token type")
        user = db.get(User, int(payload["sub"]))
    except (JWTError, ValueError, KeyError, TypeError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found or inactive")
    return user

def require_roles(*roles: Role):
    def checker(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Your role cannot perform this action")
        return user
    return checker

def scope_query(query, model, user: User):
    """Admins see all records; everyone else only their own company records."""
    if user.role in ADMIN_ROLES:
        return query
    return query.filter(model.owner_id == user.id)
