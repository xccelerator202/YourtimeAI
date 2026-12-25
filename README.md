# YourtimeAI

Bot Telegram yang terhubung ke Google Calendar. Cukup ketik jadwal dengan bahasa sehari-hari, bot akan nanya detail yang kurang, lalu langsung membuat event di kalender.

![Demo YourtimeAI](demo.gif)

## Fitur

- **Bikin jadwal** dari kalimat biasa, misalnya `senin depan jam setengah 8 malam belajar Python 2 jam`.
- **Pertanyaan lanjutan otomatis**: kalau tanggal, jam, atau durasi belum disebut, bot nanya dulu sebelum membuat event.
- **Jam ambigu**: untuk `jam 8`, bot menanyakan pagi, siang, sore, atau malam.
- **Cek bentrok**: kalau jamnya bentrok dengan event lain, bot menawarkan slot kosong berikutnya.
- **Lihat jadwal**: `jumat depan gue ada apaan?` atau `/schedule` untuk jadwal besok.
- **Pindahin jadwal**: `majuin belajar SQL besok jadi jam 7 malam`.
- **Hapus jadwal**: `hapus jadwal meeting tanggal 20`.
- **Whitelist user**: hanya Telegram user ID yang terdaftar yang bisa memakai bot.
- **`/cancel`**: membatalkan pertanyaan lanjutan yang sedang berjalan.
- Zona waktu **Asia/Jakarta (WIB)**.

## Cara kerja

1. Pesan dinormalisasi (`nlp.py`), misalnya `gue` jadi `gua`, `malem` jadi `malam`.
2. Maksud pesan dideteksi: buat, lihat, pindah, atau hapus jadwal.
3. Tanggal, jam, durasi, dan judul diambil memakai aturan regex (`parser.py`).
4. Data yang kurang ditanyakan ke user, disimpan sementara per user lewat `context.user_data`.
5. Setelah lengkap, bot memanggil Google Calendar API (`calendar_service.py`). Panggilan ini dijalankan di thread terpisah supaya bot tidak macet saat menunggu Google.

## Teknologi

- Python 3
- [python-telegram-bot](https://python-telegram-bot.org/) 22.8 (async)
- Google Calendar API (OAuth 2.0)
- pytest untuk pengujian parser
- python-dotenv untuk konfigurasi

## Struktur proyek

```
YourtimeAI/
├── bot.py               # handler Telegram dan alur percakapan
├── nlp.py               # normalisasi teks dan deteksi maksud pesan
├── parser.py            # parsing tanggal, jam, durasi, dan judul
├── calendar_service.py  # semua panggilan ke Google Calendar
├── tests/
│   └── test_parser.py   # pengujian parser
├── test_calendar.py     # skrip manual, membuat event asli (bukan bagian pytest)
├── requirements.txt
├── .env.example
└── pytest.ini
```

## Cara menjalankan

### 1. Siapkan proyek

```powershell
git clone https://github.com/xccelerator202/YourtimeAI.git
cd YourtimeAI
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Buat bot Telegram

1. Buka [@BotFather](https://t.me/BotFather) di Telegram, kirim `/newbot`, ikuti langkahnya, lalu simpan token bot.
2. Cari tahu user ID Telegram kamu lewat [@userinfobot](https://t.me/userinfobot).

### 3. Siapkan Google Calendar API

1. Buka [Google Cloud Console](https://console.cloud.google.com/), buat project baru.
2. Aktifkan **Google Calendar API**.
3. Buat **OAuth client ID** dengan tipe **Desktop app**, lalu unduh filenya.
4. Ganti namanya menjadi `credentials.json` dan taruh di folder proyek.
5. Selama aplikasi berstatus *Testing*, tambahkan akun Google kamu sebagai **test user**.

### 4. Isi konfigurasi

Salin `.env.example` menjadi `.env`, lalu isi:

```
TELEGRAM_BOT_TOKEN=token_dari_botfather
ALLOWED_USER_IDS=123456789
```

Untuk beberapa user, pisahkan dengan koma: `123456789,987654321`.

### 5. Login Google (sekali saja)

```powershell
python -c "from calendar_service import get_calendar_service; get_calendar_service(); print('Login Google berhasil')"
```

Browser akan terbuka untuk login. Setelah berhasil, file `token.json` dibuat otomatis.

### 6. Jalankan bot

```powershell
python bot.py
```

Buka bot kamu di Telegram dan kirim `/start`.

## Contoh pemakaian

| Kamu ketik | Hasilnya |
|---|---|
| `besok jam 8 malam tes bot 30 menit` | Event dibuat besok pukul 20:00 selama 30 menit |
| `besok meeting` | Bot menanyakan jam, lalu durasi |
| `jadwal besok` | Daftar jadwal besok |
| `pindahin tes bot besok jadi jam 9 malam` | Event dipindah ke 21:00 |
| `hapus jadwal tes bot besok` | Event dihapus |

## Pengujian

```powershell
python -m pytest -v
```

`test_calendar.py` sengaja tidak ikut pytest karena membuat event sungguhan di kalender.

## Keamanan

File berikut berisi data rahasia dan sudah masuk `.gitignore`. Jangan pernah di-commit atau dibagikan:

- `.env` (token bot)
- `credentials.json`
- `token.json`

Log aplikasi sengaja tidak menampilkan URL request Telegram karena URL tersebut memuat token bot.

## Batasan saat ini

- Parser memakai aturan regex, jadi beberapa bentuk kalimat belum dikenali (misalnya `pukul 8`, `setengah jam`, `1,5 jam`).
- Bot mengakses satu kalender Google milik pemilik bot, belum mendukung login per pengguna.
- Selama aplikasi Google Cloud berstatus *Testing*, `token.json` kedaluwarsa tiap 7 hari. Hapus `token.json` lalu ulangi langkah 5.

## Rencana pengembangan

- Tafsir kalimat yang tidak dikenali parser dengan LLM.
- Login Google per pengguna.
- Deploy agar bot berjalan 24 jam.
