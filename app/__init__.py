
import os

from flask import Flask, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_wtf.csrf import CSRFProtect
from flask_login import LoginManager
from sqlalchemy import text

from config import Config

db = SQLAlchemy()
migrate = Migrate()
csrf = CSRFProtect()
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Sign in to access your workspace."
login_manager.login_message_category = "error"


@login_manager.user_loader
def load_user(user_id):
    from app.models import User

    try:
        return db.session.get(User, int(user_id))
    except (TypeError, ValueError):
        return None


def create_app(config_class=None):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config_class or Config)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["DATA_FOLDER"], exist_ok=True)

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    login_manager.init_app(app)

    # Import models before registering routes.
    from app import models
    from app.auth import auth_bp
    from app.routes import bp
    from app.workspaces import current_membership, memberships_for_user

    app.register_blueprint(auth_bp)
    app.register_blueprint(bp)

    @app.context_processor
    def inject_workspace_context():
        membership = current_membership()
        return {
            "active_membership": membership,
            "active_workspace": membership.workspace if membership else None,
            "workspace_memberships": memberships_for_user(),
        }

    @app.get("/health")
    def health():
        db.session.execute(text("SELECT 1"))
        return jsonify(
            status="ok",
            service="Industrial Knowledge Assistant"
        )

    return app
