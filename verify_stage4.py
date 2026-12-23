from app import create_app
from app.models import db, CaseDetail, CaseActivity

app = create_app()

with app.app_context():
    db.create_all()
    print("CASE DETAILS TABLE: READY")
    print("CASE ACTIVITY TABLE: READY")
    print("EXISTING DATABASE: PRESERVED")
