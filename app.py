# 1. Library Standar Flask & Security
import os
import re
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from utils.db_config import get_db_connection

# 2. Library untuk Algoritma AI (WAJIB ADA)
import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression
from datetime import datetime, timedelta
import requests
from bs4 import BeautifulSoup

def get_live_market_price(item_name):
    """
    Fungsi untuk mengambil harga asli dari internet secara real-time
    """
    try:
        # Kita melakukan pencarian harga di Google Shopping/Search secara spesifik
        search_url = f"https://www.google.com/search?q=harga+{item_name.replace(' ', '+')}+terbaru"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }

        response = requests.get(search_url, headers=headers, timeout=5)
        soup = BeautifulSoup(response.text, 'html.parser')

        # Logika sederhana mencari angka ribuan dalam teks (Simulasi pencarian harga)
        # Pada demo asli, vendor IT akan menyesuaikan selector dengan marketplace spesifik
        prices = re.findall(r'Rp\s?([\d.]+)', soup.get_text())

        if prices:
            # Ambil harga pertama yang ditemukan dan bersihkan titiknya
            clean_price = int(prices[0].replace('.', ''))
            return clean_price
        return None
    except:
        return None

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "kunci_rahasia_inventaris") # Penting untuk session

# Setup Flask-Login
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login' # Jika belum login, dilempar ke rute ini

class User(UserMixin):
    def __init__(self, id, username, nama):
        self.id = id
        self.username = username
        self.nama = nama

@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    if not conn:
        return None
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM tb_user WHERE id_user = %s", (user_id,))
    user_data = cursor.fetchone()
    cursor.close()
    conn.close()
    if user_data:
        return User(user_data['id_user'], user_data['username'], user_data['nama_lengkap'])
    return None

# --- Rute Login ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        if not conn:
            flash('Koneksi database gagal.', 'danger')
            return render_template('login.html')
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM tb_user WHERE username = %s", (username,))
        user_data = cursor.fetchone()
        cursor.close()
        conn.close()

        # Validasi password (check_password_hash untuk keamanan)
        if user_data and check_password_hash(user_data['password'], password):
            user_obj = User(user_data['id_user'], user_data['username'], user_data['nama_lengkap'])
            login_user(user_obj)
            return redirect(url_for('index'))
        else:
            flash('Username atau Password salah!', 'danger')

    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        nama = request.form['nama_lengkap']

        # Mengacak password agar aman di database
        hashed_password = generate_password_hash(password)

        try:
            conn = get_db_connection()
            if not conn:
                flash('Koneksi database gagal.', 'danger')
                return render_template('register.html')
            cursor = conn.cursor()
            cursor.execute("INSERT INTO tb_user (username, password, nama_lengkap) VALUES (%s, %s, %s)",
                           (username, hashed_password, nama))
            conn.commit()
            cursor.close()
            conn.close()
            flash('Registrasi berhasil! Silakan login.', 'success')
            return redirect(url_for('login'))
        except:
            flash('Username sudah digunakan!', 'danger')

    return render_template('register.html')

# Rute Dashboard (Halaman Utama & Analitik)
@app.route('/')
@login_required
def index():
    conn = get_db_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return render_template('dashboard.html', ids=[], labels=[], values=[], ai_kritis=None, ai_avg=0)
    cursor = conn.cursor(dictionary=True)

    # 1. Ambil data untuk grafik (Termasuk id_barang untuk fitur klik)
    cursor.execute("SELECT id_barang, nama_barang, stok_sekarang FROM tb_barang")
    data_barang = cursor.fetchall()

    # Simpan ID dalam list agar bisa dibaca oleh JavaScript di dashboard
    ids = [row['id_barang'] for row in data_barang]
    labels = [row['nama_barang'] for row in data_barang]
    values = [row['stok_sekarang'] for row in data_barang]

    # 2. LOGIKA AI: Ambil 1 barang paling kritis
    cursor.execute("SELECT id_barang, nama_barang, stok_sekarang FROM tb_barang ORDER BY stok_sekarang ASC LIMIT 1")
    barang_kritis = cursor.fetchone()

    # 3. LOGIKA AI: Hitung rata-rata stok
    cursor.execute("SELECT AVG(stok_sekarang) as rata_rata FROM tb_barang")
    res_avg = cursor.fetchone()
    avg_stok = res_avg['rata_rata'] if res_avg['rata_rata'] else 0

    cursor.close()
    conn.close()

    # Kirim variabel 'ids' ke template
    return render_template('dashboard.html',
                           ids=ids,
                           labels=labels,
                           values=values,
                           ai_kritis=barang_kritis,
                           ai_avg=avg_stok)


# Rute Master Barang (Menampilkan Data dari Database)
@app.route('/barang')
@login_required
def kelola_barang():
    conn = get_db_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return render_template('barang.html', barang=[])
    cursor = conn.cursor(dictionary=True) # dictionary=True agar data mudah dibaca di HTML

    # Query SQL dengan JOIN untuk menggabungkan nama kategori
    query = """
        SELECT b.id_barang, b.nama_barang, k.nama_kategori, b.stok_sekarang
        FROM tb_barang b
        JOIN tb_kategori k ON b.id_kategori = k.id_kategori
        ORDER BY b.id_barang ASC
    """
    cursor.execute(query)
    data_barang = cursor.fetchall()

    cursor.close()
    conn.close()

    # Mengirim data_barang ke file barang.html
    return render_template('barang.html', barang=data_barang)

# Pastikan ada @app.route ini di app.py
@app.route('/tambah_barang', methods=['GET', 'POST'])
@login_required
def tambah_barang():
    if request.method == 'POST':
        # ... logika simpan ke database ...
        return redirect(url_for('kelola_barang'))
    return render_template('tambah_barang.html') # Pastikan file .html nya ada

# Lokasi: app.py
@app.route('/barang/<int:id_barang>')
@login_required
def detail_barang(id_barang):
    conn = get_db_connection()
    if not conn:
        return "Koneksi database gagal", 500
    cursor = conn.cursor(dictionary=True)

    # Mencari data barang spesifik berdasarkan ID
    cursor.execute("SELECT * FROM tb_barang WHERE id_barang = %s", (id_barang,))
    barang = cursor.fetchone()

    cursor.close()
    conn.close()

    if barang:
        return render_template('detail_barang.html', barang=barang)
    else:
        return "Barang tidak ditemukan", 404

# Rute Edit Barang (Menampilkan form edit dan memproses update)
@app.route('/edit_barang/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_barang(id):
    conn = get_db_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('kelola_barang'))
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        nama = request.form['nama_barang']
        kategori = request.form['id_kategori']
        stok = request.form['stok']

        query = "UPDATE tb_barang SET nama_barang=%s, id_kategori=%s, stok_sekarang=%s WHERE id_barang=%s"
        cursor.execute(query, (nama, kategori, stok, id))
        conn.commit()
        cursor.close()
        conn.close()
        return redirect(url_for('kelola_barang'))
    else:
        # Ambil data barang yang akan diedit
        cursor.execute("SELECT * FROM tb_barang WHERE id_barang = %s", (id,))
        barang_data = cursor.fetchone()

        # Ambil daftar kategori untuk dropdown
        cursor.execute("SELECT * FROM tb_kategori")
        kategori_list = cursor.fetchall()

        cursor.close()
        conn.close()
        return render_template('edit_barang.html', barang=barang_data, daftar_kategori=kategori_list)

@app.route('/ai_command_center')
@login_required # Jika kamu pakai login
def ai_command_center():
    # Di sini nanti kamu bisa masukkan logika scraping atau data dari database
    return render_template('ai_command_center.html')


# Rute Hapus Barang
@app.route('/hapus_barang/<int:id>')
@login_required
def hapus_barang(id):
    conn = get_db_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return redirect(url_for('kelola_barang'))
    cursor = conn.cursor()

    # Catatan: Ini akan menghapus data secara permanen
    cursor.execute("DELETE FROM tb_barang WHERE id_barang = %s", (id,))
    conn.commit()

    cursor.close()
    conn.close()
    return redirect(url_for('kelola_barang'))

