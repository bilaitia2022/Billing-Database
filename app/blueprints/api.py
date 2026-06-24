from datetime import datetime, timedelta
from flask import Blueprint, request, jsonify, g
from app.database import db
from app.models.tenant import Tenant
from app.models.customer import Customer
from app.models.product import Plan, AddOn, Item
from app.models.invoice import Invoice, InvoiceItem
from app.models.quote import Quote, QuoteItem
from app.models.credit_note import CreditNote, CreditNoteItem
from app.repositories import (
    CustomerRepository, PlanRepository, AddOnRepository, 
    InvoiceRepository, ItemRepository,
    PaymentRecordRepository, QuoteRepository, CreditNoteRepository
)
from app.services import BillingService, PaymentService, InvoiceService
from app.exceptions import ValidationException, NotFoundException



api_bp = Blueprint("api", __name__)


def compile_pdf_with_playwright(html_content):
    from flask import current_app
    if current_app.testing:
        return None

    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.set_content(html_content)
            page.wait_for_load_state("networkidle")
            pdf_data = page.pdf(
                format="A4",
                print_background=True
            )
            browser.close()
        return pdf_data
    except Exception as e:
        print(f"Playwright PDF generation failed: {e}. Falling back to xhtml2pdf.")
        return None


# --- Tenant Bootstrapping (Public) ---
@api_bp.route("/tenants", methods=["POST"])
def bootstrap_tenant():
    data = request.get_json(silent=True) or {}
    name = data.get("name")
    if not name:
        raise ValidationException("Tenant name is required.")
    
    tenant = Tenant(
        name=name,
        base_currency=data.get("base_currency", "USD"),
        tax_name=data.get("tax_name", "VAT"),
        tax_rate=data.get("tax_rate", 0.00)
    )
    db.session.add(tenant)
    db.session.commit()
    return jsonify(tenant.to_dict()), 201


@api_bp.route("/database/backup", methods=["GET"])
def backup_database():
    from app.models import Tenant, Customer, Plan, AddOn, Item, Invoice, InvoiceItem, PaymentRecord, Quote, QuoteItem, CreditNote, CreditNoteItem, Expense, RecurringExpense
    
    data = {
        "tenants": [t.to_dict() for t in db.session.query(Tenant).all()],
        "customers": [c.to_dict() for c in db.session.query(Customer).all()],
        "plans": [p.to_dict() for p in db.session.query(Plan).all()],
        "add_ons": [a.to_dict() for a in db.session.query(AddOn).all()],
        "items": [i.to_dict() for i in db.session.query(Item).all()],
        "invoices": [inv.to_dict() for inv in db.session.query(Invoice).all()],
        "invoice_items": [ii.to_dict() for ii in db.session.query(InvoiceItem).all()],
        "payment_records": [pr.to_dict() for pr in db.session.query(PaymentRecord).all()],
        "quotes": [q.to_dict() for q in db.session.query(Quote).all()],
        "quote_items": [qi.to_dict() for qi in db.session.query(QuoteItem).all()],
        "credit_notes": [cn.to_dict() for cn in db.session.query(CreditNote).all()],
        "credit_note_items": [cni.to_dict() for cni in db.session.query(CreditNoteItem).all()],
        "expenses": [e.to_dict() for e in db.session.query(Expense).all()],
        "recurring_expenses": [re.to_dict() for re in db.session.query(RecurringExpense).all()]
    }
    
    response = jsonify(data)
    response.headers["Content-Disposition"] = "attachment; filename=billing_backup.json"
    return response


def load_model_from_dict(model_cls, d):
    from datetime import datetime
    import json
    
    kwargs = {}
    for col in model_cls.__table__.columns:
        col_name = col.name
        if col_name in d:
            val = d[col_name]
            if val is not None:
                if col_name == "pdf_templates_json" and isinstance(val, dict):
                    val = json.dumps(val)
                elif col_name in ["created_at", "updated_at", "due_date", "issue_date", "valid_until", "payment_date", "expense_date", "next_expense_date"]:
                    try:
                        val = datetime.fromisoformat(val)
                    except Exception:
                        try:
                            val = datetime.strptime(val.replace("Z", ""), "%Y-%m-%dT%H:%M:%S.%f")
                        except Exception:
                            val = datetime.utcnow()
            kwargs[col_name] = val
    return model_cls(**kwargs)


@api_bp.route("/database/restore", methods=["POST"])
def restore_database():
    file = request.files.get("backup_file")
    if not file:
        raise ValidationException("No backup file provided.")
    
    import json
    try:
        data = json.load(file)
    except Exception as parse_err:
        raise ValidationException(f"Invalid JSON file format: {parse_err}")
    
    required_keys = ["tenants", "customers", "invoices", "payment_records"]
    for k in required_keys:
        if k not in data:
            raise ValidationException(f"Missing required table data: '{k}'")
            
    from app.models import Tenant, Customer, Plan, AddOn, Item, Invoice, InvoiceItem, PaymentRecord, Quote, QuoteItem, CreditNote, CreditNoteItem, Expense, RecurringExpense
    
    try:
        db.session.query(InvoiceItem).delete()
        db.session.query(QuoteItem).delete()
        db.session.query(CreditNoteItem).delete()
        db.session.query(PaymentRecord).delete()
        db.session.query(Invoice).delete()
        db.session.query(Quote).delete()
        db.session.query(CreditNote).delete()
        db.session.query(Expense).delete()
        db.session.query(RecurringExpense).delete()
        db.session.query(Customer).delete()
        db.session.query(Plan).delete()
        db.session.query(AddOn).delete()
        db.session.query(Item).delete()
        db.session.query(Tenant).delete()
        
        def restore_table(model_cls, rows):
            for row_dict in rows:
                obj = load_model_from_dict(model_cls, row_dict)
                db.session.add(obj)
                
        restore_table(Tenant, data.get("tenants", []))
        restore_table(Customer, data.get("customers", []))
        restore_table(Plan, data.get("plans", []))
        restore_table(AddOn, data.get("add_ons", []))
        restore_table(Item, data.get("items", []))
        restore_table(Expense, data.get("expenses", []))
        restore_table(RecurringExpense, data.get("recurring_expenses", []))
        
        restore_table(Invoice, data.get("invoices", []))
        restore_table(InvoiceItem, data.get("invoice_items", []))
        restore_table(PaymentRecord, data.get("payment_records", []))
        restore_table(Quote, data.get("quotes", []))
        restore_table(QuoteItem, data.get("quote_items", []))
        restore_table(CreditNote, data.get("credit_notes", []))
        restore_table(CreditNoteItem, data.get("credit_note_items", []))
        
        db.session.commit()
    except Exception as db_err:
        db.session.rollback()
        raise ValidationException(f"Database restore failed: {db_err}")
        
    return jsonify({"status": "success", "message": "Database successfully restored."}), 200


@api_bp.route("/tenants/current", methods=["GET"])
def get_current_tenant():
    return jsonify(g.tenant.to_dict()), 200


@api_bp.route("/tenants/current", methods=["PUT"])
def update_current_tenant():
    data = request.get_json(silent=True) or {}
    name = data.get("name")
    if name is not None:
        if not name.strip():
            raise ValidationException("Tenant name cannot be empty.")
        g.tenant.name = name.strip()

    if "logo" in data:
        g.tenant.logo = data["logo"]

    if "email" in data:
        g.tenant.email = data["email"]

    if "phone" in data:
        g.tenant.phone = data["phone"]

    if "website" in data:
        g.tenant.website = data["website"]

    if "address" in data:
        g.tenant.address = data["address"]

    if "base_currency" in data:
        g.tenant.base_currency = data["base_currency"]

    if "tax_name" in data:
        g.tenant.tax_name = data["tax_name"]

    if "tax_rate" in data:
        try:
            g.tenant.tax_rate = float(data["tax_rate"])
        except (ValueError, TypeError):
            g.tenant.tax_rate = 0.00

    if "pdf_template" in data:
        g.tenant.pdf_template = data["pdf_template"]

    if "pdf_primary_color" in data:
        g.tenant.pdf_primary_color = data["pdf_primary_color"]

    if "pdf_font_family" in data:
        g.tenant.pdf_font_family = data["pdf_font_family"]

    if "pdf_custom_notes" in data:
        g.tenant.pdf_custom_notes = data["pdf_custom_notes"]

    if "pdf_templates_json" in data:
        import json
        g.tenant.pdf_templates_json = json.dumps(data["pdf_templates_json"])

    db.session.commit()
    return jsonify(g.tenant.to_dict()), 200



# --- Customer Management ---
@api_bp.route("/customers", methods=["POST"])
def create_customer():
    data = request.get_json(silent=True) or {}
    display_name = data.get("display_name") or data.get("name")
    email = data.get("email")
    if not display_name or not email:
        raise ValidationException("Display name and email are required.")

    repo = CustomerRepository(db.session, g.tenant_id)
    # Check duplicate
    existing = repo.get_by_email(email)
    if existing:
        raise ValidationException(f"Customer with email '{email}' already exists for this tenant.")

    customer = Customer(
        tenant_id=g.tenant_id,
        name=display_name, # Map display_name to name for backward compatibility
        email=email,
        currency=data.get("currency", g.tenant.base_currency),
        customer_type=data.get("customer_type", "business"),
        primary_contact_salutation=data.get("primary_contact_salutation"),
        primary_contact_first_name=data.get("primary_contact_first_name"),
        primary_contact_last_name=data.get("primary_contact_last_name"),
        company_name=data.get("company_name"),
        display_name=display_name,
        phone_work_code=data.get("phone_work_code"),
        phone_work_number=data.get("phone_work_number"),
        phone_mobile_code=data.get("phone_mobile_code"),
        phone_mobile_number=data.get("phone_mobile_number"),
        language=data.get("language", "English"),
        tax_rate=data.get("tax_rate") if data.get("tax_rate") is not None else None,
        company_id=data.get("company_id"),
        payment_terms=data.get("payment_terms"),
        enable_portal=bool(data.get("enable_portal", False)),
        documents=data.get("documents"),
        website_url=data.get("website_url"),
        department=data.get("department"),
        designation=data.get("designation"),
        x_url=data.get("x_url"),
        skype=data.get("skype"),
        facebook_url=data.get("facebook_url"),
        address_line1=data.get("address_line1"),
        address_line2=data.get("address_line2"),
        city=data.get("city"),
        state=data.get("state"),
        zip_code=data.get("zip_code"),
        country=data.get("country"),
        shipping_address_line1=data.get("shipping_address_line1"),
        shipping_address_line2=data.get("shipping_address_line2"),
        shipping_city=data.get("shipping_city"),
        shipping_state=data.get("shipping_state"),
        shipping_zip_code=data.get("shipping_zip_code"),
        shipping_country=data.get("shipping_country"),
        remarks=data.get("remarks")
    )
    repo.add(customer)
    repo.save()
    return jsonify(customer.to_dict()), 201

@api_bp.route("/customers", methods=["GET"])
def list_customers():
    repo = CustomerRepository(db.session, g.tenant_id)
    customers = repo.list_by_tenant()
    return jsonify([c.to_dict() for c in customers]), 200

@api_bp.route("/customers/<customer_id>", methods=["PUT"])
def update_customer(customer_id):
    repo = CustomerRepository(db.session, g.tenant_id)
    customer = repo.get_by_id(customer_id)
    if not customer:
        raise NotFoundException(f"Customer '{customer_id}' not found.")

    data = request.get_json(silent=True) or {}
    
    display_name = data.get("display_name") or data.get("name")
    if display_name is not None:
        customer.display_name = display_name
        customer.name = display_name
        
    customer.email = data.get("email", customer.email)
    customer.currency = data.get("currency", customer.currency)
    customer.customer_type = data.get("customer_type", customer.customer_type)
    customer.primary_contact_salutation = data.get("primary_contact_salutation", customer.primary_contact_salutation)
    customer.primary_contact_first_name = data.get("primary_contact_first_name", customer.primary_contact_first_name)
    customer.primary_contact_last_name = data.get("primary_contact_last_name", customer.primary_contact_last_name)
    customer.company_name = data.get("company_name", customer.company_name)
    customer.phone_work_code = data.get("phone_work_code", customer.phone_work_code)
    customer.phone_work_number = data.get("phone_work_number", customer.phone_work_number)
    customer.phone_mobile_code = data.get("phone_mobile_code", customer.phone_mobile_code)
    customer.phone_mobile_number = data.get("phone_mobile_number", customer.phone_mobile_number)
    customer.language = data.get("language", customer.language)
    customer.tax_rate = data.get("tax_rate", customer.tax_rate)
    customer.company_id = data.get("company_id", customer.company_id)
    customer.payment_terms = data.get("payment_terms", customer.payment_terms)
    if "enable_portal" in data:
        customer.enable_portal = bool(data["enable_portal"])
    customer.documents = data.get("documents", customer.documents)
    customer.website_url = data.get("website_url", customer.website_url)
    customer.department = data.get("department", customer.department)
    customer.designation = data.get("designation", customer.designation)
    customer.x_url = data.get("x_url", customer.x_url)
    customer.skype = data.get("skype", customer.skype)
    customer.facebook_url = data.get("facebook_url", customer.facebook_url)
    
    # Billing Address
    customer.address_line1 = data.get("address_line1", customer.address_line1)
    customer.address_line2 = data.get("address_line2", customer.address_line2)
    customer.city = data.get("city", customer.city)
    customer.state = data.get("state", customer.state)
    customer.zip_code = data.get("zip_code", customer.zip_code)
    customer.country = data.get("country", customer.country)
    
    # Shipping Address
    customer.shipping_address_line1 = data.get("shipping_address_line1", customer.shipping_address_line1)
    customer.shipping_address_line2 = data.get("shipping_address_line2", customer.shipping_address_line2)
    customer.shipping_city = data.get("shipping_city", customer.shipping_city)
    customer.shipping_state = data.get("shipping_state", customer.shipping_state)
    customer.shipping_zip_code = data.get("shipping_zip_code", customer.shipping_zip_code)
    customer.shipping_country = data.get("shipping_country", customer.shipping_country)
    
    customer.remarks = data.get("remarks", customer.remarks)

    repo.save()
    return jsonify(customer.to_dict()), 200


