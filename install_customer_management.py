from pathlib import Path
import re
import shutil
from datetime import datetime

root = Path(__file__).resolve().parent
routes = root / "app" / "routes"
templates = root / "app" / "templates"
routes.mkdir(parents=True, exist_ok=True)
templates.mkdir(parents=True, exist_ok=True)

backup = root / "backups" / ("customer_management_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
backup.mkdir(parents=True, exist_ok=True)

def save_backup(path):
    if path.exists():
        destination = backup / path.relative_to(root)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)

route_file = routes / "customer_management.py"
base_file = templates / "base.html"
dashboard_file = templates / "dashboard.html"

save_backup(route_file)
save_backup(base_file)
save_backup(dashboard_file)

route_code = r'''
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required
from sqlalchemy import String, cast, or_
from app.models import db, Customer

customer_management_bp = Blueprint(
    "customer_management",
    __name__,
    url_prefix="/customers"
)

def customer_fields():
    allowed = [
        "full_name", "name", "phone", "email",
        "address", "national_id"
    ]
    return [
        column.name for column in Customer.__table__.columns
        if column.name in allowed
    ]

def customer_name(customer):
    for field in ("full_name", "name"):
        if hasattr(customer, field):
            return getattr(customer, field) or "Unnamed customer"
    return "Customer #" + str(customer.id)

def has_linked_records(customer):
    # Protect customers who have any related records, including cases.
    for relationship in Customer.__mapper__.relationships:
        try:
            related = getattr(customer, relationship.key)
            if related is None:
                continue
            if relationship.uselist and len(related) > 0:
                return True, relationship.key
            if not relationship.uselist:
                return True, relationship.key
        except Exception:
            return True, relationship.key
    return False, None

@customer_management_bp.route("/", methods=["GET"])
@login_required
def customer_list():
    search = request.args.get("q", "").strip()
    customers = Customer.query.order_by(Customer.id.desc()).all()

    if search:
        search_lower = search.lower()
        customers = [
            customer for customer in customers
            if search_lower in " ".join(
                str(getattr(customer, field, "") or "")
                for field in ("id", "full_name", "name", "phone", "email")
            ).lower()
        ]

    return render_template(
        "customers.html",
        customers=customers,
        search=search,
        customer_name=customer_name
    )

@customer_management_bp.route("/<int:customer_id>/edit", methods=["GET", "POST"])
@login_required
def edit_customer(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    fields = customer_fields()

    if request.method == "POST":
        for field in fields:
            value = request.form.get(field, "").strip()
            setattr(customer, field, value or None)

        db.session.commit()
        flash("Customer details updated successfully.", "success")
        return redirect(url_for("customer_management.customer_list"))

    return render_template(
        "customer_edit.html",
        customer=customer,
        fields=fields,
        customer_name=customer_name
    )

@customer_management_bp.route("/<int:customer_id>/delete", methods=["POST"])
@login_required
def delete_customer(customer_id):
    customer = Customer.query.get_or_404(customer_id)
    linked, relationship_name = has_linked_records(customer)

    if linked:
        flash(
            "Deletion blocked. This customer has linked records "
            "('" + str(relationship_name) + "'). Preserve the service and payment history.",
            "warning"
        )
        return redirect(url_for("customer_management.customer_list"))

    try:
        db.session.delete(customer)
        db.session.commit()
        flash("Customer deleted successfully.", "success")
    except Exception:
        db.session.rollback()
        flash(
            "Customer could not be deleted because related records may exist.",
            "warning"
        )

    return redirect(url_for("customer_management.customer_list"))
'''

route_file.write_text(route_code.strip() + "\n", encoding="utf-8")

customers_template = r'''{% extends "base.html" %}
{% block title %}Customer Management | AFYALINK{% endblock %}
{% block content %}
<style>
.customer-page{font-family:Arial,sans-serif;color:#172554}
.customer-head{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:20px}
.customer-panel{background:#fff;border:1px solid #dbe3ee;border-radius:13px;padding:18px;margin-bottom:18px}
.customer-search{display:flex;gap:8px;flex-wrap:wrap}
.customer-search input{padding:11px;border:1px solid #cbd5e1;border-radius:8px;min-width:220px}
.customer-btn{display:inline-block;padding:9px 13px;border:0;border-radius:7px;background:#0f766e;color:white!important;text-decoration:none!important;font-weight:700;cursor:pointer;font-size:13px}
.customer-btn.edit{background:#1d4ed8}
.customer-btn.delete{background:#b91c1c}
.customer-table{width:100%;border-collapse:collapse;min-width:650px}
.customer-table th,.customer-table td{text-align:left;padding:12px;border-bottom:1px solid #e2e8f0;font-size:13px}
.customer-table th{background:#f1f5f9}
.customer-scroll{overflow-x:auto}
.customer-actions{display:flex;gap:7px;flex-wrap:wrap}
.customer-muted{color:#64748b}
</style>
<div class="customer-page">
 <div class="customer-head">
  <div><h2>Customer Management</h2><p class="customer-muted">Manage customer details and protect service history.</p></div>
  <a class="customer-btn" href="{{ url_for('dashboard.index') }}">Back to Dashboard</a>
 </div>
 <div class="customer-panel">
  <form class="customer-search" method="GET">
   <input name="q" value="{{ search }}" placeholder="Search name, phone or email">
   <button class="customer-btn" type="submit">Search</button>
   <a class="customer-btn edit" href="{{ url_for('customer_management.customer_list') }}">Show All</a>
  </form>
 </div>
 <div class="customer-panel">
  <h3>Registered Customers ({{ customers|length }})</h3>
  <div class="customer-scroll">
   <table class="customer-table">
    <thead><tr><th>Customer</th><th>Phone</th><th>Email</th><th>Actions</th></tr></thead>
    <tbody>
    {% for customer in customers %}
     <tr>
      <td><strong>{{ customer_name(customer) }}</strong><br><span class="customer-muted">Customer #{{ customer.id }}</span></td>
      <td>{{ customer.phone or "-" }}</td>
      <td>{{ customer.email or "-" }}</td>
      <td><div class="customer-actions">
       <a class="customer-btn edit" href="{{ url_for('customer_management.edit_customer', customer_id=customer.id) }}">Edit</a>
       <form method="POST" action="{{ url_for('customer_management.delete_customer', customer_id=customer.id) }}" onsubmit="return confirm('Are you sure you want to delete this customer? Linked service or payment records will be protected.');">
        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
        <button class="customer-btn delete" type="submit">Delete</button>
       </form>
      </div></td>
     </tr>
    {% else %}
     <tr><td colspan="4">No customers found.</td></tr>
    {% endfor %}
    </tbody>
   </table>
  </div>
 </div>
</div>
{% endblock %}
'''

