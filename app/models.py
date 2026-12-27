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
