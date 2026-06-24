import json
from datetime import datetime, timedelta
from app.database import db
from app.models.quote import Quote
from app.models.invoice import Invoice
from app.models.credit_note import CreditNote
from app.models.payment import PaymentRecord

def test_all_document_html_views(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}

    # 1. Test Quote PDF view
    payload_quote = {
        "customer_id": bootstrap_data["cust_a_id"],
        "items": [{"name": "Consulting Services A", "quantity": 2, "unit_price": 100.00, "tax_rate": 10.00}]
    }
    res = client.post("/api/v1/quotes", headers=headers, json=payload_quote)
    assert res.status_code == 201
    quote_id = res.json["id"]

    res_pdf = client.get(f"/api/v1/quotes/{quote_id}/pdf", headers=headers)
    assert res_pdf.status_code == 200
    assert b"QUOTE ESTIMATE" in res_pdf.data
    assert b"Consulting Services A" in res_pdf.data

    # 2. Test Invoice PDF view
    res_conv = client.post(f"/api/v1/quotes/{quote_id}/convert", headers=headers)
    assert res_conv.status_code == 201
    invoice_id = res_conv.json["id"]

    res_inv_pdf = client.get(f"/api/v1/invoices/{invoice_id}/pdf", headers=headers)
    assert res_inv_pdf.status_code == 200
    assert b"INVOICE" in res_inv_pdf.data
    assert b"Consulting Services A" in res_inv_pdf.data



    # 4. Test Credit Note PDF view
    payload_cn = {
        "customer_id": bootstrap_data["cust_a_id"],
        "invoice_id": invoice_id,
        "reason": "correction",
        "items": [{"name": "Discount A", "quantity": 1, "unit_price": 50.00, "tax_rate": 10.00}]
    }
    res = client.post("/api/v1/credit-notes", headers=headers, json=payload_cn)
    assert res.status_code == 201
    cn_id = res.json["id"]

    res_cn_pdf = client.get(f"/api/v1/credit-notes/{cn_id}/pdf", headers=headers)
    assert res_cn_pdf.status_code == 200
    assert b"CREDIT NOTE" in res_cn_pdf.data
    assert b"Discount A" in res_cn_pdf.data

    # 5. Test Payment PDF view
    payload_pay = {
        "amount": 50.00,
        "payment_mode": "cash",
        "transaction_reference": "TXN12345",
        "notes": "partial payment A"
    }
    res = client.post(f"/api/v1/invoices/{invoice_id}/record-payment", headers=headers, json=payload_pay)
    assert res.status_code == 201
    payment_id = res.json["id"]

    res_pay_pdf = client.get(f"/api/v1/payments/{payment_id}/pdf", headers=headers)
    assert res_pay_pdf.status_code == 200
    assert b"PAYMENT RECEIPT" in res_pay_pdf.data
    assert b"partial payment A" in res_pay_pdf.data

    # 6. Test Invoice Download view
    res_dl = client.get(f"/api/v1/invoices/{invoice_id}/download", headers=headers)
    assert res_dl.status_code == 200
    assert b"attachment" in res_dl.headers["Content-Disposition"].encode("utf-8")
    assert b".pdf" in res_dl.headers["Content-Disposition"].encode("utf-8")
    assert res_dl.mimetype == "application/pdf"

    # 7. Test Quote Download view
    res_q_dl = client.get(f"/api/v1/quotes/{quote_id}/download", headers=headers)
    assert res_q_dl.status_code == 200
    assert b"attachment" in res_q_dl.headers["Content-Disposition"].encode("utf-8")
    assert b".pdf" in res_q_dl.headers["Content-Disposition"].encode("utf-8")
    assert res_q_dl.mimetype == "application/pdf"

    # 8. Test Credit Note Download view
    res_cn_dl = client.get(f"/api/v1/credit-notes/{cn_id}/download", headers=headers)
    assert res_cn_dl.status_code == 200
    assert b"attachment" in res_cn_dl.headers["Content-Disposition"].encode("utf-8")
    assert b".pdf" in res_cn_dl.headers["Content-Disposition"].encode("utf-8")
    assert res_cn_dl.mimetype == "application/pdf"

    # 9. Test Payment Download view
    res_pay_dl = client.get(f"/api/v1/payments/{payment_id}/download", headers=headers)
    assert res_pay_dl.status_code == 200
    assert b"attachment" in res_pay_dl.headers["Content-Disposition"].encode("utf-8")
    assert b".pdf" in res_pay_dl.headers["Content-Disposition"].encode("utf-8")
    assert res_pay_dl.mimetype == "application/pdf"


