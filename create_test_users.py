#!/usr/bin/env python3
"""
Test User Creation Script for CareSync Healthcare System
Creates different types of test users with sample data
"""

import sqlite3
import uuid
import bcrypt
from pathlib import Path

# Database configuration
DB_PATH = Path(__file__).parent / "caresync.db"


def hash_password(password):
    """Hash a password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def get_connection():
    """Establish database connection."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_user(conn, name, email, password, role):
    """
    Create a user in the database.

    Args:
        conn: Database connection
        name: User's full name
        email: User's email address
        password: Plain text password (will be hashed)
        role: User role (admin/doctor/patient)

    Returns:
        User ID of the created user
    """
    cursor = conn.cursor()

    # Check if user already exists
    cursor.execute("SELECT id FROM users WHERE email = ?", (email,))
    existing_user = cursor.fetchone()

    if existing_user:
        print(f"  ⚠️  User already exists: {email}")
        return existing_user[0]

    # Create user
    password_hash = hash_password(password)
    public_id = str(uuid.uuid4())

    cursor.execute(
        """
        INSERT INTO users (public_id, name, email, password_hash, role, status)
        VALUES (?, ?, ?, ?, ?, 'active')
        """,
        (public_id, name, email, password_hash, role),
    )

    user_id = cursor.lastrowid
    conn.commit()

    print(f"  ✓ Created {role}: {email} (password: {password})")
    return user_id


def create_patient_profile(conn, user_id, phone, address):
    """Create a patient profile."""
    cursor = conn.cursor()

    # Check if profile already exists
    cursor.execute("SELECT id FROM patients WHERE user_id = ?", (user_id,))
    if cursor.fetchone():
        print(f"    Patient profile already exists for user_id: {user_id}")
        return

    cursor.execute(
        """
        INSERT INTO patients (user_id, phone, address)
        VALUES (?, ?, ?)
        """,
        (user_id, phone, address),
    )
    conn.commit()
    print(f"    Added patient profile")


def create_doctor_profile(conn, user_id, specialization, bio, availability_info):
    """Create a doctor profile."""
    cursor = conn.cursor()

    # Check if profile already exists
    cursor.execute("SELECT id FROM doctors WHERE user_id = ?", (user_id,))
    if cursor.fetchone():
        print(f"    Doctor profile already exists for user_id: {user_id}")
        return

    cursor.execute(
        """
        INSERT INTO doctors (user_id, specialization, bio, availability_info)
        VALUES (?, ?, ?, ?)
        """,
        (user_id, specialization, bio, availability_info),
    )
    conn.commit()
    print(f"    Added doctor profile: {specialization}")


def create_admin_users(conn):
    """Create admin test users."""
    print("\n📋 Creating Admin Users...")

    admins = [
        {
            "name": "Second Administrator",
            "email": "admin@caresync.com",
            "password": "admin123",
        },
    ]

    for admin in admins:
        create_user(conn, admin["name"], admin["email"], admin["password"], "admin")


def create_doctor_users(conn):
    """Create doctor test users with profiles."""
    print("\n🩺 Creating Doctor Users...")

    doctors = [
        {
            "name": "Dr. Strange",
            "email": "strange@caresync.com",
            "password": "doctor123",
            "specialization": "Cardiology",
            "bio": "Board-certified cardiologist with 15 years of experience. Specializes in heart disease prevention and treatment.",
            "availability_info": "Monday-Friday, 9:00 AM - 5:00 PM",
        },
        {
            "name": "Dr. Bhati",
            "email": "bhati@caresync.com",
            "password": "doctor456",
            "specialization": "Pediatrics",
            "bio": "Experienced pediatrician dedicated to providing comprehensive care for children from infancy through adolescence.",
            "availability_info": "Monday-Saturday, 8:00 AM - 4:00 PM",
        },
        {
            "name": "Dr. Suraj Singh",
            "email": "suraj@caresync.com",
            "password": "doctor123",
            "specialization": "Orthopedics",
            "bio": "Orthopedic surgeon specializing in sports injuries and joint replacement surgeries.",
            "availability_info": "Tuesday-Friday, 10:00 AM - 6:00 PM",
        },
        {
            "name": "Dr. Anushka Sharma",
            "email": "emily.rodriguez@caresync.com",
            "password": "doctor123",
            "specialization": "Dermatology",
            "bio": "Dermatologist with expertise in skin cancer detection, cosmetic procedures, and treatment of chronic skin conditions.",
            "availability_info": "Monday-Thursday, 9:00 AM - 5:00 PM",
        },
        {
            "name": "Dr. Bandana Seth",
            "email": "bandana.caresync.com",
            "password": "doctor123",
            "specialization": "General Practice",
            "bio": "Family medicine physician providing comprehensive primary care for patients of all ages.",
            "availability_info": "Monday-Friday, 8:00 AM - 6:00 PM",
        },
    ]

    for doctor in doctors:
        user_id = create_user(
            conn, doctor["name"], doctor["email"], doctor["password"], "doctor"
        )
        create_doctor_profile(
            conn,
            user_id,
            doctor["specialization"],
            doctor["bio"],
            doctor["availability_info"],
        )


