from datetime import datetime, timedelta
from app.repositories import (
    InvoiceRepository, PlanRepository, AddOnRepository, CustomerRepository
)
from app.services.invoice_service import InvoiceService
from app.database import db

class BillingService:
    def __init__(self, session, tenant_id):
        self.session = session
        self.tenant_id = tenant_id
        self.invoice_repo = InvoiceRepository(session, tenant_id)
        self.plan_repo = PlanRepository(session, tenant_id)
        self.addon_repo = AddOnRepository(session, tenant_id)
        self.cust_repo = CustomerRepository(session, tenant_id)
        self.invoice_service = InvoiceService(session, tenant_id)

    def process_recurring_expenses(self, reference_date=None):
        """Processes active recurring expenses and creates regular expense records."""
        if not reference_date:
            reference_date = datetime.utcnow()

        from app.repositories import RecurringExpenseRepository, ExpenseRepository
        from app.models.expense import Expense

        rec_repo = RecurringExpenseRepository(self.session, self.tenant_id)
        exp_repo = ExpenseRepository(self.session, self.tenant_id)

        pending = rec_repo.list_active_pending_expenses(reference_date)
        for rec in pending:
            # Advance next_expense_date based on frequency
            current_next = rec.next_expense_date
            
            # Generate the regular expense record
            expense = Expense(
                tenant_id=self.tenant_id,
                amount=rec.amount,
                expense_date=current_next,
                category=rec.category,
                description=f"Recurring: {rec.description}" if rec.description else f"Recurring Expense ({rec.frequency})",
                payment_mode=rec.payment_mode,
                vendor=rec.vendor,
                tin=rec.tin,
                reference_number=f"REC-{rec.id[:8]}-{current_next.strftime('%Y%m%d')}",
                currency=rec.currency,
                amount_is=rec.amount_is,
                tax_rate=rec.tax_rate,
                reverse_charge=rec.reverse_charge,
                customer_id=rec.customer_id
            )
            exp_repo.add(expense)

            # Advance date
            if rec.frequency == "weekly":
                rec.next_expense_date = current_next + timedelta(days=7)
            elif rec.frequency == "monthly":
                rec.next_expense_date = current_next + timedelta(days=30)
            elif rec.frequency == "yearly":
                rec.next_expense_date = current_next + timedelta(days=365)
            else:
                rec.next_expense_date = current_next + timedelta(days=30)

        if pending:
            self.session.flush()

    def process_renewals(self, reference_date=None):
        """Cron/rq-worker hook processing pending renewals."""
        if not reference_date:
            reference_date = datetime.utcnow()

        # Run recurring expenses
        self.process_recurring_expenses(reference_date)
        return []
