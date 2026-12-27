from datetime import timedelta
from .navigation import MODULES, SHOP
import re
import click
from flask import Blueprint, abort, redirect, render_template, request, session
from flask.cli import with_appcontext
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash
from .models import db, User, Role, Profile, Audit, now

auth = Blueprint("auth", __name__)
admin = Blueprint("admin", __name__, url_prefix="/admin")


def phone(value):
    number = re.sub(r"[ ()-]", "", value)
    if re.fullmatch(r"0[789][0-9]{9}", number):
        number = "+234" + number[1:]
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", number):
        raise ValueError("Enter a local mobile number or include the country code.")
    if number.startswith("+234") and not re.fullmatch(r"\+234[789][0-9]{9}", number):
        raise ValueError("Check your Nigerian mobile number.")
    return number


def new_user(email, password, role):
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email address.")
    if not 12 <= len(password) <= 128:
        raise ValueError("Use 12 to 128 characters for your password.")
    user = User(email=email, password_hash=generate_password_hash(password, method="pbkdf2:sha256:1000000"),
                roles=[Role.query.filter_by(name=role).one()])
    db.session.add(user)
    db.session.flush()
    db.session.add(Audit(user_id=user.id, action="created_" + role))
    return user


@click.command("create-admin")
@click.argument("email")
@click.password_option()
@with_appcontext
def create_admin(email, password):
    try:
        new_user(email.strip().lower(), password, "SUPER_ADMIN")
        db.session.commit()
    except (ValueError, IntegrityError):
        db.session.rollback()
        raise click.ClickException("Check email uniqueness and password length (12–128).")
    click.echo("Admin created.")


@auth.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("index.html", page="register")
    form = request.form
    try:
        name = form.get("name", "").strip()
        matric = form.get("matric", "").strip().upper()
        residence = form.get("residence", "").strip()
        if not (1 <= len(name) <= 120 and 1 <= len(matric) <= 50 and len(residence) <= 160):
            raise ValueError("Check name, matric number and residence.")
        if form.get("terms") != "yes":
            raise ValueError("Accept the demo terms and privacy notice to continue.")
        number = phone(form.get("phone", ""))
        user = new_user(form.get("email", "").strip().lower(), form.get("password", ""), "CUSTOMER")
        db.session.add(Profile(user_id=user.id, full_name=name, matric_no=matric,
                               whatsapp=number, residence=residence or None,
                               whatsapp_opt_in_at=now() if form.get("updates") == "yes" else None,
                               consent_version="demo-v1"))
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return render_template("index.html", page="register", error=str(exc)), 422
    except IntegrityError:
        db.session.rollback()
        return render_template("index.html", page="register", error="Email or matric number unavailable."), 409
    return redirect("/login?created=1")


@auth.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("index.html", page="login")
    email = request.form.get("email", "").strip().lower()
    user = User.query.filter_by(email=email, active=True).first()
    if not user or not check_password_hash(user.password_hash, request.form.get("password", "")):
        return render_template("index.html", page="login", error="Check your sign-in details."), 401
    db.session.add(Audit(user_id=user.id, action="login"))
    db.session.commit()
    session.clear()
    session.permanent = True
    session["uid"] = user.id
    return redirect("/")


@auth.post("/logout")
def logout():
    session.clear()
    return redirect("/login")


def current():
    if "uid" in session:
        return User.query.filter_by(id=session["uid"], active=True).first()





@auth.get("/")
@auth.get("/shop/<section>")
def home(section="home"):
    user = current()
    if not user:
        return redirect("/login")
    if "SUPER_ADMIN" in {role.name for role in user.roles}:
        return redirect("/admin/")
    if "CUSTOMER" not in {role.name for role in user.roles}:
        abort(403)
    if section not in SHOP:
        abort(404)
    return render_template("index.html", page=section, profile=db.session.get(Profile, user.id),
                           user=user, nav=SHOP)


@auth.post("/preferences")
def preferences():
    user = current()
    if not user or "CUSTOMER" not in {r.name for r in user.roles}:
        abort(403)
    profile = db.session.get(Profile, user.id)
    choice = request.form.get("updates")
    if choice not in ("on", "off"):
        abort(422)
    if bool(profile.whatsapp_opt_in_at) != (choice == "on"):
        profile.whatsapp_opt_in_at = now() if choice == "on" else None
        db.session.add(Audit(user_id=user.id, action="updates_" + choice))
        db.session.commit()
    return redirect("/shop/profile")


@admin.before_request
def check_admin():
    user = current()
    if not user:
        abort(401)
    if "SUPER_ADMIN" not in {role.name for role in user.roles}:
        abort(403)


@admin.get("/")
@admin.get("/<section>")
def dashboard(section="overview"):
    if section not in MODULES:
        abort(404)
    data = {}
    if section in ("overview", "customers"):
        base = Profile.query.join(User)
        data.update(count=base.count(), active=base.filter(User.active.is_(True)).count(),
                    opted=base.filter(Profile.whatsapp_opt_in_at.isnot(None)).count())
    if section == "customers":
        q = request.args.get("q", "").strip()[:80]
        if q:
            base = base.filter(Profile.full_name.contains(q, autoescape=True) |
                               (Profile.matric_no == q.upper()))
        index = max(1, min(request.args.get("p", 1, type=int), 100000))
        rows = base.add_columns(User.active).order_by(
            Profile.user_id.desc()).offset((index - 1) * 20).limit(21).all()
        data.update(q=q, rows=rows[:20], more=len(rows) > 20, index=index)
    if section in ("overview", "activity"):
        data["events"] = [(e.action, (e.created_at + timedelta(hours=1)).strftime("%d %b %Y · %H:%M"))
                          for e in Audit.query.order_by(Audit.id.desc()).limit(
                              4 if section == "overview" else 50)]
    return render_template("index.html", page=section, nav=MODULES, user=current(),
                           operator=True, **data)
