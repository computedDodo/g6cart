"""G6Cart scheduling and pending orders. All stored datetimes are naive UTC."""

from datetime import datetime, timedelta
from decimal import Decimal
import re
from uuid import uuid4
from flask import abort, flash, jsonify, redirect, request, session, current_app
from itsdangerous import URLSafeSerializer, BadSignature
from . import models as m
from .models import db, Window, WindowEvent, Listing, Order, OrderItem, CartLine, Price
from .inventory import query_catalogue

WAT = timedelta(hours=1)
ZERO = Decimal("0.00")
OPEN = "OPEN_FOR_ORDERS"
PENDING = "PENDING_PAYMENT"


def clock():
    return current_app.config.get("ORDER_CLOCK", m.now)()


def state(w, t=None):
    if w is None:
        return "NO_WINDOW"
    t = t or clock()
    if w.override in ("CANCELLED", "CLOSED", "PROCESSING", "COMPLETED"):
        return w.override
    if t >= w.ends:
        return "CLOSED"
    if t < w.starts:
        return "SCHEDULED"
    if t >= w.cutoff:
        return "CHECKOUT_CLOSED"
    return "PAUSED" if w.override == "PAUSED" else OPEN


def windows():
    t = clock()
    q = Window.query.filter(
        Window.override.in_(["AUTO", "PAUSED"]), Window.ends > t
    ).order_by(Window.starts)
    return q.filter(Window.starts <= t).first(), q.filter(Window.starts > t).first()


def describe(w):
    if not w:
        return None
    return dict(
        id=w.id,
        status=state(w),
        starts_at=w.starts.isoformat() + "Z",
        ends_at=w.ends.isoformat() + "Z",
        cutoff_at=w.cutoff.isoformat() + "Z",
        timezone="Africa/Lagos",
    )


def board():
    w, n = windows()
    return dict(
        window=w, upcoming=n, phase=state(w), server_time=clock().isoformat() + "Z"
    )


def student():
    user = db.session.get(m.User, session.get("uid")) if session.get("uid") else None
    if not user or not user.active:
        abort(401)
    p = db.session.get(m.Profile, user.id)
    if (
        not p
        or "CUSTOMER" not in {r.name for r in user.roles}
        or p.status != "verified"
        or p.revision != session.get("revision")
    ):
        abort(403)
    return user.id


def lock_writes():
    # First DB statement for sensitive writes. Serialize short mutations on both DB engines.
    db.session.execute(
        db.update(m.ScheduleLock)
        .where(m.ScheduleLock.id == 1)
        .values(version=m.ScheduleLock.version + 1)
    )


def require(ok, message):
    if not ok:
        raise ValueError(message)


def integer(s, limit=10**18):
    require(
        re.fullmatch("[1-9][0-9]{0,17}", str(s)) and int(s) <= limit,
        "Enter a valid positive whole number.",
    )
    return int(s)


def field(key, limit):
    v = request.form.get(key, "").strip()
    require(0 < len(v) <= limit, "Check the " + key + " field.")
    return v


def active_prices(w=None):
    q = query_catalogue().with_entities(Price)
    if w:
        q = q.join(Listing, Listing.price_id == Price.id).filter(
            Listing.window_id == w.id
        )
    return {p.product_id: p for p in q}


def window_event(w, action, reason):
    db.session.add(
        WindowEvent(
            window_id=w.id, actor_id=session["uid"], action=action, reason=reason
        )
    )
    db.session.add(m.Audit(user_id=session["uid"], action=f"window {w.id} {action}"))


def overlaps(start, end, exclude=None):
    q = Window.query.filter(
        Window.starts < end,
        Window.ends > start,
        Window.override.in_(["AUTO", "PAUSED"]),
    )
    if exclude:
        q = q.filter(Window.id != exclude)
    require(not q.first(), "These hours overlap an existing window.")


def list_prices(w):
    selected = {integer(v) for v in request.form.getlist("prices")}
    current = {p.id for p in active_prices().values()}
    require(
        selected and selected <= current,
        "Select current, confirmed products. Reload if a price changed.",
    )
    Listing.query.filter_by(window_id=w.id).delete()
    db.session.add_all(Listing(window_id=w.id, price_id=k) for k in selected)


