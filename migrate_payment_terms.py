import sqlite3
import os

db_paths = [
    "/Volumes/BARRY EXT SSD/Cursor_Projects/SAAS BIlling_Invoice /billing.db",
    "/tmp/saas_billing.db"
]

for db_path in db_paths:
    if os.path.exists(db_path):
        print(f"Connecting to sqlite database at {db_path}...")
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Check existing columns in quotes
        cursor.execute("PRAGMA table_info(quotes);")
        columns = [col[1] for col in cursor.fetchall()]
        print("Existing columns in quotes table:", columns)
        
        # Add column if it does not exist
        col_name = "payment_terms"
        col_type = "VARCHAR(50)"
        
        if col_name not in columns:
            print(f"Adding column '{col_name}' to quotes...")
            try:
                cursor.execute(f"ALTER TABLE quotes ADD COLUMN {col_name} {col_type};")
                print(f"Column '{col_name}' added successfully.")
            except Exception as e:
                print(f"Error adding column '{col_name}':", e)
        else:
            print(f"Column '{col_name}' already exists.")
            
        conn.commit()
        conn.close()
        print(f"Migration complete for {db_path}!")
    else:
        print(f"Database not found at {db_path}.")
