"""
Authentication and authorization module for CareSync.
Provides decorators and utilities for managing user sessions and access control.
"""

from functools import wraps
from flask import session, redirect, url_for, flash


class AuthenticationError(Exception):
    """Raised when authentication fails."""

    pass


class AuthorizationError(Exception):
    """Raised when user lacks required permissions."""

    pass


def get_current_user_id():
    """
    Retrieve the current authenticated user's ID from session.

    Returns:
        User ID if authenticated, None otherwise
    """
    return session.get("user_id")


def get_current_user_role():
    """
    Retrieve the current authenticated user's role from session.

    Returns:
        User role if authenticated, None otherwise
    """
    return session.get("role")


def is_user_authenticated():
    """
    Check if a user is currently authenticated.

    Returns:
        Boolean indicating authentication status
    """
    return "user_id" in session and "role" in session


def require_authentication(required_role=None):
    """
    Decorator to enforce authentication and optional role-based authorization.

    Args:
        required_role: Specific role required to access the endpoint (optional)

    Usage:
        @app.route('/admin/dashboard')
        @require_authentication(required_role='admin')
        def admin_dashboard():
            return render_template('admin_dashboard.html')
    """

    def decorator_wrapper(view_function):
        @wraps(view_function)
        def authentication_wrapper(*args, **kwargs):
            # Check if user is authenticated
            if not is_user_authenticated():
                flash("Authentication required. Please log in to continue.", "warning")
                return redirect(url_for("login"))

            # Check role-based authorization if specified
            if required_role is not None:
                user_role = get_current_user_role()
                if user_role != required_role:
                    flash(
                        f"Access denied. {required_role.title()} privileges required.",
                        "danger",
                    )
                    return redirect(url_for("login"))

            # Authentication and authorization passed
            return view_function(*args, **kwargs)

        return authentication_wrapper

    return decorator_wrapper


def login_required(role=None):
    """
    Legacy decorator for backward compatibility.
    Redirects to require_authentication.
    """
    return require_authentication(required_role=role)


def establish_user_session(user_data):
    """
    Create a new user session with the provided data.

    Args:
        user_data: Dictionary containing user_id, role, and name
    """
    session["user_id"] = user_data.get("user_id")
    session["role"] = user_data.get("role")
    session["name"] = user_data.get("name")
    session.permanent = True


def terminate_user_session():
    """Clear all session data and log out the current user."""
    session.clear()


def check_role_permission(user_role, required_roles):
    """
    Check if user role has permission.

    Args:
        user_role: Current user's role
        required_roles: List of roles or single role string that have permission

    Returns:
        Boolean indicating if user has permission
    """
    if isinstance(required_roles, str):
        required_roles = [required_roles]

    return user_role in required_roles
