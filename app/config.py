import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from a .env file if it exists
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-key-12345")
    
    # DB Selection: SQLite by default, Postgres/Supabase if environment variable is set.
    _raw_db_url = os.environ.get("SUPABASE_DB_URL") or os.environ.get("DATABASE_URL")
    if _raw_db_url:
        # SQLAlchemy 1.4+ deprecated the 'postgres://' prefix in favor of 'postgresql://'
        if _raw_db_url.startswith("postgres://"):
            SQLALCHEMY_DATABASE_URI = _raw_db_url.replace("postgres://", "postgresql://", 1)
        else:
            SQLALCHEMY_DATABASE_URI = _raw_db_url
    else:
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{BASE_DIR / 'billing.db'}"

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Connection engine options to manage connection pooling and timeouts robustly (critical for cloud DBs)
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }

    # Enable SSL if connecting to a remote cloud Postgres (e.g. Supabase)
    if SQLALCHEMY_DATABASE_URI.startswith("postgresql"):
        _is_local_db = (
            "localhost" in SQLALCHEMY_DATABASE_URI 
            or "127.0.0.1" in SQLALCHEMY_DATABASE_URI 
            or "@db:" in SQLALCHEMY_DATABASE_URI
        )
        if not _is_local_db:
            SQLALCHEMY_ENGINE_OPTIONS["connect_args"] = {"sslmode": "require"}
    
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
    SQLALCHEMY_ENGINE_OPTIONS = {}

class ProductionConfig(Config):
    DEBUG = False

config_by_name = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig
}
