import uuid
from datetime import datetime
from sqlalchemy import String, Numeric, DateTime, Index, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import db

class CreditNote(db.Model):
    __tablename__ = "credit_notes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True)
    
    # Custom Credit Note Number sequence (unique per tenant) e.g., CN-00001
    credit_note_number: Mapped[str] = mapped_column(String(50), nullable=False)
    
    # Status: draft, issued, void
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    
    issue_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    
    subtotal: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    tax_total: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    total: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    
    # Reason for issuing credit note: return, refund, correction, other
    reason: Mapped[str] = mapped_column(String(50), nullable=False, default="correction")
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    customer = relationship("Customer")
    invoice = relationship("Invoice")
    items = relationship("CreditNoteItem", back_populates="credit_note", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("tenant_id", "credit_note_number", name="uq_tenant_credit_note_number"),
        Index("idx_tenant_credit_note", "tenant_id", "id"),
        Index("idx_tenant_customer_credit_note", "tenant_id", "customer_id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "customer_id": self.customer_id,
            "invoice_id": self.invoice_id,
            "credit_note_number": self.credit_note_number,
            "status": self.status,
            "issue_date": self.issue_date.isoformat(),
            "subtotal": float(self.subtotal),
            "tax_total": float(self.tax_total),
            "total": float(self.total),
            "currency": self.currency,
            "reason": self.reason,
            "items": [item.to_dict() for item in self.items],
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }


class CreditNoteItem(db.Model):
    __tablename__ = "credit_note_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    credit_note_id: Mapped[str] = mapped_column(String(36), ForeignKey("credit_notes.id", ondelete="CASCADE"), nullable=False)
    
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=True)
    
    quantity: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=1.00)
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    
    tax_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0.00)
    tax_amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    
    subtotal: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00) # quantity * unit_price
    total: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)    # subtotal + tax_amount

    credit_note = relationship("CreditNote", back_populates="items")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "credit_note_id": self.credit_note_id,
            "name": self.name,
            "description": self.description,
            "quantity": float(self.quantity),
            "unit_price": float(self.unit_price),
            "tax_rate": float(self.tax_rate),
            "tax_amount": float(self.tax_amount),
            "subtotal": float(self.subtotal),
            "total": float(self.total)
        }
    
    __table_args__ = (
        Index("idx_tenant_credit_note_item", "tenant_id", "credit_note_id"),
    )
