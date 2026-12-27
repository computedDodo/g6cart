from .photos import thumbnail
from flask import Response
import re
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP
from flask import abort, flash, jsonify, redirect, render_template, request, session
from sqlalchemy.exc import IntegrityError
from .models import (
    Audit,
    Category,
    Confirmation,
    DefaultRate,
    Price,
    Product,
    Source,
    Supplier,
    User,
    Profile,
    db,
)
from .navigation import MODULES

ICONS = {
    "basket": "🧺",
    "rice": "🍚",
    "produce": "🥬",
    "fruit": "🍊",
    "bread": "🍞",
    "oil": "🫗",
    "milk": "🥛",
    "eggs": "🥚",
    "tomatoes": "🍅",
    "fish": "🐟",
    "meat": "🥩",
    "drink": "🧃",
}


def field(key, limit=120, required=True):
    value = request.form.get(key, "").strip()
    if (required and not value) or len(value) > limit:
        raise ValueError("Check the " + key + " field.")
    return value


def number(name, places=2, positive=False):
    raw = field(name, 16)
    if not re.fullmatch(
        r"[0-9]{1," + str(12 - places) + r"}(?:\.[0-9]{1," + str(places) + "})?", raw
    ):
        raise ValueError(
            "Check "
            + name
            + ". Enter a non-negative number with up to "
            + str(places)
            + " decimal places."
        )
    value = Decimal(raw)
    if positive and not value:
        raise ValueError(name.title() + " must be positive.")
    return value


def identifier(name, args=None):
    raw = (request.form if args is None else args).get(name, "")
    if not re.fullmatch("[1-9][0-9]{0,17}", raw):
        abort(400)
    return int(raw)


def latest(model, **filters):
    return model.query.filter_by(**filters).order_by(model.id.desc()).first()


def calculate(cost, rule, amount):
    if rule in ("percent", "default"):
        price = cost * (1 + amount / 100)
    elif rule == "fixed":
        price = cost + amount
    elif rule == "override":
        price = amount
    else:
        raise ValueError("Unknown pricing method.")
    price = price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if price <= 0 or price >= 10**10:
        raise ValueError("Selling price outside supported range.")
    return price


def query_catalogue():
    # A newer confirmation invalidates a published price on the same source.
    last_price = (
        db.select(Price.product_id, db.func.max(Price.id).label("last"))
        .group_by(Price.product_id)
        .subquery()
    )
    last_stock = (
        db.select(Confirmation.source_id, db.func.max(Confirmation.id).label("last"))
        .group_by(Confirmation.source_id)
        .subquery()
    )
    return (
        db.session.query(Product, Price.sale, Category.name)
        .join(Category, Category.id == Product.category_id)
        .join(last_price, last_price.c.product_id == Product.id)
        .join(Price, Price.id == last_price.c.last)
        .join(Confirmation, Confirmation.id == Price.confirmation_id)
        .join(last_stock, last_stock.c.last == Confirmation.id)
        .join(Source, Source.id == Confirmation.source_id)
        .join(Supplier, Supplier.id == Source.supplier_id)
        .filter(
            Product.visible.is_(True),
            Supplier.active.is_(True),
            Confirmation.quantity > 0,
            Source.product_id == Product.id,
        )
        .order_by(Product.name, Product.id)
    )


def catalogue_data(section):
    if section != "home":
        return {}
    q = request.args.get("q", "").strip()[:80]
    category = request.args.get("category", "")[:80]
    from .ordering import windows, active_prices, remaining

    current, _ = windows()
    available = active_prices(current)
    base = query_catalogue().filter(Product.id.in_(list(available)))
    categories = sorted({name for _, _, name in base})
    if q:
        base = base.filter(Product.name.contains(q, autoescape=True))
    if category:
        base = base.filter(Category.name == category)
    items = [
        dict(
            product_id=p.id,
            price_id=available[p.id].id,
            available=remaining(available[p.id]) > 0,
            name=p.name,
            unit=p.unit,
            description=p.description,
            category=cat,
            image=ICONS.get(p.image, "🧺"),
            photo=f"/photos/{p.id}" if p.photo else None,
            price=format(price, ".2f"),
        )
        for p, price, cat in base
    ]
    return dict(items=items, categories=categories, q=q, category=category)


