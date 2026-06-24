import uuid
from datetime import datetime
from sqlalchemy import String, Numeric, DateTime, Index, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import db

class PaymentRecord(db.Model):
    __tablename__ = "payment_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False)
    
    # Mode: bank_transfer, cash, check, webhook_response
    payment_mode: Mapped[str] = mapped_column(String(30), nullable=False)
    
    # Transaction traces (bank references, check numbers, ledger refs)
    transaction_reference: Mapped[str] = mapped_column(String(100), nullable=True)
    
    amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    payment_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    # Relationships
    invoice = relationship("Invoice", back_populates="payments")

    __table_args__ = (
        Index("idx_tenant_payment", "tenant_id", "id"),
        Index("idx_tenant_invoice_payment", "tenant_id", "invoice_id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "invoice_id": self.invoice_id,
            "invoice_number": self.invoice.invoice_number if self.invoice else None,
            "customer_name": self.invoice.customer.name if (self.invoice and self.invoice.customer) else None,
            "currency": self.invoice.currency if self.invoice else "USD",
            "payment_mode": self.payment_mode,
            "transaction_reference": self.transaction_reference,
            "amount": float(self.amount),
            "payment_date": self.payment_date.isoformat(),
            "notes": self.notes,
            "created_at": self.created_at.isoformat()
        }

