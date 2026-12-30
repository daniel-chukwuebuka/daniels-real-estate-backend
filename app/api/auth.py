import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.api.deps import current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (create_access_token, create_refresh_token, decode_token,
                               hash_password, hash_token, verify_password)
from app.models.models import PasswordResetToken, RefreshToken, Role, User
from app.schemas.schemas import (ForgotPasswordIn, LoginIn, RefreshIn, RegisterIn,
                                 ResetPasswordIn, TokenOut, UserOut)
from app.services.email import send_email
from app.services.notifications import notify

router = APIRouter(prefix="/auth", tags=["Authentication"])


def issue_tokens(db: Session, user: User) -> TokenOut:
    refresh = create_refresh_token(str(user.id))
    db.add(RefreshToken(user_id=user.id, token_hash=hash_token(refresh),
                        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)))
    db.commit()
    return TokenOut(access_token=create_access_token(str(user.id)), refresh_token=refresh)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email.lower()).first():
        raise HTTPException(409, "An account with this email already exists")
    # Public registration cannot grant administrator roles.
    role = payload.role if payload.role not in (Role.SUPER_ADMIN, Role.ADMIN) else Role.TENANT
    user = User(full_name=payload.full_name, email=payload.email.lower(),
                hashed_password=hash_password(payload.password), role=role,
                company=payload.company, phone=payload.phone)
    db.add(user)
    db.commit()
    db.refresh(user)
    notify(db, user.id, "Welcome to Daniel’s Real Estate",
           "Your account has been created successfully.", "Account activity", email=user.email)
    return user


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(401, "Invalid email or password")
    if not user.is_active:
        raise HTTPException(403, "Account is inactive")
    return issue_tokens(db, user)


@router.post("/refresh", response_model=TokenOut)
def refresh(payload: RefreshIn, db: Session = Depends(get_db)):
    try:
        data = decode_token(payload.refresh_token)
        if data.get("type") != "refresh":
            raise ValueError
    except Exception:
        raise HTTPException(401, "Invalid refresh token")
    record = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_token(payload.refresh_token)).first()
    if not record or record.revoked or record.expires_at < datetime.now(timezone.utc):
        raise HTTPException(401, "Refresh token expired or revoked")
    record.revoked = True  # rotate refresh tokens
    db.commit()
    user = db.get(User, record.user_id)
    return issue_tokens(db, user)


@router.post("/logout")
def logout(payload: RefreshIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    record = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_token(payload.refresh_token),
                                            RefreshToken.user_id == user.id).first()
    if record:
        record.revoked = True
        db.commit()
    return {"message": "Logged out. Refresh token invalidated."}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if user:
        token = secrets.token_urlsafe(32)
        db.add(PasswordResetToken(user_id=user.id, token_hash=hash_token(token),
                                  expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
        db.commit()
        send_email(user.email, "Daniel’s Real Estate — Password reset",
                   f"Use this token within 1 hour to reset your password: {token}")
    # Always return the same response to avoid account enumeration.
    return {"message": "If an account exists for that email, a reset token has been sent."}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordIn, db: Session = Depends(get_db)):
    record = db.query(PasswordResetToken).filter(
        PasswordResetToken.token_hash == hash_token(payload.token)).first()
    if not record or record.used or record.expires_at < datetime.now(timezone.utc):
        raise HTTPException(400, "Reset token is invalid or expired")
    user = db.get(User, record.user_id)
    user.hashed_password = hash_password(payload.new_password)
    record.used = True
    db.query(RefreshToken).filter(RefreshToken.user_id == user.id).update({"revoked": True})
    db.commit()
    return {"message": "Password reset successful. Please log in again."}
