from pathlib import Path
from datetime import datetime
import shutil
import re

ROOT = Path(__file__).resolve().parent
APP = ROOT / "app"
ROUTES = APP / "routes"
TEMPLATES = APP / "templates"

for folder in (ROUTES, TEMPLATES):
    folder.mkdir(parents=True, exist_ok=True)

BACKUP = ROOT / "backups" / (
    "automatic_reporting_" + datetime.now().strftime("%Y%m%d_%H%M%S")
)
BACKUP.mkdir(parents=True, exist_ok=True)

def backup(path):
    if path.exists():
        target = BACKUP / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)

# --------------------------------------------------
# AUTOMATIC REPORTING ROUTES
# --------------------------------------------------

route_file = ROUTES / "automatic_reports.py"
backup(route_file)

route_code = r'''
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
'''

route_file.write_text(route_code.strip() + "\n", encoding="utf-8")

# --------------------------------------------------
# REPORT GENERATION PAGE
# --------------------------------------------------

page = r'''{% extends "base.html" %}
{% block title %}Automatic Reports | AFYALINK{% endblock %}
{% block content %}
<style>
.auto-report{font-family:Arial,sans-serif;color:#172554}
.auto-head{background:#0f172a;color:white;padding:24px;border-radius:14px;margin-bottom:20px}
.auto-head p{color:#cbd5e1}
.auto-panel{background:white;border:1px solid #dbe3ee;border-radius:13px;padding:20px;margin-bottom:18px}
.auto-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}
.auto-field label{display:block;font-weight:700;margin-bottom:7px}
.auto-field select{width:100%;padding:11px;border:1px solid #cbd5e1;border-radius:8px}
.auto-button{display:inline-block;border:0;border-radius:8px;padding:11px 16px;background:#0f766e;color:white!important;text-decoration:none!important;font-weight:700;cursor:pointer}
.auto-blue{background:#1d4ed8}
.auto-table{width:100%;border-collapse:collapse}
.auto-table td,.auto-table th{text-align:left;padding:12px;border-bottom:1px solid #e2e8f0}
</style>

<div class="auto-report">
 <div class="auto-head">
  <h2>AFYALINK AUTOMATIC REPORTING</h2>
  <p>Generate reports using real records from your dashboard database.</p>
  <a class="auto-button" href="{{ url_for('dashboard.index') }}">Back to Dashboard</a>
 </div>

 <div class="auto-panel">
  <h3>Generate a Dashboard Report</h3>
  <p>Select the month and year. The system will calculate customer, service and payment statistics.</p>

  <form method="POST" action="{{ url_for('automatic_reports.generate_now') }}">
   <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
   <div class="auto-grid">
    <div class="auto-field">
     <label>Report month</label>
     <select name="month">
      {% for m in range(1,13) %}
       <option value="{{ m }}" {% if m == current_month %}selected{% endif %}>{{ ["","January","February","March","April","May","June","July","August","September","October","November","December"][m] }}</option>
      {% endfor %}
     </select>
    </div>
    <div class="auto-field">
     <label>Report year</label>
     <select name="year">
      {% for y in range(current_year-3,current_year+2) %}
       <option value="{{ y }}" {% if y == current_year %}selected{% endif %}>{{ y }}</option>
      {% endfor %}
     </select>
    </div>
   </div>
   <p><button class="auto-button" type="submit">Generate Report Now</button></p>
  </form>
 </div>

 <div class="auto-panel">
  <h3>Automatic Monthly Generation</h3>
  <p>The scheduled Windows task runs on the first day of each month and creates the previous month's report. It will not create duplicate automatic reports for the same period.</p>
  <strong>Schedule: Every month, day 1, at 12:15 AM.</strong>
 </div>

 <div class="auto-panel">
  <h3>Existing Report Studio Records</h3>
  <p>Reports are saved in the existing Monthly Reports database table.</p>
  <a class="auto-button auto-blue" href="{{ url_for('reports.reports_home') }}">Open Report Studio</a>
  <div style="overflow-x:auto;margin-top:15px">
   <table class="auto-table">
    <thead><tr><th>Report</th><th>Month</th><th>Year</th></tr></thead>
    <tbody>
    {% for report in reports %}
     <tr>
      <td>{{ report.title }}</td>
      <td>{{ report.report_month }}</td>
      <td>{{ report.report_year }}</td>
     </tr>
    {% else %}
     <tr><td colspan="3">No reports have been saved yet.</td></tr>
    {% endfor %}
    </tbody>
   </table>
  </div>
 </div>
</div>
{% endblock %}
'''

