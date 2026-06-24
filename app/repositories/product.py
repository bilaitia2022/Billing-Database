from app.models.product import Plan, AddOn, Item
from app.repositories.base import BaseRepository

class PlanRepository(BaseRepository):
    model = Plan

    def get_by_code(self, code):
        entity = self.session.query(Plan).filter_by(
            tenant_id=self.tenant_id, 
            code=code
        ).first()
        return self._verify_tenant(entity)

    def list_active(self):
        return self.session.query(Plan).filter_by(
            tenant_id=self.tenant_id, 
            is_active=True
        ).all()


class AddOnRepository(BaseRepository):
    model = AddOn

    def get_by_code(self, code):
        entity = self.session.query(AddOn).filter_by(
            tenant_id=self.tenant_id, 
            code=code
        ).first()
        return self._verify_tenant(entity)

    def list_active(self):
        return self.session.query(AddOn).filter_by(
            tenant_id=self.tenant_id, 
            is_active=True
        ).all()


class ItemRepository(BaseRepository):
    model = Item
