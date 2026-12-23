from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, send_file
)
from flask_login import login_required, current_user
from app.models import db, ServiceCase
from app.models.payment_records import PaymentRecord
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from io import BytesIO
from sqlalchemy import func, or_
import secrets

payments_bp = Blueprint("payments", __name__, url_prefix="/payments")

METHODS = ["Cash", "M-Pesa", "Bank", "Other"]


def generate_receipt():
    while True:
        number = "AFY-RC-" + datetime.now().strftime("%Y%m%d") + "-" + secrets.token_hex(3).upper()
        if not PaymentRecord.query.filter_by(receipt_number=number).first():
            return number


@payments_bp.route("/")
@login_required
def payments_home():
    search = request.args.get("q", "").strip()

    query = PaymentRecord.query

    if search:
        query = query.filter(
            or_(
                PaymentRecord.receipt_number.ilike(f"%{search}%"),
                PaymentRecord.customer_name.ilike(f"%{search}%"),
                PaymentRecord.case_reference.ilike(f"%{search}%"),
                PaymentRecord.transaction_reference.ilike(f"%{search}%")
            )
        )

    payments = query.order_by(PaymentRecord.created_at.desc()).limit(300).all()

    today = date.today()
    today_start = datetime.combine(today, datetime.min.time())
    tomorrow_start = today_start + timedelta(days=1)

    today_total = db.session.query(
        func.coalesce(func.sum(PaymentRecord.amount), 0)
    ).filter(
        PaymentRecord.created_at >= today_start,
        PaymentRecord.created_at < tomorrow_start
    ).scalar()

    month_total = db.session.query(
        func.coalesce(func.sum(PaymentRecord.amount), 0)
    ).filter(
        func.extract("year", PaymentRecord.created_at) == date.today().year,
        func.extract("month", PaymentRecord.created_at) == date.today().month
    ).scalar()

    all_total = db.session.query(
        func.coalesce(func.sum(PaymentRecord.amount), 0)
    ).scalar()

    return render_template(
        "payments.html",
        payments=payments,
        search=search,
        today_total=today_total,
        month_total=month_total,
        all_total=all_total
    )


@payments_bp.route("/new", methods=["GET", "POST"])
@login_required
def new_payment():
    cases = ServiceCase.query.order_by(ServiceCase.id.desc()).limit(500).all()

    if request.method == "POST":
        customer_name = request.form.get("customer_name", "").strip()
        phone = request.form.get("phone", "").strip()
        method = request.form.get("method", "").strip()
        transaction_reference = request.form.get("transaction_reference", "").strip()
        description = request.form.get("description", "").strip()

        try:
            amount = Decimal(request.form.get("amount", "").strip())
        except (InvalidOperation, AttributeError):
            amount = Decimal("0")

        if not customer_name:
            flash("Enter the customer's name.", "danger")
            return redirect(url_for("payments.new_payment"))

        if not amount.is_finite() or amount <= 0:
            flash("Enter a valid payment amount greater than zero.", "danger")
            return redirect(url_for("payments.new_payment"))

        if amount > Decimal("9999999999.99"):
            flash("The payment amount is too large.", "danger")
            return redirect(url_for("payments.new_payment"))

        if method not in METHODS:
            flash("Select a valid payment method.", "danger")
            return redirect(url_for("payments.new_payment"))

        case_id = request.form.get("case_id", "").strip()
        case = None

        if case_id:
            try:
                case = db.session.get(ServiceCase, int(case_id))
            except (ValueError, TypeError):
                case = None

            if case is None:
                flash("The selected service case could not be found.", "danger")
                return redirect(url_for("payments.new_payment"))

        payment = PaymentRecord(
            receipt_number=generate_receipt(),
            case_id=case.id if case else None,
            case_reference=case.reference if case else None,
            customer_name=customer_name,
            phone=phone,
            amount=amount,
            method=method,
            transaction_reference=transaction_reference or None,
            description=description or None,
            received_by=current_user.id
        )

        db.session.add(payment)
        db.session.commit()

        flash("Payment recorded and receipt generated successfully.", "success")
        return redirect(
            url_for("payments.receipt", payment_id=payment.id)
        )

    return render_template(
        "payment_form.html",
        cases=cases,
        methods=METHODS
    )


@payments_bp.route("/receipt/<int:payment_id>")
@login_required
def receipt(payment_id):
    payment = db.session.get(PaymentRecord, payment_id)

    if payment is None:
        flash("Receipt not found.", "danger")
        return redirect(url_for("payments.payments_home"))

    return render_template("payment_receipt.html", payment=payment)


@payments_bp.route("/receipt/<int:payment_id>/pdf")
@login_required
def receipt_pdf(payment_id):
    payment = db.session.get(PaymentRecord, payment_id)

    if payment is None:
        flash("Receipt not found.", "danger")
        return redirect(url_for("payments.payments_home"))

    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm

    output = BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=22 * mm,
        leftMargin=22 * mm,
        topMargin=22 * mm,
        bottomMargin=22 * mm
    )

    styles = getSampleStyleSheet()
    center = ParagraphStyle(
        "ReceiptCenter",
        parent=styles["Normal"],
        alignment=TA_CENTER
    )

    story = [
        Paragraph("AFYALINK SERVICE MANAGER", styles["Title"]),
        Paragraph("OFFICIAL PAYMENT RECORD", center),
        Spacer(1, 20),
        Paragraph("PAYMENT RECEIPT", styles["Heading1"]),
        Spacer(1, 10)
    ]

    rows = [
        ["Receipt Number", payment.receipt_number],
        ["Customer", payment.customer_name],
        ["Phone", payment.phone or "Not provided"],
        ["Service Case", payment.case_reference or "Not linked"],
        ["Amount Received", "KES " + format(payment.amount, ",.2f")],
        ["Payment Method", payment.method],
        ["Transaction Reference", payment.transaction_reference or "Not provided"],
        ["Description", payment.description or "—"],
        ["Date Received", payment.created_at.strftime("%d %B %Y, %H:%M")],
    ]

    table = Table(rows, colWidths=[48 * mm, 105 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#E8F2F5")),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#102A43")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("PADDING", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))

    story.extend([
        table,
        Spacer(1, 25),
        Paragraph(
            "This document records a payment entered into Afyalink Service Manager. "
            "It does not by itself confirm an official government service approval.",
            styles["Normal"]
        )
    ])

    doc.build(story)
    output.seek(0)

    return send_file(
        output,
        as_attachment=True,
        download_name=payment.receipt_number + ".pdf",
        mimetype="application/pdf"
    )


@payments_bp.route("/<int:payment_id>/delete", methods=["POST"])
@login_required
def delete_payment(payment_id):
    payment = db.session.get(PaymentRecord, payment_id)

    if payment is None:
        flash("Payment record not found.", "danger")
    else:
        db.session.delete(payment)
        db.session.commit()
        flash("Payment record deleted.", "success")

    return redirect(url_for("payments.payments_home"))
