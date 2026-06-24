import json
from datetime import datetime
from app.database import db
from app.models.credit_note import CreditNote

def test_credit_note_creation_and_isolation(client, bootstrap_data):
    headers_a = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    headers_b = {"X-Tenant-ID": bootstrap_data["tenant_b_id"]}

    # Create credit note for Customer A under Tenant A
    payload = {
        "customer_id": bootstrap_data["cust_a_id"],
        "reason": "return",
        "items": [
            {"name": "Returned Widget", "quantity": 2, "unit_price": 50.00, "tax_rate": 10.00}
        ]
    }
    
    # 1. Success case
    res = client.post("/api/v1/credit-notes", headers=headers_a, json=payload)
    assert res.status_code == 201
    cn_id = res.json["id"]
    assert res.json["credit_note_number"] == "CN-00001"
    # Subtotal: 100. Tax: 10. Total: 110
    assert res.json["subtotal"] == 100.00
    assert res.json["tax_total"] == 10.00
    assert res.json["total"] == 110.00
    assert res.json["status"] == "issued"
    assert res.json["reason"] == "return"
    assert res.json["currency"] == "USD" # Inherited from Customer A

    # 2. Isolation check: retrieve using Tenant B should fail
    res_get = client.get(f"/api/v1/credit-notes/{cn_id}", headers=headers_b)
    assert res_get.status_code == 403
    assert "TenantAccessViolation" in res_get.json["error_type"]


def test_credit_note_modification_and_void(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}

    # Create credit note
    payload = {
        "customer_id": bootstrap_data["cust_a_id"],
        "reason": "correction",
        "items": [
            {"name": "Correction Line", "quantity": 1, "unit_price": 40.00, "tax_rate": 5.00}
        ]
    }
    res = client.post("/api/v1/credit-notes", headers=headers, json=payload)
    cn_id = res.json["id"]

    # Modify reason and items
    edit_payload = {
        "reason": "refund",
        "items": [
            {"name": "Correction Line", "quantity": 1, "unit_price": 20.00, "tax_rate": 5.00}
        ]
    }
    res_edit = client.put(f"/api/v1/credit-notes/{cn_id}", headers=headers, json=edit_payload)
    assert res_edit.status_code == 200
    assert res_edit.json["reason"] == "refund"
    assert res_edit.json["subtotal"] == 200.00 or res_edit.json["subtotal"] == 20.00 # Wait, quantity 1 * unit_price 20.00 = 20.00
    assert res_edit.json["subtotal"] == 20.00
    assert res_edit.json["tax_total"] == 1.00
    assert res_edit.json["total"] == 21.00

    # Void credit note
    res_void = client.post(f"/api/v1/credit-notes/{cn_id}/void", headers=headers)
    assert res_void.status_code == 200
    assert res_void.json["status"] == "void"

    # Verify modifying a voided credit note is blocked
    res_edit_blocked = client.put(f"/api/v1/credit-notes/{cn_id}", headers=headers, json={"reason": "other"})
    assert res_edit_blocked.status_code == 400
    assert "Cannot modify a voided credit note" in res_edit_blocked.json["message"]
