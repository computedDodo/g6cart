import re
import pytest
from flask_migrate import upgrade
from app import create_app
from app.models import db, Profile, User

data = dict(
    name="Demo Student",
    matric="ab/001",
    phone="08012345678",
    email="student@example.org",
    password="fictional test password",
    terms="yes",
)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("APP_ENV", "testing")
    app = create_app(
        dict(TESTING=True, SECRET_KEY="x" * 40, SQLALCHEMY_DATABASE_URI="sqlite://")
    )
    with app.app_context():
        upgrade()
    return app.test_client()


def post(c, url, form):
    token = re.search(rb'name="csrf_token" value="([^"]+)"', c.get(url).data)[
        1
    ].decode()
    return c.post(url, data=dict(form, csrf_token=token))


def test_customer(client):
    assert post(client, "/register", dict(data, role="SUPER_ADMIN")).status_code == 302
    approve_fixture(client)
    assert post(client, "/login", data).status_code == 302
    assert b"Demo Student" in client.get("/").data
    assert client.get("/admin/").status_code == 403
    with client.application.app_context():
        profile = Profile.query.one()
        assert profile.whatsapp == "+2348012345678"
        assert profile.whatsapp_opt_in_at is None
        assert User.query.one().password_hash != data["password"]
    token = re.search(rb'name="csrf_token" value="([^"]+)"', client.get("/").data)[
        1
    ].decode()
    assert client.post("/logout", data=dict(csrf_token=token)).status_code == 302
    assert client.get("/").location == "/login"


def test_consent_duplicate(client):
    assert post(client, "/register", dict(data, updates="yes")).status_code == 302
    assert (
        post(
            client,
            "/register",
            dict(data, matric=" AB/001 ", email="another@example.com"),
        ).status_code
        == 409
    )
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
    result = client.application.test_cli_runner().invoke(
        args=["create-admin", data["email"]], input=(data["password"] + "\n") * 2
    )
    assert result.exit_code == 0, result.output
    assert post(client, "/login", data).status_code == 302
    assert b"Operations" in client.get("/admin/").data
    with client.application.app_context():
        User.query.one().active = False
        db.session.commit()
    assert client.get("/admin/").status_code == 401


def test_student_navigation(client):
    post(client, "/register", data)
    approve_fixture(client)
    post(client, "/login", data)
    for path in ("/", "/shop/profile", "/shop/orders", "/shop/cart"):
        assert client.get(path).status_code == 200
    for path in ("customers", "activity", "orders", "settings"):
        assert client.get("/admin/" + path).status_code == 403
    token = re.search(
        rb'name="csrf_token" value="([^"]+)"', client.get("/shop/profile").data
    )[1].decode()
    assert client.post("/preferences", data=dict(updates="on")).status_code == 400
    for value in ("on", "off"):
        assert (
            client.post(
                "/preferences", data=dict(updates=value, csrf_token=token)
            ).status_code
            == 302
        )
        with client.application.app_context():
            assert bool(Profile.query.one().whatsapp_opt_in_at) == (value == "on")


def test_directory(client):
    from app.navigation import MODULES

    post(client, "/register", data)
    email = "admin@example.org"
    client.application.test_cli_runner().invoke(
        args=["create-admin", email], input=(data["password"] + "\n") * 2
    )
    post(client, "/login", dict(data, email=email))
    for key in MODULES:
        assert client.get("/admin/" + key).status_code == 200
    page = client.get("/admin/customers?q=ab%2F001").data
    assert b"Demo Student" in page
    assert b"AB/001" not in page and b"08012345678" not in page
    assert b"Demo Student" not in client.get("/admin/customers?q=absent").data
    assert b"Student registered" in client.get("/admin/activity").data
    assert client.get("/admin/missing").status_code == 404


def approve_fixture(client):
    with client.application.app_context():
        Profile.query.one().status = "verified"
        db.session.commit()


def admin_for(c):
    other = c.application.test_client()
    address = "operator@example.org"
    result = c.application.test_cli_runner().invoke(
        args=["create-admin", address], input=(data["password"] + "\n") * 2
    )
    assert result.exit_code == 0
    assert post(other, "/login", dict(data, email=address)).status_code == 302
    return other


def send(c, path, **values):
    token = re.search(rb'name="csrf_token" value="([^"]+)"', c.get("/admin/").data)[
        1
    ].decode()
    return c.post(path, data=dict(values, csrf_token=token))


