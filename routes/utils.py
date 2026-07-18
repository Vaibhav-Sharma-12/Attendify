# ─────────────────────────────────────────────────────────────
# utils.py — Shared Database Helpers, Decorators & Audit Logger
# Author : Atharva
# Used by: auth.py, attendance.py, leave.py, reports.py,
#          admin_users.py, admin_courses.py
# ─────────────────────────────────────────────────────────────

import sqlite3, os, datetime
from functools import wraps
from flask import session, redirect, url_for, flash, request

DB_PATH = os.path.join(os.path.dirname(__file__), '..', 'instance', 'attendify.db')


def get_db():
    """Open a SQLite connection with foreign key enforcement."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def log_action(user_id, action, details='', ip=''):
    """
    Write an entry to the audit_logs table.
    REQ-NFR-21: All significant actions must be logged.
    REQ-NFR-12: Failed logins logged with IP address.
    """
    db = get_db()
    db.execute(
        "INSERT INTO audit_logs (user_id, action, details, ip_address) VALUES (?,?,?,?)",
        (user_id, action, details, ip or request.remote_addr)
    )
    db.commit()
    db.close()


def login_required(f):
    """
    Decorator: redirect to login if no active session.
    REQ-1.8: Auto-terminate session after 30 minutes of inactivity.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to continue.', 'warning')
            return redirect(url_for('auth.login'))
        # Check 30-minute inactivity timeout
        last = session.get('last_activity')
        if last:
            elapsed = (datetime.datetime.now() - datetime.datetime.fromisoformat(last)).seconds
            if elapsed > 1800:
                session.clear()
                flash('Session expired. Please log in again.', 'warning')
                return redirect(url_for('auth.login'))
        session['last_activity'] = datetime.datetime.now().isoformat()
        return f(*args, **kwargs)
    return decorated


def role_required(*roles):
    """
    Decorator: restrict route access to specified roles only.
    REQ-1.6 / REQ-NFR-13: Server-side RBAC enforcement.
    """
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if session.get('role') not in roles:
                flash('Access denied.', 'danger')
                return redirect(url_for('auth.dashboard'))
            return f(*args, **kwargs)
        return decorated
    return decorator
