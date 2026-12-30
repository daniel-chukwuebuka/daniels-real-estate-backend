# Daniel’s Real Estate — Backend API

Complete FastAPI backend for **Daniel’s Real Estate**, a professional real estate property management SaaS platform. It supports the Daniel’s Real Estate React frontend.

Stack: Python, FastAPI, PostgreSQL, SQLAlchemy, Alembic, Pydantic, JWT authentication, bcrypt password hashing, Pytest, Docker.

## Folder structure

```text
daniels-real-estate-backend/
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/            # Database migrations
├── app/
│   ├── api/
│   │   ├── auth.py          # Register, login, refresh, logout, password reset
│   │   ├── deps.py          # Current user + role-based access control
│   │   └── resources.py     # Properties, tenants, agents, leases, payments,
│   │                        # maintenance, documents, notifications, reports
│   ├── core/
│   │   ├── config.py        # Environment settings
│   │   ├── database.py      # SQLAlchemy engine/session
│   │   └── security.py      # Password hashing + JWT
│   ├── models/models.py     # Users, properties, tenants, agents, leases,
│   │                        # payments, maintenance, documents, notifications
│   ├── schemas/schemas.py   # Pydantic request/response schemas
│   ├── services/            # S3/local storage, email, notifications, payments
│   └── main.py              # FastAPI app, CORS, logging, error handling
├── tests/                   # Pytest API tests
├── .env.example
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

## Run with Docker (API + PostgreSQL)

```bash
cp .env.example .env
# edit .env and set a long random SECRET_KEY
docker compose up --build
docker compose exec api alembic upgrade head
```

API: http://localhost:8000 · Swagger UI: http://localhost:8000/docs

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# create the PostgreSQL database, then:
alembic upgrade head
uvicorn app.main:app --reload
```

## Test with Swagger UI

1. Open http://localhost:8000/docs
2. `POST /api/v1/auth/register` — create a user (roles: Property Manager, Landlord, Real Estate Agent, Tenant; administrator roles cannot be self-granted)
3. `POST /api/v1/auth/login` — copy the `access_token`
4. Click **Authorize** and paste the token
5. Try properties, tenants, payments, maintenance, documents and reports

## API endpoints

Base path: `/api/v1`

- Auth: `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/forgot-password`, `POST /auth/reset-password`
- Properties: `GET/POST /properties`, `GET/PUT/DELETE /properties/{id}`, `GET /properties/search/advanced`, `PATCH /properties/{id}/availability`, `POST /properties/{id}/photos`
- Tenants: `GET/POST /tenants`, `GET/PUT/DELETE /tenants/{id}`
- Agents: `GET/POST /agents`, `GET/PUT/DELETE /agents/{id}`
- Leases: `GET/POST /leases`, `GET/PUT/DELETE /leases/{id}`, `GET /leases/expiring`
- Payments: `GET/POST /payments`, `GET/PUT/DELETE /payments/{id}`, `POST /payments/{id}/initiate`, `POST /payments/webhook`, `GET /payments/{id}/receipt`
- Maintenance: `GET/POST /maintenance`, `GET/PUT/DELETE /maintenance/{id}`, `PATCH /maintenance/{id}/status`
- Documents: `POST /documents/upload`, `GET /documents`, `GET /documents/{id}/download`, `DELETE /documents/{id}`
- Notifications: `GET/POST /notifications`, `PATCH /notifications/{id}/read`, `POST /notifications/generate-reminders`
- Reports: `GET /reports/dashboard`, `GET /reports/monthly-income`, `GET /reports/property-performance`

List endpoints support `search`, `page` and `page_size`.

## Security

- bcrypt password hashing; JWT access tokens plus rotating, revocable refresh tokens
- Role-based access control: Super Administrator, Administrator, Property Manager, Landlord, Real Estate Agent, Tenant
- Record ownership scoping: non-admin users only see their own properties, tenants, payments and documents
- Consistent error responses, request validation, CORS, logging
- Documents stored privately in Amazon S3 (when `AWS_S3_BUCKET` is set) with short-lived presigned download URLs; local `uploads/` fallback for development
- Payments are never marked paid by the API itself: `/payments/{id}/initiate` creates a transaction reference and keeps status Pending until the provider webhook signature is verified

## Environment variables

See `.env.example`: database URL, secret key, token lifetimes, CORS origins, AWS S3, SMTP email and payment provider settings. Never commit a real `.env`.

## Tests

```bash
pytest -q
```

Tests cover health, auth, protected endpoints, property CRUD, dashboard statistics from database records, tenant/payment/receipt flow, payment initiation staying Pending, and cross-user data isolation.