@api_bp.route("/customers/<customer_id>/soa", methods=["GET"])
@api_bp.route("/customer/<customer_id>/soa", methods=["GET"])
def get_customer_soa(customer_id):
    from app.models.payment import PaymentRecord
    from flask import render_template_string

    repo = CustomerRepository(db.session, g.tenant_id)
    customer = repo.get_by_id(customer_id)
    if not customer:
        raise NotFoundException(f"Customer '{customer_id}' not found.")

    start_date_str = request.args.get("start_date")
    end_date_str = request.args.get("end_date")

    start_date = None
    if start_date_str:
        try:
            start_date = datetime.fromisoformat(start_date_str.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            try:
                start_date = datetime.strptime(start_date_str.split("T")[0], "%Y-%m-%d")
            except ValueError:
                raise ValidationException("Invalid start_date format. Use YYYY-MM-DD.")

    end_date = None
    if end_date_str:
        try:
            end_date = datetime.fromisoformat(end_date_str.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            try:
                end_date = datetime.strptime(end_date_str.split("T")[0], "%Y-%m-%d")
            except ValueError:
                raise ValidationException("Invalid end_date format. Use YYYY-MM-DD.")
        end_date = end_date.replace(hour=23, minute=59, second=59, microsecond=999999)

    # 1. Opening Balance
    opening_balance = 0.0
    if start_date:
        pre_invoices = db.session.query(Invoice).filter(
            Invoice.tenant_id == g.tenant_id,
            Invoice.customer_id == customer.id,
            Invoice.status != "void",
            Invoice.status != "canceled",
            Invoice.issue_date < start_date
        ).all()
        
        pre_payments = db.session.query(PaymentRecord).join(Invoice).filter(
            Invoice.tenant_id == g.tenant_id,
            Invoice.customer_id == customer.id,
            Invoice.status != "void",
            Invoice.status != "canceled",
            PaymentRecord.payment_date < start_date
        ).all()
        
        opening_balance = sum(float(inv.total) for inv in pre_invoices) - sum(float(pay.amount) for pay in pre_payments)

    # 2. Period Transactions
    inv_query = db.session.query(Invoice).filter(
        Invoice.tenant_id == g.tenant_id,
        Invoice.customer_id == customer.id,
        Invoice.status != "void",
        Invoice.status != "canceled"
    )
    if start_date:
        inv_query = inv_query.filter(Invoice.issue_date >= start_date)
    if end_date:
        inv_query = inv_query.filter(Invoice.issue_date <= end_date)
    period_invoices = inv_query.all()

    pay_query = db.session.query(PaymentRecord).join(Invoice).filter(
        Invoice.tenant_id == g.tenant_id,
        Invoice.customer_id == customer.id,
        Invoice.status != "void",
        Invoice.status != "canceled"
    )
    if start_date:
        pay_query = pay_query.filter(PaymentRecord.payment_date >= start_date)
    if end_date:
        pay_query = pay_query.filter(PaymentRecord.payment_date <= end_date)
    period_payments = pay_query.all()

    total_charges = sum(float(inv.total) for inv in period_invoices)
    total_payments = sum(float(pay.amount) for pay in period_payments)
    closing_balance = opening_balance + total_charges - total_payments

    transactions = []
    for inv in period_invoices:
        transactions.append({
            "date": inv.issue_date,
            "type": "Invoice",
            "reference": inv.invoice_number,
            "amount": float(inv.total),
            "increase": True
        })
    for pay in period_payments:
        transactions.append({
            "date": pay.payment_date,
            "type": "Payment",
            "reference": pay.transaction_reference or pay.payment_mode or "Payment",
            "amount": float(pay.amount),
            "increase": False
        })
    
    transactions.sort(key=lambda tx: tx["date"])

    running = opening_balance
    for tx in transactions:
        if tx["increase"]:
            running += tx["amount"]
        else:
            running -= tx["amount"]
        tx["running_balance"] = running

    # 3. Aging breakdown
    aging = {
        "current": 0.0,
        "30": 0.0,
        "60": 0.0,
        "90": 0.0,
        "90_plus": 0.0
    }
    
    all_active_invoices = db.session.query(Invoice).filter(
        Invoice.tenant_id == g.tenant_id,
        Invoice.customer_id == customer.id,
        Invoice.status != "void",
        Invoice.status != "canceled"
    ).all()

    now = datetime.utcnow()
    for inv in all_active_invoices:
        amt_due = float(inv.amount_due)
        if amt_due > 0:
            days_overdue = (now - inv.due_date).days
            if days_overdue <= 0:
                aging["current"] += amt_due
            elif days_overdue <= 30:
                aging["30"] += amt_due
            elif days_overdue <= 60:
                aging["60"] += amt_due
            elif days_overdue <= 90:
                aging["90"] += amt_due
            else:
                aging["90_plus"] += amt_due

    settings = g.tenant.get_pdf_settings() if g.tenant else {}
    doc_settings = settings.get("customer_statement", {})
    pdf_template = doc_settings.get("template", "modern_dark")
    pdf_font_family = doc_settings.get("font_family", "Inter")
    pdf_custom_notes = doc_settings.get("custom_notes", "")
    pdf_custom_terms = doc_settings.get("terms", "")

    # Override the primary highlight color to professional Blue as requested
    pdf_primary_color = "#2563eb"

    styles = {
        "font_family": pdf_font_family,
        "primary_color": pdf_primary_color,
        "custom_notes": pdf_custom_notes,
        "terms": pdf_custom_terms
    }
    if pdf_template == "classic_light":
        styles.update({
            "bg_color": "#f8fafc",
            "card_bg": "#ffffff",
            "text_primary": "#0f172a",
            "text_secondary": "#475569",
            "border_color": "#cbd5e1",
            "badge_bg": "#f0f9ff",      # Soft blue shading
            "table_th_bg": "#e0f2fe",  # Soft blue headers
            "gradient_bg": pdf_primary_color,
            "shadow": "0 4px 6px -1px rgb(0 0 0 / 0.05), 0 2px 4px -2px rgb(0 0 0 / 0.05)",
            "calendar_icon_invert": "0"
        })
    elif pdf_template == "minimalist_clean":
        styles.update({
            "bg_color": "#ffffff",
            "card_bg": "#ffffff",
            "text_primary": "#18181b",
            "text_secondary": "#71717a",
            "border_color": "#cbd5e1",
            "badge_bg": "#f0f9ff",      # Soft blue shading
            "table_th_bg": "#ffffff",
            "gradient_bg": pdf_primary_color,
            "shadow": "none",
            "calendar_icon_invert": "0"
        })
    else: # modern_dark
        styles.update({
            "bg_color": "#0d0f12",
            "card_bg": "rgba(30, 41, 59, 0.7)",
            "text_primary": "#e2e8f0",
            "text_secondary": "#94a3b8",
            "border_color": "rgba(59, 130, 246, 0.15)",  # Subtle blue-tinted borders
            "badge_bg": "rgba(59, 130, 246, 0.04)",       # Soft blue card shading
            "table_th_bg": "rgba(59, 130, 246, 0.06)",   # Soft blue table header
            "gradient_bg": f"linear-gradient(135deg, {pdf_primary_color}, #3b82f6)",
            "shadow": "0 10px 30px rgba(0, 0, 0, 0.5)",
            "calendar_icon_invert": "1"
        })

    def format_curr(val):
        return f"{float(val or 0):,.2f}"

    def format_closing_bal(val):
        currency_symbol = "K" if customer.currency == "PGK" else customer.currency
        return f"{currency_symbol} {float(val or 0):,.2f}"

    def format_dt(dt):
        if not dt:
            return ""
        return dt.strftime('%Y-%m-%d')

    tenant_name = g.tenant.name if g.tenant else "SaaS Local Business"
    tenant_logo = g.tenant.logo if (g.tenant and g.tenant.logo) else None
    tenant_phone = g.tenant.phone if g.tenant else ""
    tenant_email = g.tenant.email if g.tenant else ""
    tenant_address = g.tenant.address if g.tenant else ""
    tenant_website = g.tenant.website if g.tenant else ""

    start_date_val = start_date.strftime('%Y-%m-%d') if start_date else ""
    end_date_val = end_date_val_temp = ""
    if end_date:
        # Get raw original date from end_date (before end-of-day replace)
        if end_date_str:
            end_date_val = end_date_str.split("T")[0]
        else:
            end_date_val = end_date.strftime('%Y-%m-%d')

    html_template = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Statement of Account - {{ customer.name }}</title>
    <style>
        * {
            box-sizing: border-box;
        }
        :root {
            --bg-color: {{ styles.bg_color }};
            --card-bg: {{ styles.card_bg }};
            --text-primary: {{ styles.text_primary }};
            --text-secondary: {{ styles.text_secondary }};
            --border-color: {{ styles.border_color }};
            --primary-color: {{ styles.primary_color }};
            --badge-bg: {{ styles.badge_bg }};
            --table-th-bg: {{ styles.table_th_bg }};
            --charge-color: #ef4444;
            --payment-color: #10b981;
            --calendar-icon-invert: {{ styles.calendar_icon_invert }};
        }

        {% if styles.bg_color == '#f8fafc' or styles.bg_color == '#ffffff' %}
        :root {
            --charge-color: #dc2626;
            --payment-color: #16a34a;
        }
        {% endif %}

        body {
            font-family: '{{ styles.font_family }}', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background-color: var(--bg-color);
            color: var(--text-primary);
            margin: 0;
            padding: 40px 20px;
            font-size: 13px;
            line-height: 1.5;
            -webkit-font-smoothing: antialiased;
        }
        .container {
            max-width: 900px;
            margin: 0 auto;
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 16px;
            padding: 40px;
            box-shadow: {{ styles.shadow }};
            backdrop-filter: blur(10px);
            -webkit-backdrop-filter: blur(10px);
        }
        
        .filter-container {
            max-width: 900px;
            margin: 0 auto 20px auto;
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 16px;
            padding: 20px;
            box-shadow: {{ styles.shadow }};
            display: flex;
            align-items: center;
            justify-content: flex-start;
            gap: 20px;
            flex-wrap: wrap;
            backdrop-filter: blur(10px);
            -webkit-backdrop-filter: blur(10px);
        }
        .filter-group {
            display: flex;
            align-items: center;
            gap: 8px;
        }
        .filter-group label {
            font-weight: 600;
            color: var(--text-secondary);
        }
        .filter-group input {
            padding: 8px 12px;
            background-color: var(--bg-color);
            border: 1px solid var(--border-color);
            border-radius: 8px;
            font-size: 13px;
            color: var(--text-primary);
            outline: none;
            transition: border-color 0.15s ease;
            cursor: pointer;
        }
        .filter-group input::-webkit-calendar-picker-indicator {
            cursor: pointer;
            filter: invert(var(--calendar-icon-invert));
        }
        .filter-group input:focus {
            border-color: var(--primary-color);
        }
        .filter-btn {
            background-color: var(--primary-color);
            color: white;
            border: none;
            border-radius: 8px;
            padding: 8px 16px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.15s ease;
        }
        .filter-btn:hover {
            opacity: 0.9;
        }

        .header-table {
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 30px;
        }
        .header-table td {
            vertical-align: top;
            border: none;
            padding: 0;
        }
        
        .summary-grid {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 15px;
            margin: 30px 0;
        }
        .summary-card {
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 15px;
            background-color: var(--badge-bg);
        }
        .summary-card .label {
            font-size: 11px;
            text-transform: uppercase;
            color: var(--text-secondary);
            font-weight: 600;
            margin-bottom: 5px;
            letter-spacing: 0.05em;
        }
        .summary-card .value {
            font-size: 16px;
            font-weight: bold;
            color: var(--text-primary);
        }

        .items-table {
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }
        .items-table th {
            background-color: var(--table-th-bg);
            color: var(--text-primary);
            text-align: left;
            padding: 12px;
            font-size: 11px;
            text-transform: uppercase;
            font-weight: bold;
            border-bottom: 1px solid var(--border-color);
            letter-spacing: 0.05em;
        }
        .items-table td {
            padding: 12px;
            border-bottom: 1px solid var(--border-color);
            color: var(--text-primary);
            font-size: 13px;
        }
        .items-table tr:last-child td {
            border-bottom: 2px solid var(--primary-color) !important;
        }
        .running-balance-row {
            background-color: var(--badge-bg);
            font-weight: 600;
        }
        
        .aging-table {
            width: 100%;
            border-collapse: collapse;
            margin-top: 30px;
        }
        .aging-table th {
            background-color: var(--table-th-bg);
            color: var(--text-primary);
            text-align: center;
            padding: 10px 8px;
            font-size: 11px;
            text-transform: uppercase;
            font-weight: bold;
            border: 1px solid var(--border-color);
            letter-spacing: 0.05em;
        }
        .aging-table td {
            text-align: center;
            padding: 12px 10px;
            border: 1px solid var(--border-color);
            font-size: 12px;
            color: var(--text-primary);
            font-weight: 600;
        }

        .print-btn {
            position: fixed;
            bottom: 30px;
            right: 30px;
            background-color: #10b981;
            color: white;
            border: none;
            border-radius: 28px;
            padding: 0 20px;
            height: 50px;
            box-shadow: 0 4px 15px rgba(16,185,129,0.4);
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
            font-weight: bold;
            font-size: 14px;
            transition: all 0.2s ease;
            z-index: 9999;
        }
        .print-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 6px 20px rgba(16,185,129,0.6);
        }

        .print-layout-table {
            width: 100%;
            border-collapse: collapse;
            border: none;
            margin: 0;
            padding: 0;
        }
        .print-only-thead, .print-only-tfoot {
            display: none;
        }

        @media print {
            :root {
                --bg-color: #ffffff;
                --card-bg: #ffffff;
                --text-primary: #0f172a;
                --text-secondary: #475569;
                --border-color: #cbd5e1;
                --badge-bg: #f8fafc;
                --table-th-bg: #f1f5f9;
                --charge-color: #b91c1c;
                --payment-color: #15803d;
            }
            @page {
                size: A4;
                margin: 0;
            }
            body {
                margin: 0 !important;
                padding: 0 !important;
                background: #ffffff !important;
                color: #0f172a !important;
            }
            .print-layout-table {
                display: table !important;
                width: 100% !important;
            }
            .print-layout-table td.print-layout-cell {
                padding-left: 20mm !important;
                padding-right: 20mm !important;
                border: none !important;
            }
            .print-only-thead {
                display: table-header-group !important;
            }
            .print-only-tfoot {
                display: table-footer-group !important;
            }
            .container {
                box-shadow: none !important;
                border: none !important;
                padding: 0 !important;
                max-width: 100% !important;
                background: #ffffff !important;
            }
            .filter-container, .print-btn {
                display: none !important;
            }
            .summary-card {
                background-color: #f8fafc !important;
                border: 1px solid #e2e8f0 !important;
                -webkit-print-color-adjust: exact;
                print-color-adjust: exact;
            }
            .items-table th, .aging-table th {
                background-color: #f1f5f9 !important;
                color: #0f172a !important;
                border-bottom: 1px solid #cbd5e1 !important;
                -webkit-print-color-adjust: exact;
                print-color-adjust: exact;
            }
            .items-table td, .aging-table td {
                color: #0f172a !important;
                border-bottom: 1px solid #cbd5e1 !important;
            }
            tr, p, .container {
                page-break-inside: avoid;
            }
        }
    </style>
</head>
<body>

    <form method="GET" class="filter-container">
        <input type="hidden" name="tenant_id" value="{{ tenant_id }}">
        <div class="filter-group">
            <label for="start_date">Start Date:</label>
            <input type="date" id="start_date" name="start_date" value="{{ start_date_val }}" onclick="try { this.showPicker(); } catch(e) {}">
        </div>
        <div class="filter-group">
            <label for="end_date">End Date:</label>
            <input type="date" id="end_date" name="end_date" value="{{ end_date_val }}" onclick="try { this.showPicker(); } catch(e) {}">
        </div>
        <button type="submit" class="filter-btn">Filter Statement</button>
    </form>

    <table class="print-layout-table">
        <thead class="print-only-thead">
            <tr>
                <td style="border: none; padding: 0;">
                    <div style="height: 15mm;"></div>
                </td>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td class="print-layout-cell" style="border: none; padding: 0; vertical-align: top;">
                    <div class="container">
        <!-- Header -->
        <table class="header-table">
            <tr>
                <td style="width: 50%;">
                    {% if tenant_logo %}
                        <div style="margin-bottom: 15px;">
                            <img src="{{ tenant_logo }}" style="max-height: 80px; max-width: 180px; object-fit: contain;" />
                        </div>
                    {% endif %}
                    <div style="font-size: 13px; line-height: 1.4; color: var(--text-primary);">
                        <strong style="font-size: 16px; display: block; margin-bottom: 4px; color: var(--text-primary);">{{ tenant_name }}</strong>
                        {% if tenant_address %}{{ tenant_address }}<br/>{% endif %}
                        {% if tenant_phone %}{{ tenant_phone }}<br/>{% endif %}
                        {% if tenant_email %}{{ tenant_email }}<br/>{% endif %}
                        {% if tenant_website %}{{ tenant_website }}{% endif %}
                    </div>
                </td>
                <td style="text-align: right; width: 50%;">
                    <div style="font-size: 32px; font-weight: 300; letter-spacing: 0.05em; color: var(--text-primary); margin: 0; line-height: 1.1;">Statement of Account</div>
                    <div style="font-size: 13px; color: var(--primary-color); margin-top: 10px; font-weight: bold;">
                        Statement Period: 
                        {% if start_date_val %}
                            {{ start_date_val }} to {{ end_date_val if end_date_val else 'Present' }}
                        {% else %}
                            All Transactions up to {{ end_date_val if end_date_val else 'Present' }}
                        {% endif %}
                    </div>
                </td>
            </tr>
        </table>

        <!-- Customer Bill To Info -->
        <div style="margin-top: 30px; border-bottom: 1px solid var(--border-color); padding-bottom: 20px;">
            <div style="font-size: 11px; font-weight: bold; text-transform: uppercase; color: var(--text-secondary); margin-bottom: 6px; letter-spacing: 0.05em;">Statement For</div>
            <div style="font-size: 13px; color: var(--text-primary); line-height: 1.5;">
                <strong style="font-size: 15px; color: var(--text-primary);">{{ customer.name }}</strong><br/>
                {% if customer.address_line1 %}{{ customer.address_line1 }}<br/>{% endif %}
                {% if customer.city %}{{ customer.city }}, {{ customer.state }} {{ customer.zip_code }}<br/>{% endif %}
                {% if customer.country %}{{ customer.country }}<br/>{% endif %}
                <span style="color: var(--text-secondary);">Email:</span> {{ customer.email }}
            </div>
        </div>

        <!-- Summary Grid -->
        <div class="summary-grid">
            <div class="summary-card">
                <div class="label">Opening Balance</div>
                <div class="value">{{ format_curr(opening_balance) }}</div>
            </div>
            <div class="summary-card">
                <div class="label">New Charges</div>
                <div class="value" style="color: var(--charge-color);">+ {{ format_curr(total_charges) }}</div>
            </div>
            <div class="summary-card">
                <div class="label">Payments</div>
                <div class="value" style="color: var(--payment-color);">- {{ format_curr(total_payments) }}</div>
            </div>
            <div class="summary-card" style="border: 2px solid var(--primary-color);">
                <div class="label" style="color: var(--primary-color);">Closing Balance</div>
                <div class="value" style="font-size: 18px; color: var(--primary-color);">{{ format_closing_bal(closing_balance) }}</div>
            </div>
        </div>

        <!-- Transactions Table -->
        <h3 style="margin-top: 35px; border-bottom: 2px solid var(--primary-color); padding-bottom: 8px; font-size: 15px; text-transform: uppercase; color: var(--text-primary); letter-spacing: 0.03em;">Transaction History</h3>
        <table class="items-table">
            <thead>
                <tr>
                    <th>Date</th>
                    <th>Type</th>
                    <th>Reference</th>
                    <th style="text-align: right;">Charge</th>
                    <th style="text-align: right;">Payment</th>
                    <th style="text-align: right;">Running Balance</th>
                </tr>
            </thead>
            <tbody>
                <tr class="running-balance-row">
                    <td colspan="5" style="color: var(--text-primary);"><strong>Opening Balance</strong></td>
                    <td style="text-align: right; color: var(--text-primary);"><strong>{{ format_curr(opening_balance) }}</strong></td>
                </tr>
                {% if transactions %}
                    {% for tx in transactions %}
                    <tr>
                        <td style="color: var(--text-primary);">{{ format_dt(tx.date) }}</td>
                        <td style="color: var(--text-primary);">{{ tx.type }}</td>
                        <td style="color: var(--text-primary);">{{ tx.reference }}</td>
                        <td style="text-align: right; color: var(--charge-color);">
                            {% if tx.increase %}
                                {{ format_curr(tx.amount) }}
                            {% else %}
                                -
                            {% endif %}
                        </td>
                        <td style="text-align: right; color: var(--payment-color);">
                            {% if not tx.increase %}
                                {{ format_curr(tx.amount) }}
                            {% else %}
                                -
                            {% endif %}
                        </td>
                        <td style="text-align: right; font-weight: 600; color: var(--text-primary);">{{ format_curr(tx.running_balance) }}</td>
                    </tr>
                    {% endfor %}
                {% else %}
                    <tr>
                        <td colspan="6" style="text-align: center; color: var(--text-secondary); padding: 20px;">No transactions recorded during this period.</td>
                    </tr>
                {% endif %}
                <tr class="running-balance-row" style="border-top: 2px solid var(--primary-color);">
                    <td colspan="5" style="color: var(--text-primary);"><strong>Closing Balance (Current Statement)</strong></td>
                    <td style="text-align: right; color: var(--primary-color);"><strong>{{ format_closing_bal(closing_balance) }}</strong></td>
                </tr>
            </tbody>
        </table>

        <!-- Aging Table -->
        <h3 style="margin-top: 40px; border-bottom: 2px solid var(--primary-color); padding-bottom: 8px; font-size: 15px; text-transform: uppercase; color: var(--text-primary); letter-spacing: 0.03em;">Overdue Aging Breakdown</h3>
        <table class="aging-table">
            <thead>
                <tr>
                    <th>Current</th>
                    <th>1 - 30 Days</th>
                    <th>31 - 60 Days</th>
                    <th>61 - 90 Days</th>
                    <th>90+ Days</th>
                    <th style="background-color: var(--primary-color); color: #ffffff;">Total Outstanding</th>
                </tr>
            </thead>
            <tbody>
                <tr>
                    <td style="color: var(--text-primary); border-color: var(--border-color);">{{ format_curr(aging.current) }}</td>
                    <td style="color: var(--text-primary); border-color: var(--border-color);">{{ format_curr(aging.get('30', 0.0)) }}</td>
                    <td style="color: var(--text-primary); border-color: var(--border-color);">{{ format_curr(aging.get('60', 0.0)) }}</td>
                    <td style="color: var(--text-primary); border-color: var(--border-color);">{{ format_curr(aging.get('90', 0.0)) }}</td>
                    <td style="color: var(--text-primary); border-color: var(--border-color);">{{ format_curr(aging.get('90_plus', 0.0)) }}</td>
                    <td style="background-color: var(--badge-bg); font-weight: bold; border-left: 2px solid var(--primary-color); color: var(--text-primary); border-color: var(--border-color);">
                        {{ format_curr(aging.current + aging.get('30', 0.0) + aging.get('60', 0.0) + aging.get('90', 0.0) + aging.get('90_plus', 0.0)) }}
                    </td>
                </tr>
            </tbody>
        </table>
                    </div>
                </td>
            </tr>
        </tbody>
        <tfoot class="print-only-tfoot">
            <tr>
                <td style="border: none; padding: 0;">
                    <div style="height: 20mm;"></div>
                </td>
            </tr>
        </tfoot>
    </table>

    <!-- Floating Print Button -->
    <button class="print-btn" onclick="window.print();">
        <svg viewBox="0 0 24 24" width="18" height="18" stroke="currentColor" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round" style="margin: 0;">
            <polyline points="6 9 6 2 18 2 18 9"></polyline>
            <path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"></path>
            <rect x="6" y="14" width="12" height="8"></rect>
        </svg>
        <span>Print Statement</span>
    </button>

</body>
</html>"""

    rendered_html = render_template_string(
        html_template,
        customer=customer,
        opening_balance=opening_balance,
        total_charges=total_charges,
        total_payments=total_payments,
        closing_balance=closing_balance,
        transactions=transactions,
        aging=aging,
        format_curr=format_curr,
        format_closing_bal=format_closing_bal,
        format_dt=format_dt,
        tenant_name=tenant_name,
        tenant_logo=tenant_logo,
        tenant_phone=tenant_phone,
        tenant_email=tenant_email,
        tenant_address=tenant_address,
        tenant_website=tenant_website,
        start_date_val=start_date_val,
        end_date_val=end_date_val,
        tenant_id=g.tenant_id,
        styles=styles
    )

    return rendered_html, 200, {"Content-Type": "text/html"}


# --- Product Catalog (Plans & AddOns) ---
@api_bp.route("/plans", methods=["POST"])
def create_plan():
    data = request.get_json(silent=True) or {}
    name = data.get("name")
    code = data.get("code")
    billing_frequency = data.get("billing_frequency")
    pricing_model = data.get("pricing_model")
    price = data.get("price", 0.0)

    if not name or not code or not billing_frequency or not pricing_model:
        raise ValidationException("Plan name, code, billing_frequency, and pricing_model are required.")

    repo = PlanRepository(db.session, g.tenant_id)
    if repo.get_by_code(code):
        raise ValidationException(f"Plan code '{code}' already exists for this tenant.")

    plan = Plan(
        tenant_id=g.tenant_id,
        name=name,
        code=code,
        description=data.get("description"),
        billing_frequency=billing_frequency,
        pricing_model=pricing_model,
        price=price,
        tiers=data.get("tiers"),
        tax_rate=data.get("tax_rate")
    )
    repo.add(plan)
    repo.save()
    return jsonify(plan.to_dict()), 201

@api_bp.route("/plans", methods=["GET"])
def list_plans():
    repo = PlanRepository(db.session, g.tenant_id)
    plans = repo.list_active()
    return jsonify([p.to_dict() for p in plans]), 200

@api_bp.route("/add-ons", methods=["POST"])
def create_addon():
    data = request.get_json(silent=True) or {}
    name = data.get("name")
    code = data.get("code")
    pricing_model = data.get("pricing_model")
    price = data.get("price", 0.0)

    if not name or not code or not pricing_model:
        raise ValidationException("AddOn name, code, and pricing_model are required.")

    repo = AddOnRepository(db.session, g.tenant_id)
    if repo.get_by_code(code):
        raise ValidationException(f"AddOn code '{code}' already exists for this tenant.")

    addon = AddOn(
        tenant_id=g.tenant_id,
        name=name,
        code=code,
        description=data.get("description"),
        pricing_model=pricing_model,
        price=price,
        tax_rate=data.get("tax_rate")
    )
    repo.add(addon)
    repo.save()
    return jsonify(addon.to_dict()), 201


@api_bp.route("/add-ons", methods=["GET"])
def list_addons():
    repo = AddOnRepository(db.session, g.tenant_id)
    addons = repo.list_active()
    return jsonify([a.to_dict() for a in addons]), 200



# --- Product Catalogue Items (Goods & Services) ---
@api_bp.route("/items", methods=["POST"])
def create_item():
    data = request.get_json(silent=True) or {}
    name = data.get("name")
    item_type = data.get("item_type") # 'goods' or 'services'
    price = data.get("selling_price", 0.0)

    if not name or not item_type:
        raise ValidationException("Item name and item_type ('goods' or 'services') are required.")

    repo = ItemRepository(db.session, g.tenant_id)
    item = Item(
        tenant_id=g.tenant_id,
        name=name,
        item_type=item_type,
        selling_price=price,
        description=data.get("description")
    )
    repo.add(item)
    repo.save()
    return jsonify(item.to_dict()), 201

@api_bp.route("/items", methods=["GET"])
def list_items():
    repo = ItemRepository(db.session, g.tenant_id)
    items = repo.list_all()
    return jsonify([i.to_dict() for i in items]), 200


@api_bp.route("/items/<item_id>", methods=["PUT"])
def update_item(item_id):
    repo = ItemRepository(db.session, g.tenant_id)
    item = repo.get_by_id(item_id)
    if not item:
        raise NotFoundException(f"Item '{item_id}' not found.")

    data = request.get_json(silent=True) or {}
    name = data.get("name")
    item_type = data.get("item_type")
    
    if name is not None:
        if not name.strip():
            raise ValidationException("Item name cannot be empty.")
        item.name = name.strip()
        
    if item_type is not None:
        if item_type not in ("goods", "services"):
            raise ValidationException("Item type must be 'goods' or 'services'.")
        item.item_type = item_type
        
    if "selling_price" in data:
        try:
            item.selling_price = float(data["selling_price"])
        except (ValueError, TypeError):
            raise ValidationException("Selling price must be a valid number.")
            
    if "description" in data:
        item.description = data["description"]
        
    repo.save()
    return jsonify(item.to_dict()), 200







# --- Invoices & Manual Payments ---
@api_bp.route("/invoices", methods=["POST"])
def create_invoice():
    """Manually creates a custom invoice (not linked to recurring subscriptions)."""
    data = request.get_json(silent=True) or {}
    customer_id = data.get("customer_id")
    due_date_str = data.get("due_date")
    items_data = data.get("items", [])

    if not customer_id or not due_date_str or not items_data:
        raise ValidationException("Customer ID, Due Date, and Items are required.")

    cust_repo = CustomerRepository(db.session, g.tenant_id)
    customer = cust_repo.get_by_id(customer_id)
    if not customer:
        raise NotFoundException("Customer not found.")

    # Parse ISO date safely
    due_date = datetime.fromisoformat(due_date_str.replace("Z", "+00:00")).replace(tzinfo=None)

    inv_repo = InvoiceRepository(db.session, g.tenant_id)
    invoice_num = inv_repo.get_next_invoice_number()

    invoice = Invoice(
        tenant_id=g.tenant_id,
        customer_id=customer_id,
        invoice_number=invoice_num,
        status="sent",
        issue_date=datetime.utcnow(),
        due_date=due_date,
        currency=customer.currency,
        subtotal=0.0,
        tax_total=0.0,
        total=0.0,
        amount_paid=0.0,
        amount_due=0.0
    )
    inv_repo.add(invoice)
    db.session.flush()

    subtotal_sum = 0.0
    tax_sum = 0.0

    for item_data in items_data:
        name = item_data.get("name")
        qty = float(item_data.get("quantity", 1.0))
        price = float(item_data.get("unit_price", 0.0))
        item_tax_rate = float(item_data.get("tax_rate", 0.0))

        if not name:
            raise ValidationException("Invoice Item name is required.")

        item_sub = qty * price
        item_tax = item_sub * (item_tax_rate / 100.0)
        item_total = item_sub + item_tax

        subtotal_sum += item_sub
        tax_sum += item_tax

        item_model = InvoiceItem(
            tenant_id=g.tenant_id,
            invoice_id=invoice.id,
            name=name,
            description=item_data.get("description"),
            quantity=qty,
            unit_price=price,
            tax_rate=item_tax_rate,
            tax_amount=item_tax,
            subtotal=item_sub,
            total=item_total
        )
        inv_repo.add_item(item_model)

    invoice.subtotal = subtotal_sum
    invoice.tax_total = tax_sum
    invoice.total = subtotal_sum + tax_sum
    invoice.amount_due = invoice.total

    db.session.flush()

    # Render HTML invoice and write file to path
    inv_service = InvoiceService(db.session, g.tenant_id)
    pdf_path = inv_service.generate_html_invoice_file(invoice)
    invoice.pdf_path = pdf_path

    inv_repo.save()
    return jsonify(invoice.to_dict()), 201

@api_bp.route("/invoices/<invoice_id>", methods=["PUT"])
def update_invoice(invoice_id):
    """Edits details or items on an existing unpaid invoice."""
    inv_repo = InvoiceRepository(db.session, g.tenant_id)
    invoice = inv_repo.get_by_id(invoice_id)
    if not invoice:
        raise NotFoundException(f"Invoice '{invoice_id}' not found.")

    if invoice.status == "paid":
        raise ValidationException("Cannot modify a fully paid invoice.")

    data = request.get_json(silent=True) or {}
    
    # Update due date
    due_date_str = data.get("due_date")
    if due_date_str:
        invoice.due_date = datetime.fromisoformat(due_date_str.replace("Z", "+00:00")).replace(tzinfo=None)

    # Update items list if provided
    items_data = data.get("items")
    if items_data is not None:
        # Delete old items
        for old_item in invoice.items:
            db.session.delete(old_item)
        
        subtotal_sum = 0.0
        tax_sum = 0.0

        for item_data in items_data:
            name = item_data.get("name")
            qty = float(item_data.get("quantity", 1.0))
            price = float(item_data.get("unit_price", 0.0))
            item_tax_rate = float(item_data.get("tax_rate", 0.0))

            if not name:
                raise ValidationException("Invoice Item name is required.")

            item_sub = qty * price
            item_tax = item_sub * (item_tax_rate / 100.0)
            item_total = item_sub + item_tax

            subtotal_sum += item_sub
            tax_sum += item_tax

            item_model = InvoiceItem(
                tenant_id=g.tenant_id,
                invoice_id=invoice.id,
                name=name,
                description=item_data.get("description"),
                quantity=qty,
                unit_price=price,
                tax_rate=item_tax_rate,
                tax_amount=item_tax,
                subtotal=item_sub,
                total=item_total
            )
            inv_repo.add_item(item_model)

        invoice.subtotal = subtotal_sum
        invoice.tax_total = tax_sum
        invoice.total = subtotal_sum + tax_sum
        invoice.amount_due = max(0.0, invoice.total - float(invoice.amount_paid))
        if invoice.amount_due == 0.0:
            invoice.status = "paid"

    db.session.flush()

    # Re-render HTML file
    inv_service = InvoiceService(db.session, g.tenant_id)
    pdf_path = inv_service.generate_html_invoice_file(invoice)
    invoice.pdf_path = pdf_path

    inv_repo.save()
    return jsonify(invoice.to_dict()), 200

@api_bp.route("/invoices", methods=["GET"])
def list_invoices():
    repo = InvoiceRepository(db.session, g.tenant_id)
    invoices = repo.list_all()
    return jsonify([i.to_dict() for i in invoices]), 200

@api_bp.route("/invoices/<invoice_id>", methods=["GET"])
def get_invoice(invoice_id):
    repo = InvoiceRepository(db.session, g.tenant_id)
    invoice = repo.get_by_id(invoice_id)
    if not invoice:
        raise NotFoundException(f"Invoice '{invoice_id}' not found.")
    return jsonify(invoice.to_dict()), 200


@api_bp.route("/invoices/<invoice_id>/pdf", methods=["GET"])
def get_invoice_pdf(invoice_id):
    repo = InvoiceRepository(db.session, g.tenant_id)
    invoice = repo.get_by_id(invoice_id)
    if not invoice:
        raise NotFoundException(f"Invoice '{invoice_id}' not found.")

    inv_service = InvoiceService(db.session, g.tenant_id)
    file_path = inv_service.generate_html_invoice_file(invoice)
    with open(file_path, "r", encoding="utf-8") as f:
        html_content = f.read()
    return html_content, 200, {"Content-Type": "text/html"}


@api_bp.route("/invoices/<invoice_id>/download", methods=["GET"])
def download_invoice_pdf(invoice_id):
    repo = InvoiceRepository(db.session, g.tenant_id)
    invoice = repo.get_by_id(invoice_id)
    if not invoice:
        raise NotFoundException(f"Invoice '{invoice_id}' not found.")

    tenant_name = g.tenant.name if g.tenant else "SaaS Local Business"
    tenant_logo = g.tenant.logo if (g.tenant and g.tenant.logo) else None
    tax_name = g.tenant.tax_name if g.tenant else "VAT"
    tenant_phone = g.tenant.phone if g.tenant else ""
    tenant_email = g.tenant.email if g.tenant else ""
    tenant_address = g.tenant.address if g.tenant else ""
    tenant_website = g.tenant.website if g.tenant else ""

    settings = g.tenant.get_pdf_settings() if g.tenant else {}
    doc_settings = settings.get("invoice", {})
    pdf_template = doc_settings.get("template", "modern_dark")
    pdf_primary_color = doc_settings.get("primary_color", "#f59e0b")
    pdf_font_family = doc_settings.get("font_family", "Inter")
    pdf_custom_notes = doc_settings.get("custom_notes", "")

    styles = {
        "font_family": pdf_font_family,
        "primary_color": pdf_primary_color,
        "custom_notes": pdf_custom_notes
    }
    # For Invoices, styling always matches the HTML screen preview (white canvas, black major, blue minor text, grey table rows)
    styles.update({
        "bg_color": "#ffffff",
        "card_bg": "#ffffff",
        "text_primary": "#000000",
        "text_secondary": "#0000ff",
        "border_color": "#cbd5e1",
        "badge_bg": "#555555",
        "table_th_bg": "#555555",
        "gradient_bg": pdf_primary_color,
    })

    html_template = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <title>Invoice - {{ invoice.invoice_number }}</title>
        <style>
            * {
                box-sizing: border-box;
            }
            @page {
                size: A4;
                margin: 20mm;
                background-color: {{ styles.bg_color }};
            }
            body {
                font-family: '{{ styles.font_family }}', -apple-system, sans-serif;
                background-color: {{ styles.bg_color }};
                color: {{ styles.text_primary }};
                margin: 0;
                padding: 0;
                font-size: 12px;
            }
            tr, p, .invoice-container {
                page-break-inside: avoid;
            }
            .invoice-container {
                width: 100%;
                max-width: 100%;
                min-height: 257mm;
                margin: 0;
                background-color: {{ styles.card_bg }};
                border: none !important;
                border-radius: 0 !important;
                padding: 0 !important;
            }
            .items-table {
                width: 100%;
                border-collapse: collapse;
                margin-top: 20px;
                margin-bottom: 20px;
            }
            .items-table th {
                background-color: #555555;
                color: #000000;
                text-align: left;
                padding: 8px 10px;
                font-size: 11px;
                text-transform: uppercase;
                font-weight: bold;
            }
            .items-table td {
                padding: 10px;
                border-bottom: 1px solid {{ styles.border_color }};
                color: #000000;
                font-size: 11px;
            }
            .items-table tr:last-child td {
                border-bottom: 2px solid #555555;
            }
            .grand-total {
                background-color: #555555;
                font-weight: bold;
            }
            .grand-total td {
                color: #000000 !important;
            }
            .status-badge {
                display: inline-block;
                padding: 4px 10px;
                border-radius: 9999px;
                font-size: 11px;
                font-weight: bold;
                text-transform: uppercase;
                margin-top: 5px;
            }
            .status-paid { background-color: rgba(16, 185, 129, 0.2); color: #10b981; }
            .status-sent { background-color: rgba(59, 130, 246, 0.2); color: #3b82f6; }
            .status-overdue { background-color: rgba(239, 68, 68, 0.2); color: #ef4444; }
            .status-draft { background-color: rgba(107, 114, 128, 0.2); color: #9ca3af; }
        </style>
    </head>
    <body>
        <div class="invoice-container">
            <!-- Header -->
            <div style="margin-bottom: 25px;">
                <table style="width: 100%; border-collapse: collapse; border: none; margin: 0;">
                    <tr>
                        <td style="vertical-align: top; width: 60%; border: none; padding: 0;">
                            {% if tenant_logo %}
                            <div style="margin-bottom: 15px;">
                                <img src="{{ tenant_logo }}" style="max-height: 80px; max-width: 180px; object-fit: contain;" />
                            </div>
                            {% endif %}
                            <div style="font-size: 13px; line-height: 1.4; color: {{ styles.text_primary }};">
                                <strong style="font-size: 15px; display: block; margin-bottom: 4px; color: {{ styles.text_primary }};">{{ tenant_name }}</strong>
                                {% if tenant_address %}
                                    {{ tenant_address }}<br/>
                                {% endif %}
                                {% if tenant_phone %}
                                    {{ tenant_phone }}<br/>
                                {% endif %}
                                {% if tenant_email %}
                                    {{ tenant_email }}<br/>
                                {% endif %}
                                {% if tenant_website %}
                                    {{ tenant_website }}
                                {% endif %}
                            </div>
                        </td>
                        <td style="text-align: right; vertical-align: top; width: 40%; border: none; padding: 0;">
                            <div style="font-size: 38px; font-weight: 300; letter-spacing: 0.05em; color: {{ styles.text_primary }}; margin: 0; line-height: 1.1;">Invoice</div>
                            <div style="display: none;">INVOICE</div>
                            <div style="font-size: 14px; font-weight: bold; color: {{ styles.text_secondary }}; margin-top: 5px;"># {{ invoice.invoice_number }}</div>
                            <div style="margin-top: 5px;"><span class="status-badge status-{{ invoice.status }}">{{ invoice.status }}</span></div>
                        </td>
                    </tr>
                </table>
            </div>

            <!-- Bill To & Meta Section Grid -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 30px; margin-bottom: 25px;">
                <tr>
                    <td style="width: 50%; vertical-align: top; padding-right: 20px; border: none;">
                        <div style="font-size: 12px; font-weight: bold; text-transform: uppercase; color: {{ styles.text_secondary }}; margin-bottom: 6px; letter-spacing: 0.03em;">Bill To</div>
                        <div style="font-size: 13px; color: {{ styles.text_primary }}; line-height: 1.5;">
                            <strong style="font-size: 14px; color: {{ styles.text_primary }};">{{ invoice.customer.name }}</strong><br/>
                            {% if invoice.customer.address_line1 %}
                                {{ invoice.customer.address_line1 }}<br/>
                            {% endif %}
                            {% if invoice.customer.city %}
                                {{ invoice.customer.city }}, {{ invoice.customer.state }} {{ invoice.customer.zip_code }}<br/>
                            {% endif %}
                            {% if invoice.customer.country %}
                                {{ invoice.customer.country }}<br/>
                            {% endif %}
                            {{ invoice.customer.email }}
                        </div>
                    </td>
                    <td style="width: 50%; vertical-align: top; border: none;">
                        <table style="width: 240px; float: right; border-collapse: collapse; border: none; margin-bottom: 0;">
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Invoice Date :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: {{ styles.text_primary }}; font-weight: bold; border: none; width: 120px;">{{ invoice.issue_date.strftime('%d %b %Y') }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Due Date :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: {{ styles.text_primary }}; font-weight: bold; border: none;">{{ invoice.due_date.strftime('%d %b %Y') }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Reference# :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: {{ styles.text_primary }}; font-weight: bold; border: none;">{{ invoice.invoice_number }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Items Table -->
            <table class="items-table">
                <thead>
                    <tr>
                        <th style="width: 5%;">#</th>
                        <th style="width: 45%;">Item & Description</th>
                        <th style="width: 12%; text-align: right;">Qty</th>
                        <th style="width: 13%; text-align: right;">Rate</th>
                        <th style="width: 12%; text-align: right;">Tax Rate</th>
                        <th style="width: 13%; text-align: right;">Amount</th>
                    </tr>
                </thead>
                <tbody>
                    {% for item in invoice.items %}
                    <tr>
                        <td style="vertical-align: top;">{{ loop.index }}</td>
                        <td style="vertical-align: top;">
                            <strong style="color: {{ styles.text_primary }}">{{ item.name }}</strong>
                            {% if item.description %}
                            <br/><span style="font-size: 10px; color: {{ styles.text_secondary }};">{{ item.description }}</span>
                            {% endif %}
                        </td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ format_quantity(item.quantity) }}</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(item.unit_price) }}</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ format_tax_rate(item.tax_rate) }}%</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(item.subtotal) }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>

            <!-- Totals Section Table -->
            <table style="width: 100%; margin-top: 15px;">
                <tr>
                    <td style="width: 55%; border: none;"></td>
                    <td style="width: 45%; border: none; text-align: right; vertical-align: top;">
                        <table style="width: 300px; margin-left: auto; border-collapse: collapse; border: none;">
                            <tr>
                                <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: {{ styles.text_secondary }}; border: none;">Sub Total</td>
                                <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: {{ styles.text_primary }}; font-weight: bold; border: none; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(invoice.subtotal) }}</td>
                            </tr>
                            {% if invoice.tax_total > 0 %}
                            <tr>
                                <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: {{ styles.text_secondary }}; border: none;">{{ tax_name }} Total</td>
                                <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: {{ styles.text_primary }}; font-weight: bold; border: none; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(invoice.tax_total) }}</td>
                            </tr>
                            {% endif %}
                            <tr class="grand-total" style="background-color: {{ styles.badge_bg }};">
                                <td style="padding: 10px 12px; text-align: left; font-size: 14px; font-weight: bold; color: {{ styles.text_primary }}; border: none; border-radius: 4px 0 0 4px;">Total Due</td>
                                <td style="padding: 10px 12px; text-align: right; font-size: 14px; font-weight: bold; color: {{ styles.primary_color }}; border: none; border-radius: 0 4px 4px 0; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(invoice.total) }}</td>
                            </tr>
                            {% if invoice.amount_paid > 0 %}
                            <tr>
                                <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: #10b981; border: none;">Amount Paid</td>
                                <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: #10b981; font-weight: bold; border: none; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(invoice.amount_paid) }}</td>
                            </tr>
                            {% endif %}
                            <tr>
                                <td style="padding: 8px 12px; text-align: left; font-size: 13px; font-weight: bold; color: {{ styles.text_primary }}; border: none;">Balance Due</td>
                                <td style="padding: 8px 12px; text-align: right; font-size: 13px; font-weight: bold; color: {{ styles.text_primary }}; border: none; white-space: nowrap;">{{ invoice.currency }} {{ format_amount(invoice.amount_due) }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Footer -->
            <div class="footer" style="margin-top: 40px; text-align: left; border-top: 1px solid {{ styles.border_color }}; padding-top: 20px;">
                <div style="margin-bottom: 20px;">
                    <h4 style="font-size: 13px; font-weight: bold; margin: 0 0 6px 0; color: {{ styles.text_primary }};">Notes</h4>
                    <p style="font-size: 12px; margin: 0; color: {{ styles.text_secondary }}; line-height: 1.4;">
                        {% if styles.custom_notes %}
                            {{ styles.custom_notes }}
                        {% else %}
                            Thank you for your business. For bank transfer, please quote reference: {{ invoice.invoice_number }}
                        {% endif %}
                    </p>
                </div>
            </div>
        </div>
    </body>
    </html>
    """

    def format_amount(amount):
        return f"{float(amount):,.2f}"

    def format_quantity(q):
        if float(q).is_integer():
            return str(int(q))
        return f"{float(q):.2f}"

    def format_tax_rate(tr):
        if float(tr).is_integer():
            return str(int(tr))
        return f"{float(tr):.2f}"

    from flask import render_template_string
    html_content = render_template_string(
        html_template,
        invoice=invoice,
        tenant_name=tenant_name,
        tenant_logo=tenant_logo,
        tenant_phone=tenant_phone,
        tenant_email=tenant_email,
        tenant_address=tenant_address,
        tenant_website=tenant_website,
        tax_name=tax_name,
        format_amount=format_amount,
        format_quantity=format_quantity,
        format_tax_rate=format_tax_rate,
        styles=styles
    )

    pdf_data = compile_pdf_with_playwright(html_content)
    if pdf_data is not None:
        from io import BytesIO
        from flask import send_file
        pdf_buffer = BytesIO(pdf_data)
        pdf_buffer.seek(0)
        return send_file(
            pdf_buffer,
            as_attachment=True,
            download_name=f"Invoice-{invoice.invoice_number}.pdf",
            mimetype="application/pdf"
        )

    from io import BytesIO
    from xhtml2pdf import pisa
    from flask import send_file

    pdf_buffer = BytesIO()
    pisa_status = pisa.CreatePDF(BytesIO(html_content.encode("utf-8")), dest=pdf_buffer)
    if pisa_status.err:
        inv_service = InvoiceService(db.session, g.tenant_id)
        file_path = inv_service.generate_html_invoice_file(invoice)
        return send_file(
            file_path,
            as_attachment=True,
            download_name=f"Invoice-{invoice.invoice_number}.html",
            mimetype="text/html"
        )

    pdf_buffer.seek(0)
    return send_file(
        pdf_buffer,
        as_attachment=True,
        download_name=f"Invoice-{invoice.invoice_number}.pdf",
        mimetype="application/pdf"
    )

@api_bp.route("/invoices/<invoice_id>/record-payment", methods=["POST"])
def record_payment(invoice_id):
    data = request.get_json(silent=True) or {}
    amount = data.get("amount")
    payment_mode = data.get("payment_mode")
    transaction_reference = data.get("transaction_reference")
    notes = data.get("notes")

    if not amount or not payment_mode:
        raise ValidationException("Amount and Payment Mode are required.")

    payment_service = PaymentService(db.session, g.tenant_id)
    payment = payment_service.record_payment(
        invoice_id=invoice_id,
        amount=amount,
        payment_mode=payment_mode,
        transaction_reference=transaction_reference,
        notes=notes
    )
    return jsonify(payment.to_dict()), 201


@api_bp.route("/payments", methods=["GET"])
def list_payments():
    repo = PaymentRecordRepository(db.session, g.tenant_id)
    payments = repo.list_all()
    return jsonify([p.to_dict() for p in payments]), 200


@api_bp.route("/payments/<pay_id>/pdf", methods=["GET"])
def get_payment_pdf(pay_id):
    repo = PaymentRecordRepository(db.session, g.tenant_id)
    payment = repo.get_by_id(pay_id)
    if not payment:
        raise NotFoundException(f"Payment '{pay_id}' not found.")

    settings = g.tenant.get_pdf_settings() if g.tenant else {}
    doc_settings = settings.get("payment_receipt", {})
    pdf_template = doc_settings.get("template", "modern_dark")
    pdf_primary_color = doc_settings.get("primary_color", "#f59e0b")
    pdf_font_family = doc_settings.get("font_family", "Inter")
    pdf_custom_notes = doc_settings.get("custom_notes", "")

    tenant_name = g.tenant.name if g.tenant else "SaaS Local Business"
    tenant_logo = g.tenant.logo if (g.tenant and g.tenant.logo) else None
    tenant_phone = g.tenant.phone if g.tenant else ""
    tenant_email = g.tenant.email if g.tenant else ""
    tenant_address = g.tenant.address if g.tenant else ""
    tenant_website = g.tenant.website if g.tenant else ""
    currency_code = payment.invoice.currency if (payment.invoice and payment.invoice.currency) else "USD"

    styles = {
        "font_family": pdf_font_family,
        "primary_color": pdf_primary_color,
        "custom_notes": pdf_custom_notes
    }
    # Quotes format defaults: white canvas, black primary text, blue minor labels, gray table headers/totals
    styles.update({
        "bg_color": "#ffffff",
        "card_bg": "#ffffff",
        "text_primary": "#000000",
        "text_secondary": "#0000ff",
        "border_color": "#cbd5e1",
        "badge_bg": "#555555",
        "table_th_bg": "#555555",
        "gradient_bg": pdf_primary_color,
        "shadow": "0 4px 6px -1px rgb(0 0 0 / 0.05), 0 2px 4px -2px rgb(0 0 0 / 0.05)"
    })

    html_template = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <title>Payment Receipt - {{ payment.id[:8] }}</title>
        <style>
            * {
                box-sizing: border-box;
            }
            :root {
                --bg-color: {{ styles.bg_color }};
                --card-bg: #ffffff;
                --text-primary: #000000;
                --text-secondary: #0000ff;
                --border-color: {{ styles.border_color }};
                --primary-color: {{ styles.primary_color }};
                --badge-bg: {{ styles.badge_bg }};
            }
            body {
                font-family: '{{ styles.font_family }}', -apple-system, sans-serif;
                background-color: #ffffff;
                color: var(--text-primary);
                margin: 0;
                padding: 40px;
            }
            .payment-card {
                max-width: 800px;
                margin: 0 auto;
                background: var(--card-bg);
                border: 1px solid var(--border-color);
                border-radius: 16px;
                padding: 40px;
                box-shadow: {{ styles.shadow }};
            }
            .items-table {
                width: 100%;
                border-collapse: collapse;
                margin-top: 25px;
                margin-bottom: 25px;
            }
            .items-table th {
                background-color: #555555;
                color: #000000;
                text-align: left;
                padding: 10px 12px;
                font-size: 12px;
                text-transform: uppercase;
                border-bottom: 1px solid var(--border-color);
                font-weight: 600;
            }
            .items-table td {
                padding: 12px;
                border-bottom: 1px solid var(--border-color);
                color: #000000;
                font-size: 13px;
            }
            .items-table tr:last-child td {
                border-bottom: 2px solid #555555 !important;
            }
            .grand-total {
                background-color: #555555 !important;
            }
            .grand-total td {
                color: #000000 !important;
            }
            @media print {
                :root {
                    --card-bg: #ffffff;
                    --text-primary: #000000;
                    --text-secondary: #0000ff;
                    --border-color: {{ styles.border_color }};
                }
                @page {
                    size: A4;
                    margin: 20mm;
                    background-color: #ffffff;
                }
                tr, p, .payment-card {
                    page-break-inside: avoid;
                }
                .print-btn {
                    display: none !important;
                }
                body {
                    padding: 0 !important;
                    background: #ffffff !important;
                    color: #000000 !important;
                }
                .payment-card {
                    max-width: none !important;
                    width: 100% !important;
                    min-height: 257mm !important;
                    margin: 0 !important;
                    border: none !important;
                    box-shadow: none !important;
                    padding: 0 !important;
                    background: #ffffff !important;
                }
                .items-table th {
                    background-color: #555555 !important;
                    color: #000000 !important;
                }
                .items-table td {
                    color: #000000 !important;
                }
                .items-table tr:last-child td {
                    border-bottom: 2px solid #555555 !important;
                }
                .grand-total {
                    background-color: #555555 !important;
                }
                .grand-total td {
                    color: #000000 !important;
                }
            }
            .print-btn {
                box-sizing: border-box;
            }
            .print-btn:hover {
                transform: translateY(-2px);
                box-shadow: 0 6px 20px rgba(16,185,129,0.6) !important;
            }
        </style>
    </head>
    <body>
        <div class="payment-card">
            <!-- Header -->
            <div style="margin-bottom: 25px;">
                <table style="width: 100%; border-collapse: collapse; border: none; margin: 0;">
                    <tr>
                        <td style="vertical-align: top; width: 60%; border: none; padding: 0;">
                            {% if tenant_logo %}
                            <div style="margin-bottom: 15px;">
                                <img src="{{ tenant_logo }}" style="max-height: 80px; max-width: 180px; object-fit: contain;" />
                            </div>
                            {% endif %}
                            <div style="font-size: 13px; line-height: 1.4; color: var(--text-primary);">
                                <strong style="font-size: 15px; display: block; margin-bottom: 4px; color: var(--text-primary);">{{ tenant_name }}</strong>
                                {% if tenant_address %}
                                    {{ tenant_address }}<br/>
                                {% endif %}
                                {% if tenant_phone %}
                                    {{ tenant_phone }}<br/>
                                {% endif %}
                                {% if tenant_email %}
                                    {{ tenant_email }}<br/>
                                {% endif %}
                                {% if tenant_website %}
                                    {{ tenant_website }}
                                {% endif %}
                            </div>
                        </td>
                        <td style="text-align: right; vertical-align: top; width: 40%; border: none; padding: 0;">
                            <div style="font-size: 32px; font-weight: 300; letter-spacing: 0.05em; color: var(--text-primary); margin: 0; line-height: 1.1;">Payment Receipt</div>
                            <div style="display: none;">PAYMENT RECEIPT</div>
                            <div style="font-size: 14px; font-weight: bold; color: var(--text-secondary); margin-top: 5px;">Receipt ID: {{ payment.id }}</div>
                        </td>
                    </tr>
                </table>
            </div>

            <!-- Bill To & Meta Section Grid -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 30px; margin-bottom: 25px;">
                <tr>
                    <td style="width: 50%; vertical-align: top; padding-right: 20px; border: none;">
                        <div style="font-size: 12px; font-weight: bold; text-transform: uppercase; color: var(--text-secondary); margin-bottom: 6px; letter-spacing: 0.03em;">Paid By</div>
                        <div style="font-size: 13px; color: var(--text-primary); line-height: 1.5;">
                            {% if payment.invoice and payment.invoice.customer %}
                                <strong style="font-size: 14px; color: var(--text-primary);">{{ payment.invoice.customer.name }}</strong><br/>
                                {% if payment.invoice.customer.address_line1 %}
                                    {{ payment.invoice.customer.address_line1 }}<br/>
                                {% endif %}
                                {% if payment.invoice.customer.city %}
                                    {{ payment.invoice.customer.city }}, {{ payment.invoice.customer.state }} {{ payment.invoice.customer.zip_code }}<br/>
                                {% endif %}
                                {% if payment.invoice.customer.country %}
                                    {{ payment.invoice.customer.country }}<br/>
                                {% endif %}
                                {{ payment.invoice.customer.email }}
                            {% else %}
                                Unknown Customer
                            {% endif %}
                        </div>
                    </td>
                    <td style="width: 50%; vertical-align: top; border: none;">
                        <table style="width: 240px; float: right; border-collapse: collapse; border: none; margin-bottom: 0;">
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Payment Date :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none; width: 120px;">{{ payment.payment_date.strftime('%Y-%m-%d %H:%M:%S') }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Payment Method :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none;">{{ payment.payment_mode | replace('_', ' ') | title }}</td>
                            </tr>
                            {% if payment.transaction_reference %}
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Reference :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none;">{{ payment.transaction_reference }}</td>
                            </tr>
                            {% endif %}
                            {% if payment.invoice %}
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Invoice Ref :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none;">{{ payment.invoice.invoice_number }}</td>
                            </tr>
                            {% endif %}
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Items Table -->
            <table class="items-table">
                <thead>
                    <tr>
                        <th style="width: 60%;">Description</th>
                        <th style="text-align: right; width: 20%;">Status</th>
                        <th style="text-align: right; width: 20%;">Amount Paid</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td style="vertical-align: top;">
                            Payment received for Invoice {% if payment.invoice %}<strong>{{ payment.invoice.invoice_number }}</strong>{% else %}Reference{% endif %}
                            {% if payment.notes %}
                            <span style="font-size: 11px; color: var(--text-secondary); display: block; margin-top: 4px; line-height: 1.4;">Notes: {{ payment.notes }}</span>
                            {% endif %}
                        </td>
                        <td style="text-align: right; vertical-align: top; color: #10b981; font-weight: bold;">SUCCESS</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ currency }} {{ format_amount(payment.amount) }}</td>
                    </tr>
                </tbody>
            </table>

            <!-- Totals Section -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 15px;">
                <tr>
                    <td style="width: 55%; border: none;"></td>
                    <td style="width: 45%; border: none; text-align: right; vertical-align: top;">
                        <table style="width: 300px; margin-left: auto; border-collapse: collapse; border: none;">
                            <tr class="grand-total" style="background-color: var(--badge-bg);">
                                <td style="padding: 10px 12px; text-align: left; font-size: 14px; font-weight: bold; color: var(--text-primary); border: none; border-radius: 4px 0 0 4px;">Total Received</td>
                                <td style="padding: 10px 12px; text-align: right; font-size: 14px; font-weight: bold; color: var(--text-primary); border: none; border-radius: 0 4px 4px 0; white-space: nowrap;">{{ currency }} {{ format_amount(payment.amount) }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Notes / Footer -->
            <div class="footer" style="margin-top: 40px; text-align: left; border-top: 1px solid var(--border-color); padding-top: 20px;">
                <div>
                    <p style="font-size: 12px; margin: 0; color: var(--text-secondary); line-height: 1.4;">
                        {% if styles.custom_notes %}
                            {{ styles.custom_notes }}
                        {% else %}
                            This is an automated confirmation of payment receipt. Thank you for your payment!
                        {% endif %}
                    </p>
                </div>
            </div>
        </div>

        <!-- Floating PDF / Print Action Button -->
        <button class="print-btn" onclick="window.location.href='/api/v1/payments/{{ payment.id }}/download?tenant_id={{ g.tenant.id if g.tenant else '' }}'" style="position: fixed; bottom: 30px; right: 30px; background-color: #10b981; color: white; border: none; border-radius: 28px; padding: 0 20px; height: 50px; box-shadow: 0 4px 15px rgba(16,185,129,0.4); cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 8px; font-weight: bold; font-size: 14px; transition: all 0.2s ease; z-index: 9999;">
            <svg viewBox="0 0 24 24" width="18" height="18" stroke="currentColor" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round" style="margin: 0;">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
                <polyline points="14 2 14 8 20 8"></polyline>
                <line x1="16" y1="13" x2="8" y2="13"></line>
                <line x1="16" y1="17" x2="8" y2="17"></line>
                <polyline points="10 9 9 9 8 9"></polyline>
            </svg>
            <span>PDF</span>
        </button>
    </body>
    </html>
    """

    def format_amount(amount):
        return f"{float(amount):,.2f}"

    from flask import render_template_string
    rendered_html = render_template_string(
        html_template,
        payment=payment,
        tenant_name=tenant_name,
        tenant_logo=tenant_logo,
        tenant_address=tenant_address,
        tenant_phone=tenant_phone,
        tenant_email=tenant_email,
        tenant_website=tenant_website,
        currency=currency_code,
        format_amount=format_amount,
        styles=styles
    )
    return rendered_html, 200, {"Content-Type": "text/html"}


@api_bp.route("/payments/<pay_id>/download", methods=["GET"])
def download_payment_pdf(pay_id):
    repo = PaymentRecordRepository(db.session, g.tenant_id)
    payment = repo.get_by_id(pay_id)
    if not payment:
        raise NotFoundException(f"Payment '{pay_id}' not found.")

    tenant_name = g.tenant.name if g.tenant else "SaaS Local Business"
    tenant_logo = g.tenant.logo if (g.tenant and g.tenant.logo) else None
    tenant_phone = g.tenant.phone if g.tenant else ""
    tenant_email = g.tenant.email if g.tenant else ""
    tenant_address = g.tenant.address if g.tenant else ""
    tenant_website = g.tenant.website if g.tenant else ""
    currency_code = payment.invoice.currency if (payment.invoice and payment.invoice.currency) else "USD"

    settings = g.tenant.get_pdf_settings() if g.tenant else {}
    doc_settings = settings.get("payment_receipt", {})
    pdf_template = doc_settings.get("template", "modern_dark")
    pdf_primary_color = doc_settings.get("primary_color", "#f59e0b")
    pdf_font_family = doc_settings.get("font_family", "Inter")
    pdf_custom_notes = doc_settings.get("custom_notes", "")

    styles = {
        "font_family": pdf_font_family,
        "primary_color": pdf_primary_color,
        "custom_notes": pdf_custom_notes
    }
    # For Payments PDF download, styling always matches the HTML preview
    styles.update({
        "bg_color": "#ffffff",
        "card_bg": "#ffffff",
        "text_primary": "#000000",
        "text_secondary": "#0000ff",
        "border_color": "#cbd5e1",
        "badge_bg": "#555555",
        "table_th_bg": "#555555",
        "gradient_bg": pdf_primary_color,
    })

    html_template = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <title>Payment Receipt - {{ payment.id[:8] }}</title>
        <style>
            * {
                box-sizing: border-box;
            }
            @page {
                size: A4;
                margin: 20mm;
                background-color: {{ styles.bg_color }};
            }
            body {
                font-family: '{{ styles.font_family }}', -apple-system, sans-serif;
                background-color: {{ styles.bg_color }};
                color: {{ styles.text_primary }};
                margin: 0;
                padding: 0;
                font-size: 12px;
            }
            tr, p, .payment-container {
                page-break-inside: avoid;
            }
            .payment-container {
                width: 100%;
                max-width: 100%;
                min-height: 257mm;
                margin: 0;
                background-color: {{ styles.card_bg }};
                border: none !important;
                border-radius: 0 !important;
                padding: 0 !important;
            }
            .items-table {
                width: 100%;
                border-collapse: collapse;
                margin-top: 20px;
                margin-bottom: 20px;
            }
            .items-table th {
                background-color: #555555;
                color: #000000;
                text-align: left;
                padding: 8px 10px;
                font-size: 11px;
                text-transform: uppercase;
                font-weight: bold;
            }
            .items-table td {
                padding: 10px;
                border-bottom: 1px solid {{ styles.border_color }};
                color: #000000;
                font-size: 11px;
            }
            .items-table tr:last-child td {
                border-bottom: 2px solid #555555;
            }
            .grand-total {
                background-color: #555555;
                font-weight: bold;
            }
            .grand-total td {
                color: #000000 !important;
            }
        </style>
    </head>
    <body>
        <div class="payment-container">
            <!-- Header -->
            <div style="margin-bottom: 25px;">
                <table style="width: 100%; border-collapse: collapse; border: none; margin: 0;">
                    <tr>
                        <td style="vertical-align: top; width: 60%; border: none; padding: 0;">
                            {% if tenant_logo %}
                            <div style="margin-bottom: 15px;">
                                <img src="{{ tenant_logo }}" style="max-height: 80px; max-width: 180px; object-fit: contain;" />
                            </div>
                            {% endif %}
                            <div style="font-size: 13px; line-height: 1.4; color: {{ styles.text_primary }};">
                                <strong style="font-size: 15px; display: block; margin-bottom: 4px; color: {{ styles.text_primary }};">{{ tenant_name }}</strong>
                                {% if tenant_address %}
                                    {{ tenant_address }}<br/>
                                {% endif %}
                                {% if tenant_phone %}
                                    {{ tenant_phone }}<br/>
                                {% endif %}
                                {% if tenant_email %}
                                    {{ tenant_email }}<br/>
                                {% endif %}
                                {% if tenant_website %}
                                    {{ tenant_website }}
                                {% endif %}
                            </div>
                        </td>
                        <td style="text-align: right; vertical-align: top; width: 40%; border: none; padding: 0;">
                            <div style="font-size: 32px; font-weight: 300; letter-spacing: 0.05em; color: {{ styles.text_primary }}; margin: 0; line-height: 1.1;">Payment Receipt</div>
                            <div style="display: none;">PAYMENT RECEIPT</div>
                            <div style="font-size: 12px; font-weight: bold; color: {{ styles.text_secondary }}; margin-top: 5px;">Receipt ID: {{ payment.id }}</div>
                        </td>
                    </tr>
                </table>
            </div>

            <!-- Bill To & Meta Section Grid -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 30px; margin-bottom: 25px;">
                <tr>
                    <td style="width: 50%; vertical-align: top; padding-right: 20px; border: none;">
                        <div style="font-size: 11px; font-weight: bold; text-transform: uppercase; color: {{ styles.text_secondary }}; margin-bottom: 6px; letter-spacing: 0.03em;">Paid By</div>
                        <div style="font-size: 11px; color: {{ styles.text_primary }}; line-height: 1.4;">
                            {% if payment.invoice and payment.invoice.customer %}
                                <strong style="font-size: 12px; color: {{ styles.text_primary }};">{{ payment.invoice.customer.name }}</strong><br/>
                                {% if payment.invoice.customer.address_line1 %}
                                    {{ payment.invoice.customer.address_line1 }}<br/>
                                {% endif %}
                                {% if payment.invoice.customer.city %}
                                    {{ payment.invoice.customer.city }}, {{ payment.invoice.customer.state }} {{ payment.invoice.customer.zip_code }}<br/>
                                {% endif %}
                                {% if payment.invoice.customer.country %}
                                    {{ payment.invoice.customer.country }}<br/>
                                {% endif %}
                                {{ payment.invoice.customer.email }}
                            {% else %}
                                Unknown Customer
                            {% endif %}
                        </div>
                    </td>
                    <td style="width: 50%; vertical-align: top; border: none;">
                        <table style="width: 220px; margin-left: auto; border-collapse: collapse; border: none; margin-bottom: 0;">
                            <tr>
                                <td style="padding: 4px 0; text-align: left; font-size: 11px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Payment Date :</td>
                                <td style="padding: 4px 0; text-align: right; font-size: 11px; color: {{ styles.text_primary }}; font-weight: bold; border: none; width: 110px;">{{ payment.payment_date.strftime('%Y-%m-%d %H:%M:%S') }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 4px 0; text-align: left; font-size: 11px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Payment Method :</td>
                                <td style="padding: 4px 0; text-align: right; font-size: 11px; color: {{ styles.text_primary }}; font-weight: bold; border: none;">{{ payment.payment_mode | replace('_', ' ') | title }}</td>
                            </tr>
                            {% if payment.transaction_reference %}
                            <tr>
                                <td style="padding: 4px 0; text-align: left; font-size: 11px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Reference :</td>
                                <td style="padding: 4px 0; text-align: right; font-size: 11px; color: {{ styles.text_primary }}; font-weight: bold; border: none;">{{ payment.transaction_reference }}</td>
                            </tr>
                            {% endif %}
                            {% if payment.invoice %}
                            <tr>
                                <td style="padding: 4px 0; text-align: left; font-size: 11px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Invoice Ref :</td>
                                <td style="padding: 4px 0; text-align: right; font-size: 11px; color: {{ styles.text_primary }}; font-weight: bold; border: none;">{{ payment.invoice.invoice_number }}</td>
                            </tr>
                            {% endif %}
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Items Table -->
            <table class="items-table">
                <thead>
                    <tr>
                        <th style="width: 60%;">Description</th>
                        <th style="text-align: right; width: 20%;">Status</th>
                        <th style="text-align: right; width: 20%;">Amount Paid</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td style="vertical-align: top;">
                            Payment received for Invoice {% if payment.invoice %}<strong>{{ payment.invoice.invoice_number }}</strong>{% else %}Reference{% endif %}
                            {% if payment.notes %}
                            <span style="font-size: 10px; color: {{ styles.text_secondary }}; display: block; margin-top: 4px; line-height: 1.4;">Notes: {{ payment.notes }}</span>
                            {% endif %}
                        </td>
                        <td style="text-align: right; vertical-align: top; color: #10b981; font-weight: bold;">SUCCESS</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ currency }} {{ format_amount(payment.amount) }}</td>
                    </tr>
                </tbody>
            </table>

            <!-- Totals Section -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 15px;">
                <tr>
                    <td style="width: 55%; border: none;"></td>
                    <td style="width: 45%; border: none; text-align: right; vertical-align: top;">
                        <table style="width: 300px; margin-left: auto; border-collapse: collapse; border: none;">
                            <tr class="grand-total" style="background-color: {{ styles.badge_bg }};">
                                <td style="padding: 10px 12px; text-align: left; font-size: 14px; font-weight: bold; color: {{ styles.text_primary }}; border: none; border-radius: 4px 0 0 4px;">Total Received</td>
                                <td style="padding: 10px 12px; text-align: right; font-size: 14px; font-weight: bold; color: {{ styles.text_primary }}; border: none; border-radius: 0 4px 4px 0; white-space: nowrap;">{{ currency }} {{ format_amount(payment.amount) }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Notes / Footer -->
            <div class="footer" style="margin-top: 40px; text-align: left; border-top: 1px solid {{ styles.border_color }}; padding-top: 20px;">
                <div>
                    <p style="font-size: 12px; margin: 0; color: {{ styles.text_secondary }}; line-height: 1.4;">
                        {% if styles.custom_notes %}
                            {{ styles.custom_notes }}
                        {% else %}
                            This is an automated confirmation of payment receipt. Thank you for your payment!
                        {% endif %}
                    </p>
                </div>
            </div>
        </div>
    </body>
    </html>
    """

    def format_amount(amount):
        return f"{float(amount):,.2f}"

    from flask import render_template_string
    html_content = render_template_string(
        html_template,
        payment=payment,
        tenant_name=tenant_name,
        tenant_logo=tenant_logo,
        tenant_address=tenant_address,
        tenant_phone=tenant_phone,
        tenant_email=tenant_email,
        tenant_website=tenant_website,
        currency=currency_code,
        format_amount=format_amount,
        styles=styles
    )

    pdf_data = compile_pdf_with_playwright(html_content)
    if pdf_data is not None:
        from io import BytesIO
        from flask import send_file
        pdf_buffer = BytesIO(pdf_data)
        pdf_buffer.seek(0)
        return send_file(
            pdf_buffer,
            as_attachment=True,
            download_name=f"PaymentReceipt-{payment.id[:8]}.pdf",
            mimetype="application/pdf"
        )

    from io import BytesIO
    from xhtml2pdf import pisa
    from flask import send_file

    pdf_buffer = BytesIO()
    pisa_status = pisa.CreatePDF(BytesIO(html_content.encode("utf-8")), dest=pdf_buffer)
    if pisa_status.err:
        return html_content, 200, {"Content-Type": "text/html", "Content-Disposition": f"attachment; filename=PaymentReceipt-{payment.id[:8]}.html"}

    pdf_buffer.seek(0)
    return send_file(
        pdf_buffer,
        as_attachment=True,
        download_name=f"PaymentReceipt-{payment.id[:8]}.pdf",
        mimetype="application/pdf"
    )


# --- Scheduled Renewals (Cron Runner Hook) ---
@api_bp.route("/billing/run-renewals", methods=["POST"])
def run_renewals():
    # Allow reference date input for simulation testing
    data = request.get_json(silent=True) or {}
    ref_date_str = data.get("reference_date")
    ref_date = None
    if ref_date_str:
        ref_date = datetime.fromisoformat(ref_date_str)

    billing_service = BillingService(db.session, g.tenant_id)
    renewed_subs = billing_service.process_renewals(ref_date)
    return jsonify({
        "renewed_subscriptions_count": len(renewed_subs),
        "renewed_subscription_ids": [s.id for s in renewed_subs]
    }), 200


# --- Quote Management & Conversion ---
@api_bp.route("/quotes", methods=["POST"])
def create_quote():
    data = request.get_json(silent=True) or {}
    customer_id = data.get("customer_id")
    valid_until_str = data.get("valid_until")
    items_data = data.get("items", [])

    if not customer_id or not items_data:
        raise ValidationException("Customer ID and Items are required.")

    cust_repo = CustomerRepository(db.session, g.tenant_id)
    customer = cust_repo.get_by_id(customer_id)
    if not customer:
        raise NotFoundException("Customer not found.")

    issue_date_str = data.get("issue_date")
    if issue_date_str:
        try:
            issue_date = datetime.fromisoformat(issue_date_str.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            issue_date = datetime.strptime(issue_date_str.split("T")[0], "%Y-%m-%d")
    else:
        issue_date = datetime.utcnow()

    payment_terms = data.get("payment_terms")
    if payment_terms:
        import re
        match = re.search(r'\d+', payment_terms)
        if match:
            days = int(match.group(0))
            valid_until = issue_date + timedelta(days=days)
        elif any(k in payment_terms.lower() for k in ["receipt", "immediate", "due"]):
            valid_until = issue_date
        else:
            if valid_until_str:
                valid_until = datetime.fromisoformat(valid_until_str.replace("Z", "+00:00")).replace(tzinfo=None)
            else:
                valid_until = issue_date + timedelta(days=30)
    else:
        if valid_until_str:
            valid_until = datetime.fromisoformat(valid_until_str.replace("Z", "+00:00")).replace(tzinfo=None)
        else:
            valid_until = issue_date + timedelta(days=30)

    quote_repo = QuoteRepository(db.session, g.tenant_id)
    quote_num = quote_repo.get_next_quote_number()

    quote = Quote(
        tenant_id=g.tenant_id,
        customer_id=customer_id,
        quote_number=quote_num,
        status=data.get("status", "sent"),
        description=data.get("description"),
        notes=data.get("notes"),
        terms=data.get("terms"),
        payment_terms=payment_terms,
        issue_date=issue_date,
        valid_until=valid_until,
        currency=customer.currency,
        subtotal=0.0,
        tax_total=0.0,
        total=0.0
    )
    quote_repo.add(quote)
    db.session.flush()

    subtotal_sum = 0.0
    tax_sum = 0.0

    for item_data in items_data:
        name = item_data.get("name")
        qty = float(item_data.get("quantity", 1.0))
        price = float(item_data.get("unit_price", 0.0))
        item_tax_rate = float(item_data.get("tax_rate", 0.0))

        if not name:
            raise ValidationException("Quote Item name is required.")

        item_sub = qty * price
        item_tax = item_sub * (item_tax_rate / 100.0)
        item_total = item_sub + item_tax

        subtotal_sum += item_sub
        tax_sum += item_tax

        item_model = QuoteItem(
            tenant_id=g.tenant_id,
            quote_id=quote.id,
            name=name,
            description=item_data.get("description"),
            quantity=qty,
            unit_price=price,
            tax_rate=item_tax_rate,
            tax_amount=item_tax,
            subtotal=item_sub,
            total=item_total
        )
        quote_repo.add_item(item_model)

    quote.subtotal = subtotal_sum
    quote.tax_total = tax_sum
    quote.total = subtotal_sum + tax_sum

    quote_repo.save()
    return jsonify(quote.to_dict()), 201

@api_bp.route("/quotes", methods=["GET"])
def list_quotes():
    repo = QuoteRepository(db.session, g.tenant_id)
    quotes = repo.list_all()
    return jsonify([q.to_dict() for q in quotes]), 200

@api_bp.route("/quotes/<quote_id>", methods=["GET"])
def get_quote(quote_id):
    repo = QuoteRepository(db.session, g.tenant_id)
    quote = repo.get_by_id(quote_id)
    if not quote:
        raise NotFoundException(f"Quote '{quote_id}' not found.")
    return jsonify(quote.to_dict()), 200


@api_bp.route("/quotes/<quote_id>/pdf", methods=["GET"])
def get_quote_pdf(quote_id):
    repo = QuoteRepository(db.session, g.tenant_id)
    quote = repo.get_by_id(quote_id)
    if not quote:
        raise NotFoundException(f"Quote '{quote_id}' not found.")

    tenant_name = g.tenant.name if g.tenant else "SaaS Local Business"
    tenant_logo = g.tenant.logo if (g.tenant and g.tenant.logo) else None
    tax_name = g.tenant.tax_name if g.tenant else "VAT"

    settings = g.tenant.get_pdf_settings() if g.tenant else {}
    doc_settings = settings.get("quote", {})
    pdf_template = doc_settings.get("template", "modern_dark")
    pdf_primary_color = doc_settings.get("primary_color", "#f59e0b")
    pdf_font_family = doc_settings.get("font_family", "Inter")
    pdf_custom_notes = doc_settings.get("custom_notes", "")
    pdf_custom_terms = doc_settings.get("terms", "")

    styles = {
        "font_family": pdf_font_family,
        "primary_color": pdf_primary_color,
        "custom_notes": pdf_custom_notes,
        "terms": pdf_custom_terms
    }
    if pdf_template == "classic_light":
        styles.update({
            "bg_color": "#f8fafc",
            "card_bg": "#ffffff",
            "text_primary": "#0f172a",
            "text_secondary": "#475569",
            "border_color": "#e2e8f0",
            "badge_bg": "#f1f5f9",
            "table_th_bg": "#f1f5f9",
            "gradient_bg": pdf_primary_color,
            "shadow": "0 4px 6px -1px rgb(0 0 0 / 0.05), 0 2px 4px -2px rgb(0 0 0 / 0.05)"
        })
    elif pdf_template == "minimalist_clean":
        styles.update({
            "bg_color": "#ffffff",
            "card_bg": "#ffffff",
            "text_primary": "#18181b",
            "text_secondary": "#71717a",
            "border_color": "#e4e4e7",
            "badge_bg": "#fafafa",
            "table_th_bg": "#ffffff",
            "gradient_bg": pdf_primary_color,
            "shadow": "none"
        })
    else: # modern_dark
        styles.update({
            "bg_color": "#0d0f12",
            "card_bg": "rgba(30, 41, 59, 0.7)",
            "text_primary": "#e2e8f0",
            "text_secondary": "#94a3b8",
            "border_color": "rgba(255, 255, 255, 0.08)",
            "badge_bg": "rgba(255, 255, 255, 0.03)",
            "table_th_bg": "rgba(255, 255, 255, 0.03)",
            "gradient_bg": f"linear-gradient(135deg, {pdf_primary_color}, #eab308)",
            "shadow": "0 10px 30px rgba(0, 0, 0, 0.5)"
        })

    html_template = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <title>Quote - {{ quote.quote_number }}</title>
        <style>
            * {
                box-sizing: border-box;
            }
            :root {
                --bg-color: {{ styles.bg_color }};
                --card-bg: #ffffff;
                --text-primary: #000000;
                --text-secondary: #0000ff;
                --border-color: {{ styles.border_color }};
                --primary-color: {{ styles.primary_color }};
                --badge-bg: {{ styles.badge_bg }};
            }
            body {
                font-family: '{{ styles.font_family }}', -apple-system, sans-serif;
                background-color: #ffffff;
                color: var(--text-primary);
                margin: 0;
                padding: 40px;
            }
            .quote-card {
                max-width: 800px;
                margin: 0 auto;
                background: var(--card-bg);
                border: 1px solid var(--border-color);
                border-radius: 16px;
                padding: 40px;
                box-shadow: {{ styles.shadow }};
            }
            .items-table {
                width: 100%;
                border-collapse: collapse;
                margin-top: 25px;
                margin-bottom: 25px;
            }
            .items-table th {
                background-color: #555555;
                color: #000000;
                text-align: left;
                padding: 10px 12px;
                font-size: 12px;
                text-transform: uppercase;
                border-bottom: 1px solid var(--border-color);
                font-weight: 600;
            }
            .items-table td {
                padding: 12px;
                border-bottom: 1px solid var(--border-color);
                color: #000000;
                font-size: 13px;
            }
            .items-table tr:last-child td {
                border-bottom: 2px solid #555555 !important;
            }
            .grand-total {
                background-color: #555555 !important;
            }
            .grand-total td {
                color: #000000 !important;
            }
            @media print {
                :root {
                    --card-bg: #ffffff;
                    --text-primary: #000000;
                    --text-secondary: #0000ff;
                    --border-color: {{ styles.border_color }};
                }
                @page {
                    size: A4;
                    margin: 20mm;
                    background-color: #ffffff;
                }
                tr, p, .quote-card {
                    page-break-inside: avoid;
                }
                .print-btn {
                    display: none !important;
                }
                body {
                    padding: 0 !important;
                    background: #ffffff !important;
                    color: #000000 !important;
                }
                .quote-card {
                    max-width: none !important;
                    width: 100% !important;
                    min-height: 257mm !important;
                    margin: 0 !important;
                    border: none !important;
                    box-shadow: none !important;
                    padding: 0 !important;
                    background: #ffffff !important;
                }
                .items-table th {
                    background-color: #555555 !important;
                    color: #000000 !important;
                }
                .items-table td {
                    color: #000000 !important;
                }
                .items-table tr:last-child td {
                    border-bottom: 2px solid #555555 !important;
                }
                .grand-total {
                    background-color: #555555 !important;
                }
                .grand-total td {
                    color: #000000 !important;
                }
            }
            .print-btn {
                box-sizing: border-box;
            }
            .print-btn:hover {
                transform: translateY(-2px);
                box-shadow: 0 6px 20px rgba(16,185,129,0.6) !important;
            }
        </style>
    </head>
    <body>
        <div class="quote-card">
            <!-- Header -->
            <div style="margin-bottom: 25px;">
                <table style="width: 100%; border-collapse: collapse; border: none; margin: 0;">
                    <tr>
                        <td style="vertical-align: top; width: 60%; border: none; padding: 0;">
                            {% if tenant_logo %}
                            <div style="margin-bottom: 15px;">
                                <img src="{{ tenant_logo }}" style="max-height: 80px; max-width: 180px; object-fit: contain;" />
                            </div>
                            {% endif %}
                            <div style="font-size: 13px; line-height: 1.4; color: var(--text-primary);">
                                <strong style="font-size: 15px; display: block; margin-bottom: 4px; color: var(--text-primary);">{{ tenant_name }}</strong>
                                {% if tenant_address %}
                                    {{ tenant_address }}<br/>
                                {% endif %}
                                {% if tenant_phone %}
                                    {{ tenant_phone }}<br/>
                                {% endif %}
                                {% if tenant_email %}
                                    {{ tenant_email }}<br/>
                                {% endif %}
                                {% if tenant_website %}
                                    {{ tenant_website }}
                                {% endif %}
                            </div>
                        </td>
                        <td style="text-align: right; vertical-align: top; width: 40%; border: none; padding: 0;">
                            <div style="font-size: 38px; font-weight: 300; letter-spacing: 0.05em; color: var(--text-primary); margin: 0; line-height: 1.1;">Quote</div>
                            <div style="display: none;">QUOTE ESTIMATE</div>
                            <div style="font-size: 14px; font-weight: bold; color: var(--text-secondary); margin-top: 5px;"># {{ quote.quote_number }}</div>
                        </td>
                    </tr>
                </table>
            </div>

            <!-- Bill To & Meta Section Grid -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 30px; margin-bottom: 25px;">
                <tr>
                    <td style="width: 50%; vertical-align: top; padding-right: 20px; border: none;">
                        <div style="font-size: 12px; font-weight: bold; text-transform: uppercase; color: var(--text-secondary); margin-bottom: 6px; letter-spacing: 0.03em;">Bill To</div>
                        <div style="font-size: 13px; color: var(--text-primary); line-height: 1.5;">
                            <strong style="font-size: 14px; color: var(--text-primary);">{{ quote.customer.name }}</strong><br/>
                            {% if quote.customer.address_line1 %}
                                {{ quote.customer.address_line1 }}<br/>
                            {% endif %}
                            {% if quote.customer.city %}
                                {{ quote.customer.city }}, {{ quote.customer.state }} {{ quote.customer.zip_code }}<br/>
                            {% endif %}
                            {% if quote.customer.country %}
                                {{ quote.customer.country }}<br/>
                            {% endif %}
                            {{ quote.customer.email }}
                        </div>
                    </td>
                    <td style="width: 50%; vertical-align: top; border: none;">
                        <table style="width: 240px; float: right; border-collapse: collapse; border: none; margin-bottom: 0;">
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Quote Date :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none; width: 120px;">{{ quote.issue_date.strftime('%d %b %Y') }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Expiry Date :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none;">{{ quote.valid_until.strftime('%d %b %Y') }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Reference# :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none;">{{ quote.quote_number.replace('QT-', 'SO-') }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Subject Line -->
            <div style="margin-top: 15px; margin-bottom: 25px; font-size: 13px; line-height: 1.5;">
                <span style="font-weight: bold; color: var(--text-secondary); display: block; margin-bottom: 4px;">Subject :</span>
                <span style="color: var(--text-primary);">{{ quote.description or '' }}</span>
            </div>

            <!-- Items Table -->
            <table class="items-table">
                <thead>
                    <tr>
                        <th style="width: 5%;">#</th>
                        <th style="width: 50%;">Item & Description</th>
                        <th style="width: 12%; text-align: right;">Qty</th>
                        <th style="width: 13%; text-align: right;">Rate</th>
                        <th style="width: 10%; text-align: right;">Discount</th>
                        <th style="width: 10%; text-align: right;">Amount</th>
                    </tr>
                </thead>
                <tbody>
                    {% for item in quote.items %}
                    <tr>
                        <td style="vertical-align: top;">{{ loop.index }}</td>
                        <td style="vertical-align: top;">
                            <strong style="color: var(--text-primary); display: block; margin-bottom: 4px;">{{ item.name }}</strong>
                            {% if item.description %}
                            <span style="font-size: 11px; color: var(--text-secondary); display: block; line-height: 1.4;">{{ item.description }}</span>
                            {% endif %}
                        </td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">
                            {{ "%.2f"|format(item.quantity) }}
                        </td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ "%.2f"|format(item.unit_price) }}</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">0.00</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ "%.2f"|format(item.subtotal) }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>

            <!-- Totals Section -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 15px;">
                <tr>
                    <td style="width: 55%; border: none;"></td>
                    <td style="width: 45%; border: none; text-align: right; vertical-align: top;">
                        <table style="width: 300px; margin-left: auto; border-collapse: collapse; border: none;">
                            <tr>
                                <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: var(--text-secondary); border: none;">Sub Total</td>
                                <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none; white-space: nowrap;">{{ "%.2f"|format(quote.subtotal) }}</td>
                            </tr>
                            {% if quote.tax_total > 0 %}
                            <tr>
                                <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: var(--text-secondary); border: none;">{{ tax_name }} Total</td>
                                <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none; white-space: nowrap;">{{ "%.2f"|format(quote.tax_total) }}</td>
                            </tr>
                            {% endif %}
                            <tr class="grand-total" style="background-color: var(--badge-bg);">
                                <td style="padding: 10px 12px; text-align: left; font-size: 14px; font-weight: bold; color: var(--text-primary); border: none; border-radius: 4px 0 0 4px;">Total</td>
                                <td style="padding: 10px 12px; text-align: right; font-size: 14px; font-weight: bold; color: var(--primary-color); border: none; border-radius: 0 4px 4px 0; white-space: nowrap;">{{ quote.currency }} {{ format_amount(quote.total) }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Notes & Terms -->
            <div class="footer" style="margin-top: 40px; text-align: left; border-top: 1px solid var(--border-color); padding-top: 20px;">
                <div style="margin-bottom: 20px;">
                    <h4 style="font-size: 13px; font-weight: bold; margin: 0 0 6px 0; color: var(--text-primary);">Notes</h4>
                    <p style="font-size: 12px; margin: 0; color: var(--text-secondary); line-height: 1.4;">
                        {{ quote.notes or styles.custom_notes or 'Looking forward for your business.' }}
                    </p>
                </div>
                <div>
                    <h4 style="font-size: 13px; font-weight: bold; margin: 0 0 6px 0; color: var(--text-primary);">Terms &amp; Conditions</h4>
                    <p style="font-size: 11px; margin: 0; color: var(--text-secondary); line-height: 1.4;">
                        {{ quote.terms or styles.terms or "Your company's Terms and Conditions will be displayed here." }}
                    </p>
                </div>
                <div style="text-align: right; font-size: 11px; color: var(--text-secondary); margin-top: 30px;">1</div>
            </div>
        </div>
        <!-- Floating PDF / Print Action Button -->
        <button class="print-btn" onclick="window.location.href='/api/v1/quotes/{{ quote.id }}/download?tenant_id={{ g.tenant.id if g.tenant else '' }}'" style="position: fixed; bottom: 30px; right: 30px; background-color: #10b981; color: white; border: none; border-radius: 28px; padding: 0 20px; height: 50px; box-shadow: 0 4px 15px rgba(16,185,129,0.4); cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 8px; font-weight: bold; font-size: 14px; transition: all 0.2s ease; z-index: 9999;">
            <svg viewBox="0 0 24 24" width="18" height="18" stroke="currentColor" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round" style="margin: 0;">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
                <polyline points="14 2 14 8 20 8"></polyline>
                <line x1="16" y1="13" x2="8" y2="13"></line>
                <line x1="16" y1="17" x2="8" y2="17"></line>
                <polyline points="10 9 9 9 8 9"></polyline>
            </svg>
            <span>PDF</span>
        </button>
    </body>
    </html>
    """

    def format_amount(amount):
        return f"{float(amount):,.2f}"

    from flask import render_template_string
    rendered_html = render_template_string(
        html_template,
        quote=quote,
        tenant_name=tenant_name,
        tenant_logo=tenant_logo,
        tenant_address=g.tenant.address if g.tenant else None,
        tenant_phone=g.tenant.phone if g.tenant else None,
        tenant_email=g.tenant.email if g.tenant else None,
        tenant_website=g.tenant.website if g.tenant else None,
        tax_name=tax_name,
        format_amount=format_amount,
        styles=styles
    )
    from flask import make_response
    response = make_response(rendered_html)
    response.headers["Content-Type"] = "text/html"
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

@api_bp.route("/quotes/<quote_id>/download", methods=["GET"])
def download_quote_pdf(quote_id):
    repo = QuoteRepository(db.session, g.tenant_id)
    quote = repo.get_by_id(quote_id)
    if not quote:
        raise NotFoundException(f"Quote '{quote_id}' not found.")

    tenant_name = g.tenant.name if g.tenant else "SaaS Local Business"
    tenant_logo = g.tenant.logo if (g.tenant and g.tenant.logo) else None
    tax_name = g.tenant.tax_name if g.tenant else "VAT"

    settings = g.tenant.get_pdf_settings() if g.tenant else {}
    doc_settings = settings.get("quote", {})
    pdf_template = doc_settings.get("template", "modern_dark")
    pdf_primary_color = doc_settings.get("primary_color", "#f59e0b")
    pdf_font_family = doc_settings.get("font_family", "Inter")
    pdf_custom_notes = doc_settings.get("custom_notes", "")
    pdf_custom_terms = doc_settings.get("terms", "")

    styles = {
        "font_family": pdf_font_family,
        "primary_color": pdf_primary_color,
        "custom_notes": pdf_custom_notes,
        "terms": pdf_custom_terms
    }
    # For Quotes, styling always matches the HTML screen preview (white canvas, black major, blue minor text, grey table rows)
    styles.update({
        "bg_color": "#ffffff",
        "card_bg": "#ffffff",
        "text_primary": "#000000",
        "text_secondary": "#0000ff",
        "border_color": "#cbd5e1",
        "badge_bg": "#555555",
        "table_th_bg": "#555555",
        "gradient_bg": pdf_primary_color,
    })

    html_template = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <title>Quote - {{ quote.quote_number }}</title>
        <style>
            * {
                box-sizing: border-box;
            }
            @page {
                size: A4;
                margin: 20mm;
                background-color: {{ styles.bg_color }};
            }
            body {
                font-family: '{{ styles.font_family }}', -apple-system, sans-serif;
                background-color: {{ styles.bg_color }};
                color: {{ styles.text_primary }};
                margin: 0;
                padding: 0;
                font-size: 12px;
            }
            tr, p, .quote-container {
                page-break-inside: avoid;
            }
            .quote-container {
                width: 100%;
                max-width: 100%;
                min-height: 257mm;
                margin: 0;
                background-color: {{ styles.card_bg }};
                border: none !important;
                border-radius: 0 !important;
                padding: 0 !important;
            }
            .items-table {
                width: 100%;
                border-collapse: collapse;
                margin-top: 20px;
                margin-bottom: 20px;
            }
            .items-table th {
                background-color: #555555;
                color: #000000;
                text-align: left;
                padding: 8px 10px;
                font-size: 11px;
                text-transform: uppercase;
                font-weight: bold;
            }
            .items-table td {
                padding: 10px;
                border-bottom: 1px solid {{ styles.border_color }};
                color: #000000;
                font-size: 11px;
            }
            .items-table tr:last-child td {
                border-bottom: 2px solid #555555;
            }
            .grand-total {
                background-color: #555555;
                font-weight: bold;
            }
            .grand-total td {
                color: #000000 !important;
            }
        </style>
    </head>
    <body>
        <div class="quote-container">
            <!-- Header -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-bottom: 20px;">
                <tr>
                    <td style="vertical-align: top; width: 60%; border: none; padding: 0;">
                        {% if tenant_logo %}
                        <div style="margin-bottom: 12px;">
                            <img src="{{ tenant_logo }}" style="max-height: 60px; max-width: 150px; object-fit: contain;" />
                        </div>
                        {% endif %}
                        <div style="font-size: 11px; line-height: 1.4; color: {{ styles.text_primary }};">
                            <strong style="font-size: 13px; display: block; margin-bottom: 4px; color: {{ styles.text_primary }};">{{ tenant_name }}</strong>
                            {% if tenant_address %}
                                {{ tenant_address }}<br/>
                            {% endif %}
                            {% if tenant_phone %}
                                {{ tenant_phone }}<br/>
                            {% endif %}
                            {% if tenant_email %}
                                {{ tenant_email }}<br/>
                            {% endif %}
                            {% if tenant_website %}
                                {{ tenant_website }}
                            {% endif %}
                        </div>
                    </td>
                    <td style="text-align: right; vertical-align: top; width: 40%; border: none; padding: 0;">
                        <div style="font-size: 32px; font-weight: 300; letter-spacing: 0.05em; color: {{ styles.text_primary }}; margin: 0; line-height: 1.1;">Quote</div>
                        <div style="display: none;">QUOTE ESTIMATE</div>
                        <div style="font-size: 12px; font-weight: bold; color: {{ styles.text_secondary }}; margin-top: 5px;"># {{ quote.quote_number }}</div>
                    </td>
                </tr>
            </table>

            <!-- Bill To & Meta Section Grid -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 20px; margin-bottom: 20px;">
                <tr>
                    <td style="width: 50%; vertical-align: top; padding-right: 20px; border: none;">
                        <div style="font-size: 11px; font-weight: bold; text-transform: uppercase; color: {{ styles.text_secondary }}; margin-bottom: 6px; letter-spacing: 0.03em;">Bill To</div>
                        <div style="font-size: 11px; color: {{ styles.text_primary }}; line-height: 1.4;">
                            <strong style="font-size: 12px; color: {{ styles.text_primary }};">{{ quote.customer.name }}</strong><br/>
                            {% if quote.customer.address_line1 %}
                                {{ quote.customer.address_line1 }}<br/>
                            {% endif %}
                            {% if quote.customer.city %}
                                {{ quote.customer.city }}, {{ quote.customer.state }} {{ quote.customer.zip_code }}<br/>
                            {% endif %}
                            {% if quote.customer.country %}
                                {{ quote.customer.country }}<br/>
                            {% endif %}
                            {{ quote.customer.email }}
                        </div>
                    </td>
                    <td style="width: 50%; vertical-align: top; border: none; text-align: right;">
                        <table style="width: 220px; margin-left: auto; border-collapse: collapse; border: none; margin-bottom: 0;">
                            <tr>
                                <td style="padding: 4px 0; text-align: left; font-size: 11px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Quote Date :</td>
                                <td style="padding: 4px 0; text-align: right; font-size: 11px; color: {{ styles.text_primary }}; font-weight: bold; border: none; width: 110px;">{{ quote.issue_date.strftime('%d %b %Y') }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 4px 0; text-align: left; font-size: 11px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Expiry Date :</td>
                                <td style="padding: 4px 0; text-align: right; font-size: 11px; color: {{ styles.text_primary }}; font-weight: bold; border: none;">{{ quote.valid_until.strftime('%d %b %Y') }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 4px 0; text-align: left; font-size: 11px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Reference# :</td>
                                <td style="padding: 4px 0; text-align: right; font-size: 11px; color: {{ styles.text_primary }}; font-weight: bold; border: none;">{{ quote.quote_number.replace('QT-', 'SO-') }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Subject Line -->
            <div style="margin-top: 10px; margin-bottom: 20px; font-size: 11px; line-height: 1.4;">
                <span style="font-weight: bold; color: {{ styles.text_secondary }}; display: block; margin-bottom: 2px;">Subject :</span>
                <span style="color: {{ styles.text_primary }};">{{ quote.description or '' }}</span>
            </div>

            <!-- Items Table -->
            <table class="items-table">
                <thead>
                    <tr>
                        <th style="width: 5%;">#</th>
                        <th style="width: 50%;">Item & Description</th>
                        <th style="width: 12%; text-align: right;">Qty</th>
                        <th style="width: 13%; text-align: right;">Rate</th>
                        <th style="width: 10%; text-align: right;">Discount</th>
                        <th style="width: 10%; text-align: right;">Amount</th>
                    </tr>
                </thead>
                <tbody>
                    {% for item in quote.items %}
                    <tr>
                        <td style="vertical-align: top;">{{ loop.index }}</td>
                        <td style="vertical-align: top;">
                            <strong style="color: {{ styles.text_primary }}; display: block; margin-bottom: 2px;">{{ item.name }}</strong>
                            {% if item.description %}
                            <span style="font-size: 9px; color: {{ styles.text_secondary }}; display: block; line-height: 1.3;">{{ item.description }}</span>
                            {% endif %}
                        </td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">
                            {{ "%.2f"|format(item.quantity) }}
                        </td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ "%.2f"|format(item.unit_price) }}</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">0.00</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ "%.2f"|format(item.subtotal) }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>

            <!-- Totals Section -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 10px;">
                <tr>
                    <td style="width: 55%; border: none;"></td>
                    <td style="width: 45%; border: none; text-align: right; vertical-align: top;">
                        <table style="width: 280px; margin-left: auto; border-collapse: collapse; border: none;">
                            <tr>
                                <td style="padding: 6px 10px; text-align: left; font-size: 11px; color: {{ styles.text_secondary }}; border: none;">Sub Total</td>
                                <td style="padding: 6px 10px; text-align: right; font-size: 11px; color: {{ styles.text_primary }}; font-weight: bold; border: none; white-space: nowrap;">{{ "%.2f"|format(quote.subtotal) }}</td>
                            </tr>
                            {% if quote.tax_total > 0 %}
                            <tr>
                                <td style="padding: 6px 10px; text-align: left; font-size: 11px; color: {{ styles.text_secondary }}; border: none;">{{ tax_name }} Total</td>
                                <td style="padding: 6px 10px; text-align: right; font-size: 11px; color: {{ styles.text_primary }}; font-weight: bold; border: none; white-space: nowrap;">{{ "%.2f"|format(quote.tax_total) }}</td>
                            </tr>
                            {% endif %}
                            <tr class="grand-total" style="background-color: {{ styles.badge_bg }};">
                                <td style="padding: 8px 10px; text-align: left; font-size: 12px; font-weight: bold; color: {{ styles.text_primary }}; border: none;">Total</td>
                                <td style="padding: 8px 10px; text-align: right; font-size: 12px; font-weight: bold; color: {{ styles.primary_color }}; border: none; white-space: nowrap;">{{ quote.currency }} {{ format_amount(quote.total) }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Notes & Terms -->
            <div style="margin-top: 30px; text-align: left; border-top: 1px solid {{ styles.border_color }}; padding-top: 15px;">
                <div style="margin-bottom: 15px;">
                    <strong style="font-size: 11px; color: {{ styles.text_primary }}; display: block; margin-bottom: 4px;">Notes</strong>
                    <span style="font-size: 10px; color: {{ styles.text_secondary }}; display: block; line-height: 1.3;">
                        {{ quote.notes or styles.custom_notes or 'Looking forward for your business.' }}
                    </span>
                </div>
                <div>
                    <strong style="font-size: 11px; color: {{ styles.text_primary }}; display: block; margin-bottom: 4px;">Terms &amp; Conditions</strong>
                    <span style="font-size: 9px; color: {{ styles.text_secondary }}; display: block; line-height: 1.3;">
                        {{ quote.terms or styles.terms or "Your company's Terms and Conditions will be displayed here." }}
                    </span>
                </div>
                <div style="text-align: right; font-size: 9px; color: {{ styles.text_secondary }}; margin-top: 20px;">1</div>
            </div>
        </div>
    </body>
    </html>
    """

    def format_amount(amount):
        return f"{float(amount):,.2f}"

    from flask import render_template_string
    html_content = render_template_string(
        html_template,
        quote=quote,
        tenant_name=tenant_name,
        tenant_logo=tenant_logo,
        tenant_address=g.tenant.address if g.tenant else None,
        tenant_phone=g.tenant.phone if g.tenant else None,
        tenant_email=g.tenant.email if g.tenant else None,
        tenant_website=g.tenant.website if g.tenant else None,
        tax_name=tax_name,
        format_amount=format_amount,
        styles=styles
    )

    pdf_data = compile_pdf_with_playwright(html_content)
    if pdf_data is not None:
        from io import BytesIO
        from flask import send_file
        pdf_buffer = BytesIO(pdf_data)
        pdf_buffer.seek(0)
        return send_file(
            pdf_buffer,
            as_attachment=True,
            download_name=f"Quote-{quote.quote_number}.pdf",
            mimetype="application/pdf"
        )

    from io import BytesIO
    from xhtml2pdf import pisa
    from flask import send_file

    pdf_buffer = BytesIO()
    pisa_status = pisa.CreatePDF(BytesIO(html_content.encode("utf-8")), dest=pdf_buffer)
    if pisa_status.err:
        return html_content, 200, {"Content-Type": "text/html", "Content-Disposition": f"attachment; filename=Quote-{quote.quote_number}.html"}

    pdf_buffer.seek(0)
    return send_file(
        pdf_buffer,
        as_attachment=True,
        download_name=f"Quote-{quote.quote_number}.pdf",
        mimetype="application/pdf"
    )

@api_bp.route("/quotes/<quote_id>", methods=["PUT"])
def update_quote(quote_id):
    quote_repo = QuoteRepository(db.session, g.tenant_id)
    quote = quote_repo.get_by_id(quote_id)
    if not quote:
        raise NotFoundException(f"Quote '{quote_id}' not found.")

    if quote.status == "converted":
        raise ValidationException("Cannot modify a converted quote.")

    data = request.get_json(silent=True) or {}
    
    issue_date_str = data.get("issue_date")
    if issue_date_str:
        try:
            quote.issue_date = datetime.fromisoformat(issue_date_str.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            quote.issue_date = datetime.strptime(issue_date_str.split("T")[0], "%Y-%m-%d")
            
    if "payment_terms" in data:
        quote.payment_terms = data.get("payment_terms")

    valid_until_str = data.get("valid_until")
    if quote.payment_terms:
        import re
        match = re.search(r'\d+', quote.payment_terms)
        if match:
            days = int(match.group(0))
            quote.valid_until = quote.issue_date + timedelta(days=days)
        elif any(k in quote.payment_terms.lower() for k in ["receipt", "immediate", "due"]):
            quote.valid_until = quote.issue_date
        else:
            if valid_until_str:
                quote.valid_until = datetime.fromisoformat(valid_until_str.replace("Z", "+00:00")).replace(tzinfo=None)
    else:
        if valid_until_str:
            quote.valid_until = datetime.fromisoformat(valid_until_str.replace("Z", "+00:00")).replace(tzinfo=None)
    
    quote.status = data.get("status", quote.status)
    quote.description = data.get("description", quote.description)
    quote.notes = data.get("notes", quote.notes)
    quote.terms = data.get("terms", quote.terms)

    items_data = data.get("items")
    if items_data is not None:
        for old_item in quote.items:
            db.session.delete(old_item)
        
        subtotal_sum = 0.0
        tax_sum = 0.0

        for item_data in items_data:
            name = item_data.get("name")
            qty = float(item_data.get("quantity", 1.0))
            price = float(item_data.get("unit_price", 0.0))
            item_tax_rate = float(item_data.get("tax_rate", 0.0))

            if not name:
                raise ValidationException("Quote Item name is required.")

            item_sub = qty * price
            item_tax = item_sub * (item_tax_rate / 100.0)
            item_total = item_sub + item_tax

            subtotal_sum += item_sub
            tax_sum += item_tax

            item_model = QuoteItem(
                tenant_id=g.tenant_id,
                quote_id=quote.id,
                name=name,
                description=item_data.get("description"),
                quantity=qty,
                unit_price=price,
                tax_rate=item_tax_rate,
                tax_amount=item_tax,
                subtotal=item_sub,
                total=item_total
            )
            quote_repo.add_item(item_model)

        quote.subtotal = subtotal_sum
        quote.tax_total = tax_sum
        quote.total = subtotal_sum + tax_sum

    quote_repo.save()
    return jsonify(quote.to_dict()), 200

@api_bp.route("/quotes/<quote_id>/convert", methods=["POST"])
def convert_quote(quote_id):
    quote_repo = QuoteRepository(db.session, g.tenant_id)
    quote = quote_repo.get_by_id(quote_id)
    if not quote:
        raise NotFoundException(f"Quote '{quote_id}' not found.")

    if quote.status == "converted":
        raise ValidationException("Quote has already been converted to an invoice.")

    # Create Invoice from Quote
    inv_repo = InvoiceRepository(db.session, g.tenant_id)
    invoice_num = inv_repo.get_next_invoice_number()

    invoice = Invoice(
        tenant_id=g.tenant_id,
        customer_id=quote.customer_id,
        invoice_number=invoice_num,
        status="sent",
        issue_date=datetime.utcnow(),
        due_date=datetime.utcnow() + timedelta(days=15),
        currency=quote.currency,
        subtotal=quote.subtotal,
        tax_total=quote.tax_total,
        total=quote.total,
        amount_paid=0.0,
        amount_due=quote.total
    )
    inv_repo.add(invoice)
    db.session.flush()

    for q_item in quote.items:
        inv_item = InvoiceItem(
            tenant_id=g.tenant_id,
            invoice_id=invoice.id,
            name=q_item.name,
            description=q_item.description,
            quantity=q_item.quantity,
            unit_price=q_item.unit_price,
            tax_rate=q_item.tax_rate,
            tax_amount=q_item.tax_amount,
            subtotal=q_item.subtotal,
            total=q_item.total
        )
        inv_repo.add_item(inv_item)

    db.session.flush()

    # Generate HTML invoice file using InvoiceService
    inv_service = InvoiceService(db.session, g.tenant_id)
    pdf_path = inv_service.generate_html_invoice_file(invoice)
    invoice.pdf_path = pdf_path

    # Mark quote as converted and link to invoice
    quote.status = "converted"
    quote.converted_invoice_id = invoice.id

    db.session.commit()
    return jsonify(invoice.to_dict()), 201


# --- Credit Note Management ---
@api_bp.route("/credit-notes", methods=["POST"])
def create_credit_note():
    data = request.get_json(silent=True) or {}
    customer_id = data.get("customer_id")
    invoice_id = data.get("invoice_id")
    reason = data.get("reason", "correction")
    items_data = data.get("items", [])

    if not customer_id or not items_data:
        raise ValidationException("Customer ID and Items are required.")

    cust_repo = CustomerRepository(db.session, g.tenant_id)
    customer = cust_repo.get_by_id(customer_id)
    if not customer:
        raise NotFoundException("Customer not found.")

    if invoice_id:
        inv_repo = InvoiceRepository(db.session, g.tenant_id)
        invoice = inv_repo.get_by_id(invoice_id)
        if not invoice:
            raise NotFoundException("Invoice not found.")

    cn_repo = CreditNoteRepository(db.session, g.tenant_id)
    cn_num = cn_repo.get_next_credit_note_number()

    cn = CreditNote(
        tenant_id=g.tenant_id,
        customer_id=customer_id,
        invoice_id=invoice_id,
        credit_note_number=cn_num,
        status=data.get("status", "issued"),
        issue_date=datetime.utcnow(),
        currency=customer.currency,
        reason=reason,
        subtotal=0.0,
        tax_total=0.0,
        total=0.0
    )
    cn_repo.add(cn)
    db.session.flush()

    subtotal_sum = 0.0
    tax_sum = 0.0

    for item_data in items_data:
        name = item_data.get("name")
        qty = float(item_data.get("quantity", 1.0))
        price = float(item_data.get("unit_price", 0.0))
        item_tax_rate = float(item_data.get("tax_rate", 0.0))

        if not name:
            raise ValidationException("Credit Note Item name is required.")

        item_sub = qty * price
        item_tax = item_sub * (item_tax_rate / 100.0)
        item_total = item_sub + item_tax

        subtotal_sum += item_sub
        tax_sum += item_tax

        item_model = CreditNoteItem(
            tenant_id=g.tenant_id,
            credit_note_id=cn.id,
            name=name,
            description=item_data.get("description"),
            quantity=qty,
            unit_price=price,
            tax_rate=item_tax_rate,
            tax_amount=item_tax,
            subtotal=item_sub,
            total=item_total
        )
        cn_repo.add_item(item_model)

    cn.subtotal = subtotal_sum
    cn.tax_total = tax_sum
    cn.total = subtotal_sum + tax_sum

    cn_repo.save()
    return jsonify(cn.to_dict()), 201

@api_bp.route("/credit-notes", methods=["GET"])
def list_credit_notes():
    repo = CreditNoteRepository(db.session, g.tenant_id)
    cns = repo.list_all()
    return jsonify([c.to_dict() for c in cns]), 200

@api_bp.route("/credit-notes/<cn_id>", methods=["GET"])
def get_credit_note(cn_id):
    repo = CreditNoteRepository(db.session, g.tenant_id)
    cn = repo.get_by_id(cn_id)
    if not cn:
        raise NotFoundException(f"Credit Note '{cn_id}' not found.")
    return jsonify(cn.to_dict()), 200


@api_bp.route("/credit-notes/<cn_id>/pdf", methods=["GET"])
def get_credit_note_pdf(cn_id):
    repo = CreditNoteRepository(db.session, g.tenant_id)
    cn = repo.get_by_id(cn_id)
    if not cn:
        raise NotFoundException(f"Credit Note '{cn_id}' not found.")

    settings = g.tenant.get_pdf_settings() if g.tenant else {}
    doc_settings = settings.get("credit_note", {})
    pdf_template = doc_settings.get("template", "modern_dark")
    pdf_primary_color = doc_settings.get("primary_color", "#f59e0b")
    pdf_font_family = doc_settings.get("font_family", "Inter")
    pdf_custom_notes = doc_settings.get("custom_notes", "")

    tenant_name = g.tenant.name if g.tenant else "SaaS Local Business"
    tenant_logo = g.tenant.logo if (g.tenant and g.tenant.logo) else None
    tax_name = g.tenant.tax_name if g.tenant else "VAT"
    tenant_phone = g.tenant.phone if g.tenant else ""
    tenant_email = g.tenant.email if g.tenant else ""
    tenant_address = g.tenant.address if g.tenant else ""
    tenant_website = g.tenant.website if g.tenant else ""

    styles = {
        "font_family": pdf_font_family,
        "primary_color": pdf_primary_color,
        "custom_notes": pdf_custom_notes
    }
    # Quotes format defaults: white canvas, black primary text, blue minor labels, gray table headers/totals
    styles.update({
        "bg_color": "#ffffff",
        "card_bg": "#ffffff",
        "text_primary": "#000000",
        "text_secondary": "#0000ff",
        "border_color": "#cbd5e1",
        "badge_bg": "#555555",
        "table_th_bg": "#555555",
        "gradient_bg": pdf_primary_color,
        "shadow": "0 4px 6px -1px rgb(0 0 0 / 0.05), 0 2px 4px -2px rgb(0 0 0 / 0.05)"
    })

    html_template = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <title>Credit Note - {{ credit_note.credit_note_number }}</title>
        <style>
            * {
                box-sizing: border-box;
            }
            :root {
                --bg-color: {{ styles.bg_color }};
                --card-bg: #ffffff;
                --text-primary: #000000;
                --text-secondary: #0000ff;
                --border-color: {{ styles.border_color }};
                --primary-color: {{ styles.primary_color }};
                --badge-bg: {{ styles.badge_bg }};
            }
            body {
                font-family: '{{ styles.font_family }}', -apple-system, sans-serif;
                background-color: #ffffff;
                color: var(--text-primary);
                margin: 0;
                padding: 40px;
            }
            .cn-card {
                max-width: 800px;
                margin: 0 auto;
                background: var(--card-bg);
                border: 1px solid var(--border-color);
                border-radius: 16px;
                padding: 40px;
                box-shadow: {{ styles.shadow }};
            }
            .items-table {
                width: 100%;
                border-collapse: collapse;
                margin-top: 25px;
                margin-bottom: 25px;
            }
            .items-table th {
                background-color: #555555;
                color: #000000;
                text-align: left;
                padding: 10px 12px;
                font-size: 12px;
                text-transform: uppercase;
                border-bottom: 1px solid var(--border-color);
                font-weight: 600;
            }
            .items-table td {
                padding: 12px;
                border-bottom: 1px solid var(--border-color);
                color: #000000;
                font-size: 13px;
            }
            .items-table tr:last-child td {
                border-bottom: 2px solid #555555 !important;
            }
            .grand-total {
                background-color: #555555 !important;
            }
            .grand-total td {
                color: #000000 !important;
            }
            @media print {
                :root {
                    --card-bg: #ffffff;
                    --text-primary: #000000;
                    --text-secondary: #0000ff;
                    --border-color: {{ styles.border_color }};
                }
                @page {
                    size: A4;
                    margin: 20mm;
                    background-color: #ffffff;
                }
                tr, p, .cn-card {
                    page-break-inside: avoid;
                }
                .print-btn {
                    display: none !important;
                }
                body {
                    padding: 0 !important;
                    background: #ffffff !important;
                    color: #000000 !important;
                }
                .cn-card {
                    max-width: none !important;
                    width: 100% !important;
                    min-height: 257mm !important;
                    margin: 0 !important;
                    border: none !important;
                    box-shadow: none !important;
                    padding: 0 !important;
                    background: #ffffff !important;
                }
                .items-table th {
                    background-color: #555555 !important;
                    color: #000000 !important;
                }
                .items-table td {
                    color: #000000 !important;
                }
                .items-table tr:last-child td {
                    border-bottom: 2px solid #555555 !important;
                }
                .grand-total {
                    background-color: #555555 !important;
                }
                .grand-total td {
                    color: #000000 !important;
                }
            }
            .print-btn {
                box-sizing: border-box;
            }
            .print-btn:hover {
                transform: translateY(-2px);
                box-shadow: 0 6px 20px rgba(16,185,129,0.6) !important;
            }
            .status-badge {
                display: inline-block;
                padding: 4px 10px;
                border-radius: 9999px;
                font-size: 11px;
                font-weight: bold;
                text-transform: uppercase;
                margin-top: 5px;
            }
            .status-issued { background-color: rgba(16, 185, 129, 0.2); color: #10b981; }
            .status-draft { background-color: rgba(107, 114, 128, 0.2); color: #9ca3af; }
            .status-void { background-color: rgba(239, 68, 68, 0.2); color: #ef4444; }
        </style>
    </head>
    <body>
        <div class="cn-card">
            <!-- Header -->
            <div style="margin-bottom: 25px;">
                <table style="width: 100%; border-collapse: collapse; border: none; margin: 0;">
                    <tr>
                        <td style="vertical-align: top; width: 60%; border: none; padding: 0;">
                            {% if tenant_logo %}
                            <div style="margin-bottom: 15px;">
                                <img src="{{ tenant_logo }}" style="max-height: 80px; max-width: 180px; object-fit: contain;" />
                            </div>
                            {% endif %}
                            <div style="font-size: 13px; line-height: 1.4; color: var(--text-primary);">
                                <strong style="font-size: 15px; display: block; margin-bottom: 4px; color: var(--text-primary);">{{ tenant_name }}</strong>
                                {% if tenant_address %}
                                    {{ tenant_address }}<br/>
                                {% endif %}
                                {% if tenant_phone %}
                                    {{ tenant_phone }}<br/>
                                {% endif %}
                                {% if tenant_email %}
                                    {{ tenant_email }}<br/>
                                {% endif %}
                                {% if tenant_website %}
                                    {{ tenant_website }}
                                {% endif %}
                            </div>
                        </td>
                        <td style="text-align: right; vertical-align: top; width: 40%; border: none; padding: 0;">
                            <div style="font-size: 32px; font-weight: 300; letter-spacing: 0.05em; color: var(--text-primary); margin: 0; line-height: 1.1;">Credit Note</div>
                            <div style="display: none;">CREDIT NOTE</div>
                            <div style="font-size: 14px; font-weight: bold; color: var(--text-secondary); margin-top: 5px;"># {{ credit_note.credit_note_number }}</div>
                            <div style="margin-top: 5px;"><span class="status-badge status-{{ credit_note.status }}">{{ credit_note.status }}</span></div>
                        </td>
                    </tr>
                </table>
            </div>

            <!-- Bill To & Meta Section Grid -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 30px; margin-bottom: 25px;">
                <tr>
                    <td style="width: 50%; vertical-align: top; padding-right: 20px; border: none;">
                        <div style="font-size: 12px; font-weight: bold; text-transform: uppercase; color: var(--text-secondary); margin-bottom: 6px; letter-spacing: 0.03em;">Credited Customer</div>
                        <div style="font-size: 13px; color: var(--text-primary); line-height: 1.5;">
                            <strong style="font-size: 14px; color: var(--text-primary);">{{ credit_note.customer.name }}</strong><br/>
                            {% if credit_note.customer.address_line1 %}
                                {{ credit_note.customer.address_line1 }}<br/>
                            {% endif %}
                            {% if credit_note.customer.city %}
                                {{ credit_note.customer.city }}, {{ credit_note.customer.state }} {{ credit_note.customer.zip_code }}<br/>
                            {% endif %}
                            {% if credit_note.customer.country %}
                                {{ credit_note.customer.country }}<br/>
                            {% endif %}
                            {{ credit_note.customer.email }}
                        </div>
                    </td>
                    <td style="width: 50%; vertical-align: top; border: none;">
                        <table style="width: 240px; float: right; border-collapse: collapse; border: none; margin-bottom: 0;">
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Issue Date :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none; width: 120px;">{{ credit_note.issue_date.strftime('%d %b %Y') }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Reason :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none;">{{ credit_note.reason | replace('_', ' ') | title }}</td>
                            </tr>
                            {% if credit_note.invoice %}
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Linked Invoice :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none;">{{ credit_note.invoice.invoice_number }}</td>
                            </tr>
                            {% endif %}
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: var(--text-secondary); border: none; font-weight: 500;">Currency :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none;">{{ credit_note.currency }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Items Table -->
            <table class="items-table">
                <thead>
                    <tr>
                        <th style="width: 45%;">Item & Description</th>
                        <th style="text-align: right; width: 12%;">Quantity</th>
                        <th style="text-align: right; width: 15%;">Unit Price</th>
                        <th style="text-align: right; width: 13%;">Tax Rate</th>
                        <th style="text-align: right; width: 15%;">Amount</th>
                    </tr>
                </thead>
                <tbody>
                    {% for item in credit_note.items %}
                    <tr>
                        <td style="vertical-align: top;">
                            <strong style="color: var(--text-primary); display: block; margin-bottom: 4px;">{{ item.name }}</strong>
                            {% if item.description %}
                            <span style="font-size: 11px; color: var(--text-secondary); display: block; line-height: 1.4;">{{ item.description }}</span>
                            {% endif %}
                        </td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ item.quantity }}</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ credit_note.currency }} {{ format_amount(item.unit_price) }}</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ item.tax_rate }}%</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ credit_note.currency }} {{ format_amount(item.subtotal) }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>

            <!-- Totals Section -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 15px;">
                <tr>
                    <td style="width: 55%; border: none;"></td>
                    <td style="width: 45%; border: none; text-align: right; vertical-align: top;">
                        <table style="width: 300px; margin-left: auto; border-collapse: collapse; border: none;">
                            <tr>
                                <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: var(--text-secondary); border: none;">Subtotal Credited</td>
                                <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none; white-space: nowrap;">{{ credit_note.currency }} {{ format_amount(credit_note.subtotal) }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: var(--text-secondary); border: none;">{{ tax_name }} Credited</td>
                                <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: var(--text-primary); font-weight: bold; border: none; white-space: nowrap;">{{ credit_note.currency }} {{ format_amount(credit_note.tax_total) }}</td>
                            </tr>
                            <tr class="grand-total" style="background-color: var(--badge-bg);">
                                <td style="padding: 10px 12px; text-align: left; font-size: 14px; font-weight: bold; color: var(--text-primary); border: none; border-radius: 4px 0 0 4px;">Total Adjustment</td>
                                <td style="padding: 10px 12px; text-align: right; font-size: 14px; font-weight: bold; color: var(--text-primary); border: none; border-radius: 0 4px 4px 0; white-space: nowrap;">{{ credit_note.currency }} {{ format_amount(credit_note.total) }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Notes -->
            <div class="footer" style="margin-top: 40px; text-align: left; border-top: 1px solid var(--border-color); padding-top: 20px;">
                <div>
                    <p style="font-size: 12px; margin: 0; color: var(--text-secondary); line-height: 1.4;">
                        {% if styles.custom_notes %}
                            {{ styles.custom_notes }}
                        {% else %}
                            This credit adjustment has been processed against the linked account balance. Thank you.
                        {% endif %}
                    </p>
                </div>
            </div>
        </div>

        <!-- Floating PDF / Print Action Button -->
        <button class="print-btn" onclick="window.location.href='/api/v1/credit-notes/{{ credit_note.id }}/download?tenant_id={{ g.tenant.id if g.tenant else '' }}'" style="position: fixed; bottom: 30px; right: 30px; background-color: #10b981; color: white; border: none; border-radius: 28px; padding: 0 20px; height: 50px; box-shadow: 0 4px 15px rgba(16,185,129,0.4); cursor: pointer; display: flex; align-items: center; justify-content: center; gap: 8px; font-weight: bold; font-size: 14px; transition: all 0.2s ease; z-index: 9999;">
            <svg viewBox="0 0 24 24" width="18" height="18" stroke="currentColor" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round" style="margin: 0;">
                <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path>
                <polyline points="14 2 14 8 20 8"></polyline>
                <line x1="16" y1="13" x2="8" y2="13"></line>
                <line x1="16" y1="17" x2="8" y2="17"></line>
                <polyline points="10 9 9 9 8 9"></polyline>
            </svg>
            <span>PDF</span>
        </button>
    </body>
    </html>
    """

    def format_amount(amount):
        return f"{float(amount):,.2f}"

    from flask import render_template_string
    rendered_html = render_template_string(
        html_template,
        credit_note=cn,
        tenant_name=tenant_name,
        tenant_logo=tenant_logo,
        tenant_address=tenant_address,
        tenant_phone=tenant_phone,
        tenant_email=tenant_email,
        tenant_website=tenant_website,
        tax_name=tax_name,
        format_amount=format_amount,
        styles=styles
    )
    return rendered_html, 200, {"Content-Type": "text/html"}


@api_bp.route("/credit-notes/<cn_id>/download", methods=["GET"])
def download_credit_note_pdf(cn_id):
    repo = CreditNoteRepository(db.session, g.tenant_id)
    cn = repo.get_by_id(cn_id)
    if not cn:
        raise NotFoundException(f"Credit Note '{cn_id}' not found.")

    tenant_name = g.tenant.name if g.tenant else "SaaS Local Business"
    tenant_logo = g.tenant.logo if (g.tenant and g.tenant.logo) else None
    tax_name = g.tenant.tax_name if g.tenant else "VAT"
    tenant_phone = g.tenant.phone if g.tenant else ""
    tenant_email = g.tenant.email if g.tenant else ""
    tenant_address = g.tenant.address if g.tenant else ""
    tenant_website = g.tenant.website if g.tenant else ""

    settings = g.tenant.get_pdf_settings() if g.tenant else {}
    doc_settings = settings.get("credit_note", {})
    pdf_template = doc_settings.get("template", "modern_dark")
    pdf_primary_color = doc_settings.get("primary_color", "#f59e0b")
    pdf_font_family = doc_settings.get("font_family", "Inter")
    pdf_custom_notes = doc_settings.get("custom_notes", "")

    styles = {
        "font_family": pdf_font_family,
        "primary_color": pdf_primary_color,
        "custom_notes": pdf_custom_notes
    }
    # For Credit Notes PDF download, styling always matches the HTML preview
    styles.update({
        "bg_color": "#ffffff",
        "card_bg": "#ffffff",
        "text_primary": "#000000",
        "text_secondary": "#0000ff",
        "border_color": "#cbd5e1",
        "badge_bg": "#555555",
        "table_th_bg": "#555555",
        "gradient_bg": pdf_primary_color,
    })

    html_template = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <title>Credit Note - {{ credit_note.credit_note_number }}</title>
        <style>
            * {
                box-sizing: border-box;
            }
            @page {
                size: A4;
                margin: 20mm;
                background-color: {{ styles.bg_color }};
            }
            body {
                font-family: '{{ styles.font_family }}', -apple-system, sans-serif;
                background-color: {{ styles.bg_color }};
                color: {{ styles.text_primary }};
                margin: 0;
                padding: 0;
                font-size: 12px;
            }
            tr, p, .cn-container {
                page-break-inside: avoid;
            }
            .cn-container {
                width: 100%;
                max-width: 100%;
                min-height: 257mm;
                margin: 0;
                background-color: {{ styles.card_bg }};
                border: none !important;
                border-radius: 0 !important;
                padding: 0 !important;
            }
            .items-table {
                width: 100%;
                border-collapse: collapse;
                margin-top: 20px;
                margin-bottom: 20px;
            }
            .items-table th {
                background-color: #555555;
                color: #000000;
                text-align: left;
                padding: 8px 10px;
                font-size: 11px;
                text-transform: uppercase;
                font-weight: bold;
            }
            .items-table td {
                padding: 10px;
                border-bottom: 1px solid {{ styles.border_color }};
                color: #000000;
                font-size: 11px;
            }
            .items-table tr:last-child td {
                border-bottom: 2px solid #555555;
            }
            .grand-total {
                background-color: #555555;
                font-weight: bold;
            }
            .grand-total td {
                color: #000000 !important;
            }
            .status-badge {
                display: inline-block;
                padding: 4px 10px;
                border-radius: 9999px;
                font-size: 11px;
                font-weight: bold;
                text-transform: uppercase;
                margin-top: 5px;
            }
            .status-issued { background-color: rgba(16, 185, 129, 0.2); color: #10b981; }
            .status-draft { background-color: rgba(107, 114, 128, 0.2); color: #9ca3af; }
            .status-void { background-color: rgba(239, 68, 68, 0.2); color: #ef4444; }
        </style>
    </head>
    <body>
        <div class="cn-container">
            <!-- Header -->
            <div style="margin-bottom: 25px;">
                <table style="width: 100%; border-collapse: collapse; border: none; margin: 0;">
                    <tr>
                        <td style="vertical-align: top; width: 60%; border: none; padding: 0;">
                            {% if tenant_logo %}
                            <div style="margin-bottom: 15px;">
                                <img src="{{ tenant_logo }}" style="max-height: 80px; max-width: 180px; object-fit: contain;" />
                            </div>
                            {% endif %}
                            <div style="font-size: 13px; line-height: 1.4; color: {{ styles.text_primary }};">
                                <strong style="font-size: 15px; display: block; margin-bottom: 4px; color: {{ styles.text_primary }};">{{ tenant_name }}</strong>
                                {% if tenant_address %}
                                    {{ tenant_address }}<br/>
                                {% endif %}
                                {% if tenant_phone %}
                                    {{ tenant_phone }}<br/>
                                {% endif %}
                                {% if tenant_email %}
                                    {{ tenant_email }}<br/>
                                {% endif %}
                                {% if tenant_website %}
                                    {{ tenant_website }}
                                {% endif %}
                            </div>
                        </td>
                        <td style="text-align: right; vertical-align: top; width: 40%; border: none; padding: 0;">
                            <div style="font-size: 32px; font-weight: 300; letter-spacing: 0.05em; color: {{ styles.text_primary }}; margin: 0; line-height: 1.1;">Credit Note</div>
                            <div style="display: none;">CREDIT NOTE</div>
                            <div style="font-size: 14px; font-weight: bold; color: {{ styles.text_secondary }}; margin-top: 5px;"># {{ credit_note.credit_note_number }}</div>
                            <div style="margin-top: 5px;"><span class="status-badge status-{{ credit_note.status }}">{{ credit_note.status }}</span></div>
                        </td>
                    </tr>
                </table>
            </div>

            <!-- Bill To & Meta Section Grid -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 30px; margin-bottom: 25px;">
                <tr>
                    <td style="width: 50%; vertical-align: top; padding-right: 20px; border: none;">
                        <div style="font-size: 12px; font-weight: bold; text-transform: uppercase; color: {{ styles.text_secondary }}; margin-bottom: 6px; letter-spacing: 0.03em;">Credited Customer</div>
                        <div style="font-size: 13px; color: {{ styles.text_primary }}; line-height: 1.5;">
                            <strong style="font-size: 14px; color: {{ styles.text_primary }};">{{ credit_note.customer.name }}</strong><br/>
                            {% if credit_note.customer.address_line1 %}
                                {{ credit_note.customer.address_line1 }}<br/>
                            {% endif %}
                            {% if credit_note.customer.city %}
                                {{ credit_note.customer.city }}, {{ credit_note.customer.state }} {{ credit_note.customer.zip_code }}<br/>
                            {% endif %}
                            {% if credit_note.customer.country %}
                                {{ credit_note.customer.country }}<br/>
                            {% endif %}
                            {{ credit_note.customer.email }}
                        </div>
                    </td>
                    <td style="width: 50%; vertical-align: top; border: none;">
                        <table style="width: 240px; float: right; border-collapse: collapse; border: none; margin-bottom: 0;">
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Issue Date :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: {{ styles.text_primary }}; font-weight: bold; border: none; width: 120px;">{{ credit_note.issue_date.strftime('%d %b %Y') }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Reason :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: {{ styles.text_primary }}; font-weight: bold; border: none;">{{ credit_note.reason | replace('_', ' ') | title }}</td>
                            </tr>
                            {% if credit_note.invoice %}
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Linked Invoice :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: {{ styles.text_primary }}; font-weight: bold; border: none;">{{ credit_note.invoice.invoice_number }}</td>
                            </tr>
                            {% endif %}
                            <tr>
                                <td style="padding: 6px 0; text-align: left; font-size: 13px; color: {{ styles.text_secondary }}; border: none; font-weight: 500;">Currency :</td>
                                <td style="padding: 6px 0; text-align: right; font-size: 13px; color: {{ styles.text_primary }}; font-weight: bold; border: none;">{{ credit_note.currency }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Items Table -->
            <table class="items-table">
                <thead>
                    <tr>
                        <th style="width: 45%;">Item & Description</th>
                        <th style="text-align: right; width: 12%;">Quantity</th>
                        <th style="text-align: right; width: 15%;">Unit Price</th>
                        <th style="text-align: right; width: 13%;">Tax Rate</th>
                        <th style="text-align: right; width: 15%;">Amount</th>
                    </tr>
                </thead>
                <tbody>
                    {% for item in credit_note.items %}
                    <tr>
                        <td style="vertical-align: top;">
                            <strong style="color: {{ styles.text_primary }}; display: block; margin-bottom: 4px;">{{ item.name }}</strong>
                            {% if item.description %}
                            <span style="font-size: 11px; color: {{ styles.text_secondary }}; display: block; line-height: 1.4;">{{ item.description }}</span>
                            {% endif %}
                        </td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ item.quantity }}</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ credit_note.currency }} {{ format_amount(item.unit_price) }}</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ item.tax_rate }}%</td>
                        <td style="text-align: right; vertical-align: top; white-space: nowrap;">{{ credit_note.currency }} {{ format_amount(item.subtotal) }}</td>
                    </tr>
                    {% endfor %}
                </tbody>
            </table>

            <!-- Totals Section -->
            <table style="width: 100%; border-collapse: collapse; border: none; margin-top: 15px;">
                <tr>
                    <td style="width: 55%; border: none;"></td>
                    <td style="width: 45%; border: none; text-align: right; vertical-align: top;">
                        <table style="width: 300px; margin-left: auto; border-collapse: collapse; border: none;">
                            <tr>
                                <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: {{ styles.text_secondary }}; border: none;">Subtotal Credited</td>
                                <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: {{ styles.text_primary }}; font-weight: bold; border: none; white-space: nowrap;">{{ credit_note.currency }} {{ format_amount(credit_note.subtotal) }}</td>
                            </tr>
                            <tr>
                                <td style="padding: 8px 12px; text-align: left; font-size: 13px; color: {{ styles.text_secondary }}; border: none;">{{ tax_name }} Credited</td>
                                <td style="padding: 8px 12px; text-align: right; font-size: 13px; color: {{ styles.text_primary }}; font-weight: bold; border: none; white-space: nowrap;">{{ credit_note.currency }} {{ format_amount(credit_note.tax_total) }}</td>
                            </tr>
                            <tr class="grand-total" style="background-color: {{ styles.badge_bg }};">
                                <td style="padding: 10px 12px; text-align: left; font-size: 14px; font-weight: bold; color: {{ styles.text_primary }}; border: none; border-radius: 4px 0 0 4px;">Total Adjustment</td>
                                <td style="padding: 10px 12px; text-align: right; font-size: 14px; font-weight: bold; color: {{ styles.text_primary }}; border: none; border-radius: 0 4px 4px 0; white-space: nowrap;">{{ credit_note.currency }} {{ format_amount(credit_note.total) }}</td>
                            </tr>
                        </table>
                    </td>
                </tr>
            </table>

            <!-- Notes -->
            <div class="footer" style="margin-top: 40px; text-align: left; border-top: 1px solid {{ styles.border_color }}; padding-top: 20px;">
                <div>
                    <p style="font-size: 12px; margin: 0; color: {{ styles.text_secondary }}; line-height: 1.4;">
                        {% if styles.custom_notes %}
                            {{ styles.custom_notes }}
                        {% else %}
                            This credit adjustment has been processed against the linked account balance. Thank you.
                        {% endif %}
                    </p>
                </div>
            </div>
        </div>
    </body>
    </html>
    """

    def format_amount(amount):
        return f"{float(amount):,.2f}"

    from flask import render_template_string
    html_content = render_template_string(
        html_template,
        credit_note=cn,
        tenant_name=tenant_name,
        tenant_logo=tenant_logo,
        tenant_address=tenant_address,
        tenant_phone=tenant_phone,
        tenant_email=tenant_email,
        tenant_website=tenant_website,
        tax_name=tax_name,
        format_amount=format_amount,
        styles=styles
    )

    pdf_data = compile_pdf_with_playwright(html_content)
    if pdf_data is not None:
        from io import BytesIO
        from flask import send_file
        pdf_buffer = BytesIO(pdf_data)
        pdf_buffer.seek(0)
        return send_file(
            pdf_buffer,
            as_attachment=True,
            download_name=f"CreditNote-{cn.credit_note_number}.pdf",
            mimetype="application/pdf"
        )

    from io import BytesIO
    from xhtml2pdf import pisa
    from flask import send_file

    pdf_buffer = BytesIO()
    pisa_status = pisa.CreatePDF(BytesIO(html_content.encode("utf-8")), dest=pdf_buffer)
    if pisa_status.err:
        return html_content, 200, {"Content-Type": "text/html", "Content-Disposition": f"attachment; filename=CreditNote-{cn.credit_note_number}.html"}

    pdf_buffer.seek(0)
    return send_file(
        pdf_buffer,
        as_attachment=True,
        download_name=f"CreditNote-{cn.credit_note_number}.pdf",
        mimetype="application/pdf"
    )

@api_bp.route("/credit-notes/<cn_id>", methods=["PUT"])
def update_credit_note(cn_id):
    cn_repo = CreditNoteRepository(db.session, g.tenant_id)
    cn = cn_repo.get_by_id(cn_id)
    if not cn:
        raise NotFoundException(f"Credit Note '{cn_id}' not found.")

    if cn.status == "void":
        raise ValidationException("Cannot modify a voided credit note.")

    data = request.get_json(silent=True) or {}
    cn.status = data.get("status", cn.status)
    cn.reason = data.get("reason", cn.reason)

    items_data = data.get("items")
    if items_data is not None:
        for old_item in cn.items:
            db.session.delete(old_item)
        
        subtotal_sum = 0.0
        tax_sum = 0.0

        for item_data in items_data:
            name = item_data.get("name")
            qty = float(item_data.get("quantity", 1.0))
            price = float(item_data.get("unit_price", 0.0))
            item_tax_rate = float(item_data.get("tax_rate", 0.0))

            if not name:
                raise ValidationException("Credit Note Item name is required.")

            item_sub = qty * price
            item_tax = item_sub * (item_tax_rate / 100.0)
            item_total = item_sub + item_tax

            subtotal_sum += item_sub
            tax_sum += item_tax

            item_model = CreditNoteItem(
                tenant_id=g.tenant_id,
                credit_note_id=cn.id,
                name=name,
                description=item_data.get("description"),
                quantity=qty,
                unit_price=price,
                tax_rate=item_tax_rate,
                tax_amount=item_tax,
                subtotal=item_sub,
                total=item_total
            )
            cn_repo.add_item(item_model)

        cn.subtotal = subtotal_sum
        cn.tax_total = tax_sum
        cn.total = subtotal_sum + tax_sum

    cn_repo.save()
    return jsonify(cn.to_dict()), 200

@api_bp.route("/credit-notes/<cn_id>/void", methods=["POST"])
def void_credit_note(cn_id):
    repo = CreditNoteRepository(db.session, g.tenant_id)
    cn = repo.get_by_id(cn_id)
    if not cn:
        raise NotFoundException(f"Credit Note '{cn_id}' not found.")
    if cn.status == "void":
        raise ValidationException("Credit Note is already voided.")
    
    cn.status = "void"
    repo.save()
    return jsonify(cn.to_dict()), 200



# --- Expenses Management ---

@api_bp.route("/expenses", methods=["POST"])
def create_expense():
    from app.models.expense import Expense
    from app.repositories import ExpenseRepository

    data = request.get_json(silent=True) or {}
    amount = data.get("amount")
    category = data.get("category")
    if amount is None or not category:
        raise ValidationException("Amount and Category are required.")

    repo = ExpenseRepository(db.session, g.tenant_id)
    
    # Parse expense_date if supplied, else current UTC
    expense_date_str = data.get("expense_date")
    if expense_date_str:
        expense_date = datetime.fromisoformat(expense_date_str.replace("Z", "+00:00")).replace(tzinfo=None)
    else:
        expense_date = datetime.utcnow()

    tax_rate = data.get("tax_rate")
    if tax_rate is not None and tax_rate != "":
        tax_rate = float(tax_rate)
    else:
        tax_rate = None

    expense = Expense(
        tenant_id=g.tenant_id,
        amount=float(amount),
        expense_date=expense_date,
        category=category,
        description=data.get("description"),
        payment_mode=data.get("payment_mode", "Cash"),
        reference_number=data.get("reference_number"),
        vendor=data.get("vendor"),
        tin=data.get("tin"),
        currency=data.get("currency", "USD"),
        amount_is=data.get("amount_is", "exclusive"),
        tax_rate=tax_rate,
        reverse_charge=bool(data.get("reverse_charge", False)),
        customer_id=data.get("customer_id") or None
    )
    repo.add(expense)
    repo.save()
    return jsonify(expense.to_dict()), 201


@api_bp.route("/expenses", methods=["GET"])
def list_expenses():
    from app.repositories import ExpenseRepository
    repo = ExpenseRepository(db.session, g.tenant_id)
    expenses = repo.list_all()
    expenses = sorted(expenses, key=lambda x: x.expense_date, reverse=True)
    return jsonify([e.to_dict() for e in expenses]), 200


@api_bp.route("/expenses/<expense_id>/pdf", methods=["GET"])
def get_expense_pdf(expense_id):
    from app.repositories import ExpenseRepository
    repo = ExpenseRepository(db.session, g.tenant_id)
    expense = repo.get_by_id(expense_id)
    if not expense:
        raise NotFoundException(f"Expense '{expense_id}' not found.")

    tenant_name = g.tenant.name if g.tenant else "SaaS Local Business"
    tenant_logo = g.tenant.logo if (g.tenant and g.tenant.logo) else None
    currency_code = expense.currency or "USD"

    html_template = """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8">
        <title>Expense Voucher - {{ expense.id[:8] }}</title>
        <style>
            * {
                box-sizing: border-box;
            }
            :root {
                --bg-color: #0d0f12;
                --card-bg: #ffffff;
                --text-primary: #000000;
                --text-secondary: #0000ff;
                --border-color: #cbd5e1;
                --primary-accent: #f87171;
                --table-th-bg: #f1f5f9;
            }
            body {
                font-family: 'Outfit', 'Inter', -apple-system, sans-serif;
                background-color: #ffffff;
                color: var(--text-primary);
                margin: 0;
                padding: 40px;
            }
            .expense-card {
                max-width: 800px;
                margin: 0 auto;
                background: var(--card-bg);
                backdrop-filter: blur(16px);
                border: 1px solid var(--border-color);
                border-radius: 16px;
                padding: 40px;
                box-shadow: 0 10px 30px rgba(0, 0, 0, 0.1);
            }
            .header {
                display: flex;
                justify-content: space-between;
                border-bottom: 2px solid var(--border-color);
                padding-bottom: 20px;
                margin-bottom: 30px;
            }
            .logo-section h1 {
                margin: 0;
                font-size: 28px;
                background: linear-gradient(135deg, var(--primary-accent), #f87171);
                -webkit-background-clip: text;
                -webkit-text-fill-color: transparent;
            }
            .logo-section p {
                margin: 5px 0 0 0;
                color: var(--text-secondary);
                font-size: 14px;
            }
            .details-section {
                text-align: right;
            }
            .details-section h2 {
                margin: 0;
                color: var(--text-primary);
                font-size: 24px;
            }
            .details-section p {
                margin: 5px 0;
                color: var(--text-secondary);
                font-size: 14px;
            }
            .meta-section {
                display: flex;
                justify-content: space-between;
                margin-bottom: 40px;
            }
            .meta-block h3 {
                margin: 0 0 8px 0;
                color: var(--primary-accent);
                font-size: 12px;
                text-transform: uppercase;
                letter-spacing: 0.05em;
            }
            .meta-block p {
                margin: 4px 0;
                font-size: 14px;
                color: var(--text-primary);
            }
            table {
                width: 100%;
                border-collapse: collapse;
                margin-bottom: 30px;
            }
            th {
                background: #555555 !important;
                color: #000000 !important;
                text-align: left;
                padding: 12px;
                font-size: 12px;
                text-transform: uppercase;
                border-bottom: 1px solid var(--border-color);
            }
            td {
                padding: 16px 12px;
                border-bottom: 1px solid var(--border-color);
                color: #000000;
                font-size: 14px;
            }
            .total-section {
                display: flex;
                justify-content: flex-end;
            }
            .total-table {
                width: 300px;
                margin-left: auto;
                margin-bottom: 0;
            }
            .total-table td {
                padding: 8px 12px;
                border: none;
            }
            .total-table tr.grand-total {
                background-color: #555555 !important;
            }
            .total-table tr.grand-total td {
                font-size: 18px;
                font-weight: bold;
                color: #000000 !important;
                border-top: 1px solid var(--border-color);
                padding-top: 12px;
            }
            table:not(.total-table) tbody tr:last-child td {
                border-bottom: 2px solid #555555 !important;
            }
            .footer {
                margin-top: 50px;
                text-align: center;
                font-size: 12px;
                color: var(--text-secondary);
            }
            @media print {
                :root {
                    --bg-color: #0d0f12;
                    --card-bg: rgba(30, 41, 59, 0.7);
                    --text-primary: #e2e8f0;
                    --text-secondary: #94a3b8;
                    --border-color: rgba(255, 255, 255, 0.08);
                    --table-th-bg: rgba(255, 255, 255, 0.03);
                }
                @page {
                    size: A4;
                    margin: 20mm;
                    background-color: var(--bg-color);
                }
                tr, p, .expense-card {
                    page-break-inside: avoid;
                }
                body {
                    padding: 0 !important;
                    background: var(--bg-color) !important;
                    color: var(--text-primary) !important;
                }
                .expense-card {
                    max-width: none !important;
                    width: 100% !important;
                    min-height: 257mm !important;
                    margin: 0 !important;
                    border: none !important;
                    box-shadow: none !important;
                    padding: 0 !important;
                    background: var(--card-bg) !important;
                }
                th {
                    background: var(--table-th-bg) !important;
                    color: var(--text-secondary) !important;
                }
                td {
                    color: var(--text-primary) !important;
                }
                table:not(.total-table) tbody tr:last-child td {
                    border-bottom: 1px solid var(--border-color) !important;
                }
                .total-table tr.grand-total {
                    background-color: transparent !important;
                }
                .total-table tr.grand-total td {
                    color: var(--primary-accent) !important;
                }
                .print-btn, .nav-bar, .download-btn, .floating-btn {
                    display: none !important;
                }
            }
        </style>
    </head>
    <body>
        <div class="expense-card">
            <div class="header">
                <div style="display: flex; align-items: center;">
                    {% if tenant_logo %}
                    <div style="flex-shrink: 0; margin-right: 15px; display: flex; align-items: center;">
                        <img src="{{ tenant_logo }}" style="max-height: 50px; max-width: 120px; object-fit: contain;" />
                    </div>
                    {% endif %}
                    <div class="logo-section">
                        <h1>{{ tenant_name }}</h1>
                        <p>SaaS billing operating cost record</p>
                    </div>
                </div>
                <div class="details-section">
                    <h2>EXPENSE VOUCHER</h2>
                    <p>Expense ID: <strong>{{ expense.id[:8] }}</strong></p>
                </div>
            </div>

            <div class="meta-section">
                <div class="meta-block">
                    <h3>Paid To / Vendor</h3>
                    <p><strong>{{ expense.vendor or 'N/A' }}</strong></p>
                    {% if expense.tin %}
                    <p style="font-size: 13px; color: var(--text-secondary); margin-top: 4px;">TIN: <strong>{{ expense.tin }}</strong></p>
                    {% endif %}
                    {% if expense.customer_name %}
                    <p style="margin-top: 8px; font-size: 12px; color: #94a3b8;">Linked Customer: {{ expense.customer_name }}</p>
                    {% endif %}
                </div>
                <div class="meta-block" style="text-align: right;">
                    <h3>Expense Information</h3>
                    <p><strong>Expense Date:</strong> {{ expense.expense_date.strftime('%Y-%m-%d') }}</p>
                    <p><strong>Payment Method:</strong> {{ expense.payment_mode or 'Cash' }}</p>
                    {% if expense.reference_number %}
                    <p><strong>Reference:</strong> {{ expense.reference_number }}</p>
                    {% endif %}
                </div>
            </div>

            <table>
                <thead>
                    <tr>
                        <th>Category &amp; Description</th>
                        <th style="text-align: right;">Tax Rate</th>
                        <th style="text-align: right;">Amount</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td>
                            <strong>{{ expense.category }}</strong><br>
                            <span style="font-size: 12px; color: #94a3b8;">{{ expense.description or 'No description provided' }}</span>
                        </td>
                        <td style="text-align: right;">{{ expense.tax_rate or 0 }}%</td>
                        <td style="text-align: right;">{{ currency }} {{ format_amount(expense.amount) }}</td>
                    </tr>
                </tbody>
            </table>

            <div class="total-section">
                <table class="total-table">
                    <tr class="grand-total">
                        <td>Total Expense</td>
                        <td style="text-align: right;">{{ currency }} {{ format_amount(expense.amount) }}</td>
                    </tr>
                </table>
            </div>

            <div class="footer">
                <p>This is an internal expense transaction record. Confirmed by {{ tenant_name }}.</p>
            </div>
        </div>
    </body>
    </html>
    """

    def format_amount(amount):
        return f"{float(amount):,.2f}"

    from flask import render_template_string
    rendered_html = render_template_string(
        html_template,
        expense=expense,
        tenant_name=tenant_name,
        tenant_logo=tenant_logo,
        currency=currency_code,
        format_amount=format_amount
    )
    return rendered_html, 200, {"Content-Type": "text/html"}


@api_bp.route("/reports/tax", methods=["GET"])
def get_tax_report():
    from app.models.invoice import Invoice
    from app.models.expense import Expense
    from app.models.customer import Customer
    from flask import render_template_string

    start_date_str = request.args.get("start_date")
    end_date_str = request.args.get("end_date")

    start_date = None
    if start_date_str:
        try:
            start_date = datetime.fromisoformat(start_date_str.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            try:
                start_date = datetime.strptime(start_date_str.split("T")[0], "%Y-%m-%d")
            except ValueError:
                raise ValidationException("Invalid start_date format. Use YYYY-MM-DD.")

    end_date = None
    if end_date_str:
        try:
            end_date = datetime.fromisoformat(end_date_str.replace("Z", "+00:00")).replace(tzinfo=None)
        except ValueError:
            try:
                end_date = datetime.strptime(end_date_str.split("T")[0], "%Y-%m-%d")
            except ValueError:
                raise ValidationException("Invalid end_date format. Use YYYY-MM-DD.")
        end_date = end_date.replace(hour=23, minute=59, second=59, microsecond=999999)

    # 1. Fetch Invoices and Expenses
    inv_query = db.session.query(Invoice).filter(
        Invoice.tenant_id == g.tenant_id,
        Invoice.status != "void",
        Invoice.status != "canceled"
    )
    if start_date:
        inv_query = inv_query.filter(Invoice.issue_date >= start_date)
    if end_date:
        inv_query = inv_query.filter(Invoice.issue_date <= end_date)
    invoices = inv_query.all()

    exp_query = db.session.query(Expense).filter(Expense.tenant_id == g.tenant_id)
    if start_date:
        exp_query = exp_query.filter(Expense.expense_date >= start_date)
    if end_date:
        exp_query = exp_query.filter(Expense.expense_date <= end_date)
    expenses = exp_query.all()

    # 2. Get customer names
    customers = db.session.query(Customer).filter(Customer.tenant_id == g.tenant_id).all()
    cust_map = {c.id: (c.display_name or c.name or "Unknown") for c in customers}

    # 3. Calculate Tax Collected (Invoices with tax)
    tax_invoices = [i for i in invoices if float(i.tax_total or 0.0) > 0.0]
    total_collected_tax = 0.0
    total_billed_tax = 0.0

    invoices_list = []
    for i in tax_invoices:
        tax_val = float(i.tax_total or 0.0)
        sub_val = float(i.subtotal or 0.0)
        tot_val = float(i.total or 0.0)

        total_billed_tax += tax_val
        collected = 0.0
        if i.status == "paid":
            collected = tax_val
        else:
            amt_paid = float(i.amount_paid or 0.0)
            if tot_val > 0.0:
                collected = tax_val * (amt_paid / tot_val)
        
        total_collected_tax += collected

        invoices_list.append({
            "invoice_number": i.invoice_number,
            "customer_name": cust_map.get(i.customer_id, "Unknown"),
            "date": i.issue_date.strftime("%Y-%m-%d"),
            "subtotal": sub_val,
            "tax_total": tax_val,
            "total": tot_val,
            "status": i.status.upper()
        })

    # 4. Calculate Tax Paid (Expenses with tax)
    tax_expenses = [e for e in expenses if float(e.tax_rate or 0.0) > 0.0]
    total_tax_paid = 0.0

    expenses_list = []
    for e in tax_expenses:
        amount = float(e.amount or 0.0)
        tax_rate = float(e.tax_rate or 0.0)
        tax_paid = 0.0
        subtotal = 0.0
        total = 0.0

        if e.amount_is == "inclusive":
            tax_paid = amount * (tax_rate / (100.0 + tax_rate))
            subtotal = amount - tax_paid
            total = amount
        else:
            tax_paid = amount * (tax_rate / 100.0)
            subtotal = amount
            total = amount + tax_paid

        total_tax_paid += tax_paid

        expenses_list.append({
            "category": e.category,
            "vendor": e.vendor or "-",
            "tin": e.tin or "-",
            "date": e.expense_date.strftime("%Y-%m-%d"),
            "subtotal": subtotal,
            "tax_rate": tax_rate,
            "tax_paid": tax_paid,
            "total": total,
            "payment_mode": e.payment_mode or "Cash"
        })

    net_liability = total_collected_tax - total_tax_paid

    # 5. Styling & rendering details
    settings = g.tenant.get_pdf_settings() if g.tenant else {}
    doc_settings = settings.get("customer_statement", {}) # reuse same stylesheet settings
    pdf_template = doc_settings.get("template", "modern_dark")
    pdf_font_family = doc_settings.get("font_family", "Inter")

    tenant_name = g.tenant.name if g.tenant else "SaaS Local Business"
    tenant_logo = g.tenant.logo if (g.tenant and g.tenant.logo) else None
    currency_symbol = "K" if (g.tenant and g.tenant.base_currency == "PGK") else (g.tenant.base_currency if g.tenant else "USD")

    styles = {
        "bg_color": "#0d0f12",
        "card_bg": "rgba(30, 41, 59, 0.7)",
        "text_primary": "#e2e8f0",
        "text_secondary": "#94a3b8",
        "border_color": "rgba(59, 130, 246, 0.15)",
        "badge_bg": "rgba(59, 130, 246, 0.04)",
        "table_th_bg": "rgba(59, 130, 246, 0.06)",
        "gradient_bg": "linear-gradient(135deg, #2563eb, #3b82f6)",
        "shadow": "0 10px 30px rgba(0, 0, 0, 0.5)",
        "font_family": pdf_font_family
    }

    if pdf_template == "classic_light":
        styles.update({
            "bg_color": "#f8fafc",
            "card_bg": "#ffffff",
            "text_primary": "#0f172a",
            "text_secondary": "#475569",
            "border_color": "#cbd5e1",
            "badge_bg": "#f0f9ff",
            "table_th_bg": "#e0f2fe",
            "gradient_bg": "#2563eb",
            "shadow": "0 4px 6px -1px rgb(0 0 0 / 0.05), 0 2px 4px -2px rgb(0 0 0 / 0.05)"
        })
    elif pdf_template == "minimalist_clean":
        styles.update({
            "bg_color": "#ffffff",
            "card_bg": "#ffffff",
            "text_primary": "#18181b",
            "text_secondary": "#71717a",
            "border_color": "#cbd5e1",
            "badge_bg": "#f0f9ff",
            "table_th_bg": "#ffffff",
            "gradient_bg": "#2563eb",
            "shadow": "none"
        })

    def format_curr(val):
        return f"{currency_symbol} {float(val):,.2f}"

    html_template = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>Tax Liabilities & Collected Report</title>
    <style>
        * { box-sizing: border-box; }
        :root {
            --bg-color: {{ styles.bg_color }};
            --card-bg: {{ styles.card_bg }};
            --text-primary: {{ styles.text_primary }};
            --text-secondary: {{ styles.text_secondary }};
            --border-color: {{ styles.border_color }};
            --badge-bg: {{ styles.badge_bg }};
            --table-th-bg: {{ styles.table_th_bg }};
            --primary-accent: #2563eb;
        }
        body {
            font-family: '{{ styles.font_family }}', -apple-system, BlinkMacSystemFont, sans-serif;
            background-color: var(--bg-color);
            color: var(--text-primary);
            margin: 0;
            padding: 40px 20px;
            font-size: 13px;
        }
        .container {
            max-width: 1000px;
            margin: 0 auto;
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 16px;
            padding: 40px;
            box-shadow: {{ styles.shadow }};
        }
        .header-table {
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 30px;
        }
        .header-table td { border: none; padding: 0; vertical-align: top; }
        
        .kpi-grid {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 15px;
            margin: 30px 0;
        }
        .kpi-card {
            border: 1px solid var(--border-color);
            border-radius: 12px;
            padding: 15px;
            background-color: var(--badge-bg);
        }
        .kpi-card .label {
            font-size: 10px;
            text-transform: uppercase;
            color: var(--text-secondary);
            font-weight: 600;
            margin-bottom: 5px;
        }
        .kpi-card .value {
            font-size: 16px;
            font-weight: bold;
            color: var(--text-primary);
        }
        
        .report-section {
            margin-top: 30px;
        }
        .report-section h3 {
            margin-bottom: 15px;
            font-size: 15px;
            border-bottom: 1px solid var(--border-color);
            padding-bottom: 8px;
            color: var(--text-primary);
        }
        
        table.data-table {
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 20px;
        }
        table.data-table th {
            background-color: var(--table-th-bg);
            color: var(--text-primary);
            font-size: 11px;
            text-transform: uppercase;
            font-weight: bold;
            padding: 10px 12px;
            border-bottom: 1px solid var(--border-color);
        }
        table.data-table td {
            padding: 10px 12px;
            border-bottom: 1px solid var(--border-color);
            color: var(--text-primary);
        }
        
        .badge {
            display: inline-block;
            padding: 2px 6px;
            border-radius: 4px;
            font-size: 10px;
            font-weight: 600;
        }
        .badge-paid { background: rgba(16, 185, 129, 0.15); color: #10b981; }
        .badge-pending { background: rgba(245, 158, 11, 0.15); color: #f59e0b; }
        .badge-overdue { background: rgba(239, 68, 68, 0.15); color: #ef4444; }

        .print-btn {
            position: fixed;
            bottom: 30px;
            right: 30px;
            background-color: #10b981;
            color: white;
            border: none;
            border-radius: 28px;
            padding: 0 20px;
            height: 50px;
            box-shadow: 0 4px 15px rgba(16,185,129,0.4);
            cursor: pointer;
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
            font-weight: bold;
            font-size: 14px;
            z-index: 9999;
        }

        .print-layout-table {
            width: 100%;
            border-collapse: collapse;
            border: none;
            margin: 0;
            padding: 0;
        }
        .print-only-thead, .print-only-tfoot {
            display: none;
        }

        @media print {
            :root {
                --bg-color: #ffffff;
                --card-bg: #ffffff;
                --text-primary: #0f172a;
                --text-secondary: #475569;
                --border-color: #cbd5e1;
                --badge-bg: #f8fafc;
                --table-th-bg: #f1f5f9;
            }
            @page {
                size: A4 landscape;
                margin: 0;
            }
            body {
                margin: 0 !important;
                padding: 0 !important;
                background: #ffffff !important;
                color: #0f172a !important;
            }
            .print-layout-table {
                display: table !important;
                width: 100% !important;
            }
            .print-layout-table td.print-layout-cell {
                padding-left: 20mm !important;
                padding-right: 20mm !important;
                border: none !important;
            }
            .print-only-thead {
                display: table-header-group !important;
            }
            .print-only-tfoot {
                display: table-footer-group !important;
            }
            .container {
                box-shadow: none !important;
                border: none !important;
                padding: 0 !important;
                max-width: 100% !important;
                background: #ffffff !important;
            }
            .print-btn {
                display: none !important;
            }
            tr, p, .container {
                page-break-inside: avoid;
            }
        }
    </style>
</head>
<body>

    <button onclick="window.print()" class="print-btn">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 9V2h12v7M6 18H4a2 2 0 01-2-2v-5a2 2 0 012-2h16a2 2 0 012 2v5a2 2 0 01-2 2h-2"/><path d="M6 14h12v8H6z"/></svg>
        Print Report
    </button>

    <table class="print-layout-table">
        <thead class="print-only-thead">
            <tr>
                <td style="border: none; padding: 0;">
                    <div style="height: 15mm;"></div>
                </td>
            </tr>
        </thead>
        <tbody>
            <tr>
                <td class="print-layout-cell" style="border: none; padding: 0; vertical-align: top;">
                    <div class="container">
                        <!-- Header -->
                        <table class="header-table">
                            <tr>
                                <td style="width: 50%;">
                                    {% if tenant_logo %}
                                        <div style="margin-bottom: 15px;">
                                            <img src="{{ tenant_logo }}" style="max-height: 60px; max-width: 180px; object-fit: contain;" />
                                        </div>
                                    {% endif %}
                                    <strong style="font-size: 16px; display: block; color: var(--text-primary);">{{ tenant_name }}</strong>
                                    <span style="color: var(--text-secondary);">Tax Liability &amp; Asset Statement</span>
                                </td>
                                <td style="text-align: right; width: 50%;">
                                    <div style="font-size: 26px; font-weight: 300; letter-spacing: 0.05em; color: var(--text-primary); margin: 0;">Tax Report</div>
                                    <div style="font-size: 13px; color: var(--primary-accent); margin-top: 10px; font-weight: bold;">
                                        Period: 
                                        {% if start_date_str %}
                                            {{ start_date_str }} to {{ end_date_str if end_date_str else 'Present' }}
                                        {% else %}
                                            All Transactions up to {{ end_date_str if end_date_str else 'Present' }}
                                        {% endif %}
                                    </div>
                                </td>
                            </tr>
                        </table>

                        <!-- KPIs -->
                        <div class="kpi-grid">
                            <div class="kpi-card">
                                <div class="label">Tax Collected (Sales)</div>
                                <div class="value" style="color: #10b981;">{{ format_curr(total_collected_tax) }}</div>
                            </div>
                            <div class="kpi-card">
                                <div class="label">Tax Paid (Expenses)</div>
                                <div class="value" style="color: #ef4444;">{{ format_curr(total_tax_paid) }}</div>
                            </div>
                            <div class="kpi-card">
                                <div class="label">Net Tax Liability</div>
                                <div class="value" style="color: {% if net_liability >= 0 %}#ef4444{% else %}#10b981{% endif %};">
                                    {{ format_curr(net_liability) }}
                                </div>
                            </div>
                            <div class="kpi-card">
                                <div class="label">Total Tax Billed</div>
                                <div class="value">{{ format_curr(total_billed_tax) }}</div>
                            </div>
                        </div>

                        <!-- Table 1 -->
                        <div class="report-section">
                            <h3>Tax Collected on Sales (Invoices)</h3>
                            <table class="data-table">
                                <thead>
                                    <tr>
                                        <th>Invoice #</th>
                                        <th>Customer</th>
                                        <th>Date</th>
                                        <th style="text-align: right;">Subtotal</th>
                                        <th style="text-align: right;">Tax Total</th>
                                        <th style="text-align: right;">Total Billed</th>
                                        <th>Status</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {% for i in invoices_list %}
                                    <tr>
                                        <td><strong>{{ i.invoice_number }}</strong></td>
                                        <td>{{ i.customer_name }}</td>
                                        <td>{{ i.date }}</td>
                                        <td style="text-align: right;">{{ format_curr(i.subtotal) }}</td>
                                        <td style="text-align: right; color: var(--primary-accent); font-weight: 600;">{{ format_curr(i.tax_total) }}</td>
                                        <td style="text-align: right;">{{ format_curr(i.total) }}</td>
                                        <td>
                                            {% if i.status == 'PAID' %}
                                                <span class="badge badge-paid">PAID</span>
                                            {% elif i.status == 'OVERDUE' %}
                                                <span class="badge badge-overdue">OVERDUE</span>
                                            {% else %}
                                                <span class="badge badge-pending">{{ i.status }}</span>
                                            {% endif %}
                                        </td>
                                    </tr>
                                    {% else %}
                                    <tr>
                                        <td colspan="7" style="text-align: center; color: var(--text-secondary);">No tax collected transactions in this period.</td>
                                    </tr>
                                    {% endfor %}
                                </tbody>
                            </table>
                        </div>

                        <!-- Table 2 -->
                        <div class="report-section">
                            <h3>Tax Paid on Purchases (Expenses)</h3>
                            <table class="data-table">
                                <thead>
                                    <tr>
                                        <th>Expense Category</th>
                                        <th>Vendor</th>
                                        <th>TIN</th>
                                        <th>Date</th>
                                        <th style="text-align: right;">Subtotal</th>
                                        <th style="text-align: right;">Tax Paid</th>
                                        <th style="text-align: right;">Total Cost</th>
                                        <th>Payment Method</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {% for e in expenses_list %}
                                    <tr>
                                        <td><strong>{{ e.category }}</strong></td>
                                        <td>{{ e.vendor }}</td>
                                        <td>{{ e.tin }}</td>
                                        <td>{{ e.date }}</td>
                                        <td style="text-align: right;">{{ format_curr(e.subtotal) }}</td>
                                        <td style="text-align: right; color: #ef4444; font-weight: 600;">{{ format_curr(e.tax_paid) }}</td>
                                        <td style="text-align: right;">{{ format_curr(e.total) }}</td>
                                        <td><span class="badge badge-paid">{{ e.payment_mode }}</span></td>
                                    </tr>
                                    {% else %}
                                    <tr>
                                        <td colspan="8" style="text-align: center; color: var(--text-secondary);">No tax paid transactions in this period.</td>
                                    </tr>
                                    {% endfor %}
                                </tbody>
                            </table>
                        </div>

                    </div>
                </td>
            </tr>
        </tbody>
        <tfoot class="print-only-tfoot">
            <tr>
                <td style="border: none; padding: 0;">
                    <div style="height: 20mm;"></div>
                </td>
            </tr>
        </tfoot>
    </table>
</body>
</html>"""

    rendered_html = render_template_string(
        html_template,
        styles=styles,
        invoices_list=invoices_list,
        expenses_list=expenses_list,
        total_collected_tax=total_collected_tax,
        total_tax_paid=total_tax_paid,
        net_liability=net_liability,
        total_billed_tax=total_billed_tax,
        start_date_str=start_date_str,
        end_date_str=end_date_str,
        tenant_name=tenant_name,
        tenant_logo=tenant_logo,
        format_curr=format_curr
    )
    return rendered_html, 200, {"Content-Type": "text/html"}


@api_bp.route("/expenses/<expense_id>", methods=["PUT"])
def update_expense(expense_id):
    from app.repositories import ExpenseRepository
    repo = ExpenseRepository(db.session, g.tenant_id)
    expense = repo.get_by_id(expense_id)
    if not expense:
        raise NotFoundException(f"Expense '{expense_id}' not found.")

    data = request.get_json(silent=True) or {}
    
    if "amount" in data:
        expense.amount = float(data["amount"])
    if "category" in data:
        expense.category = data["category"]
    if "description" in data:
        expense.description = data["description"]
    if "payment_mode" in data:
        expense.payment_mode = data["payment_mode"]
    if "reference_number" in data:
        expense.reference_number = data["reference_number"]
    if "vendor" in data:
        expense.vendor = data["vendor"]
    if "tin" in data:
        expense.tin = data["tin"]
    if "expense_date" in data:
        expense_date_str = data["expense_date"]
        if expense_date_str:
            expense.expense_date = datetime.fromisoformat(expense_date_str.replace("Z", "+00:00")).replace(tzinfo=None)
    if "currency" in data:
        expense.currency = data["currency"]
    if "amount_is" in data:
        expense.amount_is = data["amount_is"]
    if "tax_rate" in data:
        tr = data["tax_rate"]
        expense.tax_rate = float(tr) if (tr is not None and tr != "") else None
    if "reverse_charge" in data:
        expense.reverse_charge = bool(data["reverse_charge"])
    if "customer_id" in data:
        expense.customer_id = data["customer_id"] or None

    repo.save()
    return jsonify(expense.to_dict()), 200


@api_bp.route("/expenses/<expense_id>", methods=["DELETE"])
def delete_expense(expense_id):
    from app.repositories import ExpenseRepository
    repo = ExpenseRepository(db.session, g.tenant_id)
    expense = repo.get_by_id(expense_id)
    if not expense:
        raise NotFoundException(f"Expense '{expense_id}' not found.")

    repo.delete(expense)
    repo.save()
    return jsonify({"success": True, "message": "Expense deleted successfully."}), 200


# --- Recurring Expenses Management ---

@api_bp.route("/recurring-expenses", methods=["POST"])
def create_recurring_expense():
    from app.models.expense import RecurringExpense
    from app.repositories import RecurringExpenseRepository

    data = request.get_json(silent=True) or {}
    amount = data.get("amount")
    category = data.get("category")
    frequency = data.get("frequency") # weekly, monthly, yearly
    next_expense_date_str = data.get("next_expense_date")

    if amount is None or not category or not frequency or not next_expense_date_str:
        raise ValidationException("Amount, Category, Frequency, and Next Expense Date are required.")

    if frequency not in ("weekly", "monthly", "yearly"):
        raise ValidationException("Frequency must be one of: weekly, monthly, yearly.")

    repo = RecurringExpenseRepository(db.session, g.tenant_id)
    next_expense_date = datetime.fromisoformat(next_expense_date_str.replace("Z", "+00:00")).replace(tzinfo=None)

    tax_rate = data.get("tax_rate")
    if tax_rate is not None and tax_rate != "":
        tax_rate = float(tax_rate)
    else:
        tax_rate = None

    rec = RecurringExpense(
        tenant_id=g.tenant_id,
        amount=float(amount),
        category=category,
        description=data.get("description"),
        payment_mode=data.get("payment_mode", "Cash"),
        vendor=data.get("vendor"),
        tin=data.get("tin"),
        frequency=frequency,
        next_expense_date=next_expense_date,
        status=data.get("status", "active"),
        currency=data.get("currency", "USD"),
        amount_is=data.get("amount_is", "exclusive"),
        tax_rate=tax_rate,
        reverse_charge=bool(data.get("reverse_charge", False)),
        customer_id=data.get("customer_id") or None
    )
    repo.add(rec)
    repo.save()
    return jsonify(rec.to_dict()), 201


@api_bp.route("/recurring-expenses", methods=["GET"])
def list_recurring_expenses():
    from app.repositories import RecurringExpenseRepository
    repo = RecurringExpenseRepository(db.session, g.tenant_id)
    recs = repo.list_all()
    return jsonify([r.to_dict() for r in recs]), 200


@api_bp.route("/recurring-expenses/<rec_id>", methods=["PUT"])
def update_recurring_expense(rec_id):
    from app.repositories import RecurringExpenseRepository
    repo = RecurringExpenseRepository(db.session, g.tenant_id)
    rec = repo.get_by_id(rec_id)
    if not rec:
        raise NotFoundException(f"Recurring Expense '{rec_id}' not found.")

    data = request.get_json(silent=True) or {}
    
    if "amount" in data:
        rec.amount = float(data["amount"])
    if "category" in data:
        rec.category = data["category"]
    if "description" in data:
        rec.description = data["description"]
    if "payment_mode" in data:
        rec.payment_mode = data["payment_mode"]
    if "vendor" in data:
        rec.vendor = data["vendor"]
    if "tin" in data:
        rec.tin = data["tin"]
    if "frequency" in data:
        frequency = data["frequency"]
        if frequency not in ("weekly", "monthly", "yearly"):
            raise ValidationException("Frequency must be one of: weekly, monthly, yearly.")
        rec.frequency = frequency
    if "status" in data:
        status = data["status"]
        if status not in ("active", "paused", "cancelled"):
            raise ValidationException("Status must be one of: active, paused, cancelled.")
        rec.status = status
    if "next_expense_date" in data:
        next_expense_date_str = data["next_expense_date"]
        if next_expense_date_str:
            rec.next_expense_date = datetime.fromisoformat(next_expense_date_str.replace("Z", "+00:00")).replace(tzinfo=None)
    if "currency" in data:
        rec.currency = data["currency"]
    if "amount_is" in data:
        rec.amount_is = data["amount_is"]
    if "tax_rate" in data:
        tr = data["tax_rate"]
        rec.tax_rate = float(tr) if (tr is not None and tr != "") else None
    if "reverse_charge" in data:
        rec.reverse_charge = bool(data["reverse_charge"])
    if "customer_id" in data:
        rec.customer_id = data["customer_id"] or None

    repo.save()
    return jsonify(rec.to_dict()), 200


@api_bp.route("/recurring-expenses/<rec_id>", methods=["DELETE"])
def delete_recurring_expense(rec_id):
    from app.repositories import RecurringExpenseRepository
    repo = RecurringExpenseRepository(db.session, g.tenant_id)
    rec = repo.get_by_id(rec_id)
    if not rec:
        raise NotFoundException(f"Recurring Expense '{rec_id}' not found.")

    repo.delete(rec)
    repo.save()
    return jsonify({"success": True, "message": "Recurring expense deleted successfully."}), 200


