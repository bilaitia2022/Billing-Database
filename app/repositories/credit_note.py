from app.models.credit_note import CreditNote, CreditNoteItem
from app.repositories.base import BaseRepository

class CreditNoteRepository(BaseRepository):
    model = CreditNote

    def list_by_customer(self, customer_id):
        return self.session.query(CreditNote).filter_by(
            tenant_id=self.tenant_id, 
            customer_id=customer_id
        ).all()

    def list_by_invoice(self, invoice_id):
        return self.session.query(CreditNote).filter_by(
            tenant_id=self.tenant_id, 
            invoice_id=invoice_id
        ).all()

    def get_next_credit_note_number(self):
        """Generates the next sequential credit note number for this specific tenant (e.g., CN-00001)."""
        count = self.session.query(CreditNote).filter_by(tenant_id=self.tenant_id).count()
        next_seq = count + 1
        return f"CN-{next_seq:05d}"

    def add_item(self, credit_note_item):
        if credit_note_item.tenant_id != self.tenant_id:
            credit_note_item.tenant_id = self.tenant_id
        self.session.add(credit_note_item)
        return credit_note_item
