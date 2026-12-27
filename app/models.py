from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import BigInteger, Integer

db = SQLAlchemy()
Key = BigInteger().with_variant(Integer, "sqlite")


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


members = db.Table(
    "user_roles",
    db.Column("user_id", Key, db.ForeignKey("users.id"), primary_key=True),
    db.Column("role_id", Key, db.ForeignKey("roles.id"), primary_key=True),
)


class Role(db.Model):
    __tablename__ = "roles"
    id = db.Column(Key, primary_key=True)
    name = db.Column(db.String(32), unique=True, nullable=False)


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(Key, primary_key=True)
    email = db.Column(db.String(254), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    roles = db.relationship(Role, secondary=members)


class Profile(db.Model):
    __tablename__ = "customer_profiles"
    status = db.Column(
        db.String(16), nullable=False, default="pending", server_default="pending"
    )
    revision = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    user_id = db.Column(Key, db.ForeignKey("users.id"), primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    matric_no = db.Column(db.String(50), nullable=False, unique=True)
    whatsapp = db.Column(db.String(16), nullable=False)
    residence = db.Column(db.String(160))
    accepted_at = db.Column(db.DateTime, default=now, nullable=False)
    whatsapp_opt_in_at = db.Column(db.DateTime)
    consent_version = db.Column(db.String(30), nullable=False)


class Audit(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(Key, primary_key=True)
    user_id = db.Column(Key, db.ForeignKey("users.id"), nullable=False)
    action = db.Column(db.String(64), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)


class Review(db.Model):
    __tablename__ = "student_reviews"
    id = db.Column(Key, primary_key=True)
    student_id = db.Column(
        Key, db.ForeignKey("customer_profiles.user_id"), nullable=False, index=True
    )
    actor_id = db.Column(Key, db.ForeignKey("users.id"), nullable=False)
    actor = db.relationship(User)
    action = db.Column(db.String(24), nullable=False)
    reason = db.Column(db.String(300), nullable=False)
    recorded = db.Column(db.DateTime, default=now, nullable=False)


def pk():
    return db.Column(Key, primary_key=True)


def ref(table):
    return db.Column(Key, db.ForeignKey(table + ".id"), nullable=False, index=True)


def label(size=120):
    return db.Column(db.String(size), nullable=False)


class Supplier(db.Model):
    __tablename__ = "suppliers"
    id = pk()
    name = db.Column(db.String(120), nullable=False, unique=True)
    contact = label()
    location = label(200)
    notes = label(300)
    active = db.Column(db.Boolean, nullable=False, default=True)


class Category(db.Model):
    __tablename__ = "categories"
    id = pk()
    name = db.Column(db.String(80), nullable=False, unique=True)


class Product(db.Model):
    __tablename__ = "products"
    id = pk()
    category_id = ref("categories")
    category = db.relationship(Category)
    name = label()
    unit = label(48)
    description = label(400)
    image = label(24)
    photo = db.Column(db.LargeBinary, nullable=True)
    visible = db.Column(db.Boolean, default=False, nullable=False)
    __table_args__ = (db.UniqueConstraint("name", "unit", name="uq_product_pack"),)


class Source(db.Model):
    __tablename__ = "product_sources"
    id = pk()
    product_id = ref("products")
    supplier_id = ref("suppliers")
    product = db.relationship(Product, backref="sources")
    supplier = db.relationship(Supplier)
    __table_args__ = (
        db.UniqueConstraint("product_id", "supplier_id", name="uq_source"),
    )


class Confirmation(db.Model):
    __tablename__ = "stock_confirmations"
    id = pk()
    source_id = ref("product_sources")
    source = db.relationship(Source)
    quantity = db.Column(db.Numeric(12, 3), nullable=False)
    cost = db.Column(db.Numeric(12, 2), nullable=False)
    notes = label(300)
    actor_id = ref("users")
    actor = db.relationship(User)
    recorded = db.Column(db.DateTime, default=now, nullable=False)


class Price(db.Model):
    __tablename__ = "price_versions"
    id = pk()
    product_id = ref("products")
    confirmation_id = ref("stock_confirmations")
    confirmation = db.relationship(Confirmation)
    rule = label(16)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    sale = db.Column(db.Numeric(12, 2), nullable=False)
    actor_id = ref("users")
    actor = db.relationship(User)
    recorded = db.Column(db.DateTime, default=now, nullable=False)


class DefaultRate(db.Model):
    __tablename__ = "default_rates"
    id = pk()
    percent = db.Column(db.Numeric(12, 2), nullable=False)
    actor_id = ref("users")
    recorded = db.Column(db.DateTime, default=now, nullable=False)
