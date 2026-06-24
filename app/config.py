import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-12345")
    
    # DB Selection: SQLite by default for easy local testing, Postgres if environment variable set.
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL", 
        f"sqlite:///{BASE_DIR / 'billing.db'}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    
    # Storage for generated HTML invoices
    INVOICE_STORAGE_DIR = os.environ.get(
        "INVOICE_STORAGE_DIR",
        str(BASE_DIR / "storage" / "invoices")
    )

class DevelopmentConfig(Config):
    DEBUG = True

class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    INVOICE_STORAGE_DIR = "/tmp/billing_tests/invoices"

class ProductionConfig(Config):
    DEBUG = False

config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig
}