def stock_page(section):
    suppliers = Supplier.query.order_by(Supplier.name).all()
    categories = Category.query.order_by(Category.name).all()
    product = shop = None
    confirmations = []
    prices = []
    if request.args.get("edit"):
        key = identifier("edit", request.args)
        if section == "suppliers":
            shop = db.get_or_404(Supplier, key)
        else:
            product = db.get_or_404(Product, key)
            confirmations = (
                Confirmation.query.join(Source)
                .filter(Source.product_id == key)
                .order_by(Confirmation.id.desc())
                .all()
            )
            prices = (
                Price.query.filter_by(product_id=key).order_by(Price.id.desc()).all()
            )
    recent = {}
    for row in confirmations:
        recent.setdefault(row.source.supplier_id, row)
    public = {p.id: price for p, price, _ in query_catalogue()}
    q = request.args.get("q", "").strip()[:80]
    products = Product.query.order_by(Product.name)
    if q:
        products = products.filter(Product.name.contains(q, autoescape=True))
    return render_template(
        "index.html",
        page=section,
        operator=True,
        nav=MODULES,
        user=db.session.get(User, session["uid"]),
        suppliers=suppliers,
        shop=shop,
        categories=categories,
        products=products.all(),
        product=product,
        rate=latest(DefaultRate),
        recent=recent,
        confirmations=confirmations,
        prices=prices,
        public=public,
        icons=ICONS,
        q=q,
    )


def change(action, uid):
    if action == "supplier":
        shop = (
            db.get_or_404(Supplier, identifier("id"))
            if request.form.get("id")
            else Supplier(active=True)
        )
        shop.name = field("name")
        shop.location = field("location", 200)
        shop.contact = field("contact")
        shop.notes = field("notes", 300, False)
        db.session.add(shop)
        db.session.flush()
        return shop.id
    if action == "archive" or action == "restore":
        shop = db.get_or_404(Supplier, identifier("id"))
        if action == "archive":
            # Restoring a shop never republishes old prices automatically.
            for prod, _, _ in query_catalogue().filter(Supplier.id == shop.id):
                prod.visible = False
        shop.active = action == "restore"
        return shop.id
    if action == "category":
        cat = Category(name=field("name", 80))
        db.session.add(cat)
        db.session.flush()
        return cat.id
    if action == "rate":
        rate = DefaultRate(percent=number("percent"), actor_id=uid)
        db.session.add(rate)
        db.session.flush()
        return rate.id
    if action == "product":
        product = (
            db.get_or_404(Product, identifier("id"))
            if request.form.get("id")
            else Product(unit=field("unit", 48))
        )
        product.name = field("name")
        product.category_id = db.get_or_404(Category, identifier("category")).id
        product.description = field("description", 400, False)
        product.image = field("image", 24)
        if request.form.get("photo"):
            product.photo = thumbnail(request.form["photo"])
        elif request.form.get("remove_photo"):
            product.photo = None
        if product.image not in ICONS:
            abort(400)
        product.visible = False
        db.session.add(product)
        db.session.flush()
        return product.id
    product = (
        Product.query.filter_by(id=identifier("id")).with_for_update().first_or_404()
    )
    if action == "hide":
        product.visible = False
    elif action == "confirm":
        supplier = Supplier.query.filter_by(
            id=identifier("supplier"), active=True
        ).first_or_404()
        source = Source.query.filter_by(
            supplier_id=supplier.id, product_id=product.id
        ).first()
        if source is None:
            source = Source(product_id=product.id, supplier_id=supplier.id)
            db.session.add(source)
            db.session.flush()
        price = latest(Price, product_id=product.id)
        if price and price.confirmation.source_id == source.id:
            product.visible = False
        db.session.add(
            Confirmation(
                source=source,
                cost=number("cost", positive=True),
                quantity=number("quantity", 3),
                notes=field("notes", 300, False),
                actor_id=uid,
            )
        )
    elif action == "publish":
        record = db.get_or_404(Confirmation, identifier("confirmation"))
        if (
            record.source.product_id != product.id
            or not record.source.supplier.active
            or record.quantity <= 0
            or latest(Confirmation, source_id=record.source_id).id != record.id
        ):
            raise ValueError(
                "Choose a current, in-stock confirmation from an active shop."
            )
        rule = field("rule", 16)
        if rule == "default":
            rate = latest(DefaultRate)
            if not rate:
                raise ValueError(
                    "Set your default percentage in Pricing or select another method."
                )
            amount = rate.percent
        else:
            amount = number("amount")
        sale = calculate(record.cost, rule, amount)
        db.session.add(
            Price(
                product_id=product.id,
                confirmation=record,
                rule=rule,
                amount=amount,
                sale=sale,
                actor_id=uid,
            )
        )
        product.visible = True
    else:
        abort(404)
    return product.id


