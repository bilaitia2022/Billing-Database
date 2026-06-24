from datetime import datetime
from app.exceptions import NotFoundException, ValidationException
from app.models.payment import PaymentRecord
from app.repositories import InvoiceRepository, PaymentRecordRepository

class PaymentService:
    def __init__(self, session, tenant_id):
        self.session = session
        self.tenant_id = tenant_id
        self.invoice_repo = InvoiceRepository(session, tenant_id)
        self.payment_repo = PaymentRecordRepository(session, tenant_id)

    def record_payment(self, invoice_id, amount, payment_mode, transaction_reference, notes=None):
        """Records a manual ledger entry and matches it against an invoice's outstanding balance."""
        amount = float(amount)
        if amount <= 0:
            raise ValidationException("Payment amount must be greater than zero.")

        invoice = self.invoice_repo.get_by_id(invoice_id)
        if not invoice:
            raise NotFoundException(f"Invoice '{invoice_id}' not found.")

        # Check if invoice is already paid
        if invoice.status == "paid" or float(invoice.amount_due) <= 0:
            raise ValidationException("Invoice is already fully paid.")

        # Update invoice balance
        current_due = float(invoice.amount_due)
        new_paid = float(invoice.amount_paid) + amount
        new_due = max(0.0, current_due - amount)

        invoice.amount_paid = new_paid
        invoice.amount_due = new_due

        if new_due == 0:
            invoice.status = "paid"
        else:
            invoice.status = "sent" # remains outstanding (sent/partially paid)

        # Create ledger entry
        payment = PaymentRecord(
            tenant_id=self.tenant_id,
            invoice_id=invoice.id,
            payment_mode=payment_mode,
            transaction_reference=transaction_reference,
            amount=amount,
            payment_date=datetime.utcnow(),
            notes=notes
        )
        self.payment_repo.add(payment)
        self.payment_repo.save()

        return payment
