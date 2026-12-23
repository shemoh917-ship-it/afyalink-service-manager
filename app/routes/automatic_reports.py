from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from datetime import datetime, date
from calendar import month_name
from sqlalchemy import func, inspect
from app.models import db, Customer, ServiceCase, MonthlyReport

automatic_reports_bp = Blueprint(
    "automatic_reports",
    __name__,
    url_prefix="/reports/automatic"
)

def get_payment_model():
    # Prefer the newer payment-record table where available.
    try:
        from app.models.payment_records import PaymentRecord
        return PaymentRecord
    except Exception:
        pass

    try:
        from app.models import Payment
        return Payment
    except Exception:
        return None

def column_names(model):
    try:
        return {column.name for column in inspect(model).columns}
    except Exception:
        return set()

def field(model, *names):
    available = column_names(model)
    for name in names:
        if name in available:
            return name
    return None

def count_for_period(model, start, end):
    created = field(model, "created_at", "date_created", "created")
    if not created:
        return None

    column = getattr(model, created)
    return model.query.filter(
        column >= start,
        column < end
    ).count()

def calculate_report(month, year):
    start = datetime(year, month, 1)
    if month == 12:
        end = datetime(year + 1, 1, 1)
    else:
        end = datetime(year, month + 1, 1)

    report = []
    report.append("AFYALINK SERVICE MANAGER")
    report.append("MONTHLY OPERATIONS REPORT")
    report.append("Reporting period: %s %s" % (month_name[month], year))
    report.append("Generated: %s" % datetime.now().strftime("%d %B %Y, %H:%M"))
    report.append("=" * 55)

    # CUSTOMER STATISTICS
    report.append("")
    report.append("1. CUSTOMER STATISTICS")

    customer_total = Customer.query.count()
    customer_period = count_for_period(Customer, start, end)

    report.append("Total registered customers at report generation: %s" % customer_total)
    report.append(
        "Customers registered during reporting period: %s"
        % (customer_period if customer_period is not None else "Date field unavailable")
    )

    # SERVICE CASE STATISTICS
    report.append("")
    report.append("2. SERVICE OPERATIONS")

    case_total = ServiceCase.query.count()
    case_period = count_for_period(ServiceCase, start, end)
    status_field = field(ServiceCase, "status")

    report.append("All service cases in database: %s" % case_total)
    report.append(
        "Cases created during reporting period: %s"
        % (case_period if case_period is not None else "Date field unavailable")
    )

    if status_field:
        report.append("")
        report.append("Current case status breakdown:")
        status_column = getattr(ServiceCase, status_field)

        for status, quantity in (
            db.session.query(status_column, func.count(ServiceCase.id))
            .group_by(status_column)
            .all()
        ):
            report.append("%s: %s" % (status or "Unspecified", quantity))

    service_field = field(ServiceCase, "service_type")
    created_field = field(ServiceCase, "created_at", "date_created", "created")

    if service_field:
        report.append("")
        report.append("Services recorded during reporting period:")

        query = db.session.query(
            getattr(ServiceCase, service_field),
            func.count(ServiceCase.id)
        )

        if created_field:
            query = query.filter(
                getattr(ServiceCase, created_field) >= start,
                getattr(ServiceCase, created_field) < end
            )

        for service, quantity in query.group_by(
            getattr(ServiceCase, service_field)
        ).all():
            report.append("%s: %s" % (service or "Unspecified", quantity))

    # PAYMENT STATISTICS
    report.append("")
    report.append("3. FINANCIAL SUMMARY")

    PaymentModel = get_payment_model()

    if PaymentModel:
        amount_field = field(PaymentModel, "amount", "total_amount")
        payment_date_field = field(
            PaymentModel, "created_at", "payment_date", "date_paid"
        )

        if amount_field and payment_date_field:
            amount_column = getattr(PaymentModel, amount_field)
            date_column = getattr(PaymentModel, payment_date_field)

            result = db.session.query(
                func.coalesce(func.sum(amount_column), 0)
            ).filter(
                date_column >= start,
                date_column < end
            ).scalar()

            report.append("Payments recorded during reporting period: KES %.2f" % float(result or 0))

            payment_count = PaymentModel.query.filter(
                date_column >= start,
                date_column < end
            ).count()

            report.append("Number of payment records: %s" % payment_count)
        else:
            report.append("Payment totals unavailable: payment date or amount field not found.")
    else:
        report.append("Payment totals unavailable: no supported payment model was found.")

    report.append("")
    report.append("4. REPORT NOTES")
    report.append(
        "This report is generated from the AFYALINK database. "
        "Current totals and period totals are identified separately."
    )
    report.append(
        "Outstanding balances are not calculated unless the database "
        "contains verified billing and balance information."
    )
    report.append("")
    report.append("END OF REPORT")

    return "\n".join(report)

def create_monthly_report(month, year):
    # Reuse an existing automatically generated report for the same period.
    marker = "[AFYALINK-AUTO-REPORT:%04d-%02d]" % (year, month)

    existing = MonthlyReport.query.filter(
        MonthlyReport.title == marker
    ).first()

    if existing:
        return existing, False

    content = marker + "\n" + calculate_report(month, year)

    report = MonthlyReport()

    available = column_names(MonthlyReport)

    if "title" in available:
        report.title = "AFYALINK Monthly Operations Report - %s %s" % (
            month_name[month], year
        )

    if "report_month" in available:
        report.report_month = month

    if "report_year" in available:
        report.report_year = year

    if "content" in available:
        report.content = content

    if "created_by" in available:
        user_id = getattr(current_user, "id", None) if current_user.is_authenticated else None

        if user_id is None:
            try:
                from app.models import User
                first_user = User.query.order_by(User.id.asc()).first()
                user_id = first_user.id if first_user else None
            except Exception:
                user_id = None

        report.created_by = user_id

    db.session.add(report)
    db.session.commit()

    return report, True

@automatic_reports_bp.route("/", methods=["GET"])
@login_required
def automatic_reports_home():
    reports = MonthlyReport.query.order_by(
        MonthlyReport.report_year.desc(),
        MonthlyReport.report_month.desc()
    ).limit(30).all()

    now = datetime.now()

    return render_template(
        "automatic_reports.html",
        reports=reports,
        current_month=now.month,
        current_year=now.year
    )

@automatic_reports_bp.route("/generate", methods=["POST"])
@login_required
def generate_now():
    try:
        month = int(request.form.get("month", datetime.now().month))
        year = int(request.form.get("year", datetime.now().year))

        if month < 1 or month > 12 or year < 2000 or year > 2200:
            raise ValueError("Invalid reporting period.")

        report, created = create_monthly_report(month, year)

        if created:
            flash("Dashboard report generated successfully.", "success")
        else:
            flash("An automatic report already exists for that period.", "info")

        flash("Open Report Studio to review and export your report.", "success")

    except Exception as error:
        db.session.rollback()
        flash("Report generation failed: " + str(error), "danger")

    return redirect(url_for("reports.reports_home"))
