class BillingSystemException(Exception):
    """Base exception for all domain-specific errors in the billing system."""
    status_code = 400

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.message = message
        if status_code is not None:
            self.status_code = status_code

class TenantAccessViolation(BillingSystemException):
    """Raised when an attempt is made to access resources of another tenant."""
    def __init__(self, message="Access denied: Cross-tenant data isolation violation"):
        super().__init__(message, status_code=403)

class TenantRequiredException(BillingSystemException):
    """Raised when tenant context is missing from the request."""
    def __init__(self, message="Tenant context required (X-Tenant-ID header or parameter missing)"):
        super().__init__(message, status_code=401)

class NotFoundException(BillingSystemException):
    """Raised when a requested resource is not found."""
    def __init__(self, message="Resource not found"):
        super().__init__(message, status_code=404)

class ValidationException(BillingSystemException):
    """Raised when input validation fails."""
    def __init__(self, message="Input validation failed"):
        super().__init__(message, status_code=400)

class SubscriptionException(BillingSystemException):
    """Raised when subscription state transitions fail."""
    def __init__(self, message):
        super().__init__(message, status_code=422)

class PricingCalculationException(BillingSystemException):
    """Raised when pricing parameters or billing model logic is invalid."""
    def __init__(self, message):
        super().__init__(message, status_code=400)