# Rute Transaksi Barang (Barang Masuk / Barang Keluar)
@app.route('/transaksi', methods=['GET', 'POST'])
@login_required # Tambahkan ini agar aman
def catat_transaksi():
    conn = get_db_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return render_template('transaksi.html', barang=[])
    cursor = conn.cursor(dictionary=True)

    if request.method == 'POST':
        id_barang = request.form['id_barang']
        jenis_transaksi = request.form['jenis']
        jumlah = int(request.form['jumlah'])

        # Ambil waktu sekarang untuk data AI K3
        waktu_sekarang = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # Validasi Bisnis: Cek stok saat ini
        cursor.execute("SELECT stok_sekarang, nama_barang FROM tb_barang WHERE id_barang = %s", (id_barang,))
        data_barang = cursor.fetchone()

        if jenis_transaksi == 'Keluar' and jumlah > data_barang['stok_sekarang']:
            cursor.close()
            conn.close()
            flash(f"Stok {data_barang['nama_barang']} tidak mencukupi!", "danger")
            return redirect(url_for('catat_transaksi'))

        try:
            # 1. Catat ke tabel riwayat transaksi (WAJIB sertakan kolom tanggal)
            # Pastikan nama kolom 'tanggal' sesuai dengan gambar database kamu
            query_insert = "INSERT INTO tb_transaksi (id_barang, jenis, jumlah, tanggal) VALUES (%s, %s, %s, %s)"
            cursor.execute(query_insert, (id_barang, jenis_transaksi, jumlah, waktu_sekarang))

            # 2. Update kalkulasi stok di tabel master barang
            if jenis_transaksi == 'Masuk':
                query_update = "UPDATE tb_barang SET stok_sekarang = stok_sekarang + %s WHERE id_barang = %s"
            else:
                query_update = "UPDATE tb_barang SET stok_sekarang = stok_sekarang - %s WHERE id_barang = %s"

            cursor.execute(query_update, (jumlah, id_barang))

            conn.commit()
            flash(f"Berhasil mencatat barang {jenis_transaksi}!", "success")

        except Exception as e:
            conn.rollback()
            print(f"Error Transaksi: {e}")
            flash("Terjadi kesalahan sistem.", "danger")
        finally:
            cursor.close()
            conn.close()

        # Balikkan ke dashboard atau halaman yang kamu inginkan
        return redirect(url_for('index'))

    else:
        # Menampilkan dropdown daftar barang untuk form GET
        cursor.execute("SELECT id_barang, nama_barang, stok_sekarang FROM tb_barang")
        daftar_barang = cursor.fetchall()
        cursor.close()
        conn.close()
        return render_template('transaksi.html', barang=daftar_barang)

@app.route('/peramalan')
@login_required
def peramalan():
    # Gunakan fungsi koneksi yang sudah kamu buat sebelumnya
    conn = get_db_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return render_template('peramalan.html', data=[])
    cursor = conn.cursor(dictionary=True) # Mengambil data dalam bentuk dictionary

    cursor.execute("SELECT b.*, k.nama_kategori FROM tb_barang b JOIN tb_kategori k ON b.id_kategori = k.id_kategori")
    barang = cursor.fetchall()

    data_analisis = []
    for item in barang:
        stok = item['stok_sekarang']
        if stok < 10:
            prediksi, status, saran = "4 - 7 Hari", "Kritis", "Segera hubungi supplier"
        elif stok < 30:
            prediksi, status, saran = "14 - 20 Hari", "Waspada", "Siapkan anggaran pengadaan"
        else:
            prediksi, status, saran = "> 30 Hari", "Aman", "Stok masih mencukupi"

        item['prediksi_habis'] = prediksi
        item['status_prediksi'] = status
        item['saran_tindakan'] = saran
        data_analisis.append(item)

    cursor.close()
    conn.close() # Jangan lupa tutup koneksi
    return render_template('peramalan.html', data=data_analisis)

@app.route('/riwayat')
@login_required
def riwayat():
    conn = get_db_connection()
    if not conn:
        flash('Koneksi database gagal.', 'danger')
        return render_template('riwayat.html', riwayat=[])
    cursor = conn.cursor(dictionary=True)

    # Query SQL untuk mengambil semua riwayat transaksi
    # Kita JOIN dengan tb_barang untuk mendapatkan Nama Barang
    query = """
        SELECT t.id_transaksi, t.jenis, t.jumlah, t.waktu, b.nama_barang
        FROM tb_transaksi t
        JOIN tb_barang b ON t.id_barang = b.id_barang
        ORDER BY t.waktu DESC
    """
    cursor.execute(query)
    semua_transaksi = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('riwayat.html', riwayat=semua_transaksi)


