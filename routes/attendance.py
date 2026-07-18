# ─────────────────────────────────────────────────────────────
# attendance.py — Attendance Marking & Viewing Routes
# Author : Asheesh
# Covers : REQ-2.1 to REQ-2.12 (Mark Attendance — Faculty)
#          REQ-5.1 to REQ-5.6  (View Attendance — Student)
# ─────────────────────────────────────────────────────────────

from flask import Blueprint, render_template, request, redirect, url_for, session, flash
import datetime
from .utils import get_db, log_action, login_required, role_required

attendance_bp = Blueprint('attendance', __name__)


@attendance_bp.route('/attendance/mark', methods=['GET', 'POST'])
@login_required
@role_required('FACULTY', 'ADMIN')
def mark_attendance():
    db = get_db()

    # REQ-2.1: Faculty sees only their assigned courses
    if session['role'] == 'ADMIN':
        courses = db.execute("SELECT * FROM courses").fetchall()
    else:
        courses = db.execute(
            "SELECT c.* FROM courses c JOIN faculty_courses fc ON c.course_id=fc.course_id WHERE fc.faculty_id=?",
            (session['user_id'],)
        ).fetchall()

    if request.method == 'POST':
        course_id   = request.form.get('course_id')
        att_date    = request.form.get('att_date')
        statuses    = request.form.getlist('status')
        student_ids = request.form.getlist('student_id')

        if not course_id or not att_date:
            flash('Please select a course and date.', 'danger')
            db.close()
            return redirect(url_for('attendance.mark_attendance'))

        # REQ-2.6: Reject partial submissions
        if len(statuses) != len(student_ids) or len(student_ids) == 0:
            flash('Please mark attendance for all students.', 'danger')
            db.close()
            return redirect(url_for('attendance.mark_attendance'))

        # REQ-2.12: Warning for dates > 7 days in the past
        att_dt   = datetime.date.fromisoformat(att_date)
        days_old = (datetime.date.today() - att_dt).days
        if days_old > 7:
            flash(f'Warning: You are marking attendance for a date {days_old} days in the past.', 'warning')

        errors = []
        for sid, status in zip(student_ids, statuses):
            existing = db.execute(
                "SELECT record_id, created_at FROM attendance_records WHERE student_id=? AND course_id=? AND attendance_date=?",
                (sid, course_id, att_date)
            ).fetchone()
            if existing:
                # REQ-2.9: Allow edits within 24 hours; Admin can always edit
                created = datetime.datetime.fromisoformat(existing['created_at'])
                if (datetime.datetime.now() - created).seconds > 86400 and session['role'] != 'ADMIN':
                    errors.append(f'Cannot edit attendance older than 24h for student {sid}.')
                    continue
                db.execute(
                    "UPDATE attendance_records SET status=?, marked_by=?, updated_at=datetime('now') WHERE record_id=?",
                    (status, session['user_id'], existing['record_id'])
                )
            else:
                db.execute(
                    "INSERT INTO attendance_records (course_id, student_id, marked_by, attendance_date, status, updated_at) VALUES (?,?,?,?,?,datetime('now'))",
                    (course_id, sid, session['user_id'], att_date, status)
                )

        db.commit()
        log_action(session['user_id'], 'MARK_ATTENDANCE', f'course={course_id} date={att_date}')
        for e in errors:
            flash(e, 'warning')
        # REQ-2.8: Success confirmation message
        flash('Attendance recorded successfully.', 'success')
        db.close()
        return redirect(url_for('attendance.mark_attendance'))

    # GET — load roster
    selected_course = request.args.get('course_id')
    selected_date   = request.args.get('att_date', datetime.date.today().isoformat())
    students        = []
    existing_records = {}

    if selected_course:
        # REQ-2.3 / REQ-2.4: Display roster with Roll No, Full Name, Batch
        students = db.execute(
            """SELECT u.user_id, u.full_name, u.username, u.batch FROM users u
               JOIN enrollments e ON u.user_id=e.student_id
               WHERE e.course_id=? AND u.is_active=1 AND u.role='STUDENT' ORDER BY u.full_name""",
            (selected_course,)
        ).fetchall()

        recs = db.execute(
            "SELECT student_id, status FROM attendance_records WHERE course_id=? AND attendance_date=?",
            (selected_course, selected_date)
        ).fetchall()
        existing_records = {r['student_id']: r['status'] for r in recs}

        # REQ-2.11: Auto-populate On Leave from approved leave applications
        leaves = db.execute(
            """SELECT student_id FROM leave_requests
               WHERE course_id=? AND status='APPROVED' AND from_date<=? AND to_date>=?""",
            (selected_course, selected_date, selected_date)
        ).fetchall()
        for lv in leaves:
            if lv['student_id'] not in existing_records:
                existing_records[lv['student_id']] = 'ON_LEAVE'

    db.close()
    return render_template('mark_attendance.html',
                           courses=courses,
                           selected_course=selected_course,
                           selected_date=selected_date,
                           students=students,
                           existing_records=existing_records)


@attendance_bp.route('/attendance/view')
@login_required
@role_required('STUDENT')
def view_attendance():
    db      = get_db()
    # REQ-5.1: Student views attendance for all enrolled courses
    courses = db.execute(
        "SELECT c.* FROM courses c JOIN enrollments e ON c.course_id=e.course_id WHERE e.student_id=?",
        (session['user_id'],)
    ).fetchall()

    selected = request.args.get('course_id')
    records  = []
    summary  = None

    if selected:
        # REQ-5.2: Tabular format — Course, Date, Status
        records = db.execute(
            "SELECT * FROM attendance_records WHERE student_id=? AND course_id=? ORDER BY attendance_date DESC",
            (session['user_id'], selected)
        ).fetchall()

        held     = db.execute("SELECT COUNT(DISTINCT attendance_date) FROM attendance_records WHERE course_id=? AND student_id=?", (selected, session['user_id'])).fetchone()[0]
        leave    = db.execute("SELECT COUNT(*) FROM attendance_records WHERE course_id=? AND student_id=? AND status='ON_LEAVE'", (selected, session['user_id'])).fetchone()[0]
        attended = db.execute("SELECT COUNT(*) FROM attendance_records WHERE course_id=? AND student_id=? AND status='PRESENT'", (selected, session['user_id'])).fetchone()[0]

        effective = held - leave
        # REQ-5.5: Attendance % formula — N/A if denominator is 0
        pct = round((attended / effective) * 100, 2) if effective > 0 else None
        summary = {'held': held, 'attended': attended, 'leave': leave, 'pct': pct}

    db.close()
    return render_template('view_attendance.html',
                           courses=courses,
                           selected=selected,
                           records=records,
                           summary=summary)
