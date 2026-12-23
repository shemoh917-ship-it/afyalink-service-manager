import json
from datetime import datetime, date

from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user

from app.models import db, ServiceCase, Customer, CaseDetail, CaseActivity

case_management = Blueprint("case_management", __name__)


def get_case_details(case_id):
    record = CaseDetail.query.filter_by(case_id=case_id).first()
    if not record or not record.details_json:
        return {}
    try:
        return json.loads(record.details_json)
    except (ValueError, TypeError):
        return {}


@case_management.route("/cases")
@login_required
def cases_register():
    search = request.args.get("q", "").strip()

    query = ServiceCase.query.join(Customer)

    if search:
        pattern = f"%{search}%"
        query = query.filter(
            db.or_(
                ServiceCase.reference.ilike(pattern),
                ServiceCase.service_type.ilike(pattern),
                ServiceCase.status.ilike(pattern),
                Customer.full_name.ilike(pattern),
                Customer.phone.ilike(pattern)
            )
        )

    all_cases = query.order_by(ServiceCase.created_at.desc()).all()

    return render_template(
        "cases_register.html",
        cases=all_cases,
        search=search
    )


@case_management.route("/cases/<int:case_id>/manage", methods=["GET", "POST"])
@login_required
def manage_case(case_id):
    case = db.session.get(ServiceCase, case_id)

    if not case:
        flash("The requested case could not be found.", "error")
        return redirect(url_for("case_management.cases_register"))

    details = get_case_details(case.id)

    if request.method == "POST":
        fields = [
            "official_reference",
            "waiting_card_number",
            "application_date",
            "follow_up_date",
            "ready_date",
            "collected_date",
            "collection_reference",
            "sha_member_reference",
            "sha_household_reference",
            "dependants_count",
            "birth_registration_type",
            "birth_entry_reference",
            "notes"
        ]

        updated = {}
        for field in fields:
            updated[field] = request.form.get(field, "").strip()

        record = CaseDetail.query.filter_by(case_id=case.id).first()

        if not record:
            record = CaseDetail(case_id=case.id)
            db.session.add(record)

        record.details_json = json.dumps(updated)
        record.updated_by = current_user.id

        # Keep the main case official reference in sync.
        case.official_reference = updated["official_reference"] or None

        if updated["waiting_card_number"]:
            case.waiting_card_number = updated["waiting_card_number"]

        activity = CaseActivity(
            case_id=case.id,
            activity="Case details updated",
            notes="Service tracking information was updated.",
            created_by=current_user.id
        )
        db.session.add(activity)

        db.session.commit()

        flash("Case information saved successfully.", "success")
        return redirect(url_for("case_management.manage_case", case_id=case.id))

    activities = CaseActivity.query.filter_by(
        case_id=case.id
    ).order_by(CaseActivity.created_at.desc()).all()

    return render_template(
        "manage_case.html",
        case=case,
        details=details,
        activities=activities
    )
