import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Index, UniqueConstraint, ForeignKey, Boolean, Float, Text
from sqlalchemy.orm import Mapped, mapped_column
from app.database import db

class Customer(db.Model):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False)
    
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(120), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    
    # New Fields based on image
    customer_type: Mapped[str] = mapped_column(String(20), nullable=True, default="business") # business or individual
    
    # Primary contact details
    primary_contact_salutation: Mapped[str] = mapped_column(String(15), nullable=True)
    primary_contact_first_name: Mapped[str] = mapped_column(String(50), nullable=True)
    primary_contact_last_name: Mapped[str] = mapped_column(String(50), nullable=True)
    
    company_name: Mapped[str] = mapped_column(String(100), nullable=True)
    display_name: Mapped[str] = mapped_column(String(100), nullable=True)
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        if not self.display_name and self.name:
            self.display_name = self.name
        elif self.display_name and not self.name:
            self.name = self.display_name
    
    # Phone numbers
    phone_work_code: Mapped[str] = mapped_column(String(10), nullable=True)
    phone_work_number: Mapped[str] = mapped_column(String(30), nullable=True)
    phone_mobile_code: Mapped[str] = mapped_column(String(10), nullable=True)
    phone_mobile_number: Mapped[str] = mapped_column(String(30), nullable=True)
    
    language: Mapped[str] = mapped_column(String(30), nullable=True, default="English")
    
    # Other Details
    tax_rate: Mapped[float] = mapped_column(Float, nullable=True)
    company_id: Mapped[str] = mapped_column(String(50), nullable=True)
    payment_terms: Mapped[str] = mapped_column(String(50), nullable=True)
    enable_portal: Mapped[bool] = mapped_column(Boolean, nullable=True, default=False)
    documents: Mapped[str] = mapped_column(String(255), nullable=True)
    website_url: Mapped[str] = mapped_column(String(255), nullable=True)
    department: Mapped[str] = mapped_column(String(100), nullable=True)
    designation: Mapped[str] = mapped_column(String(100), nullable=True)
    x_url: Mapped[str] = mapped_column(String(255), nullable=True)
    skype: Mapped[str] = mapped_column(String(100), nullable=True)
    facebook_url: Mapped[str] = mapped_column(String(255), nullable=True)
    
    # Billing Address
    address_line1: Mapped[str] = mapped_column(String(255), nullable=True)
    address_line2: Mapped[str] = mapped_column(String(255), nullable=True)
    city: Mapped[str] = mapped_column(String(100), nullable=True)
    state: Mapped[str] = mapped_column(String(100), nullable=True)
    zip_code: Mapped[str] = mapped_column(String(20), nullable=True)
    country: Mapped[str] = mapped_column(String(100), nullable=True)
    
    # Shipping Address
    shipping_address_line1: Mapped[str] = mapped_column(String(255), nullable=True)
    shipping_address_line2: Mapped[str] = mapped_column(String(255), nullable=True)
    shipping_city: Mapped[str] = mapped_column(String(100), nullable=True)
    shipping_state: Mapped[str] = mapped_column(String(100), nullable=True)
    shipping_zip_code: Mapped[str] = mapped_column(String(20), nullable=True)
    shipping_country: Mapped[str] = mapped_column(String(100), nullable=True)
    
    # Remarks
    remarks: Mapped[str] = mapped_column(Text, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Indexes and constraints
    __table_args__ = (
        UniqueConstraint("tenant_id", "email", name="uq_tenant_customer_email"),
        Index("idx_tenant_customer", "tenant_id", "id"),
    )

    def to_dict(self):
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "name": self.name,
            "email": self.email,
            "currency": self.currency,
            "customer_type": self.customer_type,
            "primary_contact_salutation": self.primary_contact_salutation,
            "primary_contact_first_name": self.primary_contact_first_name,
            "primary_contact_last_name": self.primary_contact_last_name,
            "company_name": self.company_name,
            "display_name": self.display_name,
            "phone_work_code": self.phone_work_code,
            "phone_work_number": self.phone_work_number,
            "phone_mobile_code": self.phone_mobile_code,
            "phone_mobile_number": self.phone_mobile_number,
            "language": self.language,
            "tax_rate": self.tax_rate,
            "company_id": self.company_id,
            "payment_terms": self.payment_terms,
            "enable_portal": self.enable_portal,
            "documents": self.documents,
            "website_url": self.website_url,
            "department": self.department,
            "designation": self.designation,
            "x_url": self.x_url,
            "skype": self.skype,
            "facebook_url": self.facebook_url,
            "address": {
                "line1": self.address_line1,
                "line2": self.address_line2,
                "city": self.city,
                "state": self.state,
                "zip_code": self.zip_code,
                "country": self.country
            },
            "shipping_address": {
                "line1": self.shipping_address_line1,
                "line2": self.shipping_address_line2,
                "city": self.shipping_city,
                "state": self.shipping_state,
                "zip_code": self.shipping_zip_code,
                "country": self.shipping_country
            },
            "remarks": self.remarks,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }

