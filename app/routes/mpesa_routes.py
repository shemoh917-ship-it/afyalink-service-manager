import os
import secrets
import logging
from decimal import Decimal, InvalidOperation
from datetime import datetime

from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, jsonify, current_app
)
from flask_login import login_required
from sqlalchemy.exc import SQLAlchemyError

from app import csrf
from app.models import db, ServiceCase
from app.models.payment_records import PaymentRecord
from app.models.mpesa_transaction import MpesaTransaction
from app.mpesa_stk import initiate_stk, normalize_phone

mpesa_bp = Blueprint("mpesa", __name__, url_prefix="/payments/mpesa")


def make_receipt_number():
    while True:
        number = (
            "AFY-RC-"
            + datetime.now().strftime("%Y%m%d")
            + "-"
            + secrets.token_hex(3).upper()
        )

        if not PaymentRecord.query.filter_by(
            receipt_number=number
        ).first():
            return number


def callback_response():
    return jsonify({
        "ResultCode": 0,
        "ResultDesc": "Accepted"
    })


@mpesa_bp.route("/stk-push", methods=["GET", "POST"])
@login_required
def stk_push():
    cases = (
        ServiceCase.query
        .order_by(ServiceCase.id.desc())
        .limit(500)
        .all()
    )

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

            if (
                not amount.is_finite()
                or amount != amount.to_integral_value()
                or amount < 1
                or amount > 250000
            ):
                raise ValueError("Invalid amount")

        except (ValueError, InvalidOperation, TypeError):
            flash(
                "Enter a valid Kenyan phone number and whole KES amount.",
                "danger"
            )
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

        try:
            db.session.add(transaction)
            db.session.commit()

            result = initiate_stk(
                phone,
                amount,
                account_reference,
                "Afyalink payment"
            )

            checkout_id = result.get("CheckoutRequestID")

            if not checkout_id:
                raise ValueError(
                    "Daraja did not return a CheckoutRequestID."
                )

            transaction.merchant_request_id = result.get(
                "MerchantRequestID"
            )
            transaction.checkout_request_id = checkout_id
            transaction.result_description = result.get(
                "CustomerMessage"
            )
            db.session.commit()

            flash(
                "STK Push sent. Ask the customer to check their phone. "
                "Payment is not confirmed until verified.",
                "success"
            )

        except Exception:
            db.session.rollback()

            current_app.logger.exception(
                "Afyalink STK initiation failed"
            )

            transaction = db.session.get(
                MpesaTransaction,
                transaction.id
            )

            if transaction:
                transaction.status = "Initiation Failed"
                transaction.result_description = (
                    "STK initiation failed. Check server logs."
                )
                db.session.commit()

            flash(
                "STK Push could not be initiated. Check configuration.",
                "danger"
            )

        return redirect(
            url_for(
                "mpesa.transaction_status",
                transaction_id=transaction.id
            )
        )

    return render_template(
        "mpesa_stk_form.html",
        cases=cases
    )


@mpesa_bp.route("/transaction/<int:transaction_id>")
@login_required
def transaction_status(transaction_id):
    transaction = db.session.get(
        MpesaTransaction,
        transaction_id
    )

    if transaction is None:
        flash("M-Pesa transaction not found.", "danger")
        return redirect(url_for("payments.payments_home"))

    return render_template(
        "mpesa_transaction.html",
        transaction=transaction
    )


