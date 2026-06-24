from app.models.quote import Quote, QuoteItem
from app.repositories.base import BaseRepository

class QuoteRepository(BaseRepository):
    model = Quote

    def list_by_customer(self, customer_id):
        return self.session.query(Quote).filter_by(
            tenant_id=self.tenant_id, 
            customer_id=customer_id
        ).all()

    def get_next_quote_number(self):
        """Generates the next sequential quote number for this specific tenant (e.g., QT-00001)."""
        count = self.session.query(Quote).filter_by(tenant_id=self.tenant_id).count()
        next_seq = count + 1
        return f"QT-{next_seq:05d}"

    def add_item(self, quote_item):
        if quote_item.tenant_id != self.tenant_id:
            quote_item.tenant_id = self.tenant_id
        self.session.add(quote_item)
        return quote_item
