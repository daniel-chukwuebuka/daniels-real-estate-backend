import os
os.environ["DATABASE_URL"] = "sqlite:///./test_daniels_real_estate.db"
os.environ["SECRET_KEY"] = "test-secret-key-for-daniels-real-estate"
import pytest
from fastapi.testclient import TestClient
from app.core.database import Base, engine
from app.main import app

@pytest.fixture(scope="session", autouse=True)
def database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)

@pytest.fixture(scope="session")
def client(database):
    return TestClient(app)

@pytest.fixture(scope="session")
def auth_headers(client):
    client.post("/api/v1/auth/register", json={
        "full_name": "Daniel Chukwuebuka", "email": "daniel@danielsrealestate.com",
        "password": "strongpassword123", "role": "Property Manager"})
    res = client.post("/api/v1/auth/login", json={
        "email": "daniel@danielsrealestate.com", "password": "strongpassword123"})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}
