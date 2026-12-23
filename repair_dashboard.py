from pathlib import Path
from datetime import datetime
import re
import shutil

dashboard = Path("app/templates/dashboard.html")

if not dashboard.exists():
    raise SystemExit("ERROR: dashboard.html was not found.")

backup = dashboard.with_name(
    f"dashboard.backup.{datetime.now():%Y%m%d_%H%M%S}.html"
)
shutil.copy2(dashboard, backup)

source = dashboard.read_text(encoding="utf-8-sig")

# Repair accidentally duplicated Jinja opening and closing braces.
source, count = re.subn(
    r"\{\{\s*\{\{\s*(.*?)\s*\}\}\s*\}\}",
    r"{{ \1 }}",
    source,
    flags=re.DOTALL
)

dashboard.write_text(source, encoding="utf-8")

print(f"Dashboard syntax repair applied: {count} correction(s).")
print(f"Backup saved: {backup}")

# Test the dashboard template.
from app import create_app

app = create_app()

with app.app_context():
    app.jinja_env.get_template("dashboard.html")
    print("SUCCESS: Dashboard template compiled.")

print("\nREGISTERED ROUTES:")
for route in app.url_map.iter_rules():
    print(f"{route.endpoint} --> {route.rule}")

print("\nDASHBOARD REPAIR FINISHED.")