def test_review(client):
    from app.models import Review

    post(client, "/register", dict(data, status="verified"))
    assert b"under review" in post(client, "/login", data).data
    a = admin_for(client)
    link = "/admin/customers/1"
    assert a.get(link).status_code == 200
    assert a.post(link, data={"action": "approve"}).status_code == 400
    assert send(a, link, action="approve", revision=0).status_code == 302
    assert send(a, link, action="approve", revision=0).status_code == 409
    post(client, "/login", data)
    assert client.get("/shop/cart").status_code == 200
    send(a, link, action="suspend", revision=1, reason="check identity")
    assert client.get("/shop/cart").status_code == 403
    assert post(client, "/login", data).status_code == 403
    send(a, link, action="reactivate", revision=2)
    assert post(client, "/login", data).status_code == 302
    with client.application.app_context():
        assert Review.query.count() == 3
        assert Review.query.first().actor_id == 2


def test_reject(client):
    post(client, "/register", data)
    a = admin_for(client)
    link = "/admin/customers/1"
    send(a, link, action="reject", revision=0)
    assert b"Pending" in a.get(link).data
    send(a, link, action="reject", revision=0, reason="mismatch")
    assert b"declined" in post(client, "/login", data).data
    send(a, link, action="reopen", revision=1)
    assert b"under review" in post(client, "/login", data).data


def test_migration(monkeypatch):
    from sqlalchemy import text

    monkeypatch.setenv("APP_ENV", "testing")
    app = create_app(
        dict(TESTING=True, SECRET_KEY="x" * 40, SQLALCHEMY_DATABASE_URI="sqlite://")
    )
    with app.app_context():
        upgrade(revision="d305002775dc")
        db.session.execute(
            text(
                "INSERT INTO users (id,email,password_hash,active,created_at) VALUES (1,'s@example.org','saved',1,CURRENT_TIMESTAMP),(2,'a@example.org','saved',1,CURRENT_TIMESTAMP)"
            )
        )
        db.session.execute(text("INSERT INTO user_roles VALUES (1,1),(2,2)"))
        db.session.execute(
            text(
                "INSERT INTO customer_profiles(user_id,full_name,matric_no,whatsapp,accepted_at,consent_version) VALUES (1,'Legacy','LEG01','+2348012345678',CURRENT_TIMESTAMP,'demo-v1')"
            )
        )
        db.session.commit()
        upgrade()
        assert Profile.query.one().status == "pending"
        assert db.session.get(User, 1).password_hash == "saved"
    c = app.test_client()
    with c.session_transaction() as session:
        session["uid"] = 1
    assert c.get("/shop/orders").status_code == 403
    with c.session_transaction() as session:
        session["uid"] = 2
    assert c.get("/admin/").status_code == 200


def test_stock(client):
    from app.models import Price, Confirmation

    post(client, "/register", data)
    approve_fixture(client)
    post(client, "/login", data)
    a = admin_for(client)

    def change(action, **values):
        assert send(a, "/admin/stock/" + action, **values).status_code == 302

    change(
        "supplier",
        name="Secret shop",
        contact="private",
        location="street",
        notes="hidden",
    )
    change("category", name="Grains")
    change("product", name="Rice", unit="1 kg", category=1, image="rice")
    assert a.get("/admin/inventory?edit=1").status_code == 200
    change(
        "confirm", id=1, supplier=1, quantity="12", cost="100.05", notes="confidential"
    )
    change("rate", percent="10")
    assert a.get("/admin/inventory?edit=1").status_code == 200
    api = "/api/v1/catalogue"
    assert client.get(api).json["data"] == []
    change("publish", id=1, confirmation=1, rule="default")
    assert client.get(api).json["data"][0]["price"] == "110.06"
    assert a.get("/admin/inventory?edit=1").status_code == 200
    for url in ("/", api):
        body = client.get(url).data
        assert b"Rice" in body
        for hidden in (
            b"Secret shop",
            b"private",
            b"confidential",
            b"100.05",
            b"supplier_id",
        ):
            assert hidden not in body
    token = re.search(rb'name="csrf_token" value="([^"]+)"', client.get("/").data)[
        1
    ].decode()
    assert (
        client.post("/admin/stock/hide", data=dict(id=1, csrf_token=token)).status_code
        == 403
    )
    change("publish", id=1, confirmation=1, rule="fixed", amount="25")
    change("publish", id=1, confirmation=1, rule="override", amount="150")
    assert client.get(api).json["data"][0]["price"] == "150.00"
    change("archive", id=1)
    assert not client.get(api).json["data"]
    change("restore", id=1)
    assert not client.get(api).json["data"]
    change("confirm", id=1, supplier=1, quantity="0", cost="200")
    change("publish", id=1, confirmation=1, rule="percent", amount="5")
    assert not client.get(api).json["data"]
    change("confirm", id=1, supplier=1, quantity="-2", cost="1")
    with client.application.app_context():
        assert Confirmation.query.count() == 2
        assert [str(p.sale) for p in Price.query.order_by(Price.id)] == [
            "110.06",
            "125.05",
            "150.00",
        ]


