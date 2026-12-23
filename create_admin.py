from getpass import getpass
from app import create_app
from app.models import db, User

app = create_app()

with app.app_context():
    username = input("Create administrator username: ").strip()

    if len(username) < 3:
        raise SystemExit("Username must have at least 3 characters.")

    if User.query.filter_by(username=username).first():
        raise SystemExit("That username already exists.")

    password = getpass("Create administrator password (minimum 12 characters): ")
    confirm = getpass("Confirm administrator password: ")

    if len(password) < 12:
        raise SystemExit("Password must have at least 12 characters.")

    if password != confirm:
        raise SystemExit("Passwords do not match.")

    user = User(username=username, role="admin")
    user.set_password(password)

    db.session.add(user)
    db.session.commit()

    print("ADMINISTRATOR ACCOUNT CREATED SUCCESSFULLY.")
