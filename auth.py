"""Database-backed account authentication."""
import os, re, secrets, hmac
from datetime import datetime, timezone
from urllib.parse import urlparse
from flask import abort, flash, redirect, render_template, request, session, url_for
from flask_login import LoginManager, UserMixin, current_user, login_required, login_user, logout_user
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func, UniqueConstraint
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "signin"
login_manager.login_message = "Please sign in to view this page."

class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    def set_password(self, password):
        self.password_hash = generate_password_hash(password, method="scrypt")
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class CompletedLesson(db.Model):
    __tablename__ = "completed_lessons"
    __table_args__ = (UniqueConstraint("user_id", "domain", "language", "tutorial", name="uq_user_lesson"),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    domain = db.Column(db.String(120), nullable=False)
    language = db.Column(db.String(12), nullable=False)
    tutorial = db.Column(db.String(255), nullable=False)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


@login_manager.user_loader
def load_user(user_id):
    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None

def init_auth(app):
    database_url = os.environ.get("DATABASE_URL")
    if database_url and database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    if not database_url:
        os.makedirs(app.instance_path, exist_ok=True)
        database_url = "sqlite:///" + os.path.join(app.instance_path, "users.db")
    app.config.update(SQLALCHEMY_DATABASE_URI=database_url, SQLALCHEMY_TRACK_MODIFICATIONS=False)
    db.init_app(app)
    login_manager.init_app(app)
    @app.context_processor
    def inject_auth_context():
        return {"auth_user": current_user, "csrf_token": get_csrf_token}
    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response
    with app.app_context():
        db.create_all()

def get_csrf_token():
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token

def validate_csrf():
    expected = session.get("_csrf_token", "")
    supplied = request.headers.get("X-CSRFToken") or request.form.get("csrf_token", "")
    if not expected or not supplied or not hmac.compare_digest(expected, supplied):
        abort(400, description="Invalid or missing CSRF token.")

def safe_next_url(target):
    if not target:
        return None
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc or not target.startswith("/") or target.startswith("//"):
        return None
    return target

def register_auth_routes(app):
    @app.route("/signup", methods=["GET", "POST"])
    def signup():
        if current_user.is_authenticated:
            return redirect(url_for("default_index"))
        if request.method == "POST":
            validate_csrf()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 254:
                flash("Enter a valid email address.", "danger")
            elif len(password) < 10 or len(password) > 128:
                flash("Password must contain between 10 and 128 characters.", "danger")
            elif User.query.filter(func.lower(User.email) == email).first():
                flash("An account with this email already exists. Please sign in.", "warning")
            else:
                user = User(email=email)
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                session.pop("_csrf_token", None)
                login_user(user)
                flash("Your account has been created.", "success")
                return redirect(url_for("default_index"))
        return render_template("auth.html", mode="signup")

    @app.route("/signin", methods=["GET", "POST"])
    def signin():
        if current_user.is_authenticated:
            return redirect(url_for("default_index"))
        if request.method == "POST":
            validate_csrf()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            user = User.query.filter(func.lower(User.email) == email).first()
            if user is None or not user.check_password(password):
                flash("Email or password is incorrect.", "danger")
            else:
                session.pop("_csrf_token", None)
                login_user(user)
                flash("You are signed in.", "success")
                return redirect(safe_next_url(request.args.get("next")) or url_for("default_index"))
        return render_template("auth.html", mode="signin")

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():
        validate_csrf()
        logout_user()
        session.clear()
        flash("You have been signed out.", "info")
        return redirect(url_for("default_index"))

    @app.route("/account")
    @login_required
    def account():
        return render_template("account.html")
