from app.exceptions import TenantAccessViolation

class BaseRepository:
    model = None

    def __init__(self, session, tenant_id=None):
        self.session = session
        self.tenant_id = tenant_id

    def _verify_tenant(self, entity):
        if entity is None:
            return None
        # Verify tenant scope if the model has a tenant_id attribute
        if hasattr(entity, 'tenant_id') and self.tenant_id is not None:
            if entity.tenant_id != self.tenant_id:
                raise TenantAccessViolation(
                    f"Access Denied: Attempted to operate on data belonging to tenant '{entity.tenant_id}' "
                    f"under active context of tenant '{self.tenant_id}'."
                )
        return entity

    def get_by_id(self, entity_id):
        if not self.model:
            raise NotImplementedError("Repository must define a model class.")
        entity = self.session.query(self.model).filter_by(id=entity_id).first()
        return self._verify_tenant(entity)

    def list_all(self):
        if not self.model:
            raise NotImplementedError("Repository must define a model class.")
        
        query = self.session.query(self.model)
        if hasattr(self.model, 'tenant_id') and self.tenant_id is not None:
            query = query.filter_by(tenant_id=self.tenant_id)
        return query.all()

    def add(self, entity):
        if hasattr(entity, 'tenant_id') and self.tenant_id is not None:
            entity.tenant_id = self.tenant_id
        self.session.add(entity)
        return entity

    def delete(self, entity):
        self._verify_tenant(entity)
        self.session.delete(entity)

    def save(self):
        self.session.commit()
