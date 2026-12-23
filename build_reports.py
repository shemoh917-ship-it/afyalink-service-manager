from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Create required folders
(ROOT / "app" / "routes").mkdir(parents=True, exist_ok=True)
(ROOT / "app" / "templates").mkdir(parents=True, exist_ok=True)

# --------------------------------------------------
# REPORTS BLUEPRINT
# --------------------------------------------------

reports_code = r'''
from flask import (
    Blueprint, render_template, request,
    redirect, url_for, flash, send_file
)
from flask_login import login_required, current_user
from app.models import db, MonthlyReport
from io import BytesIO
from datetime import datetime
from html import escape

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")

MONTHS = [
    "January", "February", "March", "April",
    "May", "June", "July", "August",
    "September", "October", "November", "December"
]


@reports_bp.route("/")
@login_required
def reports_home():
    reports = MonthlyReport.query.order_by(
        MonthlyReport.report_year.desc(),
        MonthlyReport.report_month.desc(),
        MonthlyReport.updated_at.desc()
    ).all()

    return render_template(
        "reports.html",
        reports=reports,
        months=MONTHS
    )


@reports_bp.route("/new", methods=["GET", "POST"])
@login_required
def new_report():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()

        try:
            month = int(request.form.get("report_month"))
            year = int(request.form.get("report_year"))
        except (TypeError, ValueError):
            flash("Please select a valid reporting month and year.", "danger")
            return redirect(url_for("reports.new_report"))

        if not title or not content:
            flash("Please enter a report title and report content.", "danger")
            return redirect(url_for("reports.new_report"))

        if month < 1 or month > 12 or year < 2000 or year > 2100:
            flash("The selected reporting period is invalid.", "danger")
            return redirect(url_for("reports.new_report"))

        report = MonthlyReport(
            title=title,
            report_month=month,
            report_year=year,
            content=content,
            created_by=current_user.id
        )

        db.session.add(report)
        db.session.commit()

        flash("Monthly report saved successfully.", "success")
        return redirect(url_for("reports.reports_home"))

    return render_template(
        "report_editor.html",
        report=None,
        months=MONTHS,
        current_year=datetime.now().year
    )


@reports_bp.route("/<int:report_id>/edit", methods=["GET", "POST"])
@login_required
def edit_report(report_id):
    report = MonthlyReport.query.get_or_404(report_id)

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        content = request.form.get("content", "").strip()

        try:
            month = int(request.form.get("report_month"))
            year = int(request.form.get("report_year"))
        except (TypeError, ValueError):
            flash("Please select a valid reporting month and year.", "danger")
            return redirect(url_for("reports.edit_report", report_id=report.id))

        if not title or not content:
            flash("Please enter a report title and content.", "danger")
            return redirect(url_for("reports.edit_report", report_id=report.id))

        if month < 1 or month > 12 or year < 2000 or year > 2100:
            flash("The selected reporting period is invalid.", "danger")
            return redirect(url_for("reports.edit_report", report_id=report.id))

        report.title = title
        report.content = content
        report.report_month = month
        report.report_year = year
        report.updated_at = datetime.utcnow()

        db.session.commit()

        flash("Report updated successfully.", "success")
        return redirect(url_for("reports.reports_home"))

    return render_template(
        "report_editor.html",
        report=report,
        months=MONTHS,
        current_year=datetime.now().year
    )


@reports_bp.route("/<int:report_id>/export/<string:format>")
@login_required
def export_report(report_id, format):
    report = MonthlyReport.query.get_or_404(report_id)

    month_number = int(report.report_month)
    month_name = MONTHS[month_number - 1]
    filename = f"Afyalink_Report_{report.report_year}_{month_name}"

    if format == "docx":
        from docx import Document

        document = Document()
        document.add_heading("AFYALINK SERVICE MANAGER", 0)
        document.add_heading(report.title, level=1)
        document.add_paragraph(
            f"Reporting period: {month_name} {report.report_year}"
        )
        document.add_paragraph(
            f"Prepared on: {datetime.now().strftime('%d %B %Y')}"
        )
        document.add_heading("Report Details", level=2)

        for paragraph in report.content.splitlines():
            document.add_paragraph(paragraph)

        output = BytesIO()
        document.save(output)
        output.seek(0)

        return send_file(
            output,
            as_attachment=True,
            download_name=filename + ".docx",
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )

    elif format == "pdf":
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer
        )
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.lib.pagesizes import A4

        output = BytesIO()
        document = SimpleDocTemplate(
            output,
            pagesize=A4,
            rightMargin=0.7 * inch,
            leftMargin=0.7 * inch,
            topMargin=0.7 * inch,
            bottomMargin=0.7 * inch
        )

        styles = getSampleStyleSheet()
        story = [
            Paragraph("AFYALINK SERVICE MANAGER", styles["Title"]),
            Spacer(1, 15),
            Paragraph(escape(report.title), styles["Heading1"]),
            Paragraph(
                f"Reporting period: {month_name} {report.report_year}",
                styles["Normal"]
            ),
            Spacer(1, 15),
            Paragraph("Report Details", styles["Heading2"]),
            Spacer(1, 8)
        ]

        for paragraph in report.content.splitlines():
            if paragraph.strip():
                story.append(
                    Paragraph(escape(paragraph), styles["BodyText"])
                )
                story.append(Spacer(1, 6))

        document.build(story)
        output.seek(0)

        return send_file(
            output,
            as_attachment=True,
            download_name=filename + ".pdf",
            mimetype="application/pdf"
        )

    elif format == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Monthly Report"

        sheet["A1"] = "AFYALINK SERVICE MANAGER"
        sheet["A1"].font = Font(bold=True, size=16, color="FFFFFF")
        sheet["A1"].fill = PatternFill(
            "solid", fgColor="102A43"
        )

        sheet["A2"] = report.title
        sheet["A2"].font = Font(bold=True, size=14)

        sheet["A3"] = "Reporting period"
        sheet["B3"] = f"{month_name} {report.report_year}"

        sheet["A5"] = "REPORT DETAILS"
        sheet["A5"].font = Font(bold=True, color="FFFFFF")
        sheet["A5"].fill = PatternFill(
            "solid", fgColor="087E8B"
        )

        for index, line in enumerate(report.content.splitlines(), start=6):
            sheet.cell(row=index, column=1, value=line)
            sheet.cell(row=index, column=1).alignment = Alignment(
                wrap_text=True, vertical="top"
            )

        sheet.column_dimensions["A"].width = 100

        output = BytesIO()
        workbook.save(output)
        output.seek(0)

        return send_file(
            output,
            as_attachment=True,
            download_name=filename + ".xlsx",
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )

    flash("Unsupported export format.", "danger")
    return redirect(url_for("reports.reports_home"))
'''

