from flask import request, g
from app.exceptions import TenantRequiredException, NotFoundException
from app.models.tenant import Tenant
from app.database import db

def resolve_tenant_context():
    """Flask interceptor resolving, validating, and locking the active tenant scope."""
    # Exclude public or health check routes
    if not request.path.startswith("/api/v1/"):
        return

    # Exclude the public endpoint to bootstrap a new tenant
    if request.path == "/api/v1/tenants" and request.method == "POST":
        return

    # Exclude global database backup & restore endpoints
    if request.path in ["/api/v1/database/backup", "/api/v1/database/restore"]:
        return

    # Strategy 1: Custom HTTP Header
    tenant_id = request.headers.get("X-Tenant-ID")

    # Strategy 2: URL Query parameters
    if not tenant_id:
        tenant_id = request.args.get("tenant_id")

    # Strategy 3: Subdomain Resolution (e.g. tenant1.domain.local -> tenant1)
    if not tenant_id:
        host = request.host.split(":")[0]
        parts = host.split(".")
        if len(parts) > 2 and parts[0] != "www":
            tenant_id = parts[0]

    if not tenant_id:
        raise TenantRequiredException()

    # Verify tenant existence
    tenant = db.session.get(Tenant, tenant_id)
    if not tenant:
        raise NotFoundException(f"Tenant with ID '{tenant_id}' not found.")

    # Assign to Flask request-local storage
    g.tenant_id = tenant.id
    g.tenant = tenant
