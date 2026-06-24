import json
from datetime import datetime, timedelta
from app.database import db
from app.models.quote import Quote
from app.models.invoice import Invoice

def test_quote_creation_and_isolation(client, bootstrap_data):
    # Tenant A headers
    headers_a = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    # Tenant B headers
    headers_b = {"X-Tenant-ID": bootstrap_data["tenant_b_id"]}

    # Create a quote for Customer A under Tenant A context
    payload = {
        "customer_id": bootstrap_data["cust_a_id"],
        "valid_until": (datetime.utcnow() + timedelta(days=10)).isoformat() + "Z",
        "items": [
            {"name": "Consulting Services", "quantity": 10, "unit_price": 100.00, "tax_rate": 10.00},
            {"name": "Setup Fee", "quantity": 1, "unit_price": 200.00, "tax_rate": 0.00}
        ]
    }
    
    # 1. Success case
    res = client.post("/api/v1/quotes", headers=headers_a, json=payload)
    assert res.status_code == 201
    quote_id = res.json["id"]
    assert res.json["quote_number"] == "QT-00001"
    # Subtotal: 10*100 + 1*200 = 1200. Tax: 10% of 1000 = 100. Total: 1300
    assert res.json["subtotal"] == 1200.00
    assert res.json["tax_total"] == 100.00
    assert res.json["total"] == 1300.00
    assert res.json["status"] == "sent"
    assert res.json["currency"] == "USD" # Inherited from Customer A

    # 2. Access violation case: Try to get Quote A using Tenant B context
    res = client.get(f"/api/v1/quotes/{quote_id}", headers=headers_b)
    assert res.status_code == 403
    assert "TenantAccessViolation" in res.json["error_type"]


def test_quote_modification(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}

    # Create quote
    payload = {
        "customer_id": bootstrap_data["cust_a_id"],
        "items": [{"name": "Item A", "quantity": 1, "unit_price": 50.00, "tax_rate": 10.00}]
    }
    res = client.post("/api/v1/quotes", headers=headers, json=payload)
    assert res.status_code == 201
    quote_id = res.json["id"]

    # Modify quote (status and items)
    edit_payload = {
        "status": "accepted",
        "items": [
            {"name": "Item A", "quantity": 2, "unit_price": 50.00, "tax_rate": 10.00},
            {"name": "Item B", "quantity": 1, "unit_price": 100.00, "tax_rate": 5.00}
        ]
    }
    res = client.put(f"/api/v1/quotes/{quote_id}", headers=headers, json=edit_payload)
    assert res.status_code == 200
    assert res.json["status"] == "accepted"
    # New subtotal: 2*50 + 1*100 = 200. New tax: 10% of 100 (10) + 5% of 100 (5) = 15. Total = 215
    assert res.json["subtotal"] == 200.00
    assert res.json["tax_total"] == 15.00
    assert res.json["total"] == 215.00


def test_quote_to_invoice_conversion_flow(app, client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    
    # Create a quote
    payload = {
        "customer_id": bootstrap_data["cust_a_id"],
        "items": [{"name": "Software Licensing", "quantity": 5, "unit_price": 120.00, "tax_rate": 10.00}]
    }
    res = client.post("/api/v1/quotes", headers=headers, json=payload)
    quote_id = res.json["id"]

    # Convert quote to invoice
    res_conv = client.post(f"/api/v1/quotes/{quote_id}/convert", headers=headers)
    assert res_conv.status_code == 201
    invoice_id = res_conv.json["id"]
    assert res_conv.json["invoice_number"] == "INV-00001"
    # Subtotal: 600, Tax: 60, Total: 660
    assert res_conv.json["subtotal"] == 600.00
    assert res_conv.json["tax_total"] == 60.00
    assert res_conv.json["total"] == 660.00
    assert res_conv.json["status"] == "sent"

    # Verify that the Quote status is updated and links to the Invoice
    res_quote = client.get(f"/api/v1/quotes/{quote_id}", headers=headers)
    assert res_quote.json["status"] == "converted"
    assert res_quote.json["converted_invoice_id"] == invoice_id

    # Verify that modifying the converted quote is blocked
    edit_payload = {"status": "sent"}
    res_edit = client.put(f"/api/v1/quotes/{quote_id}", headers=headers, json=edit_payload)
    assert res_edit.status_code == 400
    assert "Cannot modify a converted quote" in res_edit.json["message"]

    # Verify that converting it again is blocked
    res_conv_again = client.post(f"/api/v1/quotes/{quote_id}/convert", headers=headers)
    assert res_conv_again.status_code == 400
    assert "already been converted" in res_conv_again.json["message"]

    # Verify Invoice database representation and PDF file existence
    with app.app_context():
        invoice = db.session.get(Invoice, invoice_id)
        assert invoice is not None
        assert invoice.pdf_path is not None
        import os
        assert os.path.exists(invoice.pdf_path)


def test_quote_payment_terms_expiry(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    
    # Define reference dates
    issue_date_iso = "2026-06-24T00:00:00"
    
    # 1. Create a quote with Net 15
    payload1 = {
        "customer_id": bootstrap_data["cust_a_id"],
        "issue_date": issue_date_iso,
        "payment_terms": "Net 15",
        "items": [{"name": "Consulting Services", "quantity": 1, "unit_price": 100.00, "tax_rate": 0.00}]
    }
    
    res1 = client.post("/api/v1/quotes", headers=headers, json=payload1)
    assert res1.status_code == 201
    assert res1.json["payment_terms"] == "Net 15"
    assert res1.json["issue_date"].startswith("2026-06-24")
    # 2026-06-24 + 15 days = 2026-07-09
    assert res1.json["valid_until"].startswith("2026-07-09")

    # 2. Create a quote with Due on Receipt
    payload2 = {
        "customer_id": bootstrap_data["cust_a_id"],
        "issue_date": issue_date_iso,
        "payment_terms": "Due on Receipt",
        "items": [{"name": "Consulting Services", "quantity": 1, "unit_price": 100.00, "tax_rate": 0.00}]
    }
    res2 = client.post("/api/v1/quotes", headers=headers, json=payload2)
    assert res2.status_code == 201
    assert res2.json["payment_terms"] == "Due on Receipt"
    assert res2.json["valid_until"].startswith("2026-06-24")

    # 3. Create a quote with custom text like "Net 45"
    payload3 = {
        "customer_id": bootstrap_data["cust_a_id"],
        "issue_date": issue_date_iso,
        "payment_terms": "Net 45 days",
        "items": [{"name": "Consulting Services", "quantity": 1, "unit_price": 100.00, "tax_rate": 0.00}]
    }
    res3 = client.post("/api/v1/quotes", headers=headers, json=payload3)
    assert res3.status_code == 201
    assert res3.json["payment_terms"] == "Net 45 days"
    # 2026-06-24 + 45 days = 2026-08-08
    assert res3.json["valid_until"].startswith("2026-08-08")

    # 4. Update the quote to another date and terms (e.g. Net 30)
    quote_id = res3.json["id"]
    update_payload = {
        "issue_date": "2026-07-01T00:00:00",
        "payment_terms": "Net 30",
        "items": [{"name": "Consulting Services", "quantity": 1, "unit_price": 100.00, "tax_rate": 0.00}]
    }
    res_update = client.put(f"/api/v1/quotes/{quote_id}", headers=headers, json=update_payload)
    assert res_update.status_code == 200
    assert res_update.json["payment_terms"] == "Net 30"
    assert res_update.json["issue_date"].startswith("2026-07-01")
    # 2026-07-01 + 30 days = 2026-07-31
    assert res_update.json["valid_until"].startswith("2026-07-31")

