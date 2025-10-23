import os
from typing import Optional

from flask import Flask, render_template, request, redirect, url_for, flash

from app import mail_server as ms
from app import config as cfg

# Point Flask at the root-level templates directory
TEMPLATES_DIR = os.path.join(os.path.dirname(__file__), "..", "templates")
app = Flask(__name__, template_folder=TEMPLATES_DIR)
app.secret_key = os.getenv("APP_SECRET_KEY", "change-me")


@app.route("/")
def index():
    return redirect(url_for("list_accounts"))


@app.route("/accounts")
def list_accounts():
    accounts = ms.list_accounts()
    return render_template("accounts.html", accounts=accounts, domain=cfg.DEFAULT_DOMAIN)


@app.route("/accounts/new")
def new_account():
    return render_template("new_account.html", domain=cfg.DEFAULT_DOMAIN)


@app.route("/accounts", methods=["POST"])
def create_account():
    username = (request.form.get("username") or "").strip()
    password = (request.form.get("password") or "").strip()
    quota_str = (request.form.get("quota_mb") or "").strip()
    quota_mb: Optional[int] = None
    if quota_str:
        try:
            quota_mb = int(quota_str)
            if quota_mb <= 0:
                quota_mb = None
        except ValueError:
            flash("Invalid quota value. Please enter an integer number of megabytes.", "error")
            return redirect(url_for("new_account"))

    if not username or not password:
        flash("Username and password are required.", "error")
        return redirect(url_for("new_account"))

    # Simple username validation
    if not all(c.isalnum() or c in {".", "-", "_"} for c in username):
        flash("Username may only contain letters, numbers, dot, dash or underscore.", "error")
        return redirect(url_for("new_account"))

    try:
        email = ms.create_account(username=username, password=password, quota_mb=quota_mb)
        flash(f"Created account {email}.", "success")
        return redirect(url_for("list_accounts"))
    except Exception as e:
        flash(f"Error creating account: {e}", "error")
        return redirect(url_for("new_account"))


@app.post("/accounts/<username>/delete")
def delete_account(username):
    try:
        ms.delete_account(username=username)
        flash(f"Deleted account {username}@{cfg.DEFAULT_DOMAIN}.", "success")
    except Exception as e:
        flash(f"Error deleting account: {e}", "error")
    return redirect(url_for("list_accounts"))


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=True)