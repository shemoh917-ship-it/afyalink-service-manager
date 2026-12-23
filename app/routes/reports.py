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
        current_year=datetime.now().year,
        current_month=datetime.now().month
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
        current_year=datetime.now().year,
        current_month=datetime.now().month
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
