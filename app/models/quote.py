import uuid
from datetime import datetime
from sqlalchemy import String, Numeric, DateTime, Index, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import db

class Quote(db.Model):
    __tablename__ = "quotes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False)
    
    # Custom Quote Number sequence (unique per tenant) e.g., QT-00001
    quote_number: Mapped[str] = mapped_column(String(50), nullable=False)
    
    # Status: draft, sent, accepted, rejected, expired, converted
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    description: Mapped[str] = mapped_column(String(255), nullable=True)
    notes: Mapped[str] = mapped_column(String(1000), nullable=True)
    terms: Mapped[str] = mapped_column(String(1000), nullable=True)
    payment_terms: Mapped[str] = mapped_column(String(50), nullable=True)
    
    issue_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    valid_until: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    
    subtotal: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    tax_total: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    total: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    
    # Track conversion to invoice
    converted_invoice_id: Mapped[str] = mapped_column(String(36), ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    customer = relationship("Customer")
    converted_invoice = relationship("Invoice")
    items = relationship("QuoteItem", back_populates="quote", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("tenant_id", "quote_number", name="uq_tenant_quote_number"),
        Index("idx_tenant_quote", "tenant_id", "id"),
        Index("idx_tenant_customer_quote", "tenant_id", "customer_id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "customer_id": self.customer_id,
            "quote_number": self.quote_number,
            "status": self.status,
            "description": self.description,
            "notes": self.notes,
            "terms": self.terms,
            "payment_terms": self.payment_terms,
            "issue_date": self.issue_date.isoformat(),
            "valid_until": self.valid_until.isoformat(),
            "subtotal": float(self.subtotal),
            "tax_total": float(self.tax_total),
            "total": float(self.total),
            "currency": self.currency,
            "converted_invoice_id": self.converted_invoice_id,
            "items": [item.to_dict() for item in self.items],
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }


class QuoteItem(db.Model):
    __tablename__ = "quote_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    quote_id: Mapped[str] = mapped_column(String(36), ForeignKey("quotes.id", ondelete="CASCADE"), nullable=False)
    
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=True)
    
    quantity: Mapped[float] = mapped_column(Numeric(12, 4), nullable=False, default=1.00)
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    
    tax_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0.00)
    tax_amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    
    subtotal: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00) # quantity * unit_price
    total: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)    # subtotal + tax_amount

    quote = relationship("Quote", back_populates="items")

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "quote_id": self.quote_id,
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
        Index("idx_tenant_quote_item", "tenant_id", "quote_id"),
    )
