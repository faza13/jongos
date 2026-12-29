# Menguji formulir dan tampilan di browser lokal

[Indeks](README.md) · [Workflow](workflow.md) · [Tes gabungan](tes-gabungan.md)

Gunakan `ork qa TASK PLAN.json` untuk menjalankan satu rencana uji pada tugas yang sudah terdaftar. Ork membuka browser baru, menjalankan langkah secara berurutan dan menyimpan laporan beserta tangkapan layar. Pada tugas baca biasa, hasilnya berupa observasi. QA tidak mengonfirmasi tes gabungan.

Untuk tugas tulis atau `qa_for`, gunakan [rencana verifikasi](verifikasi-tugas.md) setelah worker mengakui arahan. Server harus mengirim `X-Ork-Build` sesuai `input.content_hash` pada halaman dan seluruh respons XHR serta Fetch, termasuk kegagalan validasi seperti HTTP 422. Respons dengan build berbeda atau tanpa identitas membuat cek terhambat meski teks di layar sesuai. Sesudah tindakan terakhir, periksa dampaknya dengan asersi. Gunakan `ork verify run TASK ID_SKENARIO` untuk menjalankan rencana yang disetujui. Jika belum ada aturan QA, `ork qa TASK PLAN.json` pada tugas tulis mencatat cek wajib untuk langkah tersebut. Jika gagal, ulangi rencana yang sama. Menambahkan cek lain yang lulus tetap menyisakan penghambat review.

## Menyiapkan lingkungan uji

