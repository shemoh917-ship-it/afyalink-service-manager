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
