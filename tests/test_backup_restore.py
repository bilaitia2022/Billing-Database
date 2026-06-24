import json
from io import BytesIO
from app.database import db
from app.models.tenant import Tenant
from app.models.customer import Customer
from app.models.product import Plan

def test_backup_database(client, bootstrap_data):
    """Test downloading the database backup JSON file."""
    response = client.get("/api/v1/database/backup")
    assert response.status_code == 200
    assert response.headers["Content-Disposition"] == "attachment; filename=billing_backup.json"
    
    data = response.json
    assert "tenants" in data
    assert "customers" in data
    assert "plans" in data
    assert "add_ons" in data
    assert "invoices" in data
    
    # Check that bootstrap data is present in the backup
    tenants = data["tenants"]
    assert len(tenants) >= 2
    assert any(t["name"] == "Tenant Alpha" for t in tenants)
    assert any(t["name"] == "Tenant Beta" for t in tenants)

def test_restore_database_validation(client):
    """Test validation errors for the restore endpoint."""
    # 1. No file provided
    response = client.post("/api/v1/database/restore")
    assert response.status_code == 400
    assert "No backup file provided" in response.json["message"]

    # 2. Invalid JSON file format
    response = client.post(
        "/api/v1/database/restore",
        data={"backup_file": (BytesIO(b"invalid-json"), "backup.json")}
    )
    assert response.status_code == 400
    assert "Invalid JSON file format" in response.json["message"]

    # 3. Missing required keys
    incomplete_data = {
        "tenants": [],
        "customers": []
        # missing invoices and payment_records
    }
    response = client.post(
        "/api/v1/database/restore",
        data={"backup_file": (BytesIO(json.dumps(incomplete_data).encode("utf-8")), "backup.json")}
    )
    assert response.status_code == 400
    assert "Missing required table data" in response.json["message"]

def test_backup_and_restore_cycle(client, bootstrap_data, app):
    """Test full backup, data modification, and restore cycle."""
    # 1. Take a backup of the initial state
    backup_response = client.get("/api/v1/database/backup")
    assert backup_response.status_code == 200
    backup_json = backup_response.json

    # Verify initial state has 2 tenants
    with app.app_context():
        assert db.session.query(Tenant).count() == 2
        assert db.session.query(Customer).count() == 2
        assert db.session.query(Plan).count() == 4

        # 2. Modify the database (delete everything or add/change items)
        db.session.query(Customer).delete()
        db.session.query(Plan).delete()
        db.session.query(Tenant).delete()
        db.session.commit()

        assert db.session.query(Tenant).count() == 0
        assert db.session.query(Customer).count() == 0
        assert db.session.query(Plan).count() == 0

    # 3. Restore the backup JSON file
    restore_response = client.post(
        "/api/v1/database/restore",
        data={"backup_file": (BytesIO(json.dumps(backup_json).encode("utf-8")), "backup.json")}
    )
    assert restore_response.status_code == 200
    assert restore_response.json["status"] == "success"

    # 4. Verify data is successfully restored to original state
    with app.app_context():
        assert db.session.query(Tenant).count() == 2
        assert db.session.query(Customer).count() == 2
        assert db.session.query(Plan).count() == 4
        
        tenant_names = [t.name for t in db.session.query(Tenant).all()]
        assert "Tenant Alpha" in tenant_names
        assert "Tenant Beta" in tenant_names
