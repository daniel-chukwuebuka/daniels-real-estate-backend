import json
from datetime import date, datetime, timezone
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from app.api.deps import MANAGER_ROLES, current_user, require_roles, scope_query
from app.core.database import get_db
from app.models.models import (Agent, Document, Lease, MaintenanceRequest, Notification,
                               Payment, Property, Role, Tenant, User)
from app.schemas.schemas import (AgentIn, AgentOut, DocumentOut, LeaseIn, LeaseOut,
                                 MaintenanceIn, MaintenanceOut, NotificationIn, NotificationOut,
                                 PaymentIn, PaymentOut, PropertyIn, PropertyOut, TenantIn, TenantOut)
from app.services.notifications import notify
from app.services.payments import new_transaction_reference, verify_webhook_signature
from app.services.storage import presigned_url, read_local, save_upload

router = APIRouter(tags=["Daniel’s Real Estate"])
manager = require_roles(*MANAGER_ROLES)


def paginate(query, page: int, page_size: int):
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def get_scoped(db, model, item_id, user):
    item = scope_query(db.query(model), model, user).filter(model.id == item_id).first()
    if not item:
        raise HTTPException(404, "Record not found or not accessible")
    return item


def crud(collection_model, in_schema, out_schema, path, search_fields):
    r = APIRouter(prefix=f"/{path}", tags=[path.title()])

    @r.get("", response_model=dict)
    def list_items(search: str = "", page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                   db: Session = Depends(get_db), user: User = Depends(current_user)):
        q = scope_query(db.query(collection_model), collection_model, user)
        if search:
            q = q.filter(or_(*[getattr(collection_model, f).ilike(f"%{search}%") for f in search_fields]))
        result = paginate(q.order_by(collection_model.id.desc()), page, page_size)
        result["items"] = [out_schema.model_validate(i).model_dump(mode="json") for i in result["items"]]
        return result

    @r.post("", response_model=out_schema, status_code=status.HTTP_201_CREATED)
    def create_item(payload: in_schema, db: Session = Depends(get_db), user: User = Depends(manager)):
        data = payload.model_dump()
        for key in ("image_urls", "attachment_urls"):
            if key in data:
                data[key] = json.dumps(data[key])
        item = collection_model(owner_id=user.id, **data)
        db.add(item)
        db.commit()
        db.refresh(item)
        return item

    @r.get("/{item_id}", response_model=out_schema)
    def get_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
        return get_scoped(db, collection_model, item_id, user)

    @r.put("/{item_id}", response_model=out_schema)
    def update_item(item_id: int, payload: in_schema, db: Session = Depends(get_db), user: User = Depends(manager)):
        item = get_scoped(db, collection_model, item_id, user)
        data = payload.model_dump()
        for key in ("image_urls", "attachment_urls"):
            if key in data:
                data[key] = json.dumps(data[key])
        for key, value in data.items():
            setattr(item, key, value)
        db.commit()
        db.refresh(item)
        return item

    @r.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_item(item_id: int, db: Session = Depends(get_db), user: User = Depends(manager)):
        item = get_scoped(db, collection_model, item_id, user)
        db.delete(item)
        db.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    return r


router.include_router(crud(Property, PropertyIn, PropertyOut, "properties", ["name", "location", "property_type", "status"]))
router.include_router(crud(Tenant, TenantIn, TenantOut, "tenants", ["full_name", "email", "status"]))
router.include_router(crud(Agent, AgentIn, AgentOut, "agents", ["full_name", "email", "area"]))
router.include_router(crud(Lease, LeaseIn, LeaseOut, "leases", ["status"]))
router.include_router(crud(MaintenanceRequest, MaintenanceIn, MaintenanceOut, "maintenance", ["title", "property_name", "status", "assignee"]))


@router.get("/properties/search/advanced", tags=["Properties"])
def search_properties(status_filter: str | None = None, property_type: str | None = None,
                      location: str | None = None, min_price: float | None = None,
                      max_price: float | None = None, db: Session = Depends(get_db),
                      user: User = Depends(current_user)):
    q = scope_query(db.query(Property), Property, user)
    if status_filter:
        q = q.filter(Property.status == status_filter)
    if property_type:
        q = q.filter(Property.property_type == property_type)
    if location:
        q = q.filter(Property.location.ilike(f"%{location}%"))
    if min_price is not None:
        q = q.filter(Property.price >= min_price)
    if max_price is not None:
        q = q.filter(Property.price <= max_price)
    return [PropertyOut.model_validate(p).model_dump(mode="json") for p in q.all()]


@router.patch("/properties/{property_id}/availability", tags=["Properties"])
def set_availability(property_id: int, status_value: str, db: Session = Depends(get_db),
                     user: User = Depends(manager)):
    if status_value not in ("Available", "Occupied", "Maintenance"):
        raise HTTPException(422, "Status must be Available, Occupied or Maintenance")
    prop = get_scoped(db, Property, property_id, user)
    prop.status = status_value
    db.commit()
    notify(db, user.id, "Property updated", f"{prop.name} is now {status_value}.", "Property update")
    return {"id": prop.id, "status": prop.status}


@router.post("/properties/{property_id}/photos", tags=["Properties"])
async def upload_property_photo(property_id: int, file: UploadFile = File(...),
                                db: Session = Depends(get_db), user: User = Depends(manager)):
    prop = get_scoped(db, Property, property_id, user)
    key = save_upload(file.filename, await file.read(), file.content_type)
    images = json.loads(prop.image_urls or "[]")
    images.append(key)
    prop.image_urls = json.dumps(images)
    db.commit()
    return {"property_id": prop.id, "image_key": key, "images": images}


@router.get("/leases/expiring", tags=["Leases"])
def expiring_leases(within_days: int = 60, db: Session = Depends(get_db), user: User = Depends(current_user)):
    from datetime import timedelta
    q = scope_query(db.query(Lease), Lease, user).filter(
        Lease.end_date <= date.today() + timedelta(days=within_days), Lease.end_date >= date.today())
    return [LeaseOut.model_validate(x).model_dump(mode="json") for x in q.all()]


# ---- Payments ----
payments_router = crud(Payment, PaymentIn, PaymentOut, "payments", ["tenant_name", "property_name", "status"])
router.include_router(payments_router)


@router.post("/payments/{payment_id}/initiate", tags=["Payments"])
def initiate_payment(payment_id: int, db: Session = Depends(get_db), user: User = Depends(manager)):
    """Prepare a provider checkout. The payment stays Pending until the provider
    webhook verifies it — this endpoint never marks a payment as paid."""
    payment = get_scoped(db, Payment, payment_id, user)
    payment.transaction_reference = payment.transaction_reference or new_transaction_reference()
    payment.status = "Pending"
    db.commit()
    return {"payment_id": payment.id, "transaction_reference": payment.transaction_reference,
            "amount": payment.amount, "status": payment.status,
            "message": "Send the tenant to your configured payment provider checkout with this reference."}


@router.post("/payments/webhook", tags=["Payments"])
async def payment_webhook(request: Request, db: Session = Depends(get_db)):
    payload = await request.body()
    signature = request.headers.get("x-paystack-signature") or request.headers.get("verif-hash")
    if not verify_webhook_signature(payload, signature):
        raise HTTPException(401, "Invalid payment webhook signature")
    data = json.loads(payload)
    reference = (data.get("data") or {}).get("reference") or data.get("reference")
    payment = db.query(Payment).filter(Payment.transaction_reference == reference).first()
    if not payment:
        raise HTTPException(404, "Payment reference not found")
    payment.status = "Paid"
    payment.paid_at = datetime.now(timezone.utc)
    db.commit()
    notify(db, payment.owner_id, "Rent payment received",
           f"{payment.tenant_name} paid for {payment.property_name}.", "Rent reminder")
    return {"message": "Payment verified and recorded."}


@router.get("/payments/{payment_id}/receipt", tags=["Payments"])
def payment_receipt(payment_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = get_scoped(db, Payment, payment_id, user)
    text = (f"Daniel’s Real Estate\nPayment Receipt\nTenant: {p.tenant_name}\nProperty: {p.property_name}\n"
            f"Amount: NGN {p.amount:,.0f}\nStatus: {p.status}\nDue date: {p.due_date}\n"
            f"Method: {p.method}\nReference: {p.transaction_reference or 'N/A'}")
    return Response(text, media_type="text/plain",
                    headers={"Content-Disposition": f'attachment; filename="receipt-{p.id}.txt"'})


@router.patch("/maintenance/{item_id}/status", tags=["Maintenance"])
def maintenance_status(item_id: int, status_value: str, db: Session = Depends(get_db),
                       user: User = Depends(manager)):
    if status_value not in ("Open", "In progress", "Completed"):
        raise HTTPException(422, "Invalid maintenance status")
    item = get_scoped(db, MaintenanceRequest, item_id, user)
    item.status = status_value
    db.commit()
    notify(db, user.id, "Maintenance update", f"{item.title} is now {status_value}.", "Maintenance update")
    return {"id": item.id, "status": item.status}


# ---- Documents ----
@router.post("/documents/upload", response_model=DocumentOut, tags=["Documents"], status_code=201)
async def upload_document(category: str = Form(...), property_name: str | None = Form(None),
                          tenant_name: str | None = Form(None), file: UploadFile = File(...),
                          db: Session = Depends(get_db), user: User = Depends(manager)):
    key = save_upload(file.filename, await file.read(), file.content_type)
    doc = Document(owner_id=user.id, name=file.filename, category=category,
                   property_name=property_name, tenant_name=tenant_name,
                   storage_key=key, content_type=file.content_type)
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return doc


@router.get("/documents", tags=["Documents"])
def list_documents(search: str = "", db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = scope_query(db.query(Document), Document, user)
    if search:
        q = q.filter(or_(Document.name.ilike(f"%{search}%"), Document.category.ilike(f"%{search}%"),
                         Document.property_name.ilike(f"%{search}%"), Document.tenant_name.ilike(f"%{search}%")))
    return [DocumentOut.model_validate(d).model_dump(mode="json") for d in q.order_by(Document.id.desc()).all()]


@router.get("/documents/{document_id}/download", tags=["Documents"])
def download_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = get_scoped(db, Document, document_id, user)
    url = presigned_url(doc.storage_key)
    if url:
        return {"download_url": url, "expires_in_seconds": 900}
    content = read_local(doc.storage_key)
    if content is None:
        raise HTTPException(404, "Stored file not found")
    return Response(content, media_type=doc.content_type or "application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{doc.name}"'})


@router.delete("/documents/{document_id}", status_code=204, tags=["Documents"])
def delete_document(document_id: int, db: Session = Depends(get_db), user: User = Depends(manager)):
    doc = get_scoped(db, Document, document_id, user)
    db.delete(doc)
    db.commit()
    return Response(status_code=204)


# ---- Notifications ----
@router.get("/notifications", response_model=list[NotificationOut], tags=["Notifications"])
def list_notifications(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return db.query(Notification).filter(Notification.user_id == user.id).order_by(Notification.id.desc()).all()


@router.post("/notifications", response_model=NotificationOut, tags=["Notifications"], status_code=201)
def create_notification(payload: NotificationIn, db: Session = Depends(get_db), user: User = Depends(manager)):
    return notify(db, user.id, payload.title, payload.body, payload.type, email=user.email)


@router.patch("/notifications/{notification_id}/read", tags=["Notifications"])
def mark_read(notification_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = db.query(Notification).filter(Notification.id == notification_id,
                                         Notification.user_id == user.id).first()
    if not item:
        raise HTTPException(404, "Notification not found")
    item.is_read = True
    db.commit()
    return {"id": item.id, "is_read": True}


@router.post("/notifications/generate-reminders", tags=["Notifications"])
def generate_reminders(db: Session = Depends(get_db), user: User = Depends(manager)):
    """Create rent, overdue and lease-expiry notifications from database records."""
    created = 0
    today = date.today()
    for p in scope_query(db.query(Payment), Payment, user).filter(Payment.status != "Paid").all():
        if p.due_date < today:
            p.status = "Overdue"
            notify(db, user.id, "Overdue payment", f"{p.tenant_name} owes rent for {p.property_name}.", "Overdue payment")
            created += 1
        elif (p.due_date - today).days <= 7:
            notify(db, user.id, "Rent reminder", f"Rent for {p.property_name} is due on {p.due_date}.", "Rent reminder")
            created += 1
    from datetime import timedelta
    for lease in scope_query(db.query(Lease), Lease, user).filter(
            Lease.end_date <= today + timedelta(days=60), Lease.end_date >= today).all():
        notify(db, user.id, "Lease expiring soon", f"A lease ends on {lease.end_date}.", "Lease expiration")
        created += 1
    db.commit()
    return {"notifications_created": created}


# ---- Reports ----
@router.get("/reports/dashboard", tags=["Reports"])
def dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)):
    props = scope_query(db.query(Property), Property, user)
    total = props.count()
    occupied = props.filter(Property.status == "Occupied").count()
    payments = scope_query(db.query(Payment), Payment, user)
    return {
        "app": "Daniel’s Real Estate",
        "total_properties": total,
        "available_properties": props.filter(Property.status == "Available").count(),
        "occupied_properties": occupied,
        "occupancy_rate": round(occupied / total * 100, 2) if total else 0,
        "total_tenants": scope_query(db.query(Tenant), Tenant, user).count(),
        "total_agents": scope_query(db.query(Agent), Agent, user).count(),
        "rental_income_collected": payments.filter(Payment.status == "Paid").with_entities(func.coalesce(func.sum(Payment.amount), 0)).scalar(),
        "pending_payments": payments.filter(Payment.status == "Pending").count(),
        "overdue_payments": payments.filter(Payment.status == "Overdue").count(),
        "outstanding_amount": payments.filter(Payment.status != "Paid").with_entities(func.coalesce(func.sum(Payment.amount), 0)).scalar(),
        "maintenance_requests": scope_query(db.query(MaintenanceRequest), MaintenanceRequest, user).filter(MaintenanceRequest.status != "Completed").count(),
        "maintenance_expenses": scope_query(db.query(MaintenanceRequest), MaintenanceRequest, user).with_entities(func.coalesce(func.sum(MaintenanceRequest.cost), 0)).scalar(),
    }


@router.get("/reports/monthly-income", tags=["Reports"])
def monthly_income(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = (scope_query(db.query(Payment), Payment, user)
            .filter(Payment.status == "Paid", Payment.paid_at.isnot(None)).all())
    buckets: dict[str, float] = {}
    for p in rows:
        key = p.paid_at.strftime("%Y-%m")
        buckets[key] = buckets.get(key, 0) + p.amount
    return [{"month": k, "income": v} for k, v in sorted(buckets.items())]


@router.get("/reports/property-performance", tags=["Reports"])
def property_performance(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return [{"id": p.id, "name": p.name, "status": p.status, "annual_rent": p.price,
             "location": p.location} for p in scope_query(db.query(Property), Property, user).all()]
