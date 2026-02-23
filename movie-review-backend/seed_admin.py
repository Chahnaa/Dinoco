import os
import mysql.connector
from werkzeug.security import generate_password_hash
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "db"),
    "user": os.getenv("DB_USER", "movieuser"),
    "password": os.getenv("DB_PASSWORD", "StrongPassword!"),
    "database": os.getenv("DB_NAME", "movie_review_db"),
}

ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "chahnaasumeet@gmail.com")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin123!")
ADMIN_NAME = os.getenv("ADMIN_NAME", "Admin")


def main():
    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor(dictionary=True)

    cursor.execute("SELECT user_id FROM users WHERE email=%s", (ADMIN_EMAIL,))
    existing = cursor.fetchone()

    hashed = generate_password_hash(ADMIN_PASSWORD)

    if existing:
        cursor.execute(
            "UPDATE users SET role='admin', password=%s, name=%s WHERE email=%s",
            (hashed, ADMIN_NAME, ADMIN_EMAIL),
        )
        print(f"Updated admin user: {ADMIN_EMAIL}")
    else:
        cursor.execute(
            "INSERT INTO users (name, email, password, role) VALUES (%s, %s, %s, 'admin')",
            (ADMIN_NAME, ADMIN_EMAIL, hashed),
        )
        print(f"Created admin user: {ADMIN_EMAIL}")

    conn.commit()
    conn.close()

    print("Admin credentials:")
    print(f"  Email: {ADMIN_EMAIL}")
    print(f"  Password: {ADMIN_PASSWORD}")


if __name__ == "__main__":
    main()
