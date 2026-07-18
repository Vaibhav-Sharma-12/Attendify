# ─────────────────────────────────────────────────────────────
# reports.py — Attendance Report Generation & CSV Export
# Author : Roshan
# Covers : REQ-6.1 to REQ-6.7
# ─────────────────────────────────────────────────────────────

from flask import Blueprint, render_template, request, redirect, url_for, session, flash, make_response
import csv, io
from .utils import get_db, login_required, role_required

reports_bp = Blueprint('reports', __name__)


def _get_courses(db):
    """Return courses based on role — REQ-6.1 / REQ-6.2"""
    if session['role'] == 'ADMIN':
        return db.execute("SELECT * FROM courses").fetchall()
    return db.execute(
        "SELECT c.* FROM courses c JOIN faculty_courses fc ON c.course_id=fc.course_id WHERE fc.faculty_id=?",
        (session['user_id'],)
    ).fetchall()


def _build_report(db, course_id, from_date='', to_date=''):
    """Build report rows with attendance percentage per student."""
    query = """
        SELECT u.user_id, u.username as roll_no, u.full_name,
               COUNT(CASE WHEN ar.status='PRESENT'  THEN 1 END) as attended,
               COUNT(CASE WHEN ar.status='ON_LEAVE' THEN 1 END) as on_leave,
               COUNT(ar.record_id) as held
        FROM users u
        JOIN enrollments e ON u.user_id=e.student_id AND e.course_id=?
        LEFT JOIN attendance_records ar ON ar.student_id=u.user_id AND ar.course_id=?
    """
    params = [course_id, course_id]
    if from_date:
        query += " AND ar.attendance_date >= ?"
        params.append(from_date)
    if to_date:
        query += " AND ar.attendance_date <= ?"
        params.append(to_date)
    query += " GROUP BY u.user_id ORDER BY u.username"   # REQ-6.5: sorted by roll no

    rows = db.execute(query, params).fetchall()
    result = []
    for r in rows:
        effective = r['held'] - r['on_leave']
        # REQ-NFR-27: Correct attendance formula
        pct = round((r['attended'] / effective) * 100, 2) if effective > 0 else None
        result.append({
            'roll_no':   r['roll_no'],
            'full_name': r['full_name'],
            'held':      r['held'],
            'attended':  r['attended'],
            'on_leave':  r['on_leave'],
            'pct':       pct
        })
    return result


@reports_bp.route('/reports', methods=['GET'])
@login_required
@role_required('FACULTY', 'ADMIN')
def reports():
    db          = get_db()
    courses     = _get_courses(db)
    course_id   = request.args.get('course_id')
    from_date   = request.args.get('from_date', '')
    to_date     = request.args.get('to_date', '')
    report_data = []

    if course_id:
        report_data = _build_report(db, course_id, from_date, to_date)

    db.close()
    return render_template('reports.html',
                           courses=courses,
                           report_data=report_data,
                           course_id=course_id,
                           from_date=from_date,
                           to_date=to_date)


@reports_bp.route('/reports/export')
@login_required
@role_required('FACULTY', 'ADMIN')
def export_report():
    """REQ-6.6: Download report as CSV"""
    db        = get_db()
    course_id = request.args.get('course_id')
    from_date = request.args.get('from_date', '')
    to_date   = request.args.get('to_date', '')

    if not course_id:
        flash('No course selected.', 'danger')
        return redirect(url_for('reports.reports'))

    course      = db.execute("SELECT course_name FROM courses WHERE course_id=?", (course_id,)).fetchone()
    report_data = _build_report(db, course_id, from_date, to_date)
    db.close()

    output = io.StringIO()
    writer = csv.writer(output)
    # REQ-6.4: Report columns
    writer.writerow(['Roll No', 'Full Name', 'Classes Held', 'Classes Attended', 'On Leave', 'Attendance %'])
    for r in report_data:
        writer.writerow([r['roll_no'], r['full_name'], r['held'], r['attended'], r['on_leave'],
                         r['pct'] if r['pct'] is not None else 'N/A'])
    output.seek(0)

    resp = make_response(output.getvalue())
    resp.headers['Content-Disposition'] = f'attachment; filename=attendance_{course["course_name"].replace(" ","_")}.csv'
    resp.headers['Content-Type'] = 'text/csv'
    return resp
