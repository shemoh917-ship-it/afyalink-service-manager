import os
from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, redirect, url_for
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect
from app.models import db, User

load_dotenv()

login_manager = LoginManager()
csrf = CSRFProtect()

from app.models.payment_records import PaymentRecord
from app.models.mpesa_transaction import MpesaTransaction

def create_app():
    app = Flask(__name__, instance_relative_config=True)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")
    database_url = os.getenv("DATABASE_URL", "").strip()

    if database_url.startswith("postgres://"):
        database_url = database_url.replace(
            "postgres://", "postgresql+psycopg://", 1
        )
    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace(
            "postgresql://", "postgresql+psycopg://", 1
        )

    app.config["SQLALCHEMY_DATABASE_URI"] = (
        database_url if database_url else "sqlite:///afyalink.db"
    )
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = os.getenv("APP_ENV") == "production"
    app.config["REMEMBER_COOKIE_HTTPONLY"] = True
    app.config["WTF_CSRF_TIME_LIMIT"] = 3600

    if not app.config["SECRET_KEY"]:
        raise RuntimeError("SECRET_KEY missing from .env")

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to access Afyalink."

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    from app.routes.auth import auth
    from app.routes.dashboard import dashboard

    app.register_blueprint(auth)
    app.register_blueprint(dashboard)

    @app.route("/")
    def home():
        return redirect(url_for("dashboard.index"))

    with app.app_context():
        db.create_all()

    # AFYALINK AUTOMATIC BLUEPRINT CONNECTION
    from pathlib import Path as _Path
    import importlib as _importlib
    from flask import Blueprint as _Blueprint

    _routes_folder = _Path(__file__).parent / "routes"

    for _route_file in _routes_folder.glob("*.py"):
        if _route_file.stem.startswith("_"):
            continue

        try:
            _module = _importlib.import_module(
                "app.routes." + _route_file.stem
            )

            for _object in vars(_module).values():
                if isinstance(_object, _Blueprint):
                    if _object.name in ("reports", "case_management"):
                        if _object.name not in app.blueprints:
                            app.register_blueprint(_object)
                            print("CONNECTED:", _object.name)

        except Exception as _error:
            print("ROUTE MODULE ERROR:", _route_file.name, _error)



    # AFYALINK REPORTS BLUEPRINT
    from app.routes.reports import reports_bp
    if "reports" not in app.blueprints:
        app.register_blueprint(reports_bp)


    # AFYALINK PAYMENTS MODULE
    from app.routes.payment_management import payments_bp
    if "payments" not in app.blueprints:
        app.register_blueprint(payments_bp)

    # AFYALINK SERVICE CATEGORY NAVIGATION
    from app.routes.service_categories import service_categories_bp
    if "service_categories" not in app.blueprints:
        app.register_blueprint(service_categories_bp)

    # AFYALINK CUSTOMER MANAGEMENT
    from app.routes.customer_management import customer_management_bp
    if 'customer_management' not in app.blueprints:
        app.register_blueprint(customer_management_bp)

    # AFYALINK AUTOMATIC DASHBOARD REPORTING
    from app.routes.automatic_reports import automatic_reports_bp
    if 'automatic_reports' not in app.blueprints:
        app.register_blueprint(automatic_reports_bp)




    # AFYALINK M-PESA STK PUSH
    from app.routes.mpesa_routes import mpesa_bp
    if "mpesa" not in app.blueprints:
        app.register_blueprint(mpesa_bp)

    return app
