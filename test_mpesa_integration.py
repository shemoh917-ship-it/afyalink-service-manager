from app import create_app
from app.models.mpesa_transaction import MpesaTransaction

app = create_app()

print("\n===== AFYALINK M-PESA INTEGRATION TEST =====")

with app.app_context():
    print("Application:", app.name)
    print("Database model:", MpesaTransaction.__tablename__)
    print("Database table exists:",
          MpesaTransaction.__tablename__ in
          __import__("sqlalchemy").inspect(
              __import__("app.models", fromlist=["db"]).db.engine
          ).get_table_names())

    print("\nM-PESA ROUTES:")
    for rule in app.url_map.iter_rules():
        if "mpesa" in rule.rule:
            print(rule.rule, "->", rule.endpoint)

print("\nINTEGRATION TEST FINISHED")