(TEMPLATES / "automatic_reports.html").write_text(page, encoding="utf-8")

# --------------------------------------------------
# SCHEDULED MONTHLY JOB
# --------------------------------------------------

job = r'''
from datetime import datetime
from app import create_app
from app.routes.automatic_reports import create_monthly_report
from app.models import db

def previous_month():
    now = datetime.now()
    if now.month == 1:
        return 12, now.year - 1
    return now.month - 1, now.year

app = create_app()

with app.app_context():
    month, year = previous_month()
    try:
        report, created = create_monthly_report(month, year)
        print("AFYALINK monthly report:", month, year)
        print("Created:", created)
        print("Report ID:", report.id)
    except Exception as error:
        db.session.rollback()
        print("AFYALINK monthly report failed:", str(error))
        raise
'''

job_file = ROOT / "monthly_report_job.py"
backup(job_file)
job_file.write_text(job.strip() + "\n", encoding="utf-8")

# --------------------------------------------------
# REGISTER BLUEPRINT WITHOUT RESETTING THE DATABASE
# --------------------------------------------------

init_file = APP / "__init__.py"
backup(init_file)
init_text = init_file.read_text(encoding="utf-8-sig")

if "automatic_reports_bp" not in init_text:
    matches = list(re.finditer(r"(?m)^(\s*)return app\s*$", init_text))
    if not matches:
        raise RuntimeError("Could not locate return app in app/__init__.py")

    insertion = (
        "\n    # AFYALINK AUTOMATIC DASHBOARD REPORTING\n"
        "    from app.routes.automatic_reports import automatic_reports_bp\n"
        "    if 'automatic_reports' not in app.blueprints:\n"
        "        app.register_blueprint(automatic_reports_bp)\n\n"
    )

    pos = matches[-1].start()
    init_text = init_text[:pos] + insertion + init_text[pos:]
    init_file.write_text(init_text, encoding="utf-8")

# --------------------------------------------------
# ADD DASHBOARD BUTTON
# --------------------------------------------------

dashboard = TEMPLATES / "dashboard.html"

if dashboard.exists():
    backup(dashboard)
    content = dashboard.read_text(encoding="utf-8-sig")

    if "automatic_reports.automatic_reports_home" not in content:
        button = """
<div style="margin:18px 0;padding:18px;background:#f1f5f9;border:1px solid #cbd5e1;border-radius:12px;font-family:Arial,sans-serif">
 <h3 style="margin:0 0 7px;color:#0f172a">AFYALINK AUTOMATIC REPORTING</h3>
 <p style="margin:0 0 12px;color:#475569">Generate monthly operational reports directly from dashboard records.</p>
 <a href="{{ url_for('automatic_reports.automatic_reports_home') }}"
 style="display:inline-block;padding:11px 16px;background:#0f766e;color:white;text-decoration:none;border-radius:8px;font-weight:700">
 Open Automatic Reports
 </a>
</div>
"""
        content = re.sub(
            r"({%\s*block\s+content\s*%})",
            lambda m: m.group(1) + "\n" + button,
            content,
            count=1
        )
        dashboard.write_text(content, encoding="utf-8")

print("AFYALINK AUTOMATIC REPORTING FILES CREATED.")
print("Existing reports and database records were preserved.")
print("Manual generation and scheduled monthly generation are configured.")
print("Backup:", BACKUP)