def schedule():
    t = clock().replace(microsecond=0)
    if request.form.get("start_now"):
        start = t
    else:
        try:
            start = datetime.strptime(field("start", 20), "%Y-%m-%dT%H:%M") - WAT
        except ValueError:
            raise ValueError("Select a start date and time in Lagos.")
    count = integer(request.form.get("hours"), 24)
    require(
        start + timedelta(minutes=55) > t,
        "That first window has already reached its cutoff.",
    )
    overlaps(start, start + timedelta(hours=count))
    fee = request.form.get("fee", "").strip()
    require(
        not fee or re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,2})?", fee),
        "Check the delivery fee.",
    )
    grace = request.form.get("grace", "0")
    require(re.fullmatch("[0-9]{1,3}", grace), "Enter grace minutes between 0 and 999.")
    for i in range(count):
        a = start + timedelta(hours=i)
        w = Window(
            starts=a,
            ends=a + timedelta(hours=1),
            override="AUTO",
            pickup=field("pickup", 200),
            fee=Decimal(fee) if fee else None,
            grace=int(grace),
        )
        db.session.add(w)
        db.session.flush()
        list_prices(w)
        window_event(w, "schedule", "Confirmed selected products for this hour.")


def override():
    w = db.get_or_404(Window, integer(request.form.get("window")))
    require(
        integer(request.form.get("revision")) == w.revision,
        "This window changed. Reload and review it.",
    )
    t = clock().replace(microsecond=0)
    reason = field("reason", 300)
    action = request.form.get("action")
    phase = state(w, t)
    allowed = {
        "SCHEDULED": ["open", "cancel", "products"],
        OPEN: ["pause", "close", "extend", "cancel", "products"],
        "PAUSED": ["resume", "close", "extend", "cancel", "products"],
        "CHECKOUT_CLOSED": ["extend", "close", "cancel"],
        "CLOSED": ["reopen", "process"],
        "PROCESSING": ["complete"],
    }
    require(
        action in allowed.get(phase, []),
        "This action is unavailable in the current state.",
    )
    if action == "open":
        overlaps(t, w.ends, w.id)
        w.starts = t
    elif action in ("extend", "reopen"):
        minutes = integer(request.form.get("minutes"), 1440)
        if action == "reopen":
            require(minutes > 5, "Allow more than five minutes when reopening.")
            end = t + timedelta(minutes=minutes)
            overlaps(t, end, w.id)
            w.override = "AUTO"
            w.starts = t
        else:
            end = w.ends + timedelta(minutes=minutes)
            require(
                end - t > timedelta(minutes=5), "Extend beyond the five-minute buffer."
            )
            overlaps(w.ends, end, w.id)
        w.ends = end
        reason = f"+{minutes} min · {reason}"
        require(len(reason) <= 300, "Please shorten your reason.")
    elif action == "products":
        list_prices(w)
    else:
        w.override = {
            "pause": "PAUSED",
            "resume": "AUTO",
            "close": "CLOSED",
            "cancel": "CANCELLED",
            "process": "PROCESSING",
            "complete": "COMPLETED",
        }[action]
    if action in ("close", "cancel", "process", "reopen"):
        Order.query.filter_by(window_id=w.id, status=PENDING).update(
            {"status": "CANCELLED" if action == "cancel" else "PAYMENT_EXPIRED"}
        )
    w.revision += 1
    window_event(w, action, reason)


def status(order):
    if order.status == PENDING and clock() >= order.window.ends:
        return "PAYMENT_EXPIRED"
    return order.status


def admin_data(section):
    data = board()
    if section == "windows":
        data.update(
            all_windows=Window.query.order_by(Window.starts.desc()).all(),
            options=list(active_prices().values()),
            window_events=WindowEvent.query.order_by(WindowEvent.id.desc()).limit(30).all(),
            selected={(k.window_id, k.price_id) for k in Listing.query.all()},
        )
    elif section == "orders":
        q = Order.query
        if request.args.get("window", "").isdigit():
            q = q.filter_by(window_id=int(request.args["window"]))
        data.update(
            orders=q.order_by(Order.id.desc()).all(),
            all_windows=Window.query.order_by(Window.starts.desc()).all(),
        )
    return data


