from pathlib import Path
import re
import shutil
from datetime import datetime

init_file = Path("app/__init__.py")
reports_file = Path("app/routes/reports.py")

if not init_file.exists():
    raise SystemExit("Cannot find app/__init__.py")

# Preserve the existing application configuration.
source = init_file.read_text(encoding="utf-8-sig")

if not reports_file.exists():
    raise SystemExit(
        "Reports module file is missing: app/routes/reports.py. "
        "No existing files were changed."
    )

# Back up application factory.
backup = init_file.with_name(
    f"__init__.backup.{datetime.now():%Y%m%d_%H%M%S}.py"
)
shutil.copy2(init_file, backup)

# Add a safe dynamic blueprint registration inside create_app().
block = '''
    # AFYALINK REPORTS BLUEPRINT CONNECTION
    import importlib
    from flask import Blueprint

    reports_module = importlib.import_module("app.routes.reports")
    reports_blueprint = next(
        (item for item in vars(reports_module).values()
         if isinstance(item, Blueprint)),
        None
    )

    if reports_blueprint is None:
        raise RuntimeError(
            "app/routes/reports.py does not define a Flask Blueprint."
        )

    if reports_blueprint.name not in app.blueprints:
        app.register_blueprint(reports_blueprint)

    print("CONNECTED: reports")
'''

if "AFYALINK REPORTS BLUEPRINT CONNECTION" not in source:
    matches = list(re.finditer(r"(?m)^([ \t]*)return app\s*$", source))
    if not matches:
        raise SystemExit("Could not locate return app in app/__init__.py")

    match = matches[-1]
    indent = match.group(1)

    # Keep the registration at the same indentation as return app.
    block = "\n".join(
        indent + line if line else ""
        for line in block.strip("\n").splitlines()
    ) + "\n\n"

    source = source[:match.start()] + block + source[match.start():]
    init_file.write_text(source, encoding="utf-8")

print("Reports registration code installed.")

# Test application and discover actual report endpoints.
from app import create_app

application = create_app()

print("\nREGISTERED REPORT ROUTES:")
report_routes = [
    route for route in application.url_map.iter_rules()
    if route.rule.startswith("/reports")
]

for route in report_routes:
    print(f"{route.endpoint} --> {route.rule}")

# Add the expected dashboard endpoint as an alias if necessary.
if "reports.reports_home" not in application.view_functions:
    candidates = [
        (endpoint, view)
        for endpoint, view in application.view_functions.items()
        if endpoint.startswith("reports.")
    ]

    if candidates:
        endpoint, view = candidates[0]
        application.add_url_rule(
            "/reports/",
            endpoint="reports.reports_home",
            view_func=view,
            methods=["GET", "POST"]
        )
        print("Added compatibility endpoint: reports.reports_home")

# Compile templates without changing the database.
with application.app_context():
    for name in ("dashboard.html", "base.html"):
        application.jinja_env.get_template(name)
        print("TEMPLATE OK:", name)

print("\nREPAIR CHECK FINISHED.")
print("Database and administrator records were not reset.")
