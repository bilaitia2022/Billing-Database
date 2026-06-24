import json
from datetime import datetime, timedelta
from app.database import db
from app.models.invoice import Invoice
from app.services.billing_service import BillingService

def test_tenant_context_middleware(client, bootstrap_data):
    # Case A: Request without tenant ID
    res = client.get("/api/v1/customers")
    assert res.status_code == 401
    assert "Tenant context required" in res.json["message"]

    # Case B: Request with non-existent tenant ID
    res = client.get("/api/v1/customers", headers={"X-Tenant-ID": "invalid-tenant-uuid"})
    assert res.status_code == 404
    assert "not found" in res.json["message"]

    # Case C: Request with correct tenant ID
    res = client.get("/api/v1/customers", headers={"X-Tenant-ID": bootstrap_data["tenant_a_id"]})
    assert res.status_code == 200
    assert len(res.json) == 1
    assert res.json[0]["email"] == "client@alpha.com"

    # Case D: Request GET /api/v1/tenants/current with correct tenant ID
    res = client.get("/api/v1/tenants/current", headers={"X-Tenant-ID": bootstrap_data["tenant_a_id"]})
    assert res.status_code == 200
    assert res.json["id"] == bootstrap_data["tenant_a_id"]
    assert res.json["tax_rate"] == 10.0



def test_cross_tenant_isolation_violation(client, bootstrap_data):
    # Customer B belongs to Tenant B. Let's try to query Customer B using Tenant A's headers.
    headers_a = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    
    # We attempt to create an invoice for Customer B (Tenant B) under Tenant A's context.
    payload = {
        "customer_id": bootstrap_data["cust_b_id"],
        "due_date": (datetime.utcnow() + timedelta(days=10)).isoformat() + "Z",
        "items": [{"name": "Consulting Services A", "quantity": 1, "unit_price": 100.00}]
    }
    res = client.post("/api/v1/invoices", headers=headers_a, json=payload)
    
    # This should fail because the repository's base class intercepts the ID mismatch and raises TenantAccessViolation (403)
    assert res.status_code == 403
    assert "TenantAccessViolation" in res.json["error_type"]
    assert "Access Denied" in res.json["message"]