1. Jalankan aplikasi uji tepercaya pada loopback. Gunakan data percobaan dan pastikan server uji terpisah dari produksi. Klik dan pengiriman formulir benar-benar dijalankan. Pembatasan koneksi browser tidak membatasi proses di server.
2. Pastikan Python yang menjalankan Ork dapat mengimpor Playwright dengan dukungan `route_web_socket`. Launcher dan MCP menggunakan opsi `-I` yang mengabaikan paket di direktori pengguna. Ganti `python3.12` dengan interpreter yang dipakai saat [memasang Ork](../README.md#instalasi-ulang-dan-data).

   ```sh
   python3.12 -I -c 'from playwright.sync_api import BrowserContext; print(hasattr(BrowserContext, "route_web_socket"))'
   ```

   Hasil yang diharapkan adalah `True`. Jika diperlukan, siapkan virtualenv khusus Ork di luar proyek. Gunakan Python dari virtualenv yang sama untuk memasang Ork dan menjalankan pengujian.

   ```sh
   python3.12 -m venv "$HOME/.local/share/ork/qa-venv"
   "$HOME/.local/share/ork/qa-venv/bin/python" -m pip install "playwright>=1.48,<2"
   "$HOME/.local/share/ork/qa-venv/bin/python" install.py
   ```

3. Sediakan Chromium Playwright atau Google Chrome lokal. Untuk menyiapkan Chromium dari virtualenv tadi, jalankan `"$HOME/.local/share/ork/qa-venv/bin/python" -m playwright install chromium`. Ork mencoba Chromium lebih dulu, lalu Chrome lokal jika Chromium gagal dibuka. Ork tidak memasang paket atau browser secara otomatis.

## Meminta worker QA

Minta Claudia memakai `job=QA` dan sertakan URL aplikasi uji, data fiktif, langkah serta hasil harapan. Contoh permintaan untuk aplikasi yang sudah berjalan di komputer yang sama berikut memakai alias `ui`.

> Jalankan worker QA di ui untuk menguji http://127.0.0.1:8000/ pada 390 × 844 piksel. Isi nama Rani, pilih QA, centang persetujuan dan klik Simpan. Pastikan hasilnya Tersimpan dan halaman muat tanpa gulir horizontal. Laporkan langkah, perbedaan dan jalur gambar.

Setelah `ack` untuk revisi terbaru, worker QA memanggil MCP `browser_qa` dengan kolom rencana di bawah. Ork mengikatnya ke tugas worker itu. Buka **Board → Detail tugas → Linimasa** untuk melihat hasil langkah dan lokasi laporan. Periksa gambar sebelum menerima hasil.

## Menjalankan rencana

Simpan contoh berikut sebagai `formulir.json` di luar folder kerja. Sesuaikan URL, elemen dan teks hasil dengan aplikasi uji. Gunakan nilai fiktif karena isi layar dan teks hasil dapat terbaca di bukti QA.

```json
{
  "url": "http://127.0.0.1:8000/",
  "viewport": {"width": 390, "height": 844},
  "timeout_ms": 3000,
  "steps": [
    {"action": "expect_visible", "selector": "#nama"},
    {"action": "fill", "selector": "#nama", "value": "Rani"},
    {"action": "select", "selector": "select", "value": "qa"},
    {"action": "check", "selector": "input[name=setuju]"},
    {"action": "expect_in_viewport", "selector": "button"},
    {"action": "screenshot"},
    {"action": "click", "selector": "button"},
    {"action": "expect_text", "selector": "#hasil", "text": "Tersimpan"}
  ]
}
```

Dari terminal kontrol, ganti `t0123456789abcdef` dengan ID tugas sebenarnya.

```sh
ork qa t0123456789abcdef formulir.json
```

Jika formulir berhasil dikirim, pesan harus menampilkan "Tersimpan" dan lebar halaman hasil harus muat dalam 390 piksel. Periksa `state` bernilai `PASS` dan dua jalur PNG dalam `screenshots`. Ganti teks yang diharapkan menjadi "Gagal" untuk menguji laporan `FAIL`. Langkah `expect_text` akan menunjukkan `expected` bernilai "Gagal" dan `actual` bernilai "Tersimpan".

## Menentukan langkah dan batas

Gunakan JSON UTF-8 hingga 32 KiB dengan 1 sampai 24 langkah. Hanya `url` dan `steps` yang wajib. Opsi `timeout_ms` berlaku per operasi Playwright, dari 100 sampai 5000 ms dengan bawaan 3000 ms. Batas peluncuran tiap browser 10 detik. Ukuran awal `viewport` adalah 1280 × 800 piksel. Bila diisi, tentukan `width` dan `height` masing-masing 320 sampai 1920 piksel.

| `action` | Kolom tambahan | Yang diperiksa |
|---|---|---|
| `fill` | `selector`, `value` | Nilai input atau textarea sesudah diisi |
| `select` | `selector`, `value` | Nilai opsi yang terpilih |
| `check` | `selector` | Kotak centang atau tombol radio terpilih |
| `click` | `selector` | Klik berhasil dilakukan. Periksa dampaknya dengan langkah lanjutan. |
| `expect_visible` | `selector` | Elemen terlihat menurut Playwright |
| `expect_text` | `selector`, `text` | Teks terlihat cocok sepenuhnya setelah Playwright menormalkan spasi |
| `expect_in_viewport` | `selector` | Seluruh kotak elemen terlihat di dalam batas tampilan saat ini |
| `layout` | Tidak ada | Lebar konten halaman tidak melebihi lebar area tampilan |
| `screenshot` | Tidak ada | PNG area tampilan tersimpan, maksimal tiga langkah eksplisit |

Pilih satu elemen dengan selector CSS sederhana hingga 200 karakter. Gunakan tag, ID, kelas atau satu atribut bernilai, misalnya `button`, `#nama`, `.pesan` atau `input[name="nama"]`. Batas `value` adalah 1024 karakter dan `text` 300 karakter. Keduanya harus berisi teks. Ork menolak kolom tambahan, kunci JSON ganda, skrip sebagai aksi, serta nama file keluaran dari rencana.

Gunakan URL HTTP atau HTTPS hingga 2048 karakter dengan host persis `127.0.0.1`, `localhost` atau `[::1]`, tanpa nama pengguna dan kata sandi. Ork membatasi permintaan browser ke skema, host dan port awal, termasuk saat pengalihan. Port API yang berbeda, CDN atau WebSocket menyebabkan `FAIL` dengan `blocked=true`. Sajikan aset dan API dari origin yang sama. Ork memblokir service worker, menolak unduhan dan memakai konteks browser baru untuk setiap eksekusi.

## Membaca bukti

Ork memvalidasi ID tugas dan seluruh rencana sebelum membuka browser. CLI keluar dengan kode 0 untuk `PASS` dan 2 untuk `FAIL`. Kesalahan validasi menghasilkan kode 1 tanpa laporan. Jika Playwright atau browser tidak tersedia, periksa langkah `browser` pada laporan `FAIL`.

Setiap laporan memuat `task_id`, `origin`, `viewport`, `timeout_ms`, `state`, `blocked`, `steps`, `screenshots` dan `report_path`. Tiap langkah memuat `action`, `state`, `expected`, `actual` dan `selector` bila ada. Untuk `expect_text`, `actual` menampilkan hingga 300 karakter pertama dari elemen. Ork tidak menyalin `value` dari rencana ke langkah `fill` atau `select`.

Ork memeriksa respons HTTP awal lewat `open` dan menjalankan `layout` di akhir jika langkah terakhir belum memeriksanya. Pemeriksaan tampilan mengukur posisi dan ukuran. Gunakan PNG untuk menilai warna, isi dan elemen yang saling menutupi.

Pada kegagalan pertama, Ork menghentikan langkah rencana. Ork tetap mencoba mengambil tangkapan layar akhir jika halaman tersedia. Buka `report_path` untuk membaca JSON dan `screenshots` untuk melihat jalur PNG hingga 16 MiB per gambar. Setiap eksekusi memakai folder baru `$ORK_HOME/qa-<ID tugas>-<acak>/` dengan izin `0700`. File `report.json` dan `layar-*.png` memakai izin `0600`. Lokasi data bawaan adalah `~/.local/share/ork`.

Untuk memeriksa runner dari root Ork, jalankan `python3.12 -B -m unittest -v tests.test_qa`. Tes browser memakai server loopback sementara dan browser sungguhan. Jika dependensi opsional tidak tersedia, kelas browser dilewati. Tes validasi dan simulasi Playwright yang tidak tersedia tetap berjalan.
