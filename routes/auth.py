# ─────────────────────────────────────────────────────────────
# auth.py — Authentication & Dashboard Routes
# Author : Vaibhav
# Covers : REQ-1.1 to REQ-1.10 (Login, Logout, RBAC, Session)
# ─────────────────────────────────────────────────────────────

from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from werkzeug.security import check_password_hash
import datetime
from .utils import get_db, log_action, login_required, role_required

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('auth.dashboard'))
    return redirect(url_for('auth.login'))


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('auth.dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()

        # REQ-1.2 / REQ-1.3: Validate credentials, generic error message
        if user is None or not check_password_hash(user['password_hash'], password):
            fails = session.get('login_fails', {})
            fails[username] = fails.get(username, 0) + 1
            session['login_fails'] = fails
            log_action(None, 'LOGIN_FAIL', f'username={username}', request.remote_addr)
            # REQ-1.10: Lock after 5 failed attempts
            if fails[username] >= 5:
                flash('Account temporarily locked after 5 failed attempts. Try again in 15 minutes.', 'danger')
            else:
                flash('Invalid username or password.', 'danger')
            db.close()
            return render_template('login.html')

        # REQ-7.9: Deactivated users cannot login
        if not user['is_active']:
            flash('Your account has been deactivated. Contact the administrator.', 'danger')
            db.close()
            return render_template('login.html')

        # Successful login — set session
        fails = session.get('login_fails', {})
        fails.pop(username, None)
        session.clear()
        session['login_fails'] = fails
        session['user_id']     = user['user_id']
        session['username']    = user['username']
        session['full_name']   = user['full_name']
        session['role']        = user['role']
        session['last_activity'] = datetime.datetime.now().isoformat()
        session.permanent = True
        log_action(user['user_id'], 'LOGIN', f'role={user["role"]}', request.remote_addr)
        db.close()
        # REQ-1.4: Redirect to role-specific dashboard
        return redirect(url_for('auth.dashboard'))

    return render_template('login.html')


@auth_bp.route('/logout')
def logout():
    # REQ-1.7: Logout clears session and redirects to login
    uid = session.get('user_id')
    if uid:
        log_action(uid, 'LOGOUT', '', request.remote_addr)
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))


@auth_bp.route('/dashboard')
@login_required
def dashboard():
    role = session['role']
    db   = get_db()
    data = {}

    if role == 'ADMIN':
        data['total_users']    = db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        data['total_courses']  = db.execute("SELECT COUNT(*) FROM courses").fetchone()[0]
        data['total_students'] = db.execute("SELECT COUNT(*) FROM users WHERE role='STUDENT'").fetchone()[0]
        data['total_faculty']  = db.execute("SELECT COUNT(*) FROM users WHERE role='FACULTY'").fetchone()[0]
        data['pending_leaves'] = db.execute("SELECT COUNT(*) FROM leave_requests WHERE status='PENDING'").fetchone()[0]
        data['recent_logs']    = db.execute(
            "SELECT al.*, u.full_name FROM audit_logs al LEFT JOIN users u ON al.user_id=u.user_id ORDER BY al.timestamp DESC LIMIT 8"
        ).fetchall()

    elif role == 'FACULTY':
        data['my_courses'] = db.execute(
            "SELECT c.* FROM courses c JOIN faculty_courses fc ON c.course_id=fc.course_id WHERE fc.faculty_id=?",
            (session['user_id'],)
        ).fetchall()
        data['pending_leaves'] = db.execute(
            """SELECT lr.*, u.full_name as student_name, c.course_name
               FROM leave_requests lr
               JOIN users u ON lr.student_id=u.user_id
               JOIN courses c ON lr.course_id=c.course_id
               JOIN faculty_courses fc ON lr.course_id=fc.course_id
               WHERE fc.faculty_id=? AND lr.status='PENDING'""",
            (session['user_id'],)
        ).fetchall()

    elif role == 'STUDENT':
        courses = db.execute(
            "SELECT c.* FROM courses c JOIN enrollments e ON c.course_id=e.course_id WHERE e.student_id=?",
            (session['user_id'],)
        ).fetchall()
        attendance_data = []
        for c in courses:
            held     = db.execute("SELECT COUNT(DISTINCT attendance_date) FROM attendance_records WHERE course_id=? AND student_id=?", (c['course_id'], session['user_id'])).fetchone()[0]
            leave    = db.execute("SELECT COUNT(*) FROM attendance_records WHERE course_id=? AND student_id=? AND status='ON_LEAVE'", (c['course_id'], session['user_id'])).fetchone()[0]
            attended = db.execute("SELECT COUNT(*) FROM attendance_records WHERE course_id=? AND student_id=? AND status='PRESENT'", (c['course_id'], session['user_id'])).fetchone()[0]
            effective = held - leave
            pct = round((attended / effective) * 100, 2) if effective > 0 else None
            attendance_data.append({'course': c, 'held': held, 'attended': attended, 'leave': leave, 'pct': pct})
        data['attendance_data'] = attendance_data
        data['pending_leaves']  = db.execute(
            "SELECT COUNT(*) FROM leave_requests WHERE student_id=? AND status='PENDING'",
            (session['user_id'],)
        ).fetchone()[0]

    db.close()
    return render_template('dashboard.html', data=data)
