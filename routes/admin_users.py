# ─────────────────────────────────────────────────────────────
# admin_users.py — User Management Routes (Admin only)
# Author : Roshan
# Covers : REQ-7.1 to REQ-7.10
# ─────────────────────────────────────────────────────────────

from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash
from .utils import get_db, log_action, login_required, role_required

admin_users_bp = Blueprint('admin_users', __name__)


@admin_users_bp.route('/admin/users')
@login_required
@role_required('ADMIN')
def admin_users():
    db            = get_db()
    role_filter   = request.args.get('role', '')
    status_filter = request.args.get('status', '')
    search        = request.args.get('search', '')

    # REQ-7.10: Searchable and filterable user list
    q      = "SELECT * FROM users WHERE 1=1"
    params = []
    if role_filter:
        q += " AND role=?";       params.append(role_filter)
    if status_filter == 'active':
        q += " AND is_active=1"
    elif status_filter == 'inactive':
        q += " AND is_active=0"
    if search:
        q += " AND (full_name LIKE ? OR username LIKE ?)";  params += [f'%{search}%', f'%{search}%']
    q += " ORDER BY full_name"

    users = db.execute(q, params).fetchall()
    db.close()
    return render_template('admin_users.html', users=users,
                           role_filter=role_filter, status_filter=status_filter, search=search)


@admin_users_bp.route('/admin/users/create', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN')
def create_user():
    if request.method == 'POST':
        username  = request.form.get('username', '').strip()
        full_name = request.form.get('full_name', '').strip()
        email     = request.form.get('email', '').strip()
        role      = request.form.get('role', '').strip()
        password  = request.form.get('password', '')
        batch     = request.form.get('batch', '').strip()

        # REQ-7.5: Minimum password length 8
        if len(password) < 8:
            flash('Password must be at least 8 characters.', 'danger')
            return render_template('create_user.html')
        # REQ-7.4: Valid email format
        if '@' not in email or '.' not in email.split('@')[-1]:
            flash('Invalid email format.', 'danger')
            return render_template('create_user.html')

        db = get_db()
        # REQ-7.3: Username must be unique
        if db.execute("SELECT user_id FROM users WHERE username=?", (username,)).fetchone():
            flash('Username already exists.', 'danger')
            db.close()
            return render_template('create_user.html')

        # REQ-1.9 / REQ-NFR-7: Hash password with PBKDF2 (bcrypt-equivalent)
        pw_hash = generate_password_hash(password)
        db.execute(
            "INSERT INTO users (username, password_hash, full_name, email, role, batch) VALUES (?,?,?,?,?,?)",
            (username, pw_hash, full_name, email, role, batch)
        )
        db.commit()
        log_action(session['user_id'], 'CREATE_USER', f'username={username} role={role}')
        flash(f'User "{username}" created successfully.', 'success')
        db.close()
        return redirect(url_for('admin_users.admin_users'))

    return render_template('create_user.html')


@admin_users_bp.route('/admin/users/edit/<int:user_id>', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN')
def edit_user(user_id):
    db   = get_db()
    user = db.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
    if not user:
        flash('User not found.', 'danger')
        db.close()
        return redirect(url_for('admin_users.admin_users'))

    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email     = request.form.get('email', '').strip()
        role      = request.form.get('role', '').strip()
        batch     = request.form.get('batch', '').strip()
        # REQ-7.6: Admin can edit Full Name, Email, Role (NOT username — REQ-7.7)
        db.execute("UPDATE users SET full_name=?, email=?, role=?, batch=? WHERE user_id=?",
                   (full_name, email, role, batch, user_id))
        db.commit()
        log_action(session['user_id'], 'EDIT_USER', f'user_id={user_id}')
        flash('User updated successfully.', 'success')
        db.close()
        return redirect(url_for('admin_users.admin_users'))

    db.close()
    return render_template('edit_user.html', user=user)


@admin_users_bp.route('/admin/users/toggle/<int:user_id>', methods=['POST'])
@login_required
@role_required('ADMIN')
def toggle_user(user_id):
    db         = get_db()
    user       = db.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()
    new_status = 0 if user['is_active'] else 1
    # REQ-7.8: Deactivate/reactivate — data is preserved
    db.execute("UPDATE users SET is_active=? WHERE user_id=?", (new_status, user_id))
    db.commit()
    action = 'ACTIVATE_USER' if new_status else 'DEACTIVATE_USER'
    log_action(session['user_id'], action, f'user_id={user_id}')
    flash(f'User {"activated" if new_status else "deactivated"} successfully.', 'success')
    db.close()
    return redirect(url_for('admin_users.admin_users'))