def test_alternative_source_and_photo(client):
    import base64
    from app.models import Product

    post(client, "/register", data)
    approve_fixture(client)
    post(client, "/login", data)
    a = admin_for(client)

    def change(action, **values):
        assert send(a, "/admin/stock/" + action, **values).status_code == 302

    for name in ["First", "Second"]:
        change("supplier", name=name, contact="private", location="street")
    change("category", name="Vegetables")
    photo = base64.b64encode(bytes(128 * 128 * 3)).decode()
    change(
        "product", name="Tomato", unit="1 kg", category=1, image="tomatoes", photo=photo
    )
    assert client.get("/photos/1").status_code == 404
    change("confirm", id=1, supplier=1, quantity="10", cost="300")
    change("publish", id=1, confirmation=1, rule="percent", amount="10")
    change("confirm", id=1, supplier=2, quantity="1.5", cost="400")
    assert client.get("/photos/1").data.startswith(b"\x89PNG")
    api = "/api/v1/catalogue"
    assert client.get(api).json["data"][0]["price"] == "330.00"
    change("publish", id=1, confirmation=2, rule="percent", amount="15")
    assert client.get(api).json["data"][0]["price"] == "460.00"
    change("confirm", id=1, supplier=2, quantity="0", cost="400")
    assert not client.get(api).json["data"]
    with client.application.app_context():
        assert not Product.query.one().visible


def test_feedback(client):
    post(client, "/register", data)
    page = client.get("/login")
    assert b'data-kind="registered"' in page.data
    assert b'data-kind="registered"' not in client.get("/login").data
    blocked = post(client, "/login", data)
    assert b'data-kind="pending"' in blocked.data
    assert b'id="feedback"' in blocked.data
    error = post(client, "/login", dict(data, password="wrong password"))
    assert b'data-kind="error"' in error.data
    assert b'role="alert"' not in error.data.split(b"</noscript>")[-1]
    assert (
        b'data-kind="failure"'
        in client.get("/missing", headers={"Accept": "text/html"}).data
    )
    assert client.get("/api/v1/catalogue").is_json


@pytest.fixture
def shop(client):
    from datetime import datetime

    t = [datetime(2026, 12, 27, 7)]
    client.application.config["ORDER_CLOCK"] = lambda: t[0]
    post(client, "/register", data)
    approve_fixture(client)
    post(client, "/login", data)
    a = admin_for(client)

    def stock(op, **kw):
        assert send(a, "/admin/stock/" + op, **kw).status_code == 302

    stock("category", name="Food")
    for i, label in enumerate(["Rice", "Beans"], 1):
        stock(
            "supplier",
            name="Private shop " + str(i),
            location="Lafia",
            contact="Private",
        )
        stock("product", name=label, unit="1 kg", image="rice", category=1)
        stock("confirm", id=i, supplier=i, cost="1000", quantity="3")
        stock("publish", id=i, confirmation=i, rule="percent", amount="10")
    schedule = dict(
        start="2026-12-27T08:00",
        hours="2",
        prices=["1", "2"],
        pickup="Gate 2",
        fee="250",
    )
    assert send(a, "/admin/windows/schedule", **schedule).status_code == 302
    assert b"Recent changes" in a.get("/admin/windows").data
    assert (
        client.get("/api/v1/windows/current").json["data"]["status"]
        == "OPEN_FOR_ORDERS"
    )

    def write(path, **kw):
        token = re.search(
            rb'name="csrf_token" value="([^"]+)"', client.get("/shop/cart").data
        )[1].decode()
        return client.post(path, data=dict(kw, csrf_token=token))

    for i in (1, 2):
        write("/cart", product=i, price=i, quantity=1, action="add")
    quote = write("/api/v1/cart/validate").json["data"]["quote"]
    assert quote
    return a, t, write, quote, schedule


def test_cutoff(client, shop):
    from datetime import datetime
    from app.models import Order, CartLine

    a, t, write, quote, schedule = shop
    t[0] = datetime(2026, 12, 27, 7, 55)
    assert (
        client.get("/api/v1/windows/current").json["data"]["status"]
        == "CHECKOUT_CLOSED"
    )
    r = write("/api/v1/orders/checkout", method="pickup", quote=quote)
    assert r.status_code == 409 and r.json["error"]["code"] == "WINDOW_CHECKOUT_CLOSED"
    assert b'id="place" disabled' in client.get("/shop/cart").data
    t[0] = datetime(2026, 12, 27, 8)
    assert client.get("/api/v1/windows/current").json["data"]["id"] == 2
    assert (
        write("/api/v1/orders/checkout", method="pickup", quote=quote).status_code
        == 409
    )
    with client.application.app_context():
        assert not Order.query.count() and CartLine.query.count() == 2


