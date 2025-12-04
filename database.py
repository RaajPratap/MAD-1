"""
Database management module for CareSync Healthcare System.
Provides connection pooling, initialization, and administrative functions.
"""

import sqlite3
from pathlib import Path
from flask import g
from contextlib import contextmanager


class DatabaseManager:
    """Manages database connections and operations."""

    def __init__(self, db_path="caresync.db"):
        """Initialize database manager with specified path."""
        self.db_path = db_path
        self.schema_file = Path(__file__).parent / "schema.sql"

    def establish_connection(self):
        """
        Create and configure a database connection.
        Uses Flask's application context for connection management.
        """
        if "_database_connection" not in g:
            g._database_connection = sqlite3.connect(
                self.db_path, detect_types=sqlite3.PARSE_DECLTYPES
            )
            # Enable Row factory for dictionary-like access
            g._database_connection.row_factory = sqlite3.Row
            # Enable foreign key constraints
            g._database_connection.execute("PRAGMA foreign_keys = ON")

        return g._database_connection

    def teardown_connection(self, exception=None):
        """
        Safely close database connection at end of request.

        Args:
            exception: Any exception that occurred during request handling
        """
        connection = g.pop("_database_connection", None)
        if connection is not None:
            try:
                connection.close()
            except Exception as e:
                print(f"Error closing database connection: {e}")

    def initialize_schema(self):
        """Execute schema file to create or update database tables."""
        if not self.schema_file.exists():
            raise FileNotFoundError(f"Schema file not found: {self.schema_file}")

        connection = self.establish_connection()

        with open(self.schema_file, "r") as schema:
            connection.executescript(schema.read())

        connection.commit()
        print(f"Database schema initialized from {self.schema_file}")

    def provision_default_administrator(self, hashed_password):
        """
        Create default administrator account if none exists.

        Args:
            hashed_password: Pre-hashed password for the admin account
        """
        connection = self.establish_connection()
        cursor = connection.cursor()

        # Check for existing administrator
        cursor.execute("SELECT id FROM users WHERE role = ? LIMIT 1", ("admin",))

        if cursor.fetchone():
            return  # Administrator already exists

        # Create default administrator account
        admin_credentials = {
            "name": "System Administrator",
            "email": "admin@caresync.system",
            "password_hash": hashed_password,
            "role": "admin",
        }

        cursor.execute(
            """
            INSERT INTO users (name, email, password_hash, role)
            VALUES (:name, :email, :password_hash, :role)
            """,
            admin_credentials,
        )

        connection.commit()
        print(f"Default administrator created: {admin_credentials['email']}")


# Module-level instance for backward compatibility
_db_manager = DatabaseManager()


def get_db():
    """Get current database connection (Flask-compatible function)."""
    return _db_manager.establish_connection()


def close_db(exception=None):
    """Close current database connection (Flask-compatible function)."""
    _db_manager.teardown_connection(exception)


def init_db():
    """Initialize database schema (Flask-compatible function)."""
    _db_manager.initialize_schema()


def default_admin(password_hash):
    """Create default admin account (Flask-compatible function)."""
    _db_manager.provision_default_administrator(password_hash)


@contextmanager
def get_db_cursor():
    """
    Context manager for database operations with automatic commit/rollback.

    Usage:
        with get_db_cursor() as cursor:
            cursor.execute("SELECT * FROM users")
            results = cursor.fetchall()
    """
    connection = get_db()
    cursor = connection.cursor()
    try:
        yield cursor
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
