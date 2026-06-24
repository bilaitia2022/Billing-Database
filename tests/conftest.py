import pytest
from app import create_app
from app.database import db
from app.models.tenant import Tenant
from app.models.customer import Customer
from app.models.product import Plan, AddOn

@pytest.fixture(scope="function")
def app():
    app = create_app("testing")
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()

@pytest.fixture(scope="function")
def client(app):
    return app.test_client()

@pytest.fixture(scope="function")
def bootstrap_data(app):
    """Seed base isolation datasets for Tenant Alpha and Tenant Beta."""
    with app.app_context():
        # 1. Tenants
        tenant_a = Tenant(name="Tenant Alpha", base_currency="USD", tax_name="GST", tax_rate=10.00)
        tenant_b = Tenant(name="Tenant Beta", base_currency="AUD", tax_name="VAT", tax_rate=15.00)
        db.session.add_all([tenant_a, tenant_b])
        db.session.commit()

        # 2. Customers
        cust_a = Customer(
            tenant_id=tenant_a.id,
            name="Alpha Customer",
            email="client@alpha.com",
            currency="USD",
            city="Sydney",
            country="Australia"
        )
        cust_b = Customer(
            tenant_id=tenant_b.id,
            name="Beta Customer",
            email="client@beta.com",
            currency="AUD",
            city="Melbourne",
            country="Australia"
        )
        db.session.add_all([cust_a, cust_b])
        db.session.commit()

        # 3. Plans for Tenant A
        plan_a_flat = Plan(
            tenant_id=tenant_a.id,
            name="Alpha Starter Flat",
            code="alpha-flat",
            billing_frequency="monthly",
            pricing_model="flat_fee",
            price=50.00
        )
        plan_a_tiered = Plan(
            tenant_id=tenant_a.id,
            name="Alpha API Tiered",
            code="alpha-tiered",
            billing_frequency="monthly",
            pricing_model="tiered",
            price=1.00,
            tiers=[
                {"up_to": 10, "price": 10.00}, # 0-10 units at $10 each
                {"up_to": 50, "price": 8.00},  # 11-50 units at $8 each
                {"up_to": None, "price": 5.00} # 51+ units at $5 each
            ]
        )
        plan_a_volume = Plan(
            tenant_id=tenant_a.id,
            name="Alpha High Volume",
            code="alpha-volume",
            billing_frequency="monthly",
            pricing_model="volume",
            price=2.00,
            tiers=[
                {"up_to": 10, "price": 15.00},
                {"up_to": 100, "price": 12.00},
                {"up_to": None, "price": 9.00}
            ]
        )
        plan_a_metered = Plan(
            tenant_id=tenant_a.id,
            name="Alpha Metered Core",
            code="alpha-metered",
            billing_frequency="monthly",
            pricing_model="metered",
            price=5.00,
            tiers=[
                {"up_to": 100, "price": 4.00},
                {"up_to": None, "price": 3.00}
            ]
        )
        
        # AddOn for Tenant A
        addon_a = AddOn(
            tenant_id=tenant_a.id,
            name="Alpha Extra Storage",
            code="alpha-storage",
            pricing_model="flat_fee",
            price=15.00
        )
        addon_a_metered = AddOn(
            tenant_id=tenant_a.id,
            name="Alpha Metered Bandwidth",
            code="alpha-bandwidth",
            pricing_model="metered",
            price=0.50
        )

        db.session.add_all([plan_a_flat, plan_a_tiered, plan_a_volume, plan_a_metered, addon_a, addon_a_metered])
        db.session.commit()

        return {
            "tenant_a_id": tenant_a.id,
            "tenant_b_id": tenant_b.id,
            "cust_a_id": cust_a.id,
            "cust_b_id": cust_b.id,
            "plan_a_flat_id": plan_a_flat.id,
            "plan_a_tiered_id": plan_a_tiered.id,
            "plan_a_volume_id": plan_a_volume.id,
            "plan_a_metered_id": plan_a_metered.id,
            "addon_a_id": addon_a.id,
            "addon_a_metered_id": addon_a_metered.id
        }
