def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["app"] == "Daniel’s Real Estate"

def test_register_login_and_me(client, auth_headers):
    res = client.get("/api/v1/auth/me", headers=auth_headers)
    assert res.status_code == 200
    assert res.json()["email"] == "daniel@danielsrealestate.com"

def test_protected_endpoint_requires_token(client):
    assert client.get("/api/v1/properties").status_code in (401, 403)

def test_property_crud_and_dashboard(client, auth_headers):
    payload = {"name": "Emerald Court Duplex", "property_type": "Duplex",
               "location": "Lekki, Lagos", "address": "12 Admiralty Way",
               "description": "Modern duplex", "price": 4500000, "bedrooms": 5,
               "bathrooms": 6, "size_sqm": 480, "status": "Available",
               "owner_name": "Chief Emeka Obi", "image_urls": []}
    created = client.post("/api/v1/properties", json=payload, headers=auth_headers)
    assert created.status_code == 201, created.text
    prop_id = created.json()["id"]
    listed = client.get("/api/v1/properties?search=Emerald", headers=auth_headers)
    assert listed.json()["total"] == 1
    updated = client.patch(f"/api/v1/properties/{prop_id}/availability?status_value=Occupied", headers=auth_headers)
    assert updated.json()["status"] == "Occupied"
    dash = client.get("/api/v1/reports/dashboard", headers=auth_headers)
    assert dash.status_code == 200
    assert dash.json()["total_properties"] >= 1
    assert dash.json()["occupancy_rate"] == 100.0
    assert client.delete(f"/api/v1/properties/{prop_id}", headers=auth_headers).status_code == 204

def test_tenant_payment_and_receipt(client, auth_headers):
    tenant = client.post("/api/v1/tenants", json={
        "full_name": "Ibrahim Sule", "email": "ibrahim@example.com",
        "phone": "+2348035550101", "status": "Active"}, headers=auth_headers)
    assert tenant.status_code == 201, tenant.text
    payment = client.post("/api/v1/payments", json={
        "tenant_name": "Ibrahim Sule", "property_name": "Palm Heights Apartments",
        "amount": 2800000, "due_date": "2027-01-15", "status": "Pending",
        "method": "Bank transfer"}, headers=auth_headers)
    assert payment.status_code == 201, payment.text
    initiated = client.post(f"/api/v1/payments/{payment.json()['id']}/initiate", headers=auth_headers)
    assert initiated.json()["status"] == "Pending"  # never faked as paid
    assert initiated.json()["transaction_reference"].startswith("DRE-")
    receipt = client.get(f"/api/v1/payments/{payment.json()['id']}/receipt", headers=auth_headers)
    assert "Daniel’s Real Estate" in receipt.text

def test_other_user_cannot_see_my_property(client, auth_headers):
    payload = {"name": "Private Villa", "property_type": "Villa", "location": "Ikoyi",
               "address": "1 Road", "description": "Private", "price": 1000000,
               "bedrooms": 4, "bathrooms": 4, "size_sqm": 300, "status": "Available", "image_urls": []}
    created = client.post("/api/v1/properties", json=payload, headers=auth_headers)
    prop_id = created.json()["id"]
    client.post("/api/v1/auth/register", json={
        "full_name": "Other Landlord", "email": "other@example.com",
        "password": "strongpassword123", "role": "Landlord"})
    login = client.post("/api/v1/auth/login", json={"email": "other@example.com", "password": "strongpassword123"})
    other = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get(f"/api/v1/properties/{prop_id}", headers=other).status_code == 404
