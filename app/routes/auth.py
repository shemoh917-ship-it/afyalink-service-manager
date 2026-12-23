from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user, current_user
from app.models import User

auth = Blueprint("auth", __name__)

@auth.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()

        if user and user.is_active and user.check_password(password):
            login_user(user)
            return redirect(url_for("dashboard.index"))

        flash("Incorrect username or password.", "error")

    return render_template("login.html")


@auth.route("/logout", methods=["POST"])
def logout():
    logout_user()
    flash("You have signed out successfully.", "success")
    return redirect(url_for("auth.login"))
