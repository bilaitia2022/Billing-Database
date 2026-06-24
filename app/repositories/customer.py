from app.models.customer import Customer
from app.repositories.base import BaseRepository

class CustomerRepository(BaseRepository):
    model = Customer

    def get_by_email(self, email):
        entity = self.session.query(Customer).filter_by(
            tenant_id=self.tenant_id, 
            email=email
        ).first()
        return self._verify_tenant(entity)

    def list_by_tenant(self):
        return self.list_all()
