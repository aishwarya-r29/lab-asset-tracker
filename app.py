import csv
import io
import json
import os
from datetime import date, datetime
from functools import wraps

from flask import (
    Flask, render_template, request, redirect, url_for, flash,
    session, Response, abort
)
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import or_, func

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-local-secret")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
CSRFProtect(app)

database_url = os.environ.get("DATABASE_URL", "sqlite:///lab_assets.db")
# Render may provide postgres://; SQLAlchemy expects postgresql://.
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}

db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(40), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class Asset(db.Model):
    # Exactly 10 user-entered equipment attributes.
    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(db.String(30), unique=True, nullable=False, index=True)
    equipment_name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(40), nullable=False)
    manufacturer = db.Column(db.String(80), nullable=False)
    serial_number = db.Column(db.String(80), unique=True, nullable=False, index=True)
    laboratory_name = db.Column(db.String(80), nullable=False)
    purchase_date = db.Column(db.Date, nullable=False)
    purchase_cost = db.Column(db.Numeric(12, 2), nullable=False)
    equipment_condition = db.Column(db.String(20), nullable=False)
    next_maintenance_date = db.Column(db.Date, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


with app.app_context():
    db.create_all()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in to continue.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def clean_text(value):
    return (value or "").strip()


def parse_asset_form(form):
    """Validate all 10 fields before attempting a database commit."""
    values = {
        "asset_id": clean_text(form.get("asset_id")).upper(),
        "equipment_name": clean_text(form.get("equipment_name")),
        "category": clean_text(form.get("category")),
        "manufacturer": clean_text(form.get("manufacturer")),
        "serial_number": clean_text(form.get("serial_number")).upper(),
        "laboratory_name": clean_text(form.get("laboratory_name")),
        "purchase_date": clean_text(form.get("purchase_date")),
        "purchase_cost": clean_text(form.get("purchase_cost")),
        "equipment_condition": clean_text(form.get("equipment_condition")),
        "next_maintenance_date": clean_text(form.get("next_maintenance_date")),
    }

    required = {
        "asset_id": "Asset ID",
        "equipment_name": "Equipment name",
        "category": "Category",
        "manufacturer": "Manufacturer",
        "serial_number": "Serial number",
        "laboratory_name": "Laboratory name",
        "purchase_date": "Purchase date",
        "purchase_cost": "Purchase cost",
        "equipment_condition": "Condition",
        "next_maintenance_date": "Next maintenance date",
    }
    for key, label in required.items():
        if not values[key]:
            raise ValueError(f"{label} is required.")

    if len(values["asset_id"]) > 30:
        raise ValueError("Asset ID must be 30 characters or fewer.")
    if len(values["equipment_name"]) < 2 or len(values["equipment_name"]) > 100:
        raise ValueError("Equipment name must contain 2–100 characters.")
    if values["category"] not in {"Electronics", "Computer", "Mechanical", "Electrical", "Chemical", "Other"}:
        raise ValueError("Choose a valid equipment category.")
    if len(values["manufacturer"]) > 80:
        raise ValueError("Manufacturer must be 80 characters or fewer.")
    if len(values["serial_number"]) > 80:
        raise ValueError("Serial number must be 80 characters or fewer.")
    if len(values["laboratory_name"]) > 80:
        raise ValueError("Laboratory name must be 80 characters or fewer.")
    if values["equipment_condition"] not in {"Good", "Fair", "Poor", "Damaged"}:
        raise ValueError("Choose a valid equipment condition.")

    try:
        purchase_date = date.fromisoformat(values["purchase_date"])
        maintenance_date = date.fromisoformat(values["next_maintenance_date"])
    except ValueError:
        raise ValueError("Enter valid dates.")

    if purchase_date > date.today():
        raise ValueError("Purchase date cannot be in the future.")
    if maintenance_date < purchase_date:
        raise ValueError("Next maintenance date cannot be earlier than purchase date.")

    try:
        cost = float(values["purchase_cost"])
    except ValueError:
        raise ValueError("Purchase cost must be a number.")
    if cost <= 0 or cost > 9999999999:
        raise ValueError("Purchase cost must be greater than zero and within the allowed limit.")

    return {
        "asset_id": values["asset_id"],
        "equipment_name": values["equipment_name"],
        "category": values["category"],
        "manufacturer": values["manufacturer"],
        "serial_number": values["serial_number"],
        "laboratory_name": values["laboratory_name"],
        "purchase_date": purchase_date,
        "purchase_cost": round(cost, 2),
        "equipment_condition": values["equipment_condition"],
        "next_maintenance_date": maintenance_date,
    }


def duplicate_check(data, current_id=None):
    query = Asset.query
    if current_id is not None:
        query = query.filter(Asset.id != current_id)
    if query.filter(func.lower(Asset.asset_id) == data["asset_id"].lower()).first():
        raise ValueError("That Asset ID is already registered.")
    if query.filter(func.lower(Asset.serial_number) == data["serial_number"].lower()).first():
        raise ValueError("That serial number is already registered.")


@app.route("/")
def home():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return redirect(url_for("dashboard"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = clean_text(request.form.get("username")).lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if not username or len(username) < 3 or len(username) > 40:
            flash("Username must be between 3 and 40 characters.", "danger")
        elif not username.replace("_", "").replace("-", "").isalnum():
            flash("Username can contain letters, numbers, underscores and hyphens only.", "danger")
        elif len(password) < 8:
            flash("Password must contain at least 8 characters.", "danger")
        elif password != confirm:
            flash("Passwords do not match.", "danger")
        elif User.query.filter(func.lower(User.username) == username).first():
            flash("That username is already taken.", "danger")
        else:
            user = User(username=username, password_hash=generate_password_hash(password))
            db.session.add(user)
            db.session.commit()
            flash("Account created. You can now sign in.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = clean_text(request.form.get("username")).lower()
        password = request.form.get("password", "")
        user = User.query.filter(func.lower(User.username) == username).first()
        if user and check_password_hash(user.password_hash, password):
            session.clear()
            session["user_id"] = user.id
            session["username"] = user.username
            return redirect(url_for("dashboard"))
        flash("Incorrect username or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    total = Asset.query.count()
    due = Asset.query.filter(Asset.next_maintenance_date <= date.today()).count()
    poor = Asset.query.filter(Asset.equipment_condition.in_(["Poor", "Damaged"])).count()
    recent = Asset.query.order_by(Asset.created_at.desc()).limit(5).all()
    return render_template("dashboard.html", total=total, due=due, poor=poor, recent=recent)


@app.route("/assets")
@login_required
def assets():
    search = clean_text(request.args.get("q"))
    category = clean_text(request.args.get("category"))
    condition = clean_text(request.args.get("condition"))
    query = Asset.query
    if search:
        like = f"%{search}%"
        query = query.filter(or_(
            Asset.asset_id.ilike(like),
            Asset.equipment_name.ilike(like),
            Asset.serial_number.ilike(like),
            Asset.laboratory_name.ilike(like),
        ))
    if category:
        query = query.filter(Asset.category == category)
    if condition:
        query = query.filter(Asset.equipment_condition == condition)
    rows = query.order_by(Asset.created_at.desc()).all()
    return render_template("assets.html", assets=rows, q=search, selected_category=category, selected_condition=condition)


@app.route("/assets/new", methods=["GET", "POST"])
@login_required
def add_asset():
    if request.method == "POST":
        try:
            data = parse_asset_form(request.form)
            duplicate_check(data)
            db.session.add(Asset(**data))
            db.session.commit()
            flash("Equipment registered successfully.", "success")
            return redirect(url_for("assets"))
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
        except Exception:
            db.session.rollback()
            flash("Could not save the record. Check for duplicate IDs or serial numbers.", "danger")
    return render_template("asset_form.html", asset=None, page_title="Add equipment")


@app.route("/assets/<int:asset_pk>/edit", methods=["GET", "POST"])
@login_required
def edit_asset(asset_pk):
    asset = db.get_or_404(Asset, asset_pk)
    if request.method == "POST":
        try:
            data = parse_asset_form(request.form)
            duplicate_check(data, current_id=asset.id)
            for key, value in data.items():
                setattr(asset, key, value)
            db.session.commit()
            flash("Equipment details updated.", "success")
            return redirect(url_for("assets"))
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
        except Exception:
            db.session.rollback()
            flash("Could not update the record. Check for duplicate IDs or serial numbers.", "danger")
    return render_template("asset_form.html", asset=asset, page_title="Edit equipment")


@app.route("/assets/<int:asset_pk>/delete", methods=["POST"])
@login_required
def delete_asset(asset_pk):
    asset = db.get_or_404(Asset, asset_pk)
    db.session.delete(asset)
    db.session.commit()
    flash("Equipment record deleted.", "success")
    return redirect(url_for("assets"))


def export_rows():
    return Asset.query.order_by(Asset.asset_id.asc()).all()


@app.route("/export/csv")
@login_required
def export_csv():
    output = io.StringIO()
    fields = [
        "asset_id", "equipment_name", "category", "manufacturer", "serial_number",
        "laboratory_name", "purchase_date", "purchase_cost", "equipment_condition",
        "next_maintenance_date"
    ]
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for a in export_rows():
        writer.writerow({
            "asset_id": a.asset_id,
            "equipment_name": a.equipment_name,
            "category": a.category,
            "manufacturer": a.manufacturer,
            "serial_number": a.serial_number,
            "laboratory_name": a.laboratory_name,
            "purchase_date": a.purchase_date.isoformat(),
            "purchase_cost": str(a.purchase_cost),
            "equipment_condition": a.equipment_condition,
            "next_maintenance_date": a.next_maintenance_date.isoformat(),
        })
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=lab_equipment.csv"}
    )


@app.route("/export/json")
@login_required
def export_json():
    rows = []
    for a in export_rows():
        rows.append({
            "asset_id": a.asset_id,
            "equipment_name": a.equipment_name,
            "category": a.category,
            "manufacturer": a.manufacturer,
            "serial_number": a.serial_number,
            "laboratory_name": a.laboratory_name,
            "purchase_date": a.purchase_date.isoformat(),
            "purchase_cost": float(a.purchase_cost),
            "equipment_condition": a.equipment_condition,
            "next_maintenance_date": a.next_maintenance_date.isoformat(),
        })
    payload = json.dumps(rows, indent=2)
    return Response(
        payload,
        mimetype="application/json",
        headers={"Content-Disposition": "attachment; filename=lab_equipment.json"}
    )


@app.route("/maintenance")
@login_required
def maintenance():
    rows = Asset.query.filter(
        Asset.next_maintenance_date <= date.today()
    ).order_by(Asset.next_maintenance_date.asc()).all()
    upcoming = Asset.query.filter(
        Asset.next_maintenance_date > date.today()
    ).order_by(Asset.next_maintenance_date.asc()).limit(20).all()
    return render_template("maintenance.html", due=rows, upcoming=upcoming, today=date.today())


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)


@app.context_processor
def inject_today():
    return {"today": date.today().isoformat()}
