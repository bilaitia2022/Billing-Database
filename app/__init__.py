import os
from flask import Flask, jsonify
from app.config import config_by_name
from app.database import db
from app.blueprints import api_bp, resolve_tenant_context
from app.exceptions import BillingSystemException
# Import models to ensure they are registered with the SQLAlchemy metadata
import app.models

def create_app(config_name=None):
    if not config_name:
        config_name = os.environ.get("FLASK_ENV", "development")

    app = Flask(__name__)
    app.config.from_object(config_by_name[config_name])

    # Init database
    db.init_app(app)

    # Register tenant validation context middleware hook
    app.before_request(resolve_tenant_context)

    # Register Blueprints
    app.register_blueprint(api_bp, url_prefix="/api/v1")

    # --- Global Exception Interceptors (Data Isolation/Error Security) ---
    @app.errorhandler(BillingSystemException)
    def handle_billing_system_exception(e):
        """Domain-specific error formatting."""
        response = jsonify({
            "status": "error",
            "error_type": e.__class__.__name__,
            "message": e.message
        })
        response.status_code = e.status_code
        return response

    @app.errorhandler(Exception)
    def handle_generic_system_exception(e):
        """Global safety net preventing raw stack traces/SQL queries from leaking to external clients."""
        from werkzeug.exceptions import HTTPException
        
        # If it is a standard Werkzeug HTTP Exception (e.g. 404, 405), preserve its status code and message.
        if isinstance(e, HTTPException):
            return jsonify({
                "status": "error",
                "error_type": e.__class__.__name__,
                "message": e.description
            }), e.code

        # Print internally for local diagnostics
        print(f"[CRITICAL ERROR] Generic exception caught: {str(e)}", flush=True)
        
        response = jsonify({
            "status": "error",
            "error_type": "InternalServerError",
            "message": "An unexpected server-side error occurred. Diagnostic details have been logged."
        })
        response.status_code = 500
        return response

    from flask import render_template

    # Root route for landing dashboard page
    @app.route("/")
    def index_page():
        return render_template("index.html")

    # Simple health check endpoint
    @app.route("/health")
    def health_check():
        return jsonify({"status": "healthy", "service": "multi-tenant-billing-invoicing"}), 200

    return app
