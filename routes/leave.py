# ─────────────────────────────────────────────────────────────
# leave.py — Leave Application & Approval Routes
# Author : Asheesh
# Covers : REQ-3.1 to REQ-3.8 (Student Leave Application)
#          REQ-4.1 to REQ-4.8 (Faculty Leave Approval)
# ─────────────────────────────────────────────────────────────

from flask import Blueprint, render_template, request, redirect, url_for, session, flash
import datetime
from .utils import get_db, log_action, login_required, role_required

leave_bp = Blueprint('leave', __name__)


@leave_bp.route('/leave/apply', methods=['GET', 'POST'])
@login_required
@role_required('STUDENT')
def apply_leave():
    db      = get_db()
    # REQ-3.1: Student can apply for any enrolled course
    courses = db.execute(
        "SELECT c.* FROM courses c JOIN enrollments e ON c.course_id=e.course_id WHERE e.student_id=?",
        (session['user_id'],)
    ).fetchall()

    if request.method == 'POST':
        course_id = request.form.get('course_id')
        from_date = request.form.get('from_date')
        to_date   = request.form.get('to_date')
        reason    = request.form.get('reason', '').strip()

        # REQ-3.3: From Date must not be after To Date
        if from_date > to_date:
            flash('From Date cannot be after To Date.', 'danger')
        # REQ-3.4: Reason minimum 10 characters
        elif len(reason) < 10:
            flash('Reason must be at least 10 characters.', 'danger')
        else:
            db.execute(
                "INSERT INTO leave_requests (student_id, course_id, from_date, to_date, reason) VALUES (?,?,?,?,?)",
                (session['user_id'], course_id, from_date, to_date, reason)
            )
            db.commit()
            log_action(session['user_id'], 'APPLY_LEAVE', f'course={course_id}')
            # REQ-3.6: Success confirmation message
            flash('Leave application submitted successfully.', 'success')
            db.close()
            return redirect(url_for('leave.my_leaves'))

    db.close()
    return render_template('apply_leave.html', courses=courses)


@leave_bp.route('/leave/my')
@login_required
@role_required('STUDENT')
def my_leaves():
    db = get_db()
    # REQ-3.7: Student views full history with status
    leaves = db.execute(
        """SELECT lr.*, c.course_name, u.full_name as faculty_name
           FROM leave_requests lr
           JOIN courses c ON lr.course_id=c.course_id
           LEFT JOIN users u ON lr.reviewed_by=u.user_id
           WHERE lr.student_id=? ORDER BY lr.submitted_at DESC""",
        (session['user_id'],)
    ).fetchall()
    db.close()
    return render_template('my_leaves.html', leaves=leaves)


@leave_bp.route('/leave/manage')
@login_required
@role_required('FACULTY', 'ADMIN')
def manage_leaves():
    db = get_db()
    # REQ-4.1: Faculty sees pending leaves for their courses only
    if session['role'] == 'ADMIN':
        leaves = db.execute(
            """SELECT lr.*, u.full_name as student_name, c.course_name
               FROM leave_requests lr
               JOIN users u ON lr.student_id=u.user_id
               JOIN courses c ON lr.course_id=c.course_id
               WHERE lr.status='PENDING' ORDER BY lr.submitted_at DESC"""
        ).fetchall()
    else:
        leaves = db.execute(
            """SELECT lr.*, u.full_name as student_name, c.course_name
               FROM leave_requests lr
               JOIN users u ON lr.student_id=u.user_id
               JOIN courses c ON lr.course_id=c.course_id
               JOIN faculty_courses fc ON lr.course_id=fc.course_id
               WHERE fc.faculty_id=? AND lr.status='PENDING'
               ORDER BY lr.submitted_at DESC""",
            (session['user_id'],)
        ).fetchall()
    db.close()
    return render_template('manage_leaves.html', leaves=leaves)


@leave_bp.route('/leave/action/<int:leave_id>', methods=['POST'])
@login_required
@role_required('FACULTY', 'ADMIN')
def leave_action(leave_id):
    action  = request.form.get('action')
    comment = request.form.get('comment', '')
    status  = 'APPROVED' if action == 'approve' else 'REJECTED'

    db    = get_db()
    leave = db.execute("SELECT * FROM leave_requests WHERE leave_id=?", (leave_id,)).fetchone()
    if not leave:
        flash('Leave request not found.', 'danger')
        db.close()
        return redirect(url_for('leave.manage_leaves'))

    # REQ-4.5: Update status in DB
    db.execute(
        """UPDATE leave_requests SET status=?, reviewed_by=?, faculty_comment=?,
           reviewed_at=datetime('now') WHERE leave_id=?""",
        (status, session['user_id'], comment, leave_id)
    )

    # REQ-4.8: If approved, auto-update attendance records to ON_LEAVE
    if status == 'APPROVED':
        from_d = datetime.date.fromisoformat(leave['from_date'])
        to_d   = datetime.date.fromisoformat(leave['to_date'])
        cur    = from_d
        while cur <= to_d:
            existing = db.execute(
                "SELECT record_id FROM attendance_records WHERE student_id=? AND course_id=? AND attendance_date=?",
                (leave['student_id'], leave['course_id'], cur.isoformat())
            ).fetchone()
            if existing:
                db.execute(
                    "UPDATE attendance_records SET status='ON_LEAVE', updated_at=datetime('now') WHERE record_id=?",
                    (existing['record_id'],)
                )
            cur += datetime.timedelta(days=1)

    db.commit()
    # REQ-4.6: Audit trail for leave decisions
    log_action(session['user_id'], f'LEAVE_{status}', f'leave_id={leave_id}')
    flash(f'Leave application {status.lower()}.', 'success')
    db.close()
    return redirect(url_for('leave.manage_leaves'))
