# ─────────────────────────────────────────────────────────────
# admin_courses.py — Course & Enrollment Management + Audit Logs
# Author : Saurabh
# Covers : REQ-8.1 to REQ-8.9, REQ-NFR-21
# ─────────────────────────────────────────────────────────────

from flask import Blueprint, render_template, request, redirect, url_for, session, flash
from .utils import get_db, log_action, login_required, role_required

admin_courses_bp = Blueprint('admin_courses', __name__)


@admin_courses_bp.route('/admin/courses')
@login_required
@role_required('ADMIN')
def admin_courses():
    db      = get_db()
    courses = db.execute("SELECT * FROM courses ORDER BY course_code").fetchall()
    db.close()
    return render_template('admin_courses.html', courses=courses)


@admin_courses_bp.route('/admin/courses/create', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN')
def create_course():
    if request.method == 'POST':
        code    = request.form.get('course_code', '').strip().upper()
        name    = request.form.get('course_name', '').strip()
        credits = request.form.get('credits', 0)
        db      = get_db()

        # REQ-8.2: Unique course code
        if db.execute("SELECT course_id FROM courses WHERE course_code=?", (code,)).fetchone():
            flash('Course code already exists.', 'danger')
            db.close()
            return render_template('create_course.html')

        db.execute("INSERT INTO courses (course_code, course_name, credits) VALUES (?,?,?)", (code, name, credits))
        db.commit()
        log_action(session['user_id'], 'CREATE_COURSE', f'code={code}')
        flash(f'Course "{name}" created successfully.', 'success')
        db.close()
        return redirect(url_for('admin_courses.admin_courses'))

    return render_template('create_course.html')


@admin_courses_bp.route('/admin/courses/edit/<int:course_id>', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN')
def edit_course(course_id):
    db     = get_db()
    course = db.execute("SELECT * FROM courses WHERE course_id=?", (course_id,)).fetchone()

    if request.method == 'POST':
        name    = request.form.get('course_name', '').strip()
        credits = request.form.get('credits', 0)
        # REQ-8.3: Admin can edit Course Name and Credits
        db.execute("UPDATE courses SET course_name=?, credits=? WHERE course_id=?", (name, credits, course_id))
        db.commit()
        flash('Course updated.', 'success')
        db.close()
        return redirect(url_for('admin_courses.admin_courses'))

    db.close()
    return render_template('edit_course.html', course=course)


@admin_courses_bp.route('/admin/courses/delete/<int:course_id>', methods=['POST'])
@login_required
@role_required('ADMIN')
def delete_course(course_id):
    db        = get_db()
    # REQ-8.9: Cannot delete course with existing attendance records
    att_count = db.execute("SELECT COUNT(*) FROM attendance_records WHERE course_id=?", (course_id,)).fetchone()[0]
    if att_count > 0:
        flash(f'Cannot delete this course — it has {att_count} existing attendance records.', 'danger')
        db.close()
        return redirect(url_for('admin_courses.admin_courses'))

    course = db.execute("SELECT course_name FROM courses WHERE course_id=?", (course_id,)).fetchone()
    if not course:
        flash('Course not found.', 'danger')
        db.close()
        return redirect(url_for('admin_courses.admin_courses'))

    db.execute("DELETE FROM enrollments WHERE course_id=?",    (course_id,))
    db.execute("DELETE FROM faculty_courses WHERE course_id=?", (course_id,))
    db.execute("DELETE FROM courses WHERE course_id=?",         (course_id,))
    db.commit()
    log_action(session['user_id'], 'DELETE_COURSE', f'course={course["course_name"]}')
    flash(f'Course "{course["course_name"]}" deleted successfully.', 'success')
    db.close()
    return redirect(url_for('admin_courses.admin_courses'))


@admin_courses_bp.route('/admin/courses/enroll/<int:course_id>', methods=['GET', 'POST'])
@login_required
@role_required('ADMIN')
def enroll_students(course_id):
    db              = get_db()
    course          = db.execute("SELECT * FROM courses WHERE course_id=?", (course_id,)).fetchone()
    enrolled        = db.execute("SELECT u.* FROM users u JOIN enrollments e ON u.user_id=e.student_id WHERE e.course_id=? AND u.role='STUDENT'", (course_id,)).fetchall()
    enrolled_ids    = [e['user_id'] for e in enrolled]
    all_students    = db.execute("SELECT * FROM users WHERE role='STUDENT' AND is_active=1 ORDER BY full_name").fetchall()
    faculty_list    = db.execute("SELECT * FROM users WHERE role='FACULTY' AND is_active=1 ORDER BY full_name").fetchall()
    assigned_faculty= db.execute("SELECT faculty_id FROM faculty_courses WHERE course_id=?", (course_id,)).fetchall()
    assigned_ids    = [f['faculty_id'] for f in assigned_faculty]

    if request.method == 'POST':
        action = request.form.get('action')

        if action == 'enroll':
            # REQ-8.6 / REQ-8.7: Enroll students, prevent duplicates
            student_ids = request.form.getlist('student_ids')
            semester    = request.form.get('semester', 4)
            for sid in student_ids:
                try:
                    db.execute("INSERT INTO enrollments (student_id, course_id, semester) VALUES (?,?,?)", (sid, course_id, semester))
                except: pass
            db.commit()
            flash('Students enrolled.', 'success')

        elif action == 'unenroll':
            # REQ-8.8: Remove student enrollment
            sid = request.form.get('student_id')
            db.execute("DELETE FROM enrollments WHERE student_id=? AND course_id=?", (sid, course_id))
            db.commit()
            flash('Student removed from course.', 'success')

        elif action == 'assign_faculty':
            # REQ-8.4 / REQ-8.5: Assign faculty (multiple allowed)
            fid = request.form.get('faculty_id')
            try:
                db.execute("INSERT INTO faculty_courses (faculty_id, course_id) VALUES (?,?)", (fid, course_id))
                db.commit()
                flash('Faculty assigned.', 'success')
            except:
                flash('Faculty already assigned.', 'warning')

        elif action == 'unassign_faculty':
            fid = request.form.get('faculty_id')
            db.execute("DELETE FROM faculty_courses WHERE faculty_id=? AND course_id=?", (fid, course_id))
            db.commit()
            flash('Faculty removed.', 'success')

        db.close()
        return redirect(url_for('admin_courses.enroll_students', course_id=course_id))

    db.close()
    return render_template('enroll_students.html',
                           course=course, enrolled=enrolled,
                           all_students=all_students, enrolled_ids=enrolled_ids,
                           faculty_list=faculty_list, assigned_ids=assigned_ids)


@admin_courses_bp.route('/admin/logs')
@login_required
@role_required('ADMIN')
def audit_logs():
    # REQ-NFR-21: View all significant system events
    db   = get_db()
    logs = db.execute(
        "SELECT al.*, u.full_name FROM audit_logs al LEFT JOIN users u ON al.user_id=u.user_id ORDER BY al.timestamp DESC LIMIT 200"
    ).fetchall()
    db.close()
    return render_template('audit_logs.html', logs=logs)
