import uuid
from datetime import datetime
from sqlalchemy import String, ForeignKey, DateTime, Float, Index, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database import db

class Expense(db.Model):
    __tablename__ = "expenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    expense_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=True)
    payment_mode: Mapped[str] = mapped_column(String(50), nullable=True)
    reference_number: Mapped[str] = mapped_column(String(100), nullable=True)
    vendor: Mapped[str] = mapped_column(String(100), nullable=True)
    tin: Mapped[str] = mapped_column(String(100), nullable=True)
    
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    amount_is: Mapped[str] = mapped_column(String(20), nullable=False, default="exclusive")
    tax_rate: Mapped[float] = mapped_column(Float, nullable=True)
    reverse_charge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)

    customer = relationship("Customer")
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Indexing tenant-level expenses for fast listing
    __table_args__ = (
        Index("idx_tenant_expense", "tenant_id", "id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "amount": self.amount,
            "expense_date": self.expense_date.isoformat(),
            "category": self.category,
            "description": self.description,
            "payment_mode": self.payment_mode,
            "reference_number": self.reference_number,
            "vendor": self.vendor,
            "tin": self.tin,
            "currency": self.currency,
            "amount_is": self.amount_is,
            "tax_rate": self.tax_rate,
            "reverse_charge": self.reverse_charge,
            "customer_id": self.customer_id,
            "customer_name": self.customer.display_name if self.customer else None,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }


class RecurringExpense(db.Model):
    __tablename__ = "recurring_expenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=True)
    payment_mode: Mapped[str] = mapped_column(String(50), nullable=True)
    vendor: Mapped[str] = mapped_column(String(100), nullable=True)
    tin: Mapped[str] = mapped_column(String(100), nullable=True)
    
    frequency: Mapped[str] = mapped_column(String(20), nullable=False) # weekly, monthly, yearly
    next_expense_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False) # active, paused, cancelled
    
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    amount_is: Mapped[str] = mapped_column(String(20), nullable=False, default="exclusive")
    tax_rate: Mapped[float] = mapped_column(Float, nullable=True)
    reverse_charge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)

    customer = relationship("Customer")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("idx_tenant_recurring_expense", "tenant_id", "id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "amount": self.amount,
            "category": self.category,
            "description": self.description,
            "payment_mode": self.payment_mode,
            "vendor": self.vendor,
            "tin": self.tin,
            "frequency": self.frequency,
            "next_expense_date": self.next_expense_date.isoformat(),
            "status": self.status,
            "currency": self.currency,
            "amount_is": self.amount_is,
            "tax_rate": self.tax_rate,
            "reverse_charge": self.reverse_charge,
            "customer_id": self.customer_id,
            "customer_name": self.customer.display_name if self.customer else None,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }
