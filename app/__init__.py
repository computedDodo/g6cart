import os
from datetime import timedelta
from uuid import uuid4
from dotenv import load_dotenv
from flask import Flask, g, jsonify
from flask_migrate import Migrate
from flask_wtf import CSRFProtect
from werkzeug.exceptions import HTTPException
from .models import db


def create_app(config=None):
    load_dotenv()
    app = Flask(__name__)
    mode = os.getenv("APP_ENV", "development")
    if mode not in ("development", "testing", "staging", "production"):
        raise ValueError("Unknown APP_ENV")
    app.config.update(
        SECRET_KEY=os.getenv("SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL"),
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True, "pool_recycle": 240},
        SESSION_COOKIE_SECURE=mode in ("staging", "production"),
        SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
        MAX_CONTENT_LENGTH=262144,
    )
    app.config.update(config or {})
    if len(app.config["SECRET_KEY"] or "") < 32:
        raise ValueError("Set a random SECRET_KEY of at least 32 characters")
    if mode in ("staging", "production") and not str(app.config["SQLALCHEMY_DATABASE_URI"]).startswith("mysql+pymysql://"):
        raise ValueError("Set a MySQL DATABASE_URL")
    db.init_app(app)
    Migrate(app, db)

    @app.before_request
    def identify():
        g.request_id = uuid4().hex

    @app.after_request
    def headers(response):
        response.headers.update({"X-Request-ID": g.request_id, "Cache-Control": "no-store",
                                 "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY"})
        return response

    @app.errorhandler(HTTPException)
    def error(exc):
        return jsonify(success=False, error={"code": f"HTTP_{exc.code}", "message": exc.name},
                       request_id=g.request_id), exc.code

    CSRFProtect(app)

    @app.get("/health")
    def health():
        return jsonify(success=True, data={"status": "running"})

    from .auth import auth, admin, create_admin
    app.cli.add_command(create_admin)
    if mode in ("development", "testing"):
        app.register_blueprint(auth)
        app.register_blueprint(admin)
    return app
