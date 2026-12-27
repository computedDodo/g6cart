import os
import sys
from pathlib import Path

from werkzeug.serving import make_server

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from wsgi import application  # noqa: E402
from app.models import User  # noqa: E402

with application.app_context():
    User.query.limit(1).all()
with make_server("127.0.0.1", 5002, application, threaded=True) as server:
    (Path.home() / ".g6cart/server.pid").write_text(str(os.getpid()))
    server.serve_forever()
