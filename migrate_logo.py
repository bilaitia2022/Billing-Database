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
        
        # Check existing columns in tenants
        cursor.execute("PRAGMA table_info(tenants);")
        columns = [col[1] for col in cursor.fetchall()]
        print("Existing columns in tenants table:", columns)
        
        # Add columns if they do not exist
        new_cols = [
            ("logo", "VARCHAR"),
            ("email", "VARCHAR(100)"),
            ("phone", "VARCHAR(50)"),
            ("website", "VARCHAR(100)"),
            ("address", "VARCHAR(255)")
        ]
        
        for col_name, col_type in new_cols:
            if col_name not in columns:
                print(f"Adding column '{col_name}' to tenants...")
                try:
                    cursor.execute(f"ALTER TABLE tenants ADD COLUMN {col_name} {col_type};")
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

