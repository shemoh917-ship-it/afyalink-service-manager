from pathlib import Path

files = {
"app/models/mpesa_transaction.py": r"""
from datetime import datetime
from app.models import db
from sqlalchemy import Numeric


class MpesaTransaction(db.Model):
    __tablename__ = "afyalink_mpesa_transactions"

    id = db.Column(db.Integer, primary_key=True)
    merchant_request_id = db.Column(db.String(100), nullable=True)
    checkout_request_id = db.Column(db.String(100), unique=True, nullable=True)
    customer_name = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    case_id = db.Column(db.Integer, nullable=True)
    case_reference = db.Column(db.String(80), nullable=True)
    amount = db.Column(Numeric(12, 2), nullable=False)
    account_reference = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(30), default="Pending", nullable=False)
    result_code = db.Column(db.String(30), nullable=True)
    result_description = db.Column(db.Text, nullable=True)
    mpesa_receipt_number = db.Column(db.String(50), unique=True, nullable=True)
    payment_record_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow,
                           onupdate=datetime.utcnow, nullable=False)
""",

"app/mpesa_stk.py": r"""
import os
import base64
import requests
from datetime import datetime
from zoneinfo import ZoneInfo


def normalize_phone(phone):
    phone = "".join(ch for ch in str(phone) if ch.isdigit())

    if phone.startswith("0") and len(phone) == 10:
        phone = "254" + phone[1:]
    elif phone.startswith("7") or phone.startswith("1"):
        if len(phone) == 9:
            phone = "254" + phone

    if len(phone) != 12 or not phone.startswith(("2547", "2541")):
        raise ValueError("Enter a valid Kenyan Safaricom number.")

    return phone


def get_access_token():
    environment = os.getenv("MPESA_ENVIRONMENT", "sandbox").lower()

    if environment == "sandbox":
        base_url = "https://sandbox.safaricom.co.ke"
    elif environment == "production":
        base_url = "https://api.safaricom.co.ke"
    else:
        raise ValueError("Invalid MPESA_ENVIRONMENT setting.")

    consumer_key = os.getenv("MPESA_CONSUMER_KEY", "").strip()
    consumer_secret = os.getenv("MPESA_CONSUMER_SECRET", "").strip()

    if not consumer_key or not consumer_secret:
        raise ValueError("Daraja Consumer Key or Consumer Secret is missing.")

    response = requests.get(
        base_url + "/oauth/v1/generate?grant_type=client_credentials",
        auth=(consumer_key, consumer_secret),
        timeout=25
    )
    response.raise_for_status()
    token = response.json().get("access_token")

    if not token:
        raise ValueError("Safaricom did not return an access token.")

    return token, base_url


def initiate_stk(phone, amount, account_reference, description):
    phone = normalize_phone(phone)

    shortcode = os.getenv("MPESA_SHORTCODE", "").strip()
    passkey = os.getenv("MPESA_PASSKEY", "").strip()
    callback_base = os.getenv("MPESA_CALLBACK_URL", "").strip().rstrip("/")
    callback_token = os.getenv("MPESA_CALLBACK_TOKEN", "").strip()

    if not shortcode or not passkey:
        raise ValueError("M-Pesa shortcode or passkey is missing.")

    if not callback_base.startswith("https://"):
        raise ValueError("A public HTTPS callback URL is required.")

    if not callback_token:
        raise ValueError("M-Pesa callback security token is missing.")

    token, base_url = get_access_token()

    timestamp = datetime.now(
        ZoneInfo("Africa/Nairobi")
    ).strftime("%Y%m%d%H%M%S")

    password = base64.b64encode(
        (shortcode + passkey + timestamp).encode("utf-8")
    ).decode("utf-8")

    callback_url = (
        callback_base + "/payments/mpesa/callback/" + callback_token
    )

    payload = {
        "BusinessShortCode": shortcode,
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": "CustomerPayBillOnline",
        "Amount": int(amount),
        "PartyA": phone,
        "PartyB": shortcode,
        "PhoneNumber": phone,
        "CallBackURL": callback_url,
        "AccountReference": account_reference[:12],
        "TransactionDesc": description[:13]
    }

    response = requests.post(
        base_url + "/mpesa/stkpush/v1/processrequest",
        json=payload,
        headers={"Authorization": "Bearer " + token},
        timeout=30
    )
    response.raise_for_status()

    result = response.json()

    if str(result.get("ResponseCode")) != "0":
        raise ValueError(
            result.get("ResponseDescription", "Safaricom rejected the request.")
        )

    return result
""",

"app/routes/mpesa_routes.py": r"""
import os
import secrets
from decimal import Decimal, InvalidOperation
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required
from app import csrf
from app.models import db, ServiceCase
from app.models.payment_records import PaymentRecord
from app.models.mpesa_transaction import MpesaTransaction
from app.mpesa_stk import initiate_stk, normalize_phone
from datetime import datetime

mpesa_bp = Blueprint("mpesa", __name__, url_prefix="/payments/mpesa")


def make_receipt_number():
    while True:
        number = "AFY-RC-" + datetime.now().strftime("%Y%m%d") + "-" + secrets.token_hex(3).upper()
        if not PaymentRecord.query.filter_by(receipt_number=number).first():
            return number


@mpesa_bp.route("/stk-push", methods=["GET", "POST"])
@login_required
def stk_push():
    cases = ServiceCase.query.order_by(ServiceCase.id.desc()).limit(500).all()

    if request.method == "POST":
        name = request.form.get("customer_name", "").strip()
        raw_phone = request.form.get("phone", "").strip()
        raw_amount = request.form.get("amount", "").strip()
        case_id = request.form.get("case_id", "").strip()

        if not name:
            flash("Enter the customer's name.", "danger")
            return redirect(url_for("mpesa.stk_push"))

        try:
            phone = normalize_phone(raw_phone)
            amount = Decimal(raw_amount)
            if not amount.is_finite() or amount != amount.to_integral_value():
                raise ValueError()
            if amount < 1 or amount > 250000:
                raise ValueError()
        except (ValueError, InvalidOperation):
            flash("Enter a valid Kenyan phone number and whole KES amount (1–250,000).", "danger")
            return redirect(url_for("mpesa.stk_push"))

        case = None
        if case_id:
            try:
                case = db.session.get(ServiceCase, int(case_id))
            except (ValueError, TypeError):
                case = None

            if case is None:
                flash("Selected service case was not found.", "danger")
                return redirect(url_for("mpesa.stk_push"))

        account_reference = case.reference if case else "776391"

        transaction = MpesaTransaction(
            customer_name=name,
            phone=phone,
            case_id=case.id if case else None,
            case_reference=case.reference if case else None,
            amount=amount,
            account_reference=account_reference,
            status="Pending"
        )
        db.session.add(transaction)
        db.session.commit()

        try:
            result = initiate_stk(
                phone, amount, account_reference,
                "Afyalink payment"
            )

            transaction.merchant_request_id = result.get("MerchantRequestID")
            transaction.checkout_request_id = result.get("CheckoutRequestID")
            transaction.result_description = result.get("CustomerMessage")
            db.session.commit()

            flash("STK Push sent. Ask the customer to check their phone. Payment is not confirmed yet.", "success")
        except Exception as error:
            transaction.status = "Initiation Failed"
            transaction.result_description = str(error)[:500]
            db.session.commit()
            flash("STK Push could not be initiated. Check the configuration and try again.", "danger")

        return redirect(url_for("mpesa.transaction_status", transaction_id=transaction.id))

    return render_template("mpesa_stk_form.html", cases=cases)


@mpesa_bp.route("/transaction/<int:transaction_id>")
@login_required
def transaction_status(transaction_id):
    transaction = db.session.get(MpesaTransaction, transaction_id)

    if transaction is None:
        flash("M-Pesa transaction not found.", "danger")
        return redirect(url_for("payments.payments_home"))

    return render_template("mpesa_transaction.html", transaction=transaction)


@mpesa_bp.route("/callback/<token>", methods=["POST"])
@csrf.exempt
def callback(token):
    expected_token = os.getenv("MPESA_CALLBACK_TOKEN", "")

    if not expected_token or not secrets.compare_digest(token, expected_token):
        return jsonify({"ResultCode": 1, "ResultDesc": "Not found"}), 404

    data = request.get_json(silent=True) or {}
    body = data.get("Body", {})
    callback_data = body.get("stkCallback", {})

    checkout_id = callback_data.get("CheckoutRequestID")
    if not checkout_id:
        return jsonify({"ResultCode": 0, "ResultDesc": "Accepted"})

    transaction = MpesaTransaction.query.filter_by(
        checkout_request_id=checkout_id
    ).with_for_update().first()

    if transaction is None or transaction.status == "Successful":
        return jsonify({"ResultCode": 0, "ResultDesc": "Accepted"})

    result_code = str(callback_data.get("ResultCode", "UNKNOWN"))
    transaction.result_code = result_code
    transaction.result_description = str(
        callback_data.get("ResultDesc", "")
    )[:1000]

    if result_code == "0":
        items = (
            callback_data.get("CallbackMetadata", {}).get("Item", [])
        )
        metadata = {item.get("Name"): item.get("Value") for item in items}

        receipt = metadata.get("MpesaReceiptNumber")
        paid_amount = metadata.get("Amount")

        try:
            amount_matches = Decimal(str(paid_amount)) == Decimal(str(transaction.amount))
        except (InvalidOperation, TypeError):
            amount_matches = False

        if receipt and amount_matches:
            existing = PaymentRecord.query.filter_by(
                transaction_reference=str(receipt)
            ).first()

            if existing is None:
                payment = PaymentRecord(
                    receipt_number=make_receipt_number(),
                    case_id=transaction.case_id,
                    case_reference=transaction.case_reference,
                    customer_name=transaction.customer_name,
                    phone=transaction.phone,
                    amount=transaction.amount,
                    method="M-Pesa",
                    transaction_reference=str(receipt),
                    description="Confirmed through M-Pesa STK Push",
                    received_by=None
                )
                db.session.add(payment)
                db.session.flush()
                transaction.payment_record_id = payment.id
                transaction.mpesa_receipt_number = str(receipt)
                transaction.status = "Successful"
            else:
                transaction.mpesa_receipt_number = str(receipt)
                transaction.payment_record_id = existing.id
                transaction.status = "Successful"
        else:
            transaction.status = "Verification Required"
            transaction.result_description = "Callback amount or receipt did not match the pending transaction."
    else:
        transaction.status = "Failed"

    db.session.commit()
    return jsonify({"ResultCode": 0, "ResultDesc": "Accepted"})
"""
}

for filename, content in files.items():
    path = Path(filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n", encoding="utf-8")

# Register the model before db.create_all()
init_file = Path("app/__init__.py")
init_text = init_file.read_text(encoding="utf-8")

model_import = "from app.models.mpesa_transaction import MpesaTransaction"
if model_import not in init_text:
    anchor = "from app.models.payment_records import PaymentRecord"
    if anchor not in init_text:
        raise RuntimeError("Could not find payment model import in app/__init__.py")
    init_text = init_text.replace(anchor, anchor + "\n" + model_import, 1)

blueprint_block = """
    # AFYALINK M-PESA STK PUSH
    from app.routes.mpesa_routes import mpesa_bp
    if "mpesa" not in app.blueprints:
        app.register_blueprint(mpesa_bp)
"""

if "from app.routes.mpesa_routes import mpesa_bp" not in init_text:
    anchor = "    return app"
    if anchor not in init_text:
        raise RuntimeError("Could not find create_app return statement.")
    init_text = init_text.replace(anchor, blueprint_block + "\n" + anchor, 1)

init_file.write_text(init_text, encoding="utf-8")

print("Afyalink M-Pesa backend files created and registered.")