def test_checkout(client, shop):
    from datetime import datetime
    from app.models import Order

    a, t, write, quote, schedule = shop
    t[0] = datetime(2026, 12, 27, 7, 54, 59)
    payload = dict(method="delivery", quote=quote, total="1", status="PAID")
    path = "/api/v1/orders/checkout"
    assert write(path, **payload).status_code == 409
    payload.update(location="Hostel 5", instructions="Call at gate")
    for i in range(2):
        result = write(path, **payload)
        assert result.json["data"] == dict(
            reference="01-001", status="PENDING_PAYMENT", total="2450.00"
        )
    assert b"01-001" in a.get("/admin/orders?window=1").data
    send(
        a, "/admin/stock/publish", id=1, confirmation=1, rule="override", amount="2000"
    )
    with client.application.app_context():
        order = Order.query.one()
        assert len(order.items) == 2 and order.items[0].sale == 1100
    body = client.get("/shop/orders").data
    assert b"2450.00" in body and b"Private shop" not in body
    t[0] = datetime(2026, 12, 27, 8)
    assert b"Payment Expired" in client.get("/shop/orders").data


def test_cart_changes(client, shop):
    from app.models import Order

    a, t, write, quote, schedule = shop
    write("/cart", product=1, price=1, quantity=5, action="set")
    assert write("/api/v1/cart/validate").json["data"]["subtotal"] == "2200.00"
    write("/cart", product=1, price=1, quantity=2, action="set")
    path = "/api/v1/orders/checkout"
    assert write(path, method="pickup", quote=quote).status_code == 409
    updated = write("/api/v1/cart/validate").json["data"]["quote"]
    send(a, "/admin/stock/publish", id=1, confirmation=1, rule="override", amount=1300)
    assert write(path, method="pickup", quote=updated).status_code == 409
    write("/cart", product=1, action="remove")
    pickup = write("/api/v1/cart/validate").json["data"]["quote"]
    assert write("/checkout", method="pickup", quote=pickup).location == "/shop/orders"
    with client.application.app_context():
        assert Order.query.one().total == 1100


def test_window_controls(client, shop):
    from app.models import Window, WindowEvent

    a, t, write, quote, schedule = shop
    assert write("/admin/windows/schedule", **schedule).status_code == 403
    send(a, "/admin/windows/schedule", **schedule)

    def override(action, revision, reason="Demo"):
        send(
            a,
            "/admin/windows/override",
            action=action,
            revision=revision,
            window=1,
            reason=reason,
            minutes=10,
        )

    override("pause", 1, "")
    override("extend", 1)
    override("pause", 1)
    assert client.get("/api/v1/windows/current").json["data"]["status"] == "PAUSED"
    assert (
        write("/api/v1/orders/checkout", method="pickup", quote=quote).status_code
        == 409
    )
    override("resume", 2)
    override("cancel", 3)
    with client.application.app_context():
        assert Window.query.count() == 2
        assert WindowEvent.query.count() == 5
        assert db.session.get(Window, 1).override == "CANCELLED"


def test_stock_hold_and_owner_scope(client, shop):
    from datetime import datetime
    from app.models import Order

    a, t, write, quote, schedule = shop
    other = client.application.test_client()
    second = dict(
        data, email="second@example.org", matric="ABC123", name="Another student"
    )
    post(other, "/register", second)
    with client.application.app_context():
        Profile.query.filter_by(matric_no="ABC123").one().status = "verified"
        db.session.commit()
    post(other, "/login", second)

    def submit(path, **kw):
        token = re.search(
            rb'name="csrf_token" value="([^"]+)"', other.get("/shop/cart").data
        )[1].decode()
        return other.post(path, data=dict(kw, csrf_token=token))

    submit("/cart", action="add", product=1, price=1, quantity=3)
    other_quote = submit("/api/v1/cart/validate").json["data"]["quote"]
    path = "/api/v1/orders/checkout"
    assert submit(path, quote=quote, method="pickup").status_code == 409
    assert write(path, quote=quote, method="pickup").status_code == 200
    assert submit(path, quote=other_quote, method="pickup").status_code == 409
    assert b"01-001" not in other.get("/shop/orders").data
    t[0] = datetime(2026, 12, 27, 8)
    fresh = submit("/api/v1/cart/validate").json["data"]["quote"]
    assert (
        submit(path, quote=fresh, method="pickup").json["data"]["reference"] == "02-001"
    )
    with client.application.app_context():
        assert Order.query.count() == 2
