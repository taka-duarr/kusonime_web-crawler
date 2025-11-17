# Kusonime Anime Crawler — Flask + Auto Scheduler

Proyek ini adalah aplikasi web admin panel berbasis Flask untuk melakukan crawling data anime dari Kusonime.com, menyimpannya dalam bentuk JSON, dan menampilkan hasilnya dalam bentuk HTML report yang interaktif.

Aplikasi juga memiliki fitur auto-crawl harian jam 13:00 WIB, dengan deteksi anime baru (skip duplikasi).

---

![Screenshot](img/kita%20ikuyoooo.jpg)

<img src="img/kita%20ikuyoooo.jpg" width="200">

## Fitur Utama

1. Admin Panel (Flask)

- Mengatur max_workers
- Mengatur max_anime
- Menjalankan crawler manual
- Melihat status crawling
- Membuka halaman user report

2. Smart Web Crawler
   Mengambil data:

- Title
- Japanese Title
- Score
- Genre
- Season / Type / Status
- Episode count
- Duration
- Released On
- Synopsis
- Poster image
- Semua link download (group by quality)

3. HTML Report Generator
   Output: kusonime_report.html
   Fitur:

- Search
- Filter genre
- Anime grid
- Modal detail
- Statistik crawling

4. Auto Crawl (Cron)

- Berjalan otomatis jam 13:00 WIB
- Mendeteksi anime baru
- Skip duplikasi berdasarkan judul
- Update JSON
- Update HTML report

5. JSON Storage
   Disimpan di:
   kusonime_results.json

---

## Struktur Folder

project/
│── app.py
│── crawler.py
│── style.css
│── README.md
│── kusonime_results.json (auto generate)
│── kusonime_report.html (auto generate)
│── templates/
│ └── admin.html

---

## Instalasi

1. Install dependencies:

- Library untuk Crawler
  pip install requests
  pip install beautifulsoup4
  pip install brotli

- Library untuk HTML Parsing & Utilities
  pip install lxml

- Library untuk Flask Web App
  pip install flask

- Library untuk Scheduler (auto crawl)
  pip install apscheduler

2. Jalankan aplikasi:
   python app.py

Buka browser:
http://127.0.0.1:5000/

---

## Auto Crawl

Auto crawl berjalan otomatis setiap jam 13:00 WIB.

Jika berhasil, terminal akan menampilkan:

AUTO-CRAWL: START
Progress: 50/50
AUTO-CRAWL: Anime baru ditemukan: 3
AUTO-CRAWL: JSON updated
AUTO-CRAWL: HTML updated

Jika tidak ada anime baru:
AUTO-CRAWL: Tidak ada anime baru.

---

## API Endpoint

GET / → Admin panel
POST /run-crawler → Jalankan crawler manual
POST /set-settings → Update worker & max_anime
GET /status → Status crawling (JSON)
GET /report → Halaman user
GET /results-json → Download JSON hasil crawl

---

## Cara Kerja Auto-Crawl

1. Load JSON lama (jika ada)
2. Ambil list judul existing
3. Jalankan crawler baru
4. Bandingkan dengan data lama
5. Tambahkan hanya anime baru (skip duplikasi)
6. Regenerasi JSON
7. Regenerasi HTML report

---

## Tujuan Proyek

- Web katalog anime sederhana
- Database anime otomatis
- Belajar Flask + Web Crawler
- Automation harian
- Project portofolio Python

---

## Lisensi

Bebas digunakan untuk kebutuhan pribadi dan belajar.
