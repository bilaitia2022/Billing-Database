import uuid
from datetime import datetime
from sqlalchemy import String, Numeric, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from app.database import db

class Tenant(db.Model):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    base_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    
    # Custom localized default tax rate (e.g., GST at 10%, VAT at 20%)
    tax_name: Mapped[str] = mapped_column(String(20), nullable=False, default="VAT")
    tax_rate: Mapped[float] = mapped_column(Numeric(5, 2), nullable=False, default=0.00)
    
    logo: Mapped[str] = mapped_column(String, nullable=True)
    email: Mapped[str] = mapped_column(String(100), nullable=True)
    phone: Mapped[str] = mapped_column(String(50), nullable=True)
    website: Mapped[str] = mapped_column(String(100), nullable=True)
    address: Mapped[str] = mapped_column(String(255), nullable=True)
    
    # PDF templates and styling config
    pdf_template: Mapped[str] = mapped_column(String(50), nullable=True, default="modern_dark")
    pdf_primary_color: Mapped[str] = mapped_column(String(7), nullable=True, default="#f59e0b")
    pdf_font_family: Mapped[str] = mapped_column(String(50), nullable=True, default="Inter")
    pdf_custom_notes: Mapped[str] = mapped_column(String(255), nullable=True, default="")
    pdf_templates_json: Mapped[str] = mapped_column(String, nullable=True)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def get_pdf_settings(self):
        import json
        defaults = {
            "quote": {
                "template": self.pdf_template or "modern_dark",
                "primary_color": self.pdf_primary_color or "#f59e0b",
                "font_family": self.pdf_font_family or "Inter",
                "custom_notes": self.pdf_custom_notes or "",
                "terms": ""
            },
            "invoice": {
                "template": self.pdf_template or "modern_dark",
                "primary_color": self.pdf_primary_color or "#f59e0b",
                "font_family": self.pdf_font_family or "Inter",
                "custom_notes": self.pdf_custom_notes or "",
                "terms": ""
            },
            "credit_note": {
                "template": self.pdf_template or "modern_dark",
                "primary_color": self.pdf_primary_color or "#f59e0b",
                "font_family": self.pdf_font_family or "Inter",
                "custom_notes": self.pdf_custom_notes or "",
                "terms": ""
            },
            "payment_receipt": {
                "template": self.pdf_template or "modern_dark",
                "primary_color": self.pdf_primary_color or "#f59e0b",
                "font_family": self.pdf_font_family or "Inter",
                "custom_notes": self.pdf_custom_notes or "",
                "terms": ""
            },
            "customer_statement": {
                "template": self.pdf_template or "modern_dark",
                "primary_color": self.pdf_primary_color or "#f59e0b",
                "font_family": self.pdf_font_family or "Inter",
                "custom_notes": self.pdf_custom_notes or "",
                "terms": ""
            }
        }
        try:
            saved = json.loads(self.pdf_templates_json) if self.pdf_templates_json else {}
        except Exception:
            saved = {}
        for k, v in defaults.items():
            if k in saved:
                for field in ["template", "primary_color", "font_family", "custom_notes", "terms"]:
                    if field in saved[k]:
                        v[field] = saved[k][field]
        return defaults

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "base_currency": self.base_currency,
            "tax_name": self.tax_name,
            "tax_rate": float(self.tax_rate),
            "logo": self.logo,
            "email": self.email,
            "phone": self.phone,
            "website": self.website,
            "address": self.address,
            "pdf_template": self.pdf_template or "modern_dark",
            "pdf_primary_color": self.pdf_primary_color or "#f59e0b",
            "pdf_font_family": self.pdf_font_family or "Inter",
            "pdf_custom_notes": self.pdf_custom_notes or "",
            "pdf_templates_json": self.get_pdf_settings(),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }
