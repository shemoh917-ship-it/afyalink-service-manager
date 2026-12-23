import secrets
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from sqlalchemy import func
from app.models import db, Customer, ServiceCase, Payment

dashboard = Blueprint("dashboard", __name__)

SERVICES = [
    "National ID - First Application",
    "National ID - Replacement",
    "National ID - Correction",
    "Waiting Card Tracking",
    "SHA Registration",
    "SHA Dependant Registration",
    "SHA Information Update",
    "Birth Certificate - New Registration",
    "Birth Certificate - Late Registration",
    "Birth Certificate - Replacement",
    "Birth Certificate - Correction"
]

@dashboard.route("/dashboard")
@login_required
def index():
    total = ServiceCase.query.count()
    pending = ServiceCase.query.filter_by(status="Pending").count()
    processing = ServiceCase.query.filter_by(status="Processing").count()
    completed = ServiceCase.query.filter_by(status="Completed").count()

    cases = ServiceCase.query.order_by(
        ServiceCase.created_at.desc()
    ).limit(10).all()

    revenue = db.session.query(
        func.coalesce(func.sum(Payment.amount), 0)
    ).scalar()

    return render_template(
        "dashboard.html",
        total=total,
        pending=pending,
        processing=processing,
        completed=completed,
        cases=cases,
        revenue=revenue
    )


@dashboard.route("/cases/new", methods=["GET", "POST"])
@login_required
def new_case():
    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        service = request.form.get("service_type", "")
        description = request.form.get("description", "").strip()

        if not name or not phone or service not in SERVICES:
            flash("Complete the required customer and service details.", "error")
            return redirect(url_for("dashboard.new_case"))

        customer = Customer(
            full_name=name,
            phone=phone,
            email=email or None
        )
        db.session.add(customer)
        db.session.flush()

        reference = "AFY-" + secrets.token_hex(5).upper()

        case = ServiceCase(
            reference=reference,
            customer_id=customer.id,
            service_type=service,
            description=description,
            assigned_to=current_user.id
        )

        db.session.add(case)
        db.session.commit()

        flash(f"Case created successfully: {reference}", "success")
        return redirect(url_for("dashboard.index"))

    return render_template("new_case.html", services=SERVICES)


@dashboard.route("/cases/<int:case_id>/status", methods=["POST"])
@login_required
def update_status(case_id):
    case = db.get_or_404(ServiceCase, case_id)
    status = request.form.get("status")

    if status not in ["Pending", "Processing", "Awaiting Collection", "Completed", "On Hold", "Rejected"]:
        flash("Invalid case status.", "error")
        return redirect(url_for("dashboard.index"))

    case.status = status
    db.session.commit()

    flash("Case status updated.", "success")
    return redirect(url_for("dashboard.index"))
