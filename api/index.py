"""
Template Flask Login -> Dashboard
Deploy: Vercel | Database: Supabase (PostgreSQL)
"""
import os
from datetime import datetime, timedelta, timezone
from functools import wraps
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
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
    created_at = db.Column(
        db.DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=db.func.now(),
    )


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

try:
    WIB = ZoneInfo("Asia/Jakarta")
except ZoneInfoNotFoundError:
    WIB = timezone(timedelta(hours=7))


def ke_wib(dt):
    """Konversi datetime (naive UTC atau timezone-aware) ke WIB (Asia/Jakarta)."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(WIB)


NAMA_HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
NAMA_BULAN = [
    "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]
NAMA_BULAN_SINGKAT = [
    "", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
    "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
]


@app.route("/dashboard")
@login_required
def dashboard():
    sekarang_utc = datetime.now(timezone.utc)
    sekarang_wib = ke_wib(sekarang_utc)
    awal_hari_ini_wib = sekarang_wib.replace(hour=0, minute=0, second=0, microsecond=0)
    awal_hari_ini = awal_hari_ini_wib.astimezone(timezone.utc)
    awal_7_hari_wib = awal_hari_ini_wib - timedelta(days=6)
    awal_7_hari = awal_7_hari_wib.astimezone(timezone.utc)

    total_user = User.query.count()
    user_hari_ini = User.query.filter(User.created_at >= awal_hari_ini).count()

    user_7_hari_rows = (
        db.session.query(User.created_at)
        .filter(User.created_at >= awal_7_hari)
        .all()
    )
    user_7_hari = len(user_7_hari_rows)
    user_lama = max(total_user - user_7_hari, 0)

    pendaftaran_per_hari = {}
    for (created_at,) in user_7_hari_rows:
        dt_wib = ke_wib(created_at)
        if dt_wib is None:
            continue
        tgl = dt_wib.date()
        pendaftaran_per_hari[tgl] = pendaftaran_per_hari.get(tgl, 0) + 1

    chart_labels = []
    chart_data = []
    for i in range(7):
        tgl = (awal_7_hari_wib + timedelta(days=i)).date()
        chart_labels.append(f"{tgl.day} {NAMA_BULAN_SINGKAT[tgl.month]}")
        chart_data.append(pendaftaran_per_hari.get(tgl, 0))

    # Grafik batang: jumlah user terdaftar per bulan (12 bulan terakhir dalam WIB)
    bulan_keys = []
    chart_bulan_labels = []
    for i in range(11, -1, -1):
        total_bulan = sekarang_wib.year * 12 + (sekarang_wib.month - 1) - i
        thn = total_bulan // 12
        bln = (total_bulan % 12) + 1
        bulan_keys.append((thn, bln))
        chart_bulan_labels.append(f"{NAMA_BULAN_SINGKAT[bln]} {thn}")

    awal_bulan_pertama_wib = datetime(
        bulan_keys[0][0], bulan_keys[0][1], 1, 0, 0, 0, tzinfo=WIB
    )
    awal_bulan_pertama_utc = awal_bulan_pertama_wib.astimezone(timezone.utc)
    user_bulanan_rows = (
        db.session.query(User.created_at)
        .filter(User.created_at >= awal_bulan_pertama_utc)
        .all()
    )
    pendaftaran_per_bulan = {}
    for (created_at,) in user_bulanan_rows:
        dt_wib = ke_wib(created_at)
        if dt_wib is None:
            continue
        kunci = (dt_wib.year, dt_wib.month)
        pendaftaran_per_bulan[kunci] = pendaftaran_per_bulan.get(kunci, 0) + 1

    chart_bulan_data = [pendaftaran_per_bulan.get(k, 0) for k in bulan_keys]

    tanggal_hari_ini = (
        f"{NAMA_HARI[sekarang_wib.weekday()]}, "
        f"{sekarang_wib.day} {NAMA_BULAN[sekarang_wib.month]} {sekarang_wib.year}"
    )

    recent_users = (
        User.query.order_by(User.created_at.desc().nullslast(), User.id.desc())
        .limit(5)
        .all()
    )
    user_terbaru = []
    for u in recent_users:
        nama_tampil = (u.nama or u.username).strip()
        inisial = nama_tampil[0].upper() if nama_tampil else "?"
        dt_wib = ke_wib(u.created_at)
        if dt_wib is not None:
            tanggal_daftar = (
                f"{dt_wib.day} {NAMA_BULAN_SINGKAT[dt_wib.month]} {dt_wib.year}, "
                f"{dt_wib:%H:%M} WIB"
            )
        else:
            tanggal_daftar = "-"
        user_terbaru.append({
            "nama": nama_tampil,
            "inisial": inisial,
            "username": u.username,
            "tanggal_daftar": tanggal_daftar,
        })

    data_mahasiswa = Mahasiswa.query.order_by(Mahasiswa.id.desc()).all()

    return render_template(
        "dashboard.html",
        nama=session["nama"],
        tanggal_hari_ini=tanggal_hari_ini,
        total_user=total_user,
        user_hari_ini=user_hari_ini,
        user_7_hari=user_7_hari,
        user_lama=user_lama,
        chart_labels=chart_labels,
        chart_data=chart_data,
        chart_bulan_labels=chart_bulan_labels,
        chart_bulan_data=chart_bulan_data,
        user_terbaru=user_terbaru,
        mahasiswa=data_mahasiswa,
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
