import json
from datetime import datetime, timedelta
from app.database import db
from app.models.expense import Expense, RecurringExpense

def test_expense_crud_and_isolation(client, bootstrap_data):
    headers_a = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    headers_b = {"X-Tenant-ID": bootstrap_data["tenant_b_id"]}

    # Create Expense under Tenant A
    payload = {
        "amount": 125.50,
        "category": "Office Supplies",
        "description": "Ergonomic chair",
        "payment_mode": "Card",
        "vendor": "OfficeMax",
        "tin": "TIN-12345-EXP",
        "expense_date": datetime.utcnow().isoformat() + "Z"
    }

    res = client.post("/api/v1/expenses", headers=headers_a, json=payload)
    assert res.status_code == 201
    exp_id = res.json["id"]
    assert res.json["amount"] == 125.50
    assert res.json["category"] == "Office Supplies"
    assert res.json["vendor"] == "OfficeMax"
    assert res.json["tin"] == "TIN-12345-EXP"

    # List expenses under Tenant A
    res_list = client.get("/api/v1/expenses", headers=headers_a)
    assert res_list.status_code == 200
    assert len(res_list.json) >= 1
    assert any(e["id"] == exp_id and e.get("tin") == "TIN-12345-EXP" for e in res_list.json)

    # Verify Isolation: List expenses under Tenant B context (should be empty/no Tenant A expenses)
    res_list_b = client.get("/api/v1/expenses", headers=headers_b)
    assert res_list_b.status_code == 200
    assert not any(e["id"] == exp_id for e in res_list_b.json)

    # Edit Expense
    edit_payload = {
        "amount": 150.00,
        "description": "Ergonomic chair upgraded",
        "tin": "TIN-54321-EXP"
    }
    res_edit = client.put(f"/api/v1/expenses/{exp_id}", headers=headers_a, json=edit_payload)
    assert res_edit.status_code == 200
    assert res_edit.json["amount"] == 150.00
    assert res_edit.json["description"] == "Ergonomic chair upgraded"
    assert res_edit.json["tin"] == "TIN-54321-EXP"

    # Access Violation edit check
    res_edit_b = client.put(f"/api/v1/expenses/{exp_id}", headers=headers_b, json=edit_payload)
    assert res_edit_b.status_code == 403

    # Delete Expense
    res_del = client.delete(f"/api/v1/expenses/{exp_id}", headers=headers_a)
    assert res_del.status_code == 200
    assert res_del.json["success"] is True

    # Double check deleted
    res_get_del = client.get("/api/v1/expenses", headers=headers_a)
    assert not any(e["id"] == exp_id for e in res_get_del.json)


def test_recurring_expense_generation_flow(client, bootstrap_data):
    headers = {"X-Tenant-ID": bootstrap_data["tenant_a_id"]}
    
    # 1. Create a Recurring Expense Schedule
    base_date = datetime.utcnow() - timedelta(days=1) # yesterday so it triggers
    payload = {
        "amount": 1200.00,
        "category": "Rent",
        "description": "Office space rent",
        "payment_mode": "Bank Transfer",
        "vendor": "WeWork",
        "tin": "TIN-RECURRING-999",
        "frequency": "monthly",
        "next_expense_date": base_date.isoformat() + "Z"
    }
    res = client.post("/api/v1/recurring-expenses", headers=headers, json=payload)
    assert res.status_code == 201
    rec_id = res.json["id"]
    assert res.json["frequency"] == "monthly"
    assert res.json["status"] == "active"
    assert res.json["tin"] == "TIN-RECURRING-999"

    # 2. Verify regular expenses list is currently empty
    res_exp = client.get("/api/v1/expenses", headers=headers)
    assert not any(e["category"] == "Rent" for e in res_exp.json)

    # 3. Trigger renewals run-cycle (simulation date is tomorrow)
    future_date = (datetime.utcnow() + timedelta(days=1)).isoformat()
    renewal_res = client.post(
        "/api/v1/billing/run-renewals", 
        headers=headers, 
        json={"reference_date": future_date}
    )
    assert renewal_res.status_code == 200

    # 4. Verify regular expense record was automatically generated
    res_exp_after = client.get("/api/v1/expenses", headers=headers)
    rent_expenses = [e for e in res_exp_after.json if e["category"] == "Rent"]
    assert len(rent_expenses) == 1
    assert rent_expenses[0]["amount"] == 1200.00
    assert rent_expenses[0]["vendor"] == "WeWork"
    assert rent_expenses[0]["tin"] == "TIN-RECURRING-999"
    assert "Recurring: Office space rent" in rent_expenses[0]["description"]

    # 5. Verify the Recurring Expense's next_expense_date was advanced
    res_rec = client.get("/api/v1/recurring-expenses", headers=headers)
    rec_record = [r for r in res_rec.json if r["id"] == rec_id][0]
    next_date = datetime.fromisoformat(rec_record["next_expense_date"])
    expected_advanced_date = base_date + timedelta(days=30)
    assert abs((next_date - expected_advanced_date).total_seconds()) < 5 # close enough
