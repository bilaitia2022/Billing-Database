from app.models.tenant import Tenant
from app.repositories.base import BaseRepository

class TenantRepository(BaseRepository):
    model = Tenant

    def get_by_name(self, name):
        return self.session.query(Tenant).filter_by(name=name).first()
