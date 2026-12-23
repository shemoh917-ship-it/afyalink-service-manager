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