def remaining(price):
    # Pending orders reserve this confirmation until the end of their window.
    used = (
        db.session.query(db.func.sum(OrderItem.quantity))
        .join(Order, Order.id == OrderItem.order_id)
        .join(Window, Window.id == Order.window_id)
        .filter(
            OrderItem.confirmation_id == price.confirmation_id,
            db.or_(
                Order.status == "PAID",
                db.and_(Order.status == PENDING, Window.ends > clock()),
            ),
        )
        .scalar()
        or 0
    )
    return int(price.confirmation.quantity) - used


def change_cart(uid):
    pid = integer(request.form.get("product"))
    line = CartLine.query.filter_by(user_id=uid, product_id=pid).first()
    action = request.form.get("action")
    if action == "remove":
        if line:
            db.session.delete(line)
        return
    require(action in ("set", "add"), "Invalid cart action.")
    w, _ = windows()
    price = active_prices(w).get(pid)
    require(
        price and str(price.id) == request.form.get("price"),
        "The item or price changed. Review the catalogue.",
    )
    qty = integer(request.form.get("quantity"), 999999)
    if line and action == "add":
        require(
            line.price_id == price.id, "Accept the latest price in your cart first."
        )
        qty += line.quantity
    require(
        qty <= min(999999, remaining(price)),
        "That many packs are unavailable. Try a smaller quantity.",
    )
    if not line:
        line = CartLine(user_id=uid, product_id=pid)
        db.session.add(line)
    line.price_id = price.id
    line.quantity = qty


def cart(uid, w):
    prices = active_prices(w)
    rows = []
    total = ZERO
    for line in CartLine.query.filter_by(user_id=uid).order_by(CartLine.product_id):
        p = prices.get(line.product_id)
        issue = ""
        if not p:
            issue = "Unavailable in this window"
        elif line.price_id != p.id:
            issue = "Price changed. Update to accept."
        elif line.quantity > remaining(p):
            issue = "Insufficient stock"
        line_total = (p or line.price).sale * line.quantity
        total += line_total
        rows.append((line, p, line_total, issue))
    return rows, total


def signer():
    return URLSafeSerializer(current_app.secret_key, salt="g6cart-order-quote")


def snapshot(uid, w, rows):
    return [
        uid,
        w.id,
        w.revision,
        [[line.product_id, line.price_id, line.quantity] for line, *_ in rows],
    ]


def cart_data(uid):
    data = board()
    w = data["window"]
    rows, total = cart(uid, w)
    valid = bool(rows) and not any(x[3] for x in rows)
    quote = (
        signer().dumps([uuid4().hex, snapshot(uid, w, rows)])
        if valid and data["phase"] == OPEN
        else None
    )
    return dict(**data, rows=rows, subtotal=total, quote=quote, valid=valid)