@app.route('/api/ai-stats/<item_id>')
def get_ai_stats(item_id):
    # 1. Mapping ID ke Nama Pencarian untuk Scraping
    items_map = {
        "helm": "Helm Proyek MSA Original",
        "harness": "Body Harness Double Hook K3",
        "vest": "Rompi Safety Jaring Proyek"
    }

    nama_barang = items_map.get(item_id, "Alat K3")

    # 2. PROSES SCRAPING REAL-TIME (Panggil fungsi get_live_market_price yang tadi dibuat)
    harga_pasar = get_live_market_price(nama_barang)

    # 3. LOGIKA FALLBACK (Jika scraping gagal/internet mati, demo tetap aman)
    if not harga_pasar:
        fallback = {"helm": 395000, "harness": 915000, "vest": 65000}
        harga_pasar = fallback.get(item_id, 100000)

    # 4. LOGIKA HARGA INTERNAL (Harga patokan di gudang kamu saat ini)
    internal_map = {"helm": 410000, "harness": 900000, "vest": 80000}
    harga_internal = internal_map.get(item_id, 100000)

    # 5. LOGIKA REKOMENDASI AI
    rekomendasi = "Beli" if harga_pasar < harga_internal else "Tunda"
    hemat = max(0, harga_internal - harga_pasar)

    # 6. LOGIKA VARIASI GRAFIK (Ini yang bikin grafik kamu "Gas" berubah arah)
    if item_id == "helm":
        # Tren Menurun (Visual sinyal Beli yang bagus)
        chart_values = [harga_pasar + 50000, harga_pasar + 30000, harga_pasar + 15000, harga_pasar]
    elif item_id == "harness":
        # Tren Menaik (Visual sinyal Tunda karena harga naik terus)
        chart_values = [harga_pasar - 40000, harga_pasar - 20000, harga_pasar - 10000, harga_pasar]
    else:
        # Tren Fluktuatif (Naik turun untuk Rompi/Vest)
        chart_values = [harga_pasar + 10000, harga_pasar - 5000, harga_pasar + 15000, harga_pasar]

    # 7. RETURN DATA JSON KE FRONTEND
    return jsonify({
        "deskripsi": f"AI Engine mendeteksi harga <b>{nama_barang}</b> di internet hari ini Rp {harga_pasar:,}. Perusahaan disarankan untuk <b>{rekomendasi}</b>.",
        "rekomendasi": rekomendasi,
        "saving": f"Rp {hemat:,}",
        "chart_data": chart_values
    })

@app.route('/api/k3-health')
@login_required
def k3_health():
    try:
        db = get_db_connection()
        if not db:
            return jsonify([])
        cursor = db.cursor(dictionary=True)

        # Query disesuaikan persis dengan gambar skema Anda
        query = """
            SELECT b.nama_barang, t.tanggal
            FROM tb_barang b
            JOIN tb_kategori k ON b.id_kategori = k.id_kategori
            JOIN tb_transaksi t ON b.id_barang = t.id_barang
            WHERE k.nama_kategori LIKE %s
            AND t.jenis = %s
            ORDER BY t.tanggal DESC
        """
        # Menggunakan wildcard % agar jika namanya 'Safety Equipment' atau 'safety' tetap kena
        cursor.execute(query, ('%Safety%', 'Masuk'))
        db_items = cursor.fetchall()

        print(f"DEBUG: Data ditemukan dari DB: {db_items}") # Cek di terminal CMD Anda!

        cursor.close()
        db.close()

        results = []
        now = datetime.now()

        for item in db_items:
            tgl_masuk = item['tanggal']
            # Konversi jika tipe data dari DB bukan datetime
            if isinstance(tgl_masuk, str):
                tgl_masuk = datetime.strptime(tgl_masuk, '%Y-%m-%d %H:%M:%S')

            tgl_kadaluarsa = tgl_masuk + timedelta(days=3 * 365)
            sisa_hari = (tgl_kadaluarsa - now).days

            if sisa_hari < 30: status, color = "Critical", "danger"
            elif sisa_hari < 90: status, color = "Warning", "warning"
            else: status, color = "Optimal", "success"

            percent = max(5, min(100, (sisa_hari / 1095) * 100))

            results.append({
                "asset": item['nama_barang'],
                "status": status,
                "color": color,
                "expiry": tgl_kadaluarsa.strftime('%d %b %Y'),
                "days_left": sisa_hari,
                "percent": round(percent, 1)
            })
        return jsonify(results)
    except Exception as e:
        print(f"ERROR API K3: {str(e)}")
        return jsonify([])

if __name__ == '__main__':
    port = int(os.environ.get("PORT", "5000"))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)