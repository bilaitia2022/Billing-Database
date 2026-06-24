# Enterprise Multi-Tenant Subscription & Invoicing Management System

This is a robust, modular, and scalable multi-tenant subscription and invoicing management system (similar to Zoho Billing) designed for local SaaS deployments. It is implemented in **Python** using **Flask** and **SQLAlchemy**.

## Architectural Overview

The application follows clean, enterprise-grade architecture patterns:
1. **Model Layer (`app/models/`):** Contains SQLAlchemy definitions utilizing strict isolation indices.
2. **Repository Layer (`app/repositories/`):** Provides a data abstraction layer. The base repository class automates the insertion of `tenant_id` and validates that loaded data matches the active tenant context.
3. **Service Layer (`app/services/`):** Houses business rules (pricing calculations, renewal processing, and ledger records).
4. **Controller Blueprints (`app/blueprints/`):** Exposes JSON API endpoints and validates input constraints.

```
                    ┌─────────────────────────┐
                    │     HTTP Client         │
                    └────────────┬────────────┘
                                 │  [ X-Tenant-ID Header ]
                                 ▼
                    ┌─────────────────────────┐
                    │    Tenant Middleware    │ (Resolves and locks active tenant ID)
                    └────────────┬────────────┘
                                 │
                                 ▼
                    ┌─────────────────────────┐
                    │    Flask Controllers    │ (Blueprints for API routes)
                    └────────────┬────────────┘
                                 │
                                 ▼
                    ┌─────────────────────────┐
                    │      Service Layer      │ (Business rules: Pricing/Billing)
                    └────────────┬────────────┘
                                 │
                                 ▼
                    ┌─────────────────────────┐
                    │    Repository Layer     │ (Tenant isolation validation)
                    └────────────┬────────────┘
                                 │
                                 ▼
                    ┌─────────────────────────┐
                    │   PostgreSQL / SQLite   │ (Single-db, shared-schema)
                    └─────────────────────────┘
```

### Multi-Tenancy Strategy
- **Shared Schema, Single Database:** Every table contains a `tenant_id` column (except `Tenant` itself).
- **Tenant Context Interceptor:** Middleware intercepts incoming requests, fetches the tenant context using the `X-Tenant-ID` header, URL query parameters, or subdomains, and stores it in request-local memory `g.tenant_id`.
- **Isolation Guard:** The `BaseRepository` validates every database operation. If any query returns a row belonging to a different tenant, a `TenantAccessViolation` exception is raised, triggering a global interceptor that blocks the leak and returns `403 Forbidden`.

### Core Capabilities
- **Flexible Pricing Engines:**
  - **Flat Fee:** Simple, fixed-price billing.
  - **Tiered (Cumulative):** Bracket-based cumulative calculation (e.g., $10 for first 10, $8 for next 40, etc.).
  - **Volume:** Flat pricing based on which bracket the total quantity hits.
  - **Metered:** Arrears billing based on aggregated usage logged during the period.
- **Manual Payment Recording:** Supports bank transfer ledger references, cash payments, check numbers, and partial pay allocations.
- **Automated Renewals:** Exposed endpoint `/api/v1/billing/run-renewals` that processes expired active subscriptions, calculates metered totals, resets usage logs, and advances periods.

---

## Directory Structure

```
├── app/
│   ├── __init__.py           # Flask App Factory and Global Exception Handlers
│   ├── config.py             # Environments configuration (SQLite/PostgreSQL)
│   ├── database.py           # DB and SQL context helpers
│   ├── exceptions.py         # Custom HTTP-friendly exception maps
│   ├── models/               # SQLAlchemy schema definitions
│   ├── repositories/         # Core repositories with isolation guards
│   ├── services/             # Billing, Invoicing, and Payment Services
│   └── blueprints/           # Blueprints and tenant context middleware
├── tests/                    # pytest automated suite
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── run.py
```

---

## Getting Started

### 1. Local Development Setup (SQLite)

1. Clone or navigate into the workspace.
2. Initialize virtual environment and install packages:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```
3. Run the development server (auto-creates local `app/billing.db` SQLite database):
   ```bash
   python run.py
   ```

### 2. Local Docker Deployment (PostgreSQL)

Build and boot the app alongside a PostgreSQL database container:
```bash
docker-compose up --build
```
The app will bind to port `5001`.

---

## API Documentation

All endpoints (except tenant creation) require a tenant identification header:
`X-Tenant-ID: <tenant-uuid>`

### 1. Tenants
- **`POST /api/v1/tenants`** (Public)
  - Registers a new tenant entity.
  - Body:
    ```json
    {
      "name": "Acme Corp",
      "base_currency": "USD",
      "tax_name": "GST",
      "tax_rate": 10.00
    }
    ```

### 2. Customers
- **`POST /api/v1/customers`**
  - Creates a tenant-specific customer.
  - Body:
    ```json
    {
      "name": "Jane Doe",
      "email": "jane@example.com",
      "currency": "USD",
      "address_line1": "123 Main St",
      "city": "Boston",
      "country": "US"
    }
    ```
- **`GET /api/v1/customers`**
  - Lists all customers for the active tenant.

### 3. Plans & AddOns
- **`POST /api/v1/plans`**
  - Creates a plan.
  - Body (Tiered Example):
    ```json
    {
      "name": "Developer Pro",
      "code": "dev-pro-monthly",
      "billing_frequency": "monthly",
      "pricing_model": "tiered",
      "price": 1.0,
      "tiers": [
        {"up_to": 10, "price": 10.00},
        {"up_to": 50, "price": 8.00},
        {"up_to": null, "price": 5.00}
      ]
    }
    ```
- **`POST /api/v1/add-ons`**
  - Adds add-on accessories.

### 4. Subscriptions & Usage
- **`POST /api/v1/subscriptions`**
  - Starts a subscription and bills the first cycle in advance.
  - Body:
    ```json
    {
      "customer_id": "<customer-uuid>",
      "plan_id": "<plan-uuid>",
      "quantity": 1,
      "addon_items": [
        {"add_on_id": "<addon-uuid>", "quantity": 2}
      ],
      "start_in_trial": false
    }
    ```
- **`POST /api/v1/usage`**
  - Logs metered consumption.
  - Body:
    ```json
    {
      "subscription_id": "<subscription-uuid>",
      "quantity": 12,
      "description": "API hits logged"
    }
    ```

### 5. Payments
- **`POST /api/v1/invoices/<invoice-id>/record-payment`**
  - Records manual cash, check, or bank transfer payments.
  - Body:
    ```json
    {
      "amount": 88.00,
      "payment_mode": "bank_transfer",
      "transaction_reference": "BT-REF-999",
      "notes": "Direct bank transfer payment confirmed."
    }
    ```

---

## Running Automated Tests

Run the testing suite containing unit test cases:
```bash
pytest -v
```
