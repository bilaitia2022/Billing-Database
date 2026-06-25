import os
from dotenv import load_dotenv
load_dotenv()

from app import create_app
from app.database import db

app = create_app(os.environ.get("FLASK_ENV", "development"))

# Ensure SQLite database tables are bootstrapped automatically in local development.
with app.app_context():
    db.create_all()
    
    # Simple dynamic migration to add 'tin' column to existing databases if missing
    from sqlalchemy import text
    for table in ["expenses", "recurring_expenses"]:
        try:
            db.session.execute(text(f"SELECT tin FROM {table} LIMIT 1"))
        except Exception:
            db.session.rollback()
            try:
                db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN tin VARCHAR(100)"))
                db.session.commit()
                print(f"Added 'tin' column to '{table}' table.", flush=True)
            except Exception as migrate_err:
                print(f"Failed to add 'tin' column to '{table}' table: {migrate_err}", flush=True)

if __name__ == "__main__":
    # Standard development server port 5001
    app.run(host="0.0.0.0", port=5001, debug=True, use_reloader=False)
