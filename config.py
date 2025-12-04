"""
Application configuration module for CareSync Healthcare Management System.
Handles environment-specific settings and security configurations.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Establish project root directory
PROJECT_ROOT = Path(__file__).parent.absolute()
ENVIRONMENT_FILE = PROJECT_ROOT / ".env"

# Load environment variables from .env file if it exists
if ENVIRONMENT_FILE.exists():
    load_dotenv(str(ENVIRONMENT_FILE))


class BaseConfiguration:
    """Base configuration with common settings across all environments."""

    # Security settings
    SECRET_KEY = os.getenv("FLASK_SECRET_KEY")

    # Session configuration
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = 3600  # 1 hour

    # Database settings
    DB_PATH = os.getenv("DATABASE_URL", str(PROJECT_ROOT / "caresync.db"))

    # Application settings
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max upload

    @staticmethod
    def validate_configuration():
        """Verify required configuration values are present."""
        if not BaseConfiguration.SECRET_KEY:
            raise EnvironmentError(
                "FLASK_SECRET_KEY environment variable must be configured. "
                "Generate one using: python -c 'import secrets; print(secrets.token_hex(32))'"
            )


class DevelopmentConfiguration(BaseConfiguration):
    """Development environment configuration."""

    DEBUG = True
    ENV = "development"
    SESSION_COOKIE_SECURE = False  # Allow HTTP in development
    TEMPLATES_AUTO_RELOAD = True


class ProductionConfiguration(BaseConfiguration):
    """Production environment configuration with enhanced security."""

    DEBUG = False
    ENV = "production"
    TESTING = False

    # Additional production security
    SESSION_COOKIE_SECURE = True
    PREFERRED_URL_SCHEME = "https"


class TestConfiguration(BaseConfiguration):
    """Testing environment configuration."""

    TESTING = True
    DEBUG = True
    DB_PATH = ":memory:"  # Use in-memory database for tests
    WTF_CSRF_ENABLED = False


# Configuration selector dictionary
configuration_registry = {
    "development": DevelopmentConfiguration,
    "production": ProductionConfiguration,
    "testing": TestConfiguration,
}


def get_active_configuration(env_name=None):
    """
    Retrieve the appropriate configuration based on environment.

    Args:
        env_name: Environment name override (development/production/testing)

    Returns:
        Configuration class for the specified environment
    """
    if env_name is None:
        env_name = os.getenv("FLASK_ENV", "development")

    config_class = configuration_registry.get(env_name, DevelopmentConfiguration)
    config_class.validate_configuration()

    return config_class
