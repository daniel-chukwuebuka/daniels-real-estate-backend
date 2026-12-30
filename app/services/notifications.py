from sqlalchemy.orm import Session
from app.models.models import Notification
from app.services.email import send_email

def notify(db: Session, user_id: int, title: str, body: str, type_: str = "General", email: str | None = None) -> Notification:
    item = Notification(user_id=user_id, title=title, body=body, type=type_)
    db.add(item)
    db.commit()
    db.refresh(item)
    if email:
        send_email(email, f"Daniel’s Real Estate — {title}", body)
    return item
