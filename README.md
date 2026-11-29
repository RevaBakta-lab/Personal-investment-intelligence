# Personal Investment Intelligence

Aplikasi web lokal (Streamlit + SQLite) untuk mencatat, memantau, dan menganalisis portofolio
investasi pribadi: saham Indonesia, ETF/saham US, kripto, reksa dana, dan cash.
Semua data tersimpan di komputermu (`data/investment.db`). Tidak ada data portofolio yang dikirim ke server lain.
Status: **Phase 1-7 selesai**.

## Arsitektur
UI (`app.py`, `pages/`, `components/`) memanggil logika (`services/`, `utils/`), yang membaca/menulis
database lewat `database/db.py`. Rumus keuangan ada di `utils/calculations.py` dan tidak bergantung pada UI.

## Instalasi di Windows
1. Pasang Python 3.12+ dari python.org (centang "Add python.exe to PATH").
2. Buka PowerShell di folder proyek:
   ```
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
   Jika activate diblokir: `Set-ExecutionPolicy -Scope Process Bypass`, atau pakai `.venv\Scripts\activate.bat` di CMD.
3. Jalankan: `streamlit run app.py` (buka http://localhost:8501).

## Tes
`python -m unittest discover -s tests -t .` (harus berakhir dengan `OK`).

## Cara memakai (urutan yang disarankan)
1. **Settings > Umum**: pilih base currency (default IDR).
2. **Portfolio > Kelola aset**: tambah aset. Ticker BBRI untuk saham Indonesia otomatis dicari sebagai BBRI.JK,
   dan BTC sebagai BTC-USD. Buat satu aset kategori *Cash* (mis. "Kas IDR") untuk saldo cash.
3. **Settings > Kurs**: isi kurs untuk mata uang selain base (manual atau "Ambil online").
4. **Transactions**: catat BUY/SELL dst. (atau Import CSV). Setiap perubahan divalidasi dengan memutar ulang
   seluruh riwayat aset; transaksi yang membuat riwayat tidak valid (mis. jual melebihi kepemilikan) ditolak.
5. **Portfolio**: klik *Refresh market data*, lalu *Ambil data historis* untuk grafik dan analisis risiko.

## Aturan perhitungan
- Metode biaya: **average cost** (fee pembelian masuk ke biaya). Realized P/L = hasil bersih jual - average cost x jumlah dijual.
- Setiap posisi dilacak dalam mata uang aset dan base currency (memakai kurs yang dicatat saat transaksi).
  Nilai pasar memakai kurs terbaru, jadi unrealized P/L sudah memuat pengaruh kurs.
- Deposit/withdrawal (cash) bukan return investasi. Cash tidak masuk Invested Capital maupun return.
- BUY/SELL tidak otomatis mengubah saldo cash; catat DEPOSIT/WITHDRAWAL sendiri.
- SPLIT: isi quantity dengan rasio (2 = 1 lembar menjadi 2). FEE: biaya mandiri, mengurangi realized P/L.
- Dividen dicatat di Dividend Tracker (bukan Transactions) dan dihitung sebagai bagian dari total return.
  Dividen dikonversi dengan kurs terbaru karena kurs saat diterima tidak disimpan.
- Total Return = (unrealized + realized + dividen) / total biaya semua pembelian.
- TWR dan XIRR hanya mencakup investasi non-cash.

## Batasan yang perlu diketahui
- Data yfinance tidak dijamin akurat atau real-time. Jika gagal, aplikasi tidak crash: gunakan harga manual.
  Harga lebih tua dari batas (default 72 jam) ditandai *Stale*; jika tidak ada harga sama sekali dipakai harga
  transaksi terakhir (ditandai *Estimasi*).
- Grafik pertumbuhan memakai kurs terbaru untuk seluruh periode (pergerakan kurs historis tidak tergambar).
- Analisis risiko memakai return dalam mata uang asli aset dengan bobot saat ini.
- Hasil simulator (DCA, Monte Carlo, pensiun) adalah simulasi dari asumsi yang kamu isi, bukan prediksi atau jaminan.
- Angka disimpan sebagai REAL (desimal biner); selisih pembulatan sangat kecil bisa muncul pada angka besar.

## Database dan migrasi
`database/schema.sql` = versi 1. `database/migrations/002_phase2_extensions.sql` menambah tabel `fx_rates` dan kolom
tambahan. Untuk perubahan berikutnya buat `003_nama.sql`; diterapkan otomatis saat aplikasi start.
**Backup sebelum migrasi** (Settings > Data & backup), karena script migrasi tidak dibatalkan otomatis jika gagal.
Tabel: assets, transactions, price_history, dividends, settings, financial_goals, fx_rates (7 tabel).

## Backup dan restore
Settings > Data & backup: buat backup (disimpan di `data/backups/`), restore dari file `.db` (database saat ini
dibackup otomatis dulu), dan ekspor portofolio/transaksi ke CSV.

## Format CSV transaksi
`date,ticker,type,quantity,price,fee,currency,exchange_rate,notes` (kolom wajib: date, ticker, type, quantity, price).
Import bersifat semua-atau-tidak-sama-sekali.