(ROOT / "app" / "routes" / "reports.py").write_text(
    reports_code.strip() + "\n",
    encoding="utf-8"
)

# --------------------------------------------------
# REPORTS DASHBOARD TEMPLATE
# --------------------------------------------------

reports_template = r'''
{% extends "base.html" %}
{% block title %}Monthly Reports | Afyalink{% endblock %}

{% block content %}
<div class="container-fluid py-4">
    <div class="d-flex justify-content-between align-items-center flex-wrap gap-3 mb-4">
        <div>
            <h2>Monthly Reports</h2>
            <p class="text-muted">Create, manage and export your service reports.</p>
        </div>
        <a href="{{ url_for('reports.new_report') }}" class="btn btn-primary">
            + Create New Report
        </a>
    </div>

    <div class="card shadow-sm">
        <div class="card-body">
            {% if reports %}
                <div class="table-responsive">
                    <table class="table table-hover align-middle">
                        <thead>
                            <tr>
                                <th>Report Title</th>
                                <th>Reporting Period</th>
                                <th>Last Updated</th>
                                <th>Actions</th>
                            </tr>
                        </thead>
                        <tbody>
                        {% for report in reports %}
                            <tr>
                                <td><strong>{{ report.title }}</strong></td>
                                <td>
                                    {{ months[report.report_month - 1] }}
                                    {{ report.report_year }}
                                </td>
                                <td>{{ report.updated_at.strftime('%d %b %Y') if report.updated_at else '—' }}</td>
                                <td>
                                    <div class="d-flex flex-wrap gap-2">
                                        <a class="btn btn-sm btn-outline-primary"
                                           href="{{ url_for('reports.edit_report', report_id=report.id) }}">
                                            Edit
                                        </a>
                                        <a class="btn btn-sm btn-outline-success"
                                           href="{{ url_for('reports.export_report', report_id=report.id, format='docx') }}">
                                            Word
                                        </a>
                                        <a class="btn btn-sm btn-outline-danger"
                                           href="{{ url_for('reports.export_report', report_id=report.id, format='pdf') }}">
                                            PDF
                                        </a>
                                        <a class="btn btn-sm btn-outline-secondary"
                                           href="{{ url_for('reports.export_report', report_id=report.id, format='xlsx') }}">
                                            Excel
                                        </a>
                                    </div>
                                </td>
                            </tr>
                        {% endfor %}
                        </tbody>
                    </table>
                </div>
            {% else %}
                <div class="text-center py-5">
                    <h5>No monthly reports yet</h5>
                    <p class="text-muted">Create your first report to get started.</p>
                    <a href="{{ url_for('reports.new_report') }}" class="btn btn-primary">
                        Create First Report
                    </a>
                </div>
            {% endif %}
        </div>
    </div>
</div>
{% endblock %}
'''

