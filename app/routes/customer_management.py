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