def test_customer_creation_uniqueness(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    payload = {
        "name": "New Client",
        "email": "client@alpha.com", # already exists in bootstrapped data
        "currency": "USD"
    }
    
    # Duplicate email within tenant A should fail
    res = client.post("/api/v1/customers", headers=headers, json=payload)
    assert res.status_code == 400
    assert "already exists" in res.json["message"]

    # Creating with new email should succeed
    payload["email"] = "unique@alpha.com"
    res = client.post("/api/v1/customers", headers=headers, json=payload)
    assert res.status_code == 201
    assert res.json["name"] == "New Client"








def test_customer_editing(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    cust_id = bootstrap_data["cust_a_id"]

    # Retrieve current customer state
    get_res = client.get("/api/v1/customers", headers=headers)
    cust_data = [c for c in get_res.json if c["id"] == cust_id][0]
    assert cust_data["name"] == "Alpha Customer"

    # Edit details via PUT
    edit_payload = {
        "name": "Alpha Customer Edited",
        "email": "client-edited@alpha.com",
        "city": "Brisbane",
        "currency": "PGK" # PNG Kina
    }
    put_res = client.put(f"/api/v1/customers/{cust_id}", headers=headers, json=edit_payload)
    assert put_res.status_code == 200
    assert put_res.json["name"] == "Alpha Customer Edited"
    assert put_res.json["email"] == "client-edited@alpha.com"
    assert put_res.json["address"]["city"] == "Brisbane"
    assert put_res.json["currency"] == "PGK"


def test_custom_invoices_creation_and_modification(app, client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    cust_id = bootstrap_data["cust_a_id"]

    # 1. Create a custom invoice manually
    payload = {
        "customer_id": cust_id,
        "due_date": (datetime.utcnow() + timedelta(days=10)).isoformat() + "Z",
        "items": [
            {"name": "Custom Consulting Goods", "quantity": 2, "unit_price": 150.00, "tax_rate": 10.00},
            {"name": "Server Setup Support Service", "quantity": 1, "unit_price": 500.00, "tax_rate": 0.00}
        ]
    }
    create_res = client.post("/api/v1/invoices", headers=headers, json=payload)
    assert create_res.status_code == 201
    inv_id = create_res.json["id"]
    
    # Subtotal = (2 * 150) + 500 = 800. Tax = 30 + 0 = 30. Total = 830
    assert create_res.json["subtotal"] == 800.00
    assert create_res.json["tax_total"] == 30.00
    assert create_res.json["total"] == 830.00
    assert create_res.json["status"] == "sent"

    # 2. Modify items on the outstanding invoice via PUT
    edit_payload = {
        "due_date": (datetime.utcnow() + timedelta(days=15)).isoformat() + "Z",
        "items": [
            {"name": "Custom Consulting Goods", "quantity": 1, "unit_price": 150.00, "tax_rate": 10.00} # Reduced quantity
        ]
    }
    update_res = client.put(f"/api/v1/invoices/{inv_id}", headers=headers, json=edit_payload)
    assert update_res.status_code == 200
    # New subtotal = 150. New tax = 15. New total = 165
    assert update_res.json["subtotal"] == 150.00
    assert update_res.json["tax_total"] == 15.00
    assert update_res.json["total"] == 165.00
    assert update_res.json["amount_due"] == 165.00


def test_catalog_items_crud(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}

    # Create catalog item
    item_payload = {
        "name": "Local SaaS Support Package",
        "item_type": "services",
        "selling_price": 125.50,
        "description": "Premium 24/7 dedicated support package"
    }
    res = client.post("/api/v1/items", headers=headers, json=item_payload)
    assert res.status_code == 201
    assert res.json["name"] == "Local SaaS Support Package"
    assert res.json["item_type"] == "services"
    assert res.json["selling_price"] == 125.50

    # List catalog items
    list_res = client.get("/api/v1/items", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.json) == 1
    assert list_res.json[0]["name"] == "Local SaaS Support Package"

    # List add-ons
    addon_res = client.get("/api/v1/add-ons", headers=headers)
    assert addon_res.status_code == 200
    assert len(addon_res.json) >= 1


def test_invoice_html_number_formatting(app, client, bootstrap_data):
    from app.services.invoice_service import InvoiceService
    from app.repositories.invoice import InvoiceRepository
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    cust_id = bootstrap_data["cust_a_id"]

    # Create a custom invoice with large numbers
    payload = {
        "customer_id": cust_id,
        "due_date": (datetime.utcnow() + timedelta(days=10)).isoformat() + "Z",
        "items": [
            {"name": "Consulting Gold Tier Package", "quantity": 3, "unit_price": 4500.50, "tax_rate": 10.00}
        ]
    }
    create_res = client.post("/api/v1/invoices", headers=headers, json=payload)
    assert create_res.status_code == 201

    # Subtotal = 3 * 4500.50 = 13501.50
    # Tax = 10% of 13501.50 = 1350.15
    # Total = 14851.65
    assert create_res.json["subtotal"] == 13501.50
    assert create_res.json["tax_total"] == 1350.15
    assert create_res.json["total"] == 14851.65

    # Retrieve the generated invoice HTML from file system
    inv_id = create_res.json["id"]
    with app.app_context():
        inv_repo = InvoiceRepository(db.session, bootstrap_data["tenant_a_id"])
        invoice = inv_repo.get_by_id(inv_id)
        assert invoice is not None

        inv_service = InvoiceService(db.session, bootstrap_data["tenant_a_id"])
        html_content_path = inv_service.generate_html_invoice_file(invoice)

        # Read the file
        from pathlib import Path
        file_path = Path(invoice.pdf_path)
        assert file_path.exists()
        html_text = file_path.read_text()

        # Assert that numbers are formatted with commas for thousands
        assert "4,500.50" in html_text
        assert "13,501.50" in html_text
        assert "1,350.15" in html_text
        assert "14,851.65" in html_text


def test_rich_customer_creation(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    payload = {
        "display_name": "Acme Corp Ltd",
        "email": "contact@acme.com",
        "currency": "PGK",
        "customer_type": "business",
        "primary_contact_salutation": "Mr.",
        "primary_contact_first_name": "Wile",
        "primary_contact_last_name": "Coyote",
        "company_name": "Acme Corporation",
        "phone_work_code": "+675",
        "phone_work_number": "1234567",
        "phone_mobile_code": "+675",
        "phone_mobile_number": "7654321",
        "language": "English",
        "tax_rate": 10.0,
        "company_id": "CO-12345",
        "payment_terms": "due_on_receipt",
        "enable_portal": True,
        "documents": "contract.pdf",
        "website_url": "www.acme.com",
        "department": "Explosives",
        "designation": "Chief Mischief Officer",
        "x_url": "https://x.com/acme",
        "skype": "acme_skype",
        "facebook_url": "https://facebook.com/acme",
        "address_line1": "123 desert road",
        "city": "Canyon City",
        "country": "USA",
        "shipping_address_line1": "456 roadrunner lane",
        "shipping_city": "Valley City",
        "shipping_country": "USA",
        "remarks": "Frequent buyer of anvils."
    }

    res = client.post("/api/v1/customers", headers=headers, json=payload)
    assert res.status_code == 201
    
    data = res.json
    assert data["display_name"] == "Acme Corp Ltd"
    assert data["name"] == "Acme Corp Ltd"
    assert data["email"] == "contact@acme.com"
    assert data["currency"] == "PGK"
    assert data["customer_type"] == "business"
    assert data["primary_contact_salutation"] == "Mr."
    assert data["primary_contact_first_name"] == "Wile"
    assert data["primary_contact_last_name"] == "Coyote"
    assert data["company_name"] == "Acme Corporation"
    assert data["phone_work_code"] == "+675"
    assert data["phone_work_number"] == "1234567"
    assert data["phone_mobile_code"] == "+675"
    assert data["phone_mobile_number"] == "7654321"
    assert data["language"] == "English"
    assert data["tax_rate"] == 10.0
    assert data["company_id"] == "CO-12345"
    assert data["payment_terms"] == "due_on_receipt"
    assert data["enable_portal"] is True
    assert data["documents"] == "contract.pdf"
    assert data["website_url"] == "www.acme.com"
    assert data["department"] == "Explosives"
    assert data["designation"] == "Chief Mischief Officer"
    assert data["x_url"] == "https://x.com/acme"
    assert data["skype"] == "acme_skype"
    assert data["facebook_url"] == "https://facebook.com/acme"
    assert data["address"]["line1"] == "123 desert road"
    assert data["address"]["city"] == "Canyon City"
    assert data["address"]["country"] == "USA"
    assert data["shipping_address"]["line1"] == "456 roadrunner lane"
    assert data["shipping_address"]["city"] == "Valley City"
    assert data["shipping_address"]["country"] == "USA"
    assert data["remarks"] == "Frequent buyer of anvils."