(ROOT / "app" / "templates" / "reports.html").write_text(
    reports_template.strip() + "\n",
    encoding="utf-8"
)

# --------------------------------------------------
# REPORT EDITOR TEMPLATE
# --------------------------------------------------

editor_template = r'''
{% extends "base.html" %}
{% block title %}{{ 'Edit Report' if report else 'New Report' }} | Afyalink{% endblock %}

{% block content %}
<div class="container py-4">
    <div class="mb-4">
        <h2>{{ 'Edit Monthly Report' if report else 'Create Monthly Report' }}</h2>
        <p class="text-muted">Write and save your operational monthly report.</p>
    </div>

    <div class="card shadow-sm">
        <div class="card-body p-4">
            <form method="POST">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">

                <div class="mb-3">
                    <label class="form-label">Report Title</label>
                    <input type="text" name="title" class="form-control"
                           required maxlength="200"
                           value="{{ report.title if report else '' }}"
                           placeholder="e.g. Monthly Service Report">
                </div>

                <div class="row">
                    <div class="col-md-6 mb-3">
                        <label class="form-label">Reporting Month</label>
                        <select name="report_month" class="form-select" required>
                            {% for month in months %}
                                <option value="{{ loop.index }}"
                                    {% if report and report.report_month == loop.index %}selected
                                    {% elif not report and loop.index == now_month %}selected{% endif %}>
                                    {{ month }}
                                </option>
                            {% endfor %}
                        </select>
                    </div>

                    <div class="col-md-6 mb-3">
                        <label class="form-label">Reporting Year</label>
                        <input type="number" name="report_year" class="form-control"
                               min="2000" max="2100" required
                               value="{{ report.report_year if report else current_year }}">
                    </div>
                </div>

                <div class="mb-3">
                    <label class="form-label">Report Content</label>
                    <textarea name="content" class="form-control" rows="18"
                              required placeholder="Write your monthly report here...">{{ report.content if report else '' }}</textarea>
                    <small class="text-muted">
                        Your report is saved in Afyalink and can be exported to Word, PDF or Excel.
                    </small>
                </div>

                <div class="d-flex flex-wrap gap-2">
                    <button type="submit" class="btn btn-primary">
                        Save Report
                    </button>
                    <a href="{{ url_for('reports.reports_home') }}"
                       class="btn btn-outline-secondary">Cancel</a>
                </div>
            </form>
        </div>
    </div>
</div>
{% endblock %}
'''

editor_template = editor_template.replace(
    "now_month",
    "current_month"
)

(ROOT / "app" / "templates" / "report_editor.html").write_text(
    editor_template.strip() + "\n",
    encoding="utf-8"
)

# --------------------------------------------------
# CONNECT THE BLUEPRINT TO FLASK
# --------------------------------------------------

init_file = ROOT / "app" / "__init__.py"
if not init_file.exists():
    raise SystemExit("STOPPED: app/__init__.py was not found.")

init_text = init_file.read_text(encoding="utf-8")

if "reports_bp" not in init_text:
    marker = "    return app"
    position = init_text.rfind(marker)

    if position == -1:
        raise SystemExit(
            "Reports files were created, but automatic registration "
            "could not find the create_app return statement."
        )

    registration = '''
    # AFYALINK REPORTS BLUEPRINT
    from app.routes.reports import reports_bp
    if "reports" not in app.blueprints:
        app.register_blueprint(reports_bp)

'''
    init_text = init_text[:position] + registration + init_text[position:]
    init_file.write_text(init_text, encoding="utf-8")

print("REPORTS MODULE CREATED.")
print("REPORTS TEMPLATES CREATED.")
print("REPORTS BLUEPRINT CONNECTION ADDED.")
print("Existing database and administrator records were not reset.")
