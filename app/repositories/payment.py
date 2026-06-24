from app.models.payment import PaymentRecord
from app.repositories.base import BaseRepository

class PaymentRecordRepository(BaseRepository):
    model = PaymentRecord

    def list_by_invoice(self, invoice_id):
        return self.session.query(PaymentRecord).filter_by(
            tenant_id=self.tenant_id,
            invoice_id=invoice_id
        ).all()
