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
