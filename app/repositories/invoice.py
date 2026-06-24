from app.models.invoice import Invoice, InvoiceItem
from app.repositories.base import BaseRepository

class InvoiceRepository(BaseRepository):
    model = Invoice

    def list_by_customer(self, customer_id):
        return self.session.query(Invoice).filter_by(
            tenant_id=self.tenant_id, 
            customer_id=customer_id
        ).all()

    def list_by_status(self, status):
        return self.session.query(Invoice).filter_by(
            tenant_id=self.tenant_id, 
            status=status
        ).all()

    def get_next_invoice_number(self):
        """Generates the next sequential invoice number for this specific tenant (e.g., INV-00005)."""
        count = self.session.query(Invoice).filter_by(tenant_id=self.tenant_id).count()
        next_seq = count + 1
        return f"INV-{next_seq:05d}"

    def add_item(self, invoice_item):
        if invoice_item.tenant_id != self.tenant_id:
            invoice_item.tenant_id = self.tenant_id
        self.session.add(invoice_item)
        return invoice_item
