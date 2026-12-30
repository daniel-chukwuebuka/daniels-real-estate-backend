from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from app.models.models import Role


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: Role = Role.TENANT
    company: str = "Daniel’s Real Estate"
    phone: str | None = None


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserOut(ORMModel):
    id: int
    full_name: str
    email: EmailStr
    role: Role
    company: str
    phone: str | None
    is_active: bool


class PropertyIn(BaseModel):
    name: str
    property_type: str
    location: str
    address: str
    description: str
    price: float = Field(ge=0)
    bedrooms: int = Field(default=0, ge=0)
    bathrooms: int = Field(default=0, ge=0)
    size_sqm: float = Field(default=0, ge=0)
    status: str = "Available"
    owner_name: str | None = None
    agent_id: int | None = None
    image_urls: list[str] = []


class PropertyOut(PropertyIn, ORMModel):
    id: int
    owner_id: int
    image_urls: str
    created_at: datetime


class TenantIn(BaseModel):
    full_name: str
    email: EmailStr
    phone: str | None = None
    status: str = "Active"


class TenantOut(TenantIn, ORMModel):
    id: int
    owner_id: int


class AgentIn(BaseModel):
    full_name: str
    email: EmailStr
    phone: str | None = None
    area: str | None = None
    activity_notes: str | None = None


class AgentOut(AgentIn, ORMModel):
    id: int
    owner_id: int


class LeaseIn(BaseModel):
    property_id: int
    tenant_id: int
    start_date: date
    end_date: date
    rent_amount: float = Field(ge=0)
    status: str = "Active"


class LeaseOut(LeaseIn, ORMModel):
    id: int
    owner_id: int


class PaymentIn(BaseModel):
    lease_id: int | None = None
    tenant_name: str
    property_name: str
    amount: float = Field(gt=0)
    due_date: date
    status: str = "Pending"
    method: str = "Bank transfer"
    provider: str | None = None
    transaction_reference: str | None = None


class PaymentOut(PaymentIn, ORMModel):
    id: int
    owner_id: int
    paid_at: datetime | None


class MaintenanceIn(BaseModel):
    property_id: int | None = None
    title: str
    property_name: str
    tenant_name: str | None = None
    description: str | None = None
    priority: str = "Medium"
    status: str = "Open"
    assignee: str | None = None
    cost: float = Field(default=0, ge=0)
    attachment_urls: list[str] = []


class MaintenanceOut(MaintenanceIn, ORMModel):
    id: int
    owner_id: int
    attachment_urls: str


class DocumentOut(ORMModel):
    id: int
    owner_id: int
    name: str
    category: str
    property_name: str | None
    tenant_name: str | None
    content_type: str | None
    created_at: datetime


class NotificationIn(BaseModel):
    title: str
    body: str
    type: str = "General"


class NotificationOut(NotificationIn, ORMModel):
    id: int
    user_id: int
    is_read: bool
    created_at: datetime


class Page(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
