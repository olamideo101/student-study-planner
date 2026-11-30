# Student Study Planner

A local Flask and SQLite web app with lavender styling. Features: registration, login, courses, assignments, deadlines, and progress dashboard.

## Run

1. Install Python 3.10+.
2. `python -m pip install -r requirements.txt`
3. `python app.py`
4. Visit ## Live Website

[Launch Student Study Planner](https://student-study-planner-muq4.onrender.com/login)

## Existing data

If upgrading an existing project, back up `planner.db` and place the backup copy in the same folder as `app.py`. Do not delete the database. Existing users must have Werkzeug-compatible hashed passwords.

## Security

For local classroom demonstration only. Before deployment, set a strong `SECRET_KEY`, disable debug mode, add CSRF protection, HTTPS, rate limiting, and stronger validation.
