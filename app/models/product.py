import uuid
from datetime import datetime
from sqlalchemy import String, Numeric, Boolean, JSON, Index, ForeignKey, UniqueConstraint, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from app.database import db

class Plan(db.Model):
    __tablename__ = "plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=True)
    
    # Billing parameters
    billing_frequency: Mapped[str] = mapped_column(String(20), nullable=False) # 'monthly', 'yearly'
    pricing_model: Mapped[str] = mapped_column(String(20), nullable=False)     # 'flat_fee', 'tiered', 'volume', 'metered'
    
    # Base/Flat price. If tiered/volume, this can serve as the platform base price (if any).
    price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    
    # Tiers configuration: JSON list of brackets
    # e.g., [{"up_to": 10, "price": 15.00}, {"up_to": 50, "price": 12.00}, {"up_to": null, "price": 10.00}]
    tiers: Mapped[dict] = mapped_column(JSON, nullable=True)
    
    # Optional plan tax override. If null, falls back to tenant default.
    tax_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=True)
    
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_tenant_plan_code"),
        Index("idx_tenant_plan", "tenant_id", "id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "code": self.code,
            "description": self.description,
            "billing_frequency": self.billing_frequency,
            "pricing_model": self.pricing_model,
            "price": float(self.price),
            "tiers": self.tiers,
            "tax_rate": float(self.tax_rate) if self.tax_rate is not None else None,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }


class AddOn(db.Model):
    __tablename__ = "add_ons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=True)
    
    pricing_model: Mapped[str] = mapped_column(String(20), nullable=False) # 'flat_fee', 'metered'
    price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    tax_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=True)
    
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("tenant_id", "code", name="uq_tenant_addon_code"),
        Index("idx_tenant_addon", "tenant_id", "id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "code": self.code,
            "description": self.description,
            "pricing_model": self.pricing_model,
            "price": float(self.price),
            "tax_rate": float(self.tax_rate) if self.tax_rate is not None else None,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }


class Item(db.Model):
    __tablename__ = "items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    item_type: Mapped[str] = mapped_column(String(20), nullable=False) # 'goods', 'services'
    selling_price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False, default=0.00)
    description: Mapped[str] = mapped_column(String(255), nullable=True)
    
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("idx_tenant_item", "tenant_id", "id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "item_type": self.item_type,
            "selling_price": float(self.selling_price),
            "description": self.description,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }
