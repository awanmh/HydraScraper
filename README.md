# HydraScraper

**HydraScraper** adalah sistem _distributed web scraping_ berskala besar yang dirancang untuk menangani ekstraksi data berkecepatan tinggi dengan arsitektur yang tangguh dan _production-ready_. Sistem ini dibangun menggunakan Python modern (Asyncio) dan diorkestrasi menggunakan Docker.

## 🚀 Fitur Utama

- **High Throughput**: Menggunakan `aiohttp` dan `uvloop` untuk non-blocking I/O yang sangat cepat.
- **Distributed Architecture**: Worker dapat di-scale secara horizontal (tambah container = tambah kecepatan).
- **Anti-Ban Mechanisms**:
  - **User-Agent Rotation**: Mengganti identitas browser setiap request.
  - **Proxy Rotation**: Mendukung penggunaan daftar proxy untuk menyembunyikan IP asli.
  - **Politeness Delay**: Jeda acak untuk meniru perilaku manusia.
- **Reliability**:
  - **Retry Mechanism**: URL yang gagal akan dikembalikan ke antrian (Re-queue) dengan batas maksimal retry.
  - **Concurrency Control**: Menggunakan `Semaphore` untuk membatasi jumlah koneksi per worker agar tidak dianggap DDoS.
- **Data Pipeline**: Penyimpanan langsung ke PostgreSQL dengan JSONB untuk fleksibilitas data.

---

## 🛠️ Tech Stack

- **Language**: Python 3.11+
- **Core Logic**: `asyncio`, `aiohttp`, `beautifulsoup4`
- **Database**: PostgreSQL (menggunakan `asyncpg` driver)
- **Message Broker**: Redis (sebagai Job Queue)
- **Infrastructure**: Docker & Docker Compose

---

## 🔄 Alur Kerja Sistem (Workflow)

1.  **Seeder (Producer)**:
    - Membaca target URL.
    - Memasukkan task crawling ke dalam **Redis Queue** (`hydra:urls`).
2.  **Worker (Consumer)**:
    - Mengambil URL dari Redis.
    - Menggunakan **Semaphore** untuk mengatur concurrency internal (misal: 10 thread/worker).
    - Memilih **User-Agent** dan **Proxy** secara acak.
    - Melakukan HTTP Request ke target.
    - **Parsing HTML**: Mengambil Judul, Email (Regex), dan Tech Stack (Meta tags).
    - **Error Handling**: Jika gagal, melakukan retry (push balik ke Redis) hingga batas maksimal.
3.  **Database Sink**:
    - Menyimpan hasil crawling yang bersih ke tabel `crawled_data` di PostgreSQL.

---

## 📂 Struktur Project

```
HydraScraper/
├── app/
│   ├── common/         # Shared code (Pydantic Models)
│   ├── database/       # Skema Database (init.sql)
│   ├── seeder/         # Service Pengisi URL (Producer)
│   └── worker/         # Service Crawler (Consumer)
├── Dockerfile          # Definisi Image untuk Python Services
├── docker-compose.yml  # Orkestrasi seluruh container
├── requirements.txt    # Daftar dependensi Python
└── README.md           # Dokumentasi ini
```

---

## ⚙️ Cara Penggunaan

### 1. Prasyarat

Pastikan Anda telah menginstall:

- [Docker](https://www.docker.com/)
- [Docker Compose](https://docs.docker.com/compose/)

### 2. Konfigurasi

Anda dapat mengatur perilaku worker melalui Environment Variable di `docker-compose.yml`:

- `MAX_CONCURRENCY`: Jumlah request paralel per worker (Default: `10`).
- `PROXY_LIST`: Daftar proxy dipisahkan koma (Opsional). Contoh: `http://user:pass@ip:port,http://ip:port`.

### 3. Menjalankan Sistem

Jalankan perintah berikut di terminal root project:

```bash
docker-compose up --build
```

Perintah ini akan:

1. Menyalakan PostgreSQL dan Redis.
2. Menjalankan `hydra-worker` (default 3 replika).
3. Menjalankan `seeder` untuk mengisi antrian URL.

### 4. Verifikasi & Monitoring

- **Cek Logs**: Perhatikan log di terminal untuk melihat worker memproses URL.
  ```
  hydra-worker-1 | [...] Processing https://example.com (Try 1)
  hydra-worker-1 | [...] Saved data for https://example.com
  ```
- **Cek Database**:
  Masuk ke container database untuk melihat hasil:
  ```bash
  docker-compose exec postgres psql -U postgres -d hydra -c "SELECT * FROM crawled_data;"
  ```
- **Scaling Worker**:
  Untuk menambah kecepatan, Anda bisa menambah jumlah worker secara instan:
  ```bash
  docker-compose up -d --scale hydra-worker=5
  ```

---

## 🛡️ Best Practices & Safety

Sistem ini sangat _powerful_. Harap gunakan dengan bijak:

1. **Gunakan Proxy**: Jangan melakukan scraping agresif tanpa proxy, IP Anda bisa di-banned.
2. **Atur Concurrency**: Jangan set `MAX_CONCURRENCY` terlalu tinggi jika target website rentan down.
3. **Respect Robots.txt**: Implementasi saat ini mengabaikan `robots.txt` demi kesederhanaan, namun untuk production sebaiknya dipatuhi.

---

**Happy Scraping! 🐙**
