# ─────────────────────────────────────────────────────────────
# routes/__init__.py — Blueprint Registration
# Author : Atharva
# Registers all route modules into the Flask app
# ─────────────────────────────────────────────────────────────

from .auth          import auth_bp
from .attendance    import attendance_bp
from .leave         import leave_bp
from .reports       import reports_bp
from .admin_users   import admin_users_bp
from .admin_courses import admin_courses_bp


def register_blueprints(app):
    """Register all feature blueprints with the Flask application."""
    app.register_blueprint(auth_bp)
    app.register_blueprint(attendance_bp)
    app.register_blueprint(leave_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(admin_users_bp)
    app.register_blueprint(admin_courses_bp)
