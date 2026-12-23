from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent

def write_file(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")

# -------------------------------------------------------
# 1. ADD A SEPARATE, SAFE PAYMENT RECORD MODEL
# -------------------------------------------------------

model_code = r'''
from datetime import datetime
from app.models import db
from sqlalchemy import Numeric
from decimal import Decimal


class PaymentRecord(db.Model):
    __tablename__ = "afyalink_payment_records"

    id = db.Column(db.Integer, primary_key=True)
    receipt_number = db.Column(db.String(40), unique=True, nullable=False, index=True)
    case_id = db.Column(db.Integer, nullable=True, index=True)
    case_reference = db.Column(db.String(80), nullable=True)
    customer_name = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(30), nullable=True)
    amount = db.Column(Numeric(12, 2), nullable=False)
    method = db.Column(db.String(30), nullable=False)
    transaction_reference = db.Column(db.String(100), nullable=True)
    description = db.Column(db.Text, nullable=True)
    received_by = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
'''

write_file(ROOT / "app" / "models" / "payment_records.py", model_code)

# -------------------------------------------------------
# 2. REGISTER MODEL BEFORE DATABASE CREATE_ALL
# -------------------------------------------------------

init_file = ROOT / "app" / "__init__.py"
init_text = init_file.read_text(encoding="utf-8")

if "app.models.payment_records" not in init_text:
    match = re.search(r"(?m)^def create_app\s*\(", init_text)
    if not match:
        raise SystemExit("STOP: Could not safely locate create_app().")

    init_text = (
        init_text[:match.start()]
        + "from app.models.payment_records import PaymentRecord\n\n"
        + init_text[match.start():]
    )
    init_file.write_text(init_text, encoding="utf-8")

# -------------------------------------------------------
# 3. PAYMENT ROUTES
# -------------------------------------------------------

payment_routes = r'''
from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, send_file
)
from flask_login import login_required, current_user
from app.models import db, ServiceCase
from app.models.payment_records import PaymentRecord
from datetime import datetime, date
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

    today_total = db.session.query(
        func.coalesce(func.sum(PaymentRecord.amount), 0)
    ).filter(
        func.date(PaymentRecord.created_at) == date.today().isoformat()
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
'''

write_file(ROOT / "app" / "routes" / "payment_management.py", payment_routes)

# -------------------------------------------------------
# 4. PAYMENT DASHBOARD
# -------------------------------------------------------

payments_template = r'''
{% extends "base.html" %}
{% block title %}Payments | Afyalink{% endblock %}

{% block content %}
<style>
.pay-wrap{max-width:1250px;margin:25px auto;padding:12px}
.pay-banner{background:linear-gradient(120deg,#102a43,#087e8b);color:white;padding:27px;border-radius:15px;margin-bottom:22px}
.pay-stat{background:white;border:1px solid #e1e8ef;border-radius:12px;padding:20px;height:100%;box-shadow:0 4px 15px rgba(0,0,0,.04)}
.pay-stat small{color:#627d98}
.pay-stat h3{margin-top:9px;color:#102a43}
.pay-table{background:white;border-radius:12px;padding:20px;box-shadow:0 4px 15px rgba(0,0,0,.04)}
</style>

<div class="pay-wrap">
    <div class="pay-banner">
        <h2>PAYMENTS & RECEIPTS</h2>
        <p>Manage customer payments and digital receipts.</p>
        <a href="{{ url_for('payments.new_payment') }}" class="btn btn-light">
            + Record New Payment
        </a>
    </div>

    <div class="row g-3 mb-4">
        <div class="col-md-4">
            <div class="pay-stat">
                <small>Today's Collections</small>
                <h3>KES {{ "{:,.2f}".format(today_total or 0) }}</h3>
            </div>
        </div>
        <div class="col-md-4">
            <div class="pay-stat">
                <small>This Month's Collections</small>
                <h3>KES {{ "{:,.2f}".format(month_total or 0) }}</h3>
            </div>
        </div>
        <div class="col-md-4">
            <div class="pay-stat">
                <small>All Recorded Collections</small>
                <h3>KES {{ "{:,.2f}".format(all_total or 0) }}</h3>
            </div>
        </div>
    </div>

    <div class="pay-table">
        <div class="d-flex justify-content-between flex-wrap gap-3 mb-3">
            <h4>Payment History</h4>
            <form method="GET" class="d-flex gap-2">
                <input name="q" value="{{ search }}" class="form-control"
                       placeholder="Search receipts, customers or cases">
                <button class="btn btn-outline-primary">Search</button>
            </form>
        </div>

        <div class="table-responsive">
            <table class="table table-hover align-middle">
                <thead>
                    <tr>
                        <th>Receipt</th>
                        <th>Customer</th>
                        <th>Case</th>
                        <th>Amount</th>
                        <th>Method</th>
                        <th>Date</th>
                        <th>Action</th>
                    </tr>
                </thead>
                <tbody>
                {% for p in payments %}
                    <tr>
                        <td><strong>{{ p.receipt_number }}</strong></td>
                        <td>{{ p.customer_name }}</td>
                        <td>{{ p.case_reference or '—' }}</td>
                        <td>KES {{ "{:,.2f}".format(p.amount) }}</td>
                        <td>{{ p.method }}</td>
                        <td>{{ p.created_at.strftime('%d %b %Y') }}</td>
                        <td>
                            <a class="btn btn-sm btn-outline-primary"
                               href="{{ url_for('payments.receipt', payment_id=p.id) }}">
                                Receipt
                            </a>
                        </td>
                    </tr>
                {% else %}
                    <tr><td colspan="7" class="text-center py-4">
                        No payment records found.
                    </td></tr>
                {% endfor %}
                </tbody>
            </table>
        </div>
    </div>
</div>
{% endblock %}
'''

write_file(ROOT / "app" / "templates" / "payments.html", payments_template)

# -------------------------------------------------------
# 5. PAYMENT ENTRY FORM
# -------------------------------------------------------

payment_form = r'''
{% extends "base.html" %}
{% block title %}Record Payment | Afyalink{% endblock %}

{% block content %}
<div class="container py-4" style="max-width:850px">
    <h2>Record Customer Payment</h2>
    <p class="text-muted">Enter the payment details carefully.</p>

    <div class="card shadow-sm">
        <div class="card-body p-4">
            <form method="POST">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">

                <label class="form-label">Customer Name *</label>
                <input name="customer_name" class="form-control mb-3"
                       required maxlength="150">

                <label class="form-label">Phone Number</label>
                <input name="phone" class="form-control mb-3" maxlength="30">

                <label class="form-label">Link to Service Case</label>
                <select name="case_id" id="caseSelect" class="form-select mb-3">
                    <option value="">No linked case</option>
                    {% for case in cases %}
                    <option value="{{ case.id }}"
                            data-reference="{{ case.reference }}">
                        {{ case.reference }} — {{ case.service_type }}
                    </option>
                    {% endfor %}
                </select>

                <label class="form-label">Amount Received (KES) *</label>
                <input type="number" name="amount" class="form-control mb-3"
                       min="0.01" max="9999999999.99" step="0.01" required>

                <label class="form-label">Payment Method *</label>
                <select name="method" class="form-select mb-3" required>
                    <option value="">Select method</option>
                    {% for method in methods %}
                    <option value="{{ method }}">{{ method }}</option>
                    {% endfor %}
                </select>

                <label class="form-label">Transaction Reference</label>
                <input name="transaction_reference"
                       class="form-control mb-3" maxlength="100"
                       placeholder="M-Pesa code, bank reference, etc.">

                <label class="form-label">Description / Notes</label>
                <textarea name="description" class="form-control mb-4"
                          rows="3" maxlength="2000"></textarea>

                <button class="btn btn-primary" type="submit">
                    Record Payment & Generate Receipt
                </button>
                <a href="{{ url_for('payments.payments_home') }}"
                   class="btn btn-outline-secondary">Cancel</a>
            </form>
        </div>
    </div>
</div>
{% endblock %}
'''

write_file(ROOT / "app" / "templates" / "payment_form.html", payment_form)

# -------------------------------------------------------
# 6. RECEIPT PAGE
# -------------------------------------------------------

receipt_template = r'''
{% extends "base.html" %}
{% block title %}Payment Receipt | Afyalink{% endblock %}

{% block content %}
<div class="container py-4" style="max-width:850px">
    <div class="card shadow-sm">
        <div class="card-body p-4 p-md-5">
            <div class="text-center mb-4">
                <h2>AFYALINK SERVICE MANAGER</h2>
                <p class="text-muted">PAYMENT RECEIPT</p>
                <h4>{{ payment.receipt_number }}</h4>
            </div>

            <hr>
            <div class="row mb-3">
                <div class="col-sm-5 text-muted">Customer</div>
                <div class="col-sm-7 fw-bold">{{ payment.customer_name }}</div>
            </div>
            <div class="row mb-3">
                <div class="col-sm-5 text-muted">Phone</div>
                <div class="col-sm-7">{{ payment.phone or 'Not provided' }}</div>
            </div>
            <div class="row mb-3">
                <div class="col-sm-5 text-muted">Service Case</div>
                <div class="col-sm-7">{{ payment.case_reference or 'Not linked' }}</div>
            </div>
            <div class="row mb-3">
                <div class="col-sm-5 text-muted">Amount Received</div>
                <div class="col-sm-7 fs-4 fw-bold">
                    KES {{ "{:,.2f}".format(payment.amount) }}
                </div>
            </div>
            <div class="row mb-3">
                <div class="col-sm-5 text-muted">Payment Method</div>
                <div class="col-sm-7">{{ payment.method }}</div>
            </div>
            <div class="row mb-3">
                <div class="col-sm-5 text-muted">Transaction Reference</div>
                <div class="col-sm-7">{{ payment.transaction_reference or '—' }}</div>
            </div>
            <div class="row mb-3">
                <div class="col-sm-5 text-muted">Description</div>
                <div class="col-sm-7">{{ payment.description or '—' }}</div>
            </div>
            <div class="row mb-3">
                <div class="col-sm-5 text-muted">Date Received</div>
                <div class="col-sm-7">
                    {{ payment.created_at.strftime('%d %B %Y, %H:%M') }}
                </div>
            </div>
            <hr>
            <p class="text-muted small">
                This receipt records a payment entered into Afyalink Service Manager.
                It is not proof of government approval or official service completion.
            </p>

            <div class="d-flex flex-wrap gap-2 mt-4">
                <a href="{{ url_for('payments.receipt_pdf', payment_id=payment.id) }}"
                   class="btn btn-danger">Download PDF Receipt</a>
                <button onclick="window.print()" class="btn btn-outline-primary">
                    Print Receipt
                </button>
                <a href="{{ url_for('payments.payments_home') }}"
                   class="btn btn-outline-secondary">Payments Dashboard</a>
            </div>
        </div>
    </div>
</div>
{% endblock %}
'''

write_file(ROOT / "app" / "templates" / "payment_receipt.html", receipt_template)

# -------------------------------------------------------
# 7. REGISTER PAYMENTS BLUEPRINT
# -------------------------------------------------------

if "payment_management" not in init_text:
    marker = "    return app"
    position = init_text.rfind(marker)

    if position == -1:
        raise SystemExit("STOP: Could not locate create_app return statement.")

    registration = '''
    # AFYALINK PAYMENTS MODULE
    from app.routes.payment_management import payments_bp
    if "payments" not in app.blueprints:
        app.register_blueprint(payments_bp)

'''
    init_text = init_text[:position] + registration + init_text[position:]
    init_file.write_text(init_text, encoding="utf-8")

# -------------------------------------------------------
# 8. CONNECT PAYMENTS TO NAVIGATION
# -------------------------------------------------------

base_file = ROOT / "app" / "templates" / "base.html"

if base_file.exists():
    base = base_file.read_text(encoding="utf-8")

    if "payments.payments_home" not in base:
        payment_link = '''
        <a class="nav-link" href="{{ url_for('payments.payments_home') }}">
            Payments & Receipts
        </a>
'''
        nav_end = re.search(r"(?i)</nav>", base)
        if nav_end:
            base = base[:nav_end.start()] + payment_link + base[nav_end.start():]
            base_file.write_text(base, encoding="utf-8")

print("AFYALINK STAGE 5 FILES CREATED.")
print("Separate payment table prepared.")
print("Payments blueprint registered.")
print("Payment dashboard, entry form and receipt templates created.")
print("Existing administrator, service cases and reports preserved.")
