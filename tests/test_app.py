import re
import pytest
from flask_migrate import upgrade
from app import create_app
from app.models import db, Profile, User

data = dict(name="Demo Student", matric="ab/001", phone="08012345678",
            email="student@example.org", password="fictional test password", terms="yes")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("APP_ENV", "testing")
    app = create_app(dict(TESTING=True, SECRET_KEY="x"*40, SQLALCHEMY_DATABASE_URI="sqlite://"))
    with app.app_context():
        upgrade()
    return app.test_client()


def post(c, url, form):
    token = re.search(rb'name="csrf_token" value="([^"]+)"', c.get(url).data)[1].decode()
    return c.post(url, data=dict(form, csrf_token=token))


def test_customer(client):
    assert post(client, "/register", dict(data, role="SUPER_ADMIN")).status_code == 302
    assert post(client, "/login", data).status_code == 302
    assert b"Demo Student" in client.get("/").data
    assert client.get("/admin/").status_code == 403
    with client.application.app_context():
        profile = Profile.query.one()
        assert profile.whatsapp == "+2348012345678"
        assert profile.whatsapp_opt_in_at is None
        assert User.query.one().password_hash != data["password"]
    token = re.search(rb'name="csrf_token" value="([^"]+)"', client.get("/").data)[1].decode()
    assert client.post("/logout", data=dict(csrf_token=token)).status_code == 302
    assert client.get("/").location == "/login"


def test_consent_duplicate(client):
    assert post(client, "/register", dict(data, updates="yes")).status_code == 302
    assert post(client, "/register", dict(data, matric=" AB/001 ", email="another@example.com")).status_code == 409
    with client.application.app_context():
        assert Profile.query.one().whatsapp_opt_in_at
        assert User.query.count() == 1


def test_controls(client):
    assert client.get("/admin/").status_code == 401
    assert client.post("/register", data=data).status_code == 400
    assert post(client, "/register", dict(data, terms="")).status_code == 422
    assert post(client, "/register", dict(data, phone="123")).status_code == 422
    assert post(client, "/login", data).status_code == 401


def test_admin(client):
    result = client.application.test_cli_runner().invoke(args=["create-admin", data["email"]],
        input=(data["password"]+"\n")*2)
    assert result.exit_code == 0, result.output
    assert post(client, "/login", data).status_code == 302
    assert b"Operations" in client.get("/admin/").data
    with client.application.app_context():
        User.query.one().active = False
        db.session.commit()
    assert client.get("/admin/").status_code == 401


def test_student_navigation(client):
    post(client, "/register", data)
    post(client, "/login", data)
    for path in ("/", "/shop/profile", "/shop/orders", "/shop/cart"):
        assert client.get(path).status_code == 200
    for path in ("customers", "activity", "orders", "settings"):
        assert client.get("/admin/" + path).status_code == 403
    token = re.search(rb'name="csrf_token" value="([^"]+)"', client.get("/shop/profile").data)[1].decode()
    assert client.post("/preferences", data=dict(updates="on")).status_code == 400
    for value in ("on", "off"):
        assert client.post("/preferences", data=dict(updates=value, csrf_token=token)).status_code == 302
        with client.application.app_context():
            assert bool(Profile.query.one().whatsapp_opt_in_at) == (value == "on")


def test_directory(client):
    from app.navigation import MODULES
    post(client, "/register", data)
    email = "admin@example.org"
    client.application.test_cli_runner().invoke(args=["create-admin", email],
        input=(data["password"]+"\n")*2)
    post(client, "/login", dict(data, email=email))
    for key in MODULES:
        assert client.get("/admin/"+key).status_code == 200
    page = client.get("/admin/customers?q=ab%2F001").data
    assert b"Demo Student" in page
    assert b"AB/001" not in page and b"08012345678" not in page
    assert b"Demo Student" not in client.get("/admin/customers?q=absent").data
    assert b"Student registered" in client.get("/admin/activity").data
    assert client.get("/admin/missing").status_code == 404
