"""
Template Flask Login -> Dashboard
Deploy: Vercel | Database: Supabase (PostgreSQL)
"""
import os
from functools import wraps
from dotenv import load_dotenv

load_dotenv()

from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.pool import NullPool
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "ganti-secret-key-ini")

# DATABASE_URL diambil dari Environment Variable (Vercel / file .env lokal).
# Gunakan connection string "Transaction pooler" Supabase (port 6543).
db_url = os.environ.get("DATABASE_URL", "sqlite:///local.db")
# Paksa pakai driver psycopg (versi 3) supaya cocok dengan requirements.txt
if db_url.startswith("postgres://"):
    db_url = db_url.replace("postgres://", "postgresql+psycopg://", 1)
elif db_url.startswith("postgresql://"):
    db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = db_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
# NullPool: tidak menahan koneksi, cocok untuk serverless (Vercel)
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"poolclass": NullPool}

db = SQLAlchemy(app)


class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    nama = db.Column(db.String(100))


class Mahasiswa(db.Model):
    __tablename__ = "mahasiswa"

    id = db.Column(db.Integer, primary_key=True)
    nim = db.Column(db.String(20), unique=True, nullable=False)
    nama = db.Column(db.String(100), nullable=False)
    jurusan = db.Column(db.String(100), nullable=False)
    angkatan = db.Column(db.Integer, nullable=False)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Silakan login terlebih dahulu.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


@app.route("/")
def index():
    return redirect(url_for("dashboard" if "user_id" in session else "login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password_hash, password):
            session.clear()
            session["user_id"] = user.id
            session["nama"] = user.nama or user.username
            return redirect(url_for("dashboard"))

        flash("Username atau password salah.", "danger")
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        nama = request.form.get("nama", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not username or not nama or not password:
            flash("Semua kolom wajib diisi.", "danger")
            return render_template("register.html")

        if password != confirm_password:
            flash("Konfirmasi password tidak cocok.", "danger")
            return render_template("register.html")

        existing_user = User.query.filter_by(username=username).first()

        if existing_user:
            flash("Username sudah digunakan.", "danger")
            return render_template("register.html")

        password_hash = generate_password_hash(password)

        new_user = User(
            username=username,
            nama=nama,
            password_hash=password_hash
        )

        db.session.add(new_user)
        db.session.commit()

        flash("Registrasi berhasil! Silakan login.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")

@app.route("/dashboard")
@login_required
def dashboard():
    total_user = User.query.count()
    data_mahasiswa = Mahasiswa.query.order_by(Mahasiswa.id.desc()).all()

    return render_template(
        "dashboard.html",
        nama=session["nama"],
        total_user=total_user,
        mahasiswa=data_mahasiswa
    )

@app.route("/mahasiswa")
@login_required
def mahasiswa():
    data_mahasiswa = Mahasiswa.query.order_by(Mahasiswa.id.desc()).all()

    return render_template(
        "mahasiswa.html",
        mahasiswa=data_mahasiswa
    )


@app.route("/mahasiswa/tambah", methods=["GET", "POST"])
@login_required
def tambah_mahasiswa():
    if request.method == "POST":
        nim = request.form.get("nim", "").strip()
        nama = request.form.get("nama", "").strip()
        jurusan = request.form.get("jurusan", "").strip()
        angkatan = request.form.get("angkatan", "").strip()

        if not nim or not nama or not jurusan or not angkatan:
            flash("Semua kolom wajib diisi.", "danger")
            return render_template("tambah_mahasiswa.html")

        if Mahasiswa.query.filter_by(nim=nim).first():
            flash("NIM sudah terdaftar.", "danger")
            return render_template("tambah_mahasiswa.html")

        try:
            angkatan = int(angkatan)
            if angkatan < 1900 or angkatan > 2100:
                raise ValueError
        except ValueError:
            flash("Tahun angkatan tidak valid.", "danger")
            return render_template("tambah_mahasiswa.html")

        mahasiswa_baru = Mahasiswa(
            nim=nim,
            nama=nama,
            jurusan=jurusan,
            angkatan=angkatan
        )

        try:
            db.session.add(mahasiswa_baru)
            db.session.commit()
            flash("Data mahasiswa berhasil ditambahkan!", "success")
            return redirect(url_for("mahasiswa"))
        except Exception:
            db.session.rollback()
            flash("Gagal menyimpan data mahasiswa.", "danger")

    return render_template("tambah_mahasiswa.html")


@app.route("/mahasiswa/edit/<int:id>", methods=["GET", "POST"])
@login_required
def edit_mahasiswa(id):
    m = db.session.get(Mahasiswa, id)

    if m is None:
        flash("Data mahasiswa tidak ditemukan.", "danger")
        return redirect(url_for("mahasiswa"))

    if request.method == "POST":
        nim = request.form.get("nim", "").strip()
        nama = request.form.get("nama", "").strip()
        jurusan = request.form.get("jurusan", "").strip()
        angkatan = request.form.get("angkatan", "").strip()

        if not nim or not nama or not jurusan or not angkatan:
            flash("Semua kolom wajib diisi.", "danger")
            return render_template("edit_mahasiswa.html", m=m)

        existing = Mahasiswa.query.filter(
            Mahasiswa.nim == nim,
            Mahasiswa.id != id
        ).first()

        if existing:
            flash("NIM sudah digunakan mahasiswa lain.", "danger")
            return render_template("edit_mahasiswa.html", m=m)

        try:
            angkatan = int(angkatan)
            if angkatan < 1900 or angkatan > 2100:
                raise ValueError
        except ValueError:
            flash("Angkatan tidak valid.", "danger")
            return render_template("edit_mahasiswa.html", m=m)

        m.nim = nim
        m.nama = nama
        m.jurusan = jurusan
        m.angkatan = angkatan

        try:
            db.session.commit()
            flash("Data mahasiswa berhasil diperbarui!", "success")
            return redirect(url_for("mahasiswa"))
        except Exception:
            db.session.rollback()
            flash("Gagal memperbarui data.", "danger")

    return render_template("edit_mahasiswa.html", m=m)


@app.route("/mahasiswa/hapus/<int:id>", methods=["POST"])
@login_required
def hapus_mahasiswa(id):
    m = db.session.get(Mahasiswa, id)

    if m is None:
        flash("Data mahasiswa tidak ditemukan.", "danger")
        return redirect(url_for("mahasiswa"))

    try:
        db.session.delete(m)
        db.session.commit()
        flash("Data mahasiswa berhasil dihapus!", "success")
    except Exception:
        db.session.rollback()
        flash("Gagal menghapus data mahasiswa.", "danger")

    return redirect(url_for("mahasiswa"))


@app.route("/logout")
def logout():
    session.clear()
    flash("Anda telah logout.", "success")
    return redirect(url_for("login"))


if __name__ == "__main__":
    app.run(debug=True)
