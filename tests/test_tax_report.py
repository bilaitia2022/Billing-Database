import json
from datetime import datetime, timedelta
from app.database import db
from app.models.invoice import Invoice
from app.models.expense import Expense

def test_tax_report_filtering_and_calculations(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    cust_id = bootstrap_data["cust_a_id"]

    # 1. Create invoices with taxes
    # Invoice 1: within target range, partially paid
    payload_inv1 = {
        "customer_id": cust_id,
        "due_date": (datetime.utcnow() + timedelta(days=10)).isoformat() + "Z",
        "items": [
            {"name": "Consulting Services", "quantity": 1, "unit_price": 1000.00, "tax_rate": 10.00} # Subtotal 1000, Tax 100, Total 1100
        ]
    }
    # We will override the issue_date of these created invoices manually using DB session to test dates
    res1 = client.post("/api/v1/invoices", headers=headers, json=payload_inv1)
    assert res1.status_code == 201
    inv1_id = res1.json["id"]
    inv1_no = res1.json["invoice_number"]

    # Invoice 2: outside target range (older)
    payload_inv2 = {
        "customer_id": cust_id,
        "due_date": (datetime.utcnow() + timedelta(days=10)).isoformat() + "Z",
        "items": [
            {"name": "Consulting Services 2", "quantity": 1, "unit_price": 500.00, "tax_rate": 10.00} # Subtotal 500, Tax 50, Total 550
        ]
    }
    res2 = client.post("/api/v1/invoices", headers=headers, json=payload_inv2)
    assert res2.status_code == 201
    inv2_id = res2.json["id"]
    inv2_no = res2.json["invoice_number"]

    # Let's adjust invoice dates and payments directly via DB context for exact dates
    with client.application.app_context():
        inv1 = db.session.query(Invoice).get(inv1_id)
        inv2 = db.session.query(Invoice).get(inv2_id)
        
        # Date 1: 2026-06-10
        inv1.issue_date = datetime(2026, 6, 10)
        # Make inv1 partially paid (amount paid = 550 -> 50% paid, so collected tax is 50.00)
        inv1.amount_paid = 550.00
        inv1.status = "sent"

        # Date 2: 2026-05-20 (outside range if we query start_date = 2026-06-01)
        inv2.issue_date = datetime(2026, 5, 20)
        inv2.amount_paid = 550.00
        inv2.status = "paid" # Fully paid, tax = 50.00

        db.session.commit()

    # 2. Create expenses with taxes
    # Expense 1: within range, inclusive tax
    payload_exp1 = {
        "amount": 110.00, # total (inclusive)
        "category": "Office Equipment",
        "payment_mode": "Card",
        "vendor": "Supplier",
        "expense_date": "2026-06-12T10:00:00Z",
        "tax_rate": 10.00,
        "amount_is": "inclusive" # subtotal: 100, tax paid: 10
    }
    res_exp1 = client.post("/api/v1/expenses", headers=headers, json=payload_exp1)
    assert res_exp1.status_code == 201

    # Expense 2: outside range, exclusive tax
    payload_exp2 = {
        "amount": 200.00, # subtotal
        "category": "Software Subscriptions",
        "payment_mode": "Card",
        "vendor": "SaaS Corp",
        "expense_date": "2026-05-15T12:00:00Z",
        "tax_rate": 10.00,
        "amount_is": "exclusive" # subtotal: 200, tax paid: 20
    }
    res_exp2 = client.post("/api/v1/expenses", headers=headers, json=payload_exp2)
    assert res_exp2.status_code == 201

    # 3. Test API Tax Report with date filters
    # Case A: Filter range 2026-06-01 to 2026-06-20
    # Invoices within range: inv1 (issue_date: 2026-06-10)
    #   - Billed Tax: 100.00
    #   - Collected Tax: 100.00 * (550 / 1100) = 50.00
    # Expenses within range: exp1 (expense_date: 2026-06-12)
    #   - Tax Paid: 110.00 * (10 / 110) = 10.00
    # Net tax liability: 50.00 - 10.00 = 40.00
    res_report = client.get(
        "/api/v1/reports/tax?start_date=2026-06-01&end_date=2026-06-20",
        headers=headers
    )
    assert res_report.status_code == 200
    html_content = res_report.data.decode("utf-8")
    
    # Check key information rendered in the HTML view
    assert "Tax Liabilities &amp; Collected Report" in html_content or "Tax Liabilities & Collected Report" in html_content
    # KPI Totals
    # Total collected tax: USD 50.00
    # Total tax paid: USD 10.00
    # Net tax liability: USD 40.00
    assert "50.00" in html_content
    assert "10.00" in html_content
    assert "40.00" in html_content
    
    # Check that Invoice 1 is listed and Invoice 2 is not
    assert inv1_no in html_content
    assert inv2_no not in html_content
    
    # Check that Expense 1 is listed and Expense 2 is not
    assert "Office Equipment" in html_content
    assert "Software Subscriptions" not in html_content

    # Case B: Filter range 2026-05-01 to 2026-05-31
    # Invoices within range: inv2 (issue_date: 2026-05-20)
    #   - Collected Tax: 50.00
    # Expenses within range: exp2 (expense_date: 2026-05-15)
    #   - Tax Paid: 20.00
    # Net tax liability: 50.00 - 20.00 = 30.00
    res_report_may = client.get(
        "/api/v1/reports/tax?start_date=2026-05-01&end_date=2026-05-31",
        headers=headers
    )
    assert res_report_may.status_code == 200
    html_content_may = res_report_may.data.decode("utf-8")
    
    # In May report:
    # Total collected tax: USD 50.00
    # Total tax paid: USD 20.00
    # Net: USD 30.00
    assert "50.00" in html_content_may
    assert "20.00" in html_content_may
    assert "30.00" in html_content_may
    
    assert inv2_no in html_content_may
    assert inv1_no not in html_content_may
    
    assert "Software Subscriptions" in html_content_may
    assert "Office Equipment" not in html_content_may