@mpesa_bp.route("/callback/<token>", methods=["POST"])
@csrf.exempt
def callback(token):
    expected_token = os.getenv("MPESA_CALLBACK_TOKEN", "")

    if (
        not expected_token
        or not secrets.compare_digest(token, expected_token)
    ):
        return jsonify({
            "ResultCode": 1,
            "ResultDesc": "Not found"
        }), 404

    data = request.get_json(silent=True) or {}
    callback_data = (
        data.get("Body", {}).get("stkCallback", {})
    )

    checkout_id = callback_data.get("CheckoutRequestID")

    if not checkout_id:
        return callback_response()

    try:
        transaction = MpesaTransaction.query.filter_by(
            checkout_request_id=checkout_id
        ).first()

        if transaction is None:
            current_app.logger.warning(
                "M-Pesa callback received for unknown checkout ID."
            )
            return callback_response()

        # Repeated callbacks must not create another payment.
        if transaction.status == "Successful":
            return callback_response()

        result_code = str(
            callback_data.get("ResultCode", "UNKNOWN")
        )

        transaction.result_code = result_code
        transaction.result_description = str(
            callback_data.get("ResultDesc", "")
        )[:1000]

        if result_code != "0":
            transaction.status = "Failed"
            db.session.commit()
            return callback_response()

        items = (
            callback_data
            .get("CallbackMetadata", {})
            .get("Item", [])
        )

        metadata = {
            item.get("Name"): item.get("Value")
            for item in items
            if isinstance(item, dict) and item.get("Name")
        }

        receipt = metadata.get("MpesaReceiptNumber")
        paid_amount = metadata.get("Amount")
        paid_phone = metadata.get("PhoneNumber")

        try:
            amount_matches = (
                Decimal(str(paid_amount))
                == Decimal(str(transaction.amount))
            )
        except (InvalidOperation, TypeError, ValueError):
            amount_matches = False

        phone_matches = True

        if paid_phone is not None:
            try:
                phone_matches = (
                    normalize_phone(str(paid_phone))
                    == normalize_phone(transaction.phone)
                )
            except (ValueError, TypeError):
                phone_matches = False

        if not receipt or not amount_matches or not phone_matches:
            transaction.status = "Verification Required"
            transaction.result_description = (
                "Receipt, amount or phone verification did not match."
            )
            db.session.commit()
            return callback_response()

        receipt = str(receipt).strip()

        # A receipt must not be assigned to two M-Pesa transactions.
        duplicate_transaction = MpesaTransaction.query.filter(
            MpesaTransaction.mpesa_receipt_number == receipt,
            MpesaTransaction.id != transaction.id
        ).first()

        if duplicate_transaction:
            transaction.status = "Verification Required"
            transaction.result_description = (
                "This M-Pesa receipt is already linked to another transaction."
            )
            db.session.commit()
            return callback_response()

        # Check whether the receipt already has a payment record.
        existing_payment = PaymentRecord.query.filter_by(
            transaction_reference=receipt
        ).first()

        if existing_payment:
            try:
                existing_phone = normalize_phone(
                    existing_payment.phone or ""
                )
                transaction_phone = normalize_phone(
                    transaction.phone
                )

                payment_matches = (
                    existing_payment.method == "M-Pesa"
                    and Decimal(str(existing_payment.amount))
                    == Decimal(str(transaction.amount))
                    and existing_phone == transaction_phone
                )
            except (ValueError, InvalidOperation, TypeError):
                payment_matches = False

            if not payment_matches:
                transaction.status = "Verification Required"
                transaction.result_description = (
                    "An existing payment uses this receipt, "
                    "but its details do not match."
                )
                db.session.commit()
                return callback_response()

            payment = existing_payment

        else:
            payment = PaymentRecord(
                receipt_number=make_receipt_number(),
                case_id=transaction.case_id,
                case_reference=transaction.case_reference,
                customer_name=transaction.customer_name,
                phone=transaction.phone,
                amount=transaction.amount,
                method="M-Pesa",
                transaction_reference=receipt,
                description="M-Pesa STK Push payment",
                received_by=None
            )
            db.session.add(payment)
            db.session.flush()

        transaction.payment_record_id = payment.id
        transaction.mpesa_receipt_number = receipt
        transaction.status = "Successful"

        db.session.commit()

        current_app.logger.info(
            "M-Pesa callback processed and payment record linked. "
            "Transaction ID: %s",
            transaction.id
        )

        return callback_response()

    except SQLAlchemyError:
        db.session.rollback()
        current_app.logger.exception(
            "Database error while processing M-Pesa callback."
        )
        return jsonify({
            "ResultCode": 1,
            "ResultDesc": "Temporary processing error"
        }), 500

    except Exception:
        db.session.rollback()
        current_app.logger.exception(
            "Unexpected M-Pesa callback processing error."
        )
        return jsonify({
            "ResultCode": 1,
            "ResultDesc": "Processing error"
        }), 500
