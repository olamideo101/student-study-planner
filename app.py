import os
import sqlite3
from datetime import date
from functools import wraps
from flask import Flask, flash, redirect, render_template, request, session, url_for, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'local-development-only-change-me')
DATABASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'planner.db')


def db():
    connection = sqlite3.connect(DATABASE)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    return connection


def init_db():
    with db() as con:
        con.execute('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL
        )''')
        con.execute('''CREATE TABLE IF NOT EXISTS courses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            course_name TEXT NOT NULL,
            course_code TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )''')
        con.execute('''CREATE TABLE IF NOT EXISTS assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            course_id INTEGER NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            due_date TEXT NOT NULL,
            priority TEXT NOT NULL DEFAULT 'Medium',
            completed INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(course_id) REFERENCES courses(id)
        )''')


def login_required(func):
    @wraps(func)
    def wrapped(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return func(*args, **kwargs)
    return wrapped


def valid_assignment(form, con):
    title = form.get('title', '').strip()
    description = form.get('description', '').strip()
    priority = form.get('priority', '')
    due_date = form.get('due_date', '')
    try:
        course_id = int(form.get('course_id', ''))
        date.fromisoformat(due_date)
    except (ValueError, TypeError):
        return None
    course = con.execute('SELECT id FROM courses WHERE id=? AND user_id=?',
                         (course_id, session['user_id'])).fetchone()
    if not title or not course or priority not in ('Low', 'Medium', 'High'):
        return None
    return (course_id, title, description, due_date, priority)


@app.route('/')
def home():
    return redirect(url_for('dashboard' if 'user_id' in session else 'login'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        if not username or '@' not in email or len(password) < 8:
            flash('Enter a username, valid email, and password of at least 8 characters.', 'error')
        else:
            try:
                with db() as con:
                    con.execute('INSERT INTO users (username, email, password) VALUES (?, ?, ?)',
                                (username, email, generate_password_hash(password)))
                flash('Account created. You can now log in.', 'success')
                return redirect(url_for('login'))
            except sqlite3.IntegrityError:
                flash('Username or email is already registered.', 'error')
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        with db() as con:
            user = con.execute('SELECT * FROM users WHERE username=?',
                               (request.form.get('username', '').strip(),)).fetchone()
        if user and check_password_hash(user['password'], request.form.get('password', '')):
            session.clear()
            session['user_id'] = user['id']
            session['username'] = user['username']
            return redirect(url_for('dashboard'))
        flash('Incorrect username or password.', 'error')
    return render_template('login.html')


@app.route('/logout', methods=['POST'])
@login_required
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.route('/dashboard')
@login_required
def dashboard():
    with db() as con:
        courses = con.execute('SELECT COUNT(*) FROM courses WHERE user_id=?', (session['user_id'],)).fetchone()[0]
        total = con.execute('SELECT COUNT(*) FROM assignments WHERE user_id=?', (session['user_id'],)).fetchone()[0]
        completed = con.execute('SELECT COUNT(*) FROM assignments WHERE user_id=? AND completed=1', (session['user_id'],)).fetchone()[0]
        upcoming = con.execute('''SELECT a.*, c.course_code FROM assignments a JOIN courses c ON c.id=a.course_id
            WHERE a.user_id=? AND a.completed=0 ORDER BY a.due_date LIMIT 5''', (session['user_id'],)).fetchall()
    return render_template('dashboard.html', courses=courses, total=total,
                           completed=completed, progress=round(100*completed/total) if total else 0,
                           upcoming=upcoming, today=date.today().isoformat())


@app.route('/courses', methods=['GET', 'POST'])
@login_required
def courses():
    if request.method == 'POST':
        name = request.form.get('course_name', '').strip()
        code = request.form.get('course_code', '').strip()
        if not name or not code:
            flash('Course name and code are required.', 'error')
        else:
            with db() as con:
                con.execute('INSERT INTO courses (user_id, course_name, course_code) VALUES (?, ?, ?)',
                            (session['user_id'], name, code))
            flash('Course added.', 'success')
        return redirect(url_for('courses'))
    with db() as con:
        rows = con.execute('SELECT * FROM courses WHERE user_id=? ORDER BY course_code', (session['user_id'],)).fetchall()
    return render_template('courses.html', courses=rows)


@app.route('/courses/<int:course_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_course(course_id):
    with db() as con:
        course = con.execute('SELECT * FROM courses WHERE id=? AND user_id=?', (course_id, session['user_id'])).fetchone()
        if not course:
            abort(404)
        if request.method == 'POST':
            name = request.form.get('course_name', '').strip()
            code = request.form.get('course_code', '').strip()
            if name and code:
                con.execute('UPDATE courses SET course_name=?, course_code=? WHERE id=? AND user_id=?',
                            (name, code, course_id, session['user_id']))
                flash('Course updated.', 'success')
                return redirect(url_for('courses'))
            flash('Both fields are required.', 'error')
    return render_template('edit_course.html', course=course)


@app.route('/courses/<int:course_id>/delete', methods=['POST'])
@login_required
def delete_course(course_id):
    with db() as con:
        con.execute('DELETE FROM assignments WHERE course_id=? AND user_id=?', (course_id, session['user_id']))
        con.execute('DELETE FROM courses WHERE id=? AND user_id=?', (course_id, session['user_id']))
    flash('Course and its assignments deleted.', 'success')
    return redirect(url_for('courses'))


@app.route('/assignments', methods=['GET', 'POST'])
@login_required
def assignments():
    if request.method == 'POST':
        with db() as con:
            values = valid_assignment(request.form, con)
            if values:
                con.execute('''INSERT INTO assignments (user_id, course_id, title, description, due_date, priority)
                    VALUES (?, ?, ?, ?, ?, ?)''', (session['user_id'], *values))
                flash('Assignment added.', 'success')
            else:
                flash('Please complete all assignment fields correctly.', 'error')
        return redirect(url_for('assignments'))
    with db() as con:
        course_rows = con.execute('SELECT * FROM courses WHERE user_id=? ORDER BY course_code', (session['user_id'],)).fetchall()
        items = con.execute('''SELECT a.*, c.course_code FROM assignments a JOIN courses c ON a.course_id=c.id
            WHERE a.user_id=? ORDER BY a.completed, a.due_date''', (session['user_id'],)).fetchall()
    return render_template('assignments.html', courses=course_rows, assignments=items, today=date.today().isoformat())


@app.route('/assignments/<int:assignment_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_assignment(assignment_id):
    with db() as con:
        item = con.execute('SELECT * FROM assignments WHERE id=? AND user_id=?',
                           (assignment_id, session['user_id'])).fetchone()
        if not item:
            abort(404)
        if request.method == 'POST':
            values = valid_assignment(request.form, con)
            if values:
                con.execute('''UPDATE assignments SET course_id=?, title=?, description=?, due_date=?, priority=?
                    WHERE id=? AND user_id=?''', (*values, assignment_id, session['user_id']))
                flash('Assignment updated.', 'success')
                return redirect(url_for('assignments'))
            flash('Please check the assignment details.', 'error')
        course_rows = con.execute('SELECT * FROM courses WHERE user_id=? ORDER BY course_code', (session['user_id'],)).fetchall()
    return render_template('edit_assignment.html', assignment=item, courses=course_rows)


@app.route('/assignments/<int:assignment_id>/toggle', methods=['POST'])
@login_required
def toggle_assignment(assignment_id):
    with db() as con:
        con.execute('''UPDATE assignments SET completed=CASE WHEN completed=1 THEN 0 ELSE 1 END
            WHERE id=? AND user_id=?''', (assignment_id, session['user_id']))
    return redirect(url_for('assignments'))


@app.route('/assignments/<int:assignment_id>/delete', methods=['POST'])
@login_required
def delete_assignment(assignment_id):
    with db() as con:
        con.execute('DELETE FROM assignments WHERE id=? AND user_id=?', (assignment_id, session['user_id']))
    flash('Assignment deleted.', 'success')
    return redirect(url_for('assignments'))


@app.route('/deadlines')
@login_required
def deadlines():
    with db() as con:
        items = con.execute('''SELECT a.*, c.course_code FROM assignments a JOIN courses c ON a.course_id=c.id
            WHERE a.user_id=? AND a.completed=0 ORDER BY a.due_date''', (session['user_id'],)).fetchall()
    return render_template('deadlines.html', assignments=items, today=date.today().isoformat())


init_db()

if __name__ == '__main__':
    app.run(debug=True)