def attach_inventory(admin, auth):
    @admin.app_template_filter("wat")
    def wat(value):
        return (value + timedelta(hours=1)).strftime("%d %b %Y · %H:%M WAT")

    @admin.post("/stock/<action>")
    def write(action):
        dest = "/admin/" + (
            {
                "supplier": "suppliers",
                "archive": "suppliers",
                "restore": "suppliers",
                "rate": "pricing",
            }.get(action, "inventory")
        )
        try:
            key = change(action, session["uid"])
            db.session.add(Audit(user_id=session["uid"], action=f"{action} #{key}"))
            db.session.commit()
            flash(
                {
                    "supplier": "The supplier details have been saved.",
                    "archive": "The shop has been archived.",
                    "restore": "The shop has been restored. Republish any listings you want to show.",
                    "confirm": "Stock confirmation recorded. Check your selling price before publishing.",
                    "product": "Product saved. It will stay hidden until you publish a price.",
                    "publish": "Verified students can now see this product in the catalogue.",
                    "category": "The new category is ready to use.",
                    "hide": "The product is now hidden from students.",
                    "rate": "The default markup is ready for future publications.",
                }.get(action, "Saved successfully."),
                "success",
            )
            if action in ("product", "confirm", "publish", "hide"):
                dest += "?edit=" + str(key)
        except (IntegrityError, ValueError) as e:
            db.session.rollback()
            flash(
                str(e)
                if isinstance(e, ValueError)
                else "A matching record already exists. Check the name and pack size.",
                "error",
            )
            if action in (
                "product",
                "confirm",
                "publish",
                "hide",
                "supplier",
            ) and request.form.get("id"):
                dest += "?edit=" + str(identifier("id"))
        return redirect(dest)

    @auth.get("/photos/<int:pid>")
    def photo(pid):
        uid = session.get("uid")
        user = db.session.get(User, uid) if uid else None
        if not user or not user.active:
            abort(401)
        if "SUPER_ADMIN" in {r.name for r in user.roles}:
            product = db.get_or_404(Product, pid)
        else:
            product = query_catalogue().filter(Product.id == pid).first_or_404()[0]
        if not product.photo:
            abort(404)
        return Response(product.photo, mimetype="image/png")

    @auth.get("/api/v1/catalogue")
    def catalogue():
        uid = session.get("uid")
        user = db.session.get(User, uid) if uid else None
        if not user or not user.active:
            abort(401)
        if (
            "CUSTOMER" not in {r.name for r in user.roles}
            or db.session.get(Profile, uid).status != "verified"
        ):
            abort(403)
        return jsonify(success=True, data=catalogue_data("home")["items"])