def create_patient_users(conn):
    """Create patient test users with profiles."""
    print("\n👤 Creating Patient Users...")

    patients = [
        {
            "name": "Raj",
            "email": "alice.brown@example.com",
            "password": "patient123",
            "phone": "+1-555-0101",
            "address": "123 Main Street, Springfield, IL 62701",
        },
        {
            "name": "Sharma",
            "email": "bob.davis@example.com",
            "password": "patient123",
            "phone": "+1-555-0102",
            "address": "456 Oak Avenue, Chicago, IL 60601",
        },
        {
            "name": "Syndya",
            "email": "carol.martinez@example.com",
            "password": "patient123",
            "phone": "+1-555-0103",
            "address": "789 Pine Road, Naperville, IL 60540",
        },
    ]

    for patient in patients:
        user_id = create_user(
            conn, patient["name"], patient["email"], patient["password"], "patient"
        )
        create_patient_profile(conn, user_id, patient["phone"], patient["address"])


def print_summary(conn):
    """Print summary of created users."""
    cursor = conn.cursor()

    print("\n" + "=" * 60)
    print("📊 TEST USERS SUMMARY")
    print("=" * 60)

    # Count users by role
    cursor.execute("""
        SELECT role, COUNT(*) as count 
        FROM users 
        WHERE status = 'active'
        GROUP BY role
        ORDER BY role
    """)

    results = cursor.fetchall()

    for row in results:
        print(f"{row[0].capitalize()}: {row[1]} users")

    print("\n" + "=" * 60)
    print("LOGIN CREDENTIALS")
    print("=" * 60)

    print("\nADMIN ACCOUNTS:")
    cursor.execute("SELECT name, email FROM users WHERE role = 'admin' ORDER BY email")
    for row in cursor.fetchall():
        print(f"  • {row[0]}: {row[1]}")
        # Extract password from the creation (for demo purposes)
        if "admin@caresync.com" in row[1]:
            print(f"    Password: admin123")

    print("\nDOCTOR ACCOUNTS:")
    cursor.execute("""
        SELECT u.name, u.email, d.specialization 
        FROM users u
        JOIN doctors d ON u.id = d.user_id
        WHERE u.role = 'doctor'
        ORDER BY u.email
    """)
    for row in cursor.fetchall():
        print(f"  • {row[0]} ({row[2]}): {row[1]}")
        # Simple password pattern for display
        if "john.smith" in row[1]:
            print(f"    Password: doctor123")
        elif "sarah.johnson" in row[1]:
            print(f"    Password: doctor123")
        elif "michael.chen" in row[1]:
            print(f"    Password: doctor123")
        elif "emily.rodriguez" in row[1]:
            print(f"    Password: doctor123")
        elif "david.wilson" in row[1]:
            print(f"    Password: doctor123")

    print("\nPATIENT ACCOUNTS:")
    cursor.execute("""
        SELECT u.name, u.email, p.phone 
        FROM users u
        JOIN patients p ON u.id = p.user_id
        WHERE u.role = 'patient'
        ORDER BY u.email
        LIMIT 5
    """)
    for row in cursor.fetchall():
        print(f"  • {row[0]}: {row[1]}")

    print(
        f"\n  ... and more patient accounts (use password: patient123, patient456, etc.)"
    )

    print("\n" + "=" * 60)
    print("✅ All test users created successfully!")
    print("=" * 60 + "\n")


def main():
    """Main function to create all test users."""
    print("\n" + "=" * 60)
    print("CareSync Test User Creation Script")
    print("=" * 60)

    if not DB_PATH.exists():
        print(f"\n❌ Error: Database not found at {DB_PATH}")
        print("Please run the application first to initialize the database.")
        return

    try:
        conn = get_connection()

        # Create different types of users
        create_admin_users(conn)
        create_doctor_users(conn)
        create_patient_users(conn)

        # Print summary
        print_summary(conn)

        conn.close()

    except Exception as e:
        print(f"\n❌ Error creating test users: {e}")
        import traceback

        traceback.print_exc()


if __name__ == "__main__":
    main()