def test_workspace_logo_and_details_in_documents(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    logo_data = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAUA"

    # 1. Update the workspace profile with logo and metadata
    res = client.put("/api/v1/tenants/current", headers=headers, json={
        "name": "Acme Corp Logo Inc",
        "logo": logo_data,
        "email": "logo@acmecorp.com",
        "phone": "+1 555-logo",
        "website": "https://acmecorp.com",
        "address": "123 Logo Lane, Logotown"
    })
    assert res.status_code == 200
    assert res.json["name"] == "Acme Corp Logo Inc"
    assert res.json["logo"] == logo_data

    # 2. Get current tenant details to verify persistence
    res_get = client.get("/api/v1/tenants/current", headers=headers)
    assert res_get.status_code == 200
    assert res_get.json["logo"] == logo_data
    assert res_get.json["email"] == "logo@acmecorp.com"
    assert res_get.json["phone"] == "+1 555-logo"
    assert res_get.json["website"] == "https://acmecorp.com"
    assert res_get.json["address"] == "123 Logo Lane, Logotown"

    # 3. Create an expense and verify it displays the logo in the voucher HTML view
    payload_expense = {
        "category": "Software",
        "amount": 250.00,
        "expense_date": "2026-06-23",
        "payment_mode": "Credit Card",
        "vendor": "Heroku",
        "reference_number": "REF-8888",
        "description": "Monthly hosting servers"
    }
    res_exp = client.post("/api/v1/expenses", headers=headers, json=payload_expense)
    assert res_exp.status_code == 201
    expense_id = res_exp.json["id"]

    res_exp_pdf = client.get(f"/api/v1/expenses/{expense_id}/pdf", headers=headers)
    assert res_exp_pdf.status_code == 200
    assert b"EXPENSE VOUCHER" in res_exp_pdf.data
    assert b"Acme Corp Logo Inc" in res_exp_pdf.data
    assert logo_data.encode("utf-8") in res_exp_pdf.data

    # 4. Create a quote and verify it displays the logo in the quote PDF view
    payload_quote = {
        "customer_id": bootstrap_data["cust_a_id"],
        "items": [{"name": "Consulting Services A", "quantity": 1, "unit_price": 500.00, "tax_rate": 10.00}]
    }
    res_q = client.post("/api/v1/quotes", headers=headers, json=payload_quote)
    assert res_q.status_code == 201
    quote_id = res_q.json["id"]

    res_q_pdf = client.get(f"/api/v1/quotes/{quote_id}/pdf", headers=headers)
    assert res_q_pdf.status_code == 200
    assert b"QUOTE ESTIMATE" in res_q_pdf.data
    assert logo_data.encode("utf-8") in res_q_pdf.data

    # 5. Convert quote to invoice and check if invoice PDF contains logo
    res_conv = client.post(f"/api/v1/quotes/{quote_id}/convert", headers=headers)
    assert res_conv.status_code == 201
    invoice_id = res_conv.json["id"]

    res_inv_pdf = client.get(f"/api/v1/invoices/{invoice_id}/pdf", headers=headers)
    assert res_inv_pdf.status_code == 200
    assert b"INVOICE" in res_inv_pdf.data
    assert logo_data.encode("utf-8") in res_inv_pdf.data