def checkout(uid, form):
    try:
        token, expected = signer().loads(form.get("quote", ""))
    except (BadSignature, TypeError, ValueError):
        raise ValueError("Reload your cart to confirm the latest order.")
    require(expected[0] == uid, "This checkout belongs to another account.")
    previous = Order.query.filter_by(token=token, user_id=uid).first()
    if previous:
        return previous
    w, _ = windows()
    require(state(w) == OPEN, "Checkout is closed. Check the next window.")
    rows, total = cart(uid, w)
    require(
        rows and snapshot(uid, w, rows) == expected and not any(r[3] for r in rows),
        "Cart, stock, price or window changed. Review your cart before placing the order.",
    )
    method = form.get("method")
    require(method in ("pickup", "delivery"), "Choose pickup or delivery.")
    fee = ZERO
    location = w.pickup
    instructions = ""
    if method == "delivery":
        require(w.fee is not None, "Delivery is unavailable for this window.")
        fee = w.fee
        location = form.get("location", "")
        instructions = form.get("instructions", "")
        require(
            isinstance(location, str)
            and isinstance(instructions, str)
            and 0 < len(location.strip()) <= 200
            and 0 < len(instructions.strip()) <= 300,
            "Enter the delivery location and instructions.",
        )
    require(total + fee < 10**10, "Order total exceeds the supported limit.")
    w.sequence += 1
    order = Order(
        user_id=uid,
        window_id=w.id,
        public_ref=f"{w.id:02d}-{w.sequence:03d}",
        token=token,
        status=PENDING,
        method=method,
        location=location.strip(),
        instructions=instructions.strip(),
        subtotal=total,
        fee=fee,
        total=total + fee,
        currency="NGN",
    )
    db.session.add(order)
    for line, p, amount, _ in rows:
        c = p.confirmation
        order.items.append(
            OrderItem(
                product_id=line.product_id,
                price_id=p.id,
                confirmation_id=c.id,
                supplier_id=c.source.supplier_id,
                cost=c.cost,
                name=line.product.name,
                unit=line.product.unit,
                quantity=line.quantity,
                sale=p.sale,
                total=amount,
            )
        )
        db.session.delete(line)
    db.session.add(m.Audit(user_id=uid, action="checkout " + order.public_ref))
    db.session.flush()
    require(
        state(w) == OPEN,
        "Checkout closed while you were confirming. Your cart was preserved.",
    )
    return order


def customer_data(section, uid):
    if section == "cart":
        return cart_data(uid)
    if section == "orders":
        return dict(
            orders=Order.query.filter_by(user_id=uid).order_by(Order.id.desc()).all()
        )
    if section == "home":
        return board()
    return {}


def attach(admin, auth):
    admin.add_app_template_filter(
        lambda v: (v + WAT).strftime("%d %b %Y · %H:%M:%S WAT"), "wat_exact"
    )
    admin.add_app_template_global(state, "window_state")
    admin.add_app_template_global(status, "order_state")

    @admin.post("/windows/<action>")
    def manage(action):
        if action not in ("schedule", "override"):
            abort(404)
        try:
            schedule() if action == "schedule" else override()
            db.session.commit()
            flash("Order schedule updated.", "success")
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), "error")
        return redirect("/admin/windows")

    @auth.get("/api/v1/windows/<which>")
    def window_api(which):
        student()
        if which not in ("current", "next"):
            abort(404)
        w, n = windows()
        return jsonify(
            success=True,
            data=describe(w if which == "current" else n),
            server_time=clock().isoformat() + "Z",
        )

    @auth.post("/cart")
    def edit_cart():
        uid = student()
        try:
            change_cart(uid)
            db.session.commit()
            flash("Your cart has been updated.", "success")
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), "error")
        return redirect("/shop/cart")

    @auth.post("/api/v1/cart/validate")
    def validate():
        data = cart_data(student())
        return jsonify(
            success=True,
            data=dict(
                valid=data["valid"],
                status=data["phase"],
                quote=data["quote"],
                subtotal=str(data["subtotal"]),
                window=describe(data["window"]),
            ),
        )

    @auth.post("/checkout")
    @auth.post("/api/v1/orders/checkout")
    def place():
        uid = student()
        api = request.path.startswith("/api/")
        form = request.get_json() if request.is_json else request.form
        if not hasattr(form, "get"):
            abort(400)
        try:
            order = checkout(uid, form)
            db.session.commit()
            if api:
                return jsonify(
                    success=True,
                    data=dict(
                        reference=order.public_ref,
                        status=status(order),
                        total=str(order.total),
                    ),
                )
            flash(
                f"Order {order.public_ref} saved. Payment is pending. No money has been taken.",
                "success",
            )
            return redirect("/shop/orders")
        except ValueError as exc:
            db.session.rollback()
            if api:
                code = (
                    "WINDOW_CHECKOUT_CLOSED"
                    if "closed" in str(exc)
                    else "CART_REVIEW_REQUIRED"
                )
                return jsonify(
                    success=False, error=dict(code=code, message=str(exc))
                ), 409
            flash(str(exc), "error")
            return redirect("/shop/cart")