edit_template = r'''{% extends "base.html" %}
{% block title %}Edit Customer | AFYALINK{% endblock %}
{% block content %}
<style>
.customer-edit{max-width:700px;margin:20px auto;background:#fff;border:1px solid #dbe3ee;border-radius:14px;padding:24px;font-family:Arial,sans-serif}
.customer-edit label{display:block;font-weight:700;margin:14px 0 6px}
.customer-edit input{box-sizing:border-box;width:100%;padding:12px;border:1px solid #cbd5e1;border-radius:8px}
.customer-edit button,.customer-edit a{display:inline-block;margin-top:18px;padding:11px 16px;border:0;border-radius:8px;background:#0f766e;color:white;text-decoration:none;font-weight:700;cursor:pointer}
.customer-edit a{background:#475569}
</style>
<div class="customer-edit">
 <h2>Edit Customer</h2>
 <p>Update the customer's registered information.</p>
 <form method="POST">
  <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
  {% for field in fields %}
   <label for="{{ field }}">{{ field.replace("_"," ").title() }}</label>
   <input id="{{ field }}" name="{{ field }}" value="{{ getattr(customer, field, '') or '' }}">
  {% endfor %}
  <button type="submit">Save Customer Changes</button>
  <a href="{{ url_for('customer_management.customer_list') }}">Cancel</a>
 </form>
</div>
{% endblock %}
'''

# Jinja does not expose Python getattr by default; use attribute lookup instead.
edit_template = edit_template.replace(
    "{{ getattr(customer, field, '') or '' }}",
    "{{ customer|attr(field) or '' }}"
)

(templates / "customers.html").write_text(customers_template, encoding="utf-8")
(templates / "customer_edit.html").write_text(edit_template, encoding="utf-8")

# Register the new blueprint inside create_app().
init_file = root / "app" / "__init__.py"
save_backup(init_file)
init_text = init_file.read_text(encoding="utf-8-sig")

if "customer_management_bp" not in init_text:
    match = list(re.finditer(r"(?m)^(\s*)return app\s*$", init_text))
    if not match:
        raise RuntimeError("Could not find 'return app' in app/__init__.py.")
    insertion = (
        "\n    # AFYALINK CUSTOMER MANAGEMENT\n"
        "    from app.routes.customer_management import customer_management_bp\n"
        "    if 'customer_management' not in app.blueprints:\n"
        "        app.register_blueprint(customer_management_bp)\n\n"
    )
    position = match[-1].start()
    init_text = init_text[:position] + insertion + init_text[position:]
    init_file.write_text(init_text, encoding="utf-8")

# Add a dashboard shortcut without replacing the dashboard.
if dashboard_file.exists():
    dashboard_text = dashboard_file.read_text(encoding="utf-8-sig")
    if "customer_management.customer_list" not in dashboard_text:
        shortcut = """
<div style="margin:14px 0">
 <a href="{{ url_for('customer_management.customer_list') }}"
 style="display:inline-block;padding:11px 16px;background:#0f766e;color:white;text-decoration:none;border-radius:8px;font-weight:700">
 Customer Management - Edit / Delete Customers
 </a>
</div>
"""
        dashboard_text = re.sub(
            r"({%\s*block\s+content\s*%})",
            r"\1\n" + shortcut,
            dashboard_text,
            count=1
        )
        dashboard_file.write_text(dashboard_text, encoding="utf-8")

print("CUSTOMER MANAGEMENT MODULE CREATED.")
print("Edit and delete actions added.")
print("Deletion protection for linked records enabled.")
print("Dashboard shortcut added.")
print("Backups:", backup)
print("Existing database and administrator records were not reset.")
