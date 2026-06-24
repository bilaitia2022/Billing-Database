import json
from datetime import datetime, timedelta
from app.database import db
from app.models.invoice import Invoice, InvoiceItem
from app.models.payment import PaymentRecord

def test_customer_soa_calculations_and_filtering(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    customer_id = bootstrap_data["cust_a_id"]

    # 1. Create Invoices with different dates
    # We will insert them directly to DB to control the date/time fields.
    base_date = datetime(2026, 6, 1, 12, 0, 0)
    
    # Invoice 1: June 1, 2026 - Total 100 USD (due June 15)
    inv1 = Invoice(
        tenant_id=bootstrap_data["tenant_a_id"],
        customer_id=customer_id,
        invoice_number="INV-SOA-01",
        status="sent",
        issue_date=base_date,
        due_date=base_date + timedelta(days=14),
        subtotal=100.00,
        tax_total=0.00,
        total=100.00,
        amount_paid=0.00,
        amount_due=100.00,
        currency="USD"
    )
    
    # Invoice 2: June 15, 2026 - Total 200 USD (due June 29)
    inv2 = Invoice(
        tenant_id=bootstrap_data["tenant_a_id"],
        customer_id=customer_id,
        invoice_number="INV-SOA-02",
        status="sent",
        issue_date=base_date + timedelta(days=14),
        due_date=base_date + timedelta(days=28),
        subtotal=200.00,
        tax_total=0.00,
        total=200.00,
        amount_paid=0.00,
        amount_due=200.00,
        currency="USD"
    )
    
    db.session.add_all([inv1, inv2])
    db.session.commit()

    # 2. Record Payments
    # Payment 1: June 10, 2026 - 40 USD against INV-SOA-01
    pay1 = PaymentRecord(
        tenant_id=bootstrap_data["tenant_a_id"],
        invoice_id=inv1.id,
        payment_mode="cash",
        amount=40.00,
        payment_date=base_date + timedelta(days=9),
        notes="First payment"
    )
    # Payment 2: June 20, 2026 - 80 USD against INV-SOA-02
    pay2 = PaymentRecord(
        tenant_id=bootstrap_data["tenant_a_id"],
        invoice_id=inv2.id,
        payment_mode="bank_transfer",
        amount=80.00,
        payment_date=base_date + timedelta(days=19),
        notes="Second payment"
    )
    db.session.add_all([pay1, pay2])
    
    # Update invoice paid/due amounts
    inv1.amount_paid = 40.00
    inv1.amount_due = 60.00
    
    inv2.amount_paid = 80.00
    inv2.amount_due = 120.00
    db.session.commit()

    # Test GET /api/v1/customers/<id>/soa without filter
    res = client.get(f"/api/v1/customers/{customer_id}/soa", headers=headers)
    assert res.status_code == 200
    assert b"Statement of Account" in res.data
    assert b"Alpha Customer" in res.data
    assert b"INV-SOA-01" in res.data
    assert b"INV-SOA-02" in res.data
    assert b"0.00" in res.data # Opening Balance

    # Test GET /api/v1/customers/<id>/soa with date filters:
    # start_date: 2026-06-12
    # end_date: 2026-06-25
    # Expected:
    # - Opening Balance: inv1 (100) - pay1 (40) = 60
    # - New Charges: inv2 (200)
    # - Total Payments: pay2 (80)
    # - Closing Balance: 60 + 200 - 80 = 180
    params = {
        "start_date": "2026-06-12",
        "end_date": "2026-06-25"
    }
    res_filter = client.get(f"/api/v1/customers/{customer_id}/soa", headers=headers, query_string=params)
    assert res_filter.status_code == 200
    
    # Verify values are in the rendered template
    html = res_filter.data.decode("utf-8")
    assert "60.00" in html # Opening Balance
    assert "200.00" in html # New Charges
    assert "80.00" in html # Payments
    assert "USD 180.00" in html # Closing Balance
    
    # Invoices/payments outside the range should NOT be in table but in opening balance,
    # except that INV-SOA-01 won't be listed in the transaction table rows but INV-SOA-02 will.
    assert "INV-SOA-02" in html
    assert "INV-SOA-01" not in html # Should be hidden as it's before start_date

    # Test aging breakdown
    # Total outstanding = inv1.amount_due (60) + inv2.amount_due (120) = 180
    assert "180.00" in html


def test_item_editing(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    
    # 1. Create a catalogue item
    payload = {
        "name": "Original Item",
        "item_type": "goods",
        "selling_price": 50.00,
        "description": "Original description"
    }
    res = client.post("/api/v1/items", headers=headers, json=payload)
    assert res.status_code == 201
    item_id = res.json["id"]
    
    # 2. Update the item
    update_payload = {
        "name": "Updated Item Name",
        "item_type": "services",
        "selling_price": 75.50,
        "description": "Updated description"
    }
    res_update = client.put(f"/api/v1/items/{item_id}", headers=headers, json=update_payload)
    assert res_update.status_code == 200
    assert res_update.json["name"] == "Updated Item Name"
    assert res_update.json["item_type"] == "services"
    assert float(res_update.json["selling_price"]) == 75.50
    assert res_update.json["description"] == "Updated description"
    
    # 3. Verify it was updated in the list
    res_list = client.get("/api/v1/items", headers=headers)
    assert res_list.status_code == 200
    items = res_list.json
    updated_item = next(i for i in items if i["id"] == item_id)
    assert updated_item["name"] == "Updated Item Name"
    assert float(updated_item["selling_price"]) == 75.50
