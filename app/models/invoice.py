import uuid
from datetime import datetime
from sqlalchemy import String, Numeric, DateTime, Index, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import db

class Invoice(db.Model):
    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    
    # Custom Invoice Number sequence (unique per tenant) e.g., INV-00001
    invoice_number: Mapped[str] = mapped_column(String(50), nullable=False)
    
    # Status: draft, sent, paid, overdue, void, canceled
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    
    issue_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    due_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    
    subtotal: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    tax_total: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    total: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    
    amount_paid: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    amount_due: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    pdf_path: Mapped[str] = mapped_column(String(255), nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    customer = relationship("Customer")
    items = relationship("InvoiceItem", back_populates="invoice", cascade="all, delete-orphan")
    payments = relationship("PaymentRecord", back_populates="invoice", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("tenant_id", "invoice_number", name="uq_tenant_invoice_number"),
        Index("idx_tenant_invoice", "tenant_id", "id"),
        Index("idx_tenant_customer_invoice", "tenant_id", "customer_id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "customer_id": self.customer_id,
            "invoice_number": self.invoice_number,
            "status": self.status,
            "issue_date": self.issue_date.isoformat(),
            "due_date": self.due_date.isoformat(),
            "subtotal": float(self.subtotal),
            "tax_total": float(self.tax_total),
            "total": float(self.total),
            "amount_paid": float(self.amount_paid),
            "amount_due": float(self.amount_due),
            "currency": self.currency,
            "pdf_path": self.pdf_path,
            "items": [item.to_dict() for item in self.items],
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }


class InvoiceItem(db.Model):
    __tablename__ = "invoice_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False)
    
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=True)
    
    quantity: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=1.00)
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    
    tax_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0.00)
    tax_amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    
    subtotal: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00) # quantity * unit_price
    total: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)    # subtotal + tax_amount

    invoice = relationship("Invoice", back_populates="items")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "invoice_id": self.invoice_id,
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
        Index("idx_tenant_invoice_item", "tenant_id", "invoice_id"),
    )
