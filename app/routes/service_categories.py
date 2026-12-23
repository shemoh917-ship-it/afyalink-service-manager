from flask import Blueprint, render_template, request
from flask_login import login_required
from app.models import ServiceCase

service_categories_bp = Blueprint(
    "service_categories",
    __name__,
    url_prefix="/services"
)

CATEGORIES = {
    "id": ("National ID Services", ["National ID", "ID Registration", "ID Replacement"]),
    "waiting-cards": ("Waiting Cards", ["Waiting Card"]),
    "sha": ("SHA Services", ["SHA", "SHA Registration"]),
    "birth-certificates": ("Birth Certificates", ["Birth Certificate"])
}

@service_categories_bp.route("/<category>")
@login_required
def category_page(category):
    if category not in CATEGORIES:
        return "Service category not found", 404

    title, search_terms = CATEGORIES[category]

    cases = ServiceCase.query.order_by(
        ServiceCase.created_at.desc()
    ).all()

    matching_cases = [
        case for case in cases
        if any(term.lower() in (case.service_type or "").lower()
               for term in search_terms)
    ]

    return render_template(
        "service_category.html",
        title=title,
        cases=matching_cases,
        category=category
    )
