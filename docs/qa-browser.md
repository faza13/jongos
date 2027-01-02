# Browser interaktif dan pengujian UI lokal di Herdr

[Indeks](README.md) · [Workflow](workflow.md) · [Tes gabungan](tes-gabungan.md)

Gunakan `ork qa TASK PLAN.json` untuk menjalankan satu rencana uji pada tugas yang sudah terdaftar. Ork membuka browser baru, menjalankan langkah secara berurutan dan menyimpan laporan beserta tangkapan layar. Pada tugas baca biasa, hasilnya berupa observasi. QA tidak mengonfirmasi tes gabungan.

Untuk tugas tulis atau `qa_for`, gunakan [rencana verifikasi](verifikasi-tugas.md) setelah worker mengakui arahan. Pastikan server uji mengirim `X-Ork-Build` pada halaman dan seluruh respons XHR serta Fetch, termasuk kegagalan validasi seperti HTTP 422. Ork memeriksa identitas build meski teks di layar sudah sesuai. Setelah tindakan terakhir, periksa dampaknya dengan asersi.

| Kondisi | Cara menguji |
|---|---|
| Skenario QA sudah ditinjau, belum pernah diukur dengan `--server` dan aplikasi uji sudah berjalan | Jalankan `ork verify run TASK ID_SKENARIO`. Gunakan build dari isi tugas dengan identitas `input.content_hash`. Untuk [worker QA terpisah](verifikasi-tugas.md#menggunakan-worker-qa-terpisah), gunakan salinan penulis yang disiapkan lewat `ready_for_qa`. |
| Tugas tulis tanpa skenario QA terpilih dan aplikasi uji sudah berjalan | Jalankan `ork qa TASK PLAN.json`. Untuk rencana langsung yang baru, Ork [memeriksa kesiapan server](#memeriksa-kesiapan-server) sebelum mencatat cek wajib. |
| Operator perlu membangun aplikasi dari tugas tulis dan hasil prasyaratnya atau mengulangi skenario yang sudah memakai `--server` | Jalankan [`ork qa TASK PLAN.json --server SERVER.json`](#menjalankan-server-untuk-salinan-gabungan). Server memakai identitas salinan gabungan. |

Untuk menguji halaman dan backend dua penulis dalam satu putaran integrasi, gunakan [pemeriksaan formulir dan API](e2e.md). Jalur itu menggunakan browser lokal terpisah, domain masukan OpenAPI dan aturan katalog. Buktinya ada di `runs[].e2e`. Untuk mengambil tangkapan layar atau menguji tata letak, gunakan rencana QA di halaman ini.

## Memilih browser di Herdr

| Kebutuhan | Cara menjalankan |
|---|---|
| Menguji UI lokal dari Claudia atau worker | Minta [worker QA](#meminta-worker-qa) menjalankan `browser_qa`. Ork memakai Playwright pada profil baru. Hanya origin lokal yang diuji yang bisa diakses. |
| Memakai `@Browser` bawaan atau `@Chrome` dengan profil yang sudah login | Mulai tugas di ChatGPT Desktop. Untuk Chrome, periksa **Settings → Computer Use → Chrome** dan pastikan ekstensi terhubung. |
| Menjelajah atau menguji secara interaktif dengan sesi bersih | Minta Claudia atau worker memakai [`ork_browser`](#playwright-mcp-di-herdr). Setiap server `ork_browser` membuka sesi Chrome tanpa jendela dengan penyimpanan sementara tersendiri. |
| Menggunakan akun yang sudah login di Google Chrome | Minta [`ork_chrome`](#playwright-mcp-di-herdr) secara eksplisit dan setujui koneksi di profil yang sesuai. Worker yang terhubung ke profil yang sama berbagi status login. |

[Panduan Browser OpenAI](https://learn.chatgpt.com/docs/browser?surface=cli) menyatakan browser bawaan tidak tersedia di Codex CLI. [Ekstensi Chrome ChatGPT](https://learn.chatgpt.com/docs/chrome-extension) menggunakan aplikasi Desktop. Sesi Codex di terminal Herdr bisa memuat alat `cua_repl` tetapi gagal menemukan host peramban. Lihat [uji pembanding di Mac yang sama](verification.md#perbandingan-akses-browser-pada-30-desember-2026).

Pada macOS, dari terminal biasa di Herdr, pilih salah satu [tautan aplikasi Desktop](https://learn.chatgpt.com/docs/reference/commands) berikut untuk menyiapkan draf. Contoh ini mengasumsikan server uji berjalan di port 8000.

```sh
open 'codex://new?prompt=%40Browser%20Buka%20http%3A%2F%2F127.0.0.1%3A8000%2F'
open 'codex://new?prompt=%40Chrome%20Buka%20http%3A%2F%2F127.0.0.1%3A8000%2F'
```

Periksa draf, pilih peramban yang dimaksud dan kirim di Desktop. Gunakan hanya URL yang boleh tercatat di riwayat terminal. Percakapan baru ini terpisah dari tugas Ork. Hasilnya tidak otomatis masuk ke laporan worker.

## Playwright MCP di Herdr

Siapkan Google Chrome lokal, Node.js 20+ dan pnpm. Periksa dengan `node --version` dan `pnpm --version`. Dari root Ork, pakai Python 3.12+ yang sama dengan instalasi Ork. Jika belum menggunakan lingkungan QA, ganti jalur Python di bawah dengan `python3.12`.

```sh
"$HOME/.local/share/ork/qa-venv/bin/python" -B install.py --playwright-mcp
ork doctor
```

Pada instalasi pertama, kamu bisa langsung menyertakan `--playwright-mcp`. Ork membuat direktori data `~/.local/share/ork` dengan izin `0700` sebelum memasang paket. Bila direktori sudah ada dengan akses grup atau pengguna lain, pemasang berhenti dan mempertahankan izin lama. Jika direktori tersebut memang milikmu dan khusus Ork, periksa dengan `ls -ld "$HOME/.local/share/ork"` lalu batasi akses dengan `chmod 700 "$HOME/.local/share/ork"` sebelum mengulang.

Pemasang menjalankan `pnpm install --frozen-lockfile --ignore-scripts --config.engine-strict=true --ignore-workspace` di direktori sementara. Ork memeriksa versi paket dari [pnpm-lock.yaml](../integrations/playwright-mcp/pnpm-lock.yaml) sebelum memindahkan hasil ke `~/.local/share/ork/playwright-mcp/0.0.88/`. Pemasangan Ork tanpa `--playwright-mcp` tidak memerlukan pnpm.

Ork menambahkan kedua server [Playwright MCP](https://playwright.dev/docs/getting-started-mcp) pada konfigurasi peluncuran Codex dan Claude Code. Untuk AGY, gunakan `browser_qa` dari MCP Ork untuk QA lokal. Ork tidak mengedit `~/.codex/config.toml`. Terminal yang sedang berjalan tetap memakai pengaturan awal.

1. Periksa `playwright_mcp.installed` pada `ork doctor`. Nilai `true` menunjukkan berkas server dan Node tersedia. Koneksi Chrome baru diuji saat membuka halaman.
2. Mulai sesi baru. Untuk memperbarui sesi Codex yang sudah berjalan, tunggu agen siaga. Di **Ork → Board**, gunakan [Perbarui Claudia](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) atau [Agen → Perbarui worker](recovery.md#memperbarui-worker-tanpa-kehilangan-percakapan), lalu **Lanjutkan**. Periksa daftar alat MCP di tab agen, misalnya dengan `/mcp` di Codex. Pastikan `ork`, `ork_browser` dan `ork_chrome` tersedia sebelum meminta pengujian. Periksa dialog kepercayaan dan akses di CLI yang dipilih.
3. Untuk Browser, minta “Gunakan ork_browser untuk membuka http://127.0.0.1:8000/ dan laporkan judulnya.” Ganti URL dengan aplikasi uji yang berjalan. Profil `--isolated` mulai kosong dan dibuang ketika server berakhir. Navigasi di sesi yang sama mempertahankan data situs.
4. Untuk Chrome, pasang [Playwright Extension dari Microsoft](https://chromewebstore.google.com/detail/playwright-extension/mmlmfjhmonkocbjadbfplnigmagldckm) pada profil yang sudah login. Ekstensi ChatGPT terpisah. Minta “Gunakan ork_chrome di tab baru untuk membuka http://127.0.0.1:8000/ dan laporkan judulnya.” Periksa permintaan [koneksi ekstensi](https://playwright.dev/mcp/configuration/browser-extension) dan setujui hanya sesi yang kamu minta. Pastikan judul cocok dan halaman terbuka di profil yang benar.

Jika `profile` kosong, Playwright memakai `Default`. Untuk memilih profil lain, buka `chrome://version` di profil tujuan. Ambil hanya nama folder terakhir pada **Profile Path**, misalnya `Profile 1`. Jalankan perintah berikut lalu mulai sesi baru atau perbarui sesi Codex saat siaga.

```sh
"$HOME/.local/share/ork/qa-venv/bin/python" -B install.py --playwright-mcp --chrome-profile "Profile 1"
```

Pemasangan ulang tanpa opsi profil mempertahankan pilihan. Gunakan `--chrome-profile ""` untuk kembali ke `Default`. Jika ekstensi tidak ditemukan atau permintaan berakhir setelah 90 detik, cek profil, status ekstensi di `chrome://extensions` dan persetujuan koneksi. Pada macOS, Ork memakai aplikasi Google Chrome di `/Applications` bila tersedia agar Chrome sendiri membuka halaman persetujuan. Tidak perlu menyalin profil, membagikan token atau mengaktifkan remote debugging.

**Batas penggunaan.** Kedua server dapat mengakses internet. Tab Chrome baru tetap memakai akun asli. Jangan memasukkan rahasia dalam prompt atau mengunggah bukti berisi data pribadi. Folder `<home Ork>/playwright/<ID sesi>/ork_browser/` dan `ork_chrome/` menyimpan hasil seperti snapshot dan log secara terpisah. Berkas ini dapat bertahan setelah sesi ditutup. Interaksi MCP tidak memenuhi pemeriksaan wajib `browser_qa` atau `verify`. Lihat [hasil pengujian langsung](verification.md#playwright-mcp-di-herdr).

### Memulihkan paket Playwright MCP

Untuk beralih dari npm, memperbaiki kesalahan di `ork doctor` atau memulihkan modul yang hilang, pastikan Node.js 20+ dan pnpm tersedia. Jalankan dari root Ork dengan Python yang sama. Ganti `python3.12` dengan jalur virtualenv bila perlu.

```sh
python3.12 install.py --playwright-mcp
ork doctor
```

Ork memakai kembali paket jika `pnpm-lock.yaml` sama dengan salinan di sumber Ork dan `--version` mengembalikan versi yang sesuai. Ork tetap memperbarui jalur Node. Untuk instalasi npm lama, lockfile yang berubah atau paket yang gagal diperiksa, Ork memasang ulang dengan pnpm. Setelah versi baru terverifikasi, Ork menyimpan salinan lama di `~/.local/share/ork/playwright-mcp/0.0.88.backup-*`. Jika pnpm gagal, paket dan profil lama tetap utuh. Tanpa opsi `--chrome-profile`, pemasang mempertahankan pilihan profil yang tersimpan.

Pastikan `playwright_mcp.installed` bernilai `true` dan `profile` sesuai. Untuk menguji koneksi, buka halaman lokal lewat server yang dibutuhkan. Sesuaikan sesi lama saat agen siaga.

## Menyiapkan lingkungan uji

1. Siapkan aplikasi uji tepercaya pada loopback. Jalankan sendiri jika tidak memakai `--server`. Gunakan data percobaan dan pastikan server uji terpisah dari produksi. Klik dan pengiriman formulir benar-benar dijalankan. Pembatasan koneksi browser tidak membatasi proses di server.
2. Pastikan Python yang menjalankan Ork dapat mengimpor Playwright dengan dukungan `route_web_socket`. Launcher dan MCP menggunakan opsi `-I` yang mengabaikan paket di direktori pengguna. Ganti `python3.12` dengan interpreter yang dipakai saat [memasang Ork](../README.md#instalasi-ulang-dan-data).

   ```sh
   python3.12 -I -c 'from playwright.sync_api import BrowserContext; print(hasattr(BrowserContext, "route_web_socket"))'
   ```

   Hasil yang diharapkan adalah `True`. Jika diperlukan, siapkan virtualenv khusus Ork di luar proyek. Gunakan Python dari virtualenv yang sama untuk memasang Ork dan menjalankan pengujian.

   ```sh
   mkdir -p -m 700 "$HOME/.local/share/ork"
   python3.12 -m venv "$HOME/.local/share/ork/qa-venv"
   "$HOME/.local/share/ork/qa-venv/bin/python" -m pip install "playwright>=1.48,<2"
   "$HOME/.local/share/ork/qa-venv/bin/python" install.py
   ```

3. Sediakan Chromium Playwright atau Google Chrome lokal. Untuk menyiapkan Chromium dari virtualenv tadi, jalankan `"$HOME/.local/share/ork/qa-venv/bin/python" -m playwright install chromium`. Ork mencoba Chromium lebih dulu, lalu Chrome lokal jika Chromium gagal dibuka. Ork tidak memasang paket atau browser secara otomatis.

## Memeriksa kesiapan server

Pada tugas tulis biasa, sebelum percobaan pertama untuk rencana QA langsung di luar skenario terpilih, Ork mengirim `HEAD` ke URL tujuan. Hal ini berlaku untuk `ork qa` dan `browser_qa`. Gunakan URL akhir yang mengembalikan HTTP 2xx tanpa pengalihan. Server harus mengirim `X-Ork-Build` sesuai isi tugas. Ork tidak mengirim hash yang diharapkan dalam permintaan tersebut.

Jika muncul **QA belum dimulai**, periksa port, dukungan `HEAD`, TLS dan identitas build. Perbaiki lingkungan dan jalankan lagi. Kegagalan awal ini tidak menambahkan cek wajib. Ork juga memeriksa kembali isi salinan, percobaan, revisi dan status tugas sebelum mencatat pengukuran. Jika ada perubahan selama `HEAD`, siapkan build yang sesuai lalu ulangi perintah. Sesudah pengukuran dimulai, kegagalan tetap tercatat. Ulangi rencana yang sama setelah memperbaiki penyebabnya. Menjalankan cek lain yang lulus tidak menghapus penghambat sebelumnya.

## Menjalankan server untuk salinan gabungan

Hanya operator di terminal kontrol yang menjalankan `--server`. Untuk uji pertama, pilih tugas tulis berstatus `running` setelah worker mengakui arahan terbaru. Gunakan alur ini tanpa pasangan `qa_for`. Jika ada skenario QA terpilih, isi rencana harus cocok tepat dengan satu skenario itu.

Ork menyiapkan salinan sementara dari sumber, perubahan tugas dan hasil dependensi tulis yang sudah lulus review dependensi dalam proyek dan permintaan yang sama. Hasil proyek lain tidak disalin. Periksa perintah tepercaya di `SERVER.json` sebelum menjalankannya. `argv` adalah larik program dan argumen tanpa ekspansi shell. `timeout` mengatur waktu tunggu kesiapan server, 1 sampai 900 detik dengan bawaan 120. Proses berjalan di salinan sementara dengan hak akses akun lokal. Ork menghentikan kelompok proses server dan membuang salinan setelah pengujian.

| Variabel | Pemakaian oleh server uji |
|---|---|
| `ORK_TEST_ROOT` | Baca sumber dan bangun aplikasi dari direktori kerja ini. |
| `ORK_QA_ORIGIN` | Dengarkan hanya pada alamat loopback dan port dari rencana. |
| `ORK_QA_BUILD` | Kirim hash sumber gabungan ini melalui `X-Ork-Build` hanya untuk aplikasi yang dibuat dari salinan tersebut. |

Ork menunggu `HEAD` yang sesuai sebelum memulai browser. Server boleh membuat berkas keluaran build baru. Ork memeriksa ulang isi dan izin berkas input sebelum dan sesudah uji browser. Jangan meneruskan hash ke aplikasi lain, menempelkan header pada server lama atau memasangnya di produksi. Uji ini memverifikasi satu tugas. Untuk beberapa penulis, tetap jalankan [tes gabungan dan konfirmasi hasilnya](tes-gabungan.md) sesudah semua laporan lulus.

Setelah pengukuran dengan `--server` dimulai, skenario itu harus diuji ulang dengan `--server`, termasuk untuk rencana QA terpilih. Periksa `criteria[].retry` lewat `ork verify status TASK`. Hasil lulus dari salinan satu tugas yang tercatat sesudah pengujian gabungan oleh versi lama akan tampil sebagai `STALE`. Untuk perincian rencana, sertakan kembali `--refine-from LAMA.json`. Sesudah laporan masuk, [uji ulang pada status review atau done](verifikasi-tugas.md#memeriksa-qa-dengan-hasil-prasyarat) hanya tersedia untuk skenario yang sudah memakai server, dengan salinan yang cocok dengan laporan lulus dan tanpa keputusan diff.

### Contoh membaca judul proyek

Contoh ini menguji judul pada baris pertama [README Ork](../README.md) dengan Python 3.12. Gunakan tugas tulis latihan pada salinan proyek Ork tanpa skenario QA terpilih. Pastikan port 8172 kosong. Jalankan dari terminal kontrol, ganti `TASK` dengan ID tugas. Contoh hanya menyajikan judul yang dibaca dari berkas dalam salinan uji.

```sh
uji=$(mktemp -d)
cat > "$uji/judul.py" <<'PY'
import os
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

root = Path(os.environ["ORK_TEST_ROOT"])
if root.resolve() != Path.cwd() or os.environ["ORK_QA_ORIGIN"] != "http://127.0.0.1:8172":
    raise SystemExit("Periksa folder dan origin uji")
judul = (root / "README.md").read_text(encoding="utf-8").splitlines()[0]
if not judul.startswith("# "):
    raise SystemExit("Judul README tidak ditemukan")
isi = f"<!doctype html><h1>{escape(judul[2:])}</h1>".encode()

class Halaman(BaseHTTPRequestHandler):
    def do_HEAD(self):
        if self.path != "/":
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html;charset=utf-8")
        self.send_header("Content-Length", str(len(isi)))
        self.send_header("X-Ork-Build", os.environ["ORK_QA_BUILD"])
        self.end_headers()
        if self.command == "GET":
            self.wfile.write(isi)

    do_GET = do_HEAD

HTTPServer(("127.0.0.1", 8172), Halaman).serve_forever()
PY
python3.12 -I - "$uji/judul.py" > "$uji/server.json" <<'PY'
import json, sys
print(json.dumps({"argv": [sys.executable, "-I", sys.argv[1]], "timeout": 120}))
PY
cat > "$uji/rencana.json" <<'JSON'
{
  "url": "http://127.0.0.1:8172/",
  "steps": [{"action":"expect_text","selector":"h1","text":"Ork · Codex, Claude Code dan AGY di Herdr"}]
}
JSON
ork qa TASK "$uji/rencana.json" --server "$uji/server.json"
ork verify status TASK
```

Jika judul sesuai, periksa `PASS`, tangkapan layar dan `build_id` yang cocok dengan `server.build_hash` pada hasil verifikasi. Judul yang berbeda menyebabkan `expect_text` gagal. Contoh ini hanya membuktikan isi judul dan tampilan halaman contoh.

### Memperinci rencana yang terhenti saat membuka halaman

Gunakan `ork qa TASK BARU.json --server SERVER.json --refine-from LAMA.json` hanya untuk rencana langsung tanpa skenario QA terpilih. Simpan JSON asli sebagai `LAMA.json`. Seluruh percobaan rencana itu harus berstatus `ERROR` lingkungan saat `open`, tanpa identitas build yang terbaca, dengan cek `build` gagal dan tanpa langkah pengguna yang sudah dijalankan. Tangkapan layar otomatis boleh ada. Kegagalan `HEAD` tanpa riwayat cukup ditangani dengan memperbaiki server.

Pertahankan URL, `viewport`, `timeout_ms`, urutan dan jumlah asersi. Hanya dua perincian berikut yang diizinkan.

- Tambahkan `scroll_into_view` tepat sebelum `expect_in_viewport` dengan `selector` yang sama.
- Untuk tabel, ubah `expect_text` menjadi `expect_cell` dengan `selector` dan `text` yang sama. Tambahkan `row` dan `column` untuk menentukan sel.

Contohnya, jika langkah awal adalah `{"action":"expect_text","selector":"#fakultas","text":"FK-101"}`, langkah baru untuk baris pertama kolom kedua adalah `{"action":"expect_cell","selector":"#fakultas","row":1,"column":2,"text":"FK-101"}`. Periksa rujukan percobaan lama di `refines` dan hasil pengukuran baru. Asersi yang sudah berjalan dan gagal tidak bisa diganti dengan cara ini.

## Meminta worker QA

Minta Claudia memakai `job=QA` dan sertakan URL aplikasi uji, data fiktif, langkah serta hasil harapan. Contoh permintaan untuk aplikasi yang sudah berjalan di komputer yang sama berikut memakai alias `ui`.

> Jalankan worker QA di ui untuk menguji http://127.0.0.1:8000/ pada 390 × 844 piksel. Isi nama Rani, pilih QA, centang persetujuan dan klik Simpan. Pastikan hasilnya Tersimpan dan halaman muat tanpa gulir horizontal. Laporkan langkah, perbedaan dan jalur gambar.

Setelah `ack` untuk revisi terbaru, worker QA memanggil MCP `browser_qa` dengan kolom rencana di bawah. Ork mengikatnya ke tugas worker itu. Worker memeriksa hasil setiap langkah dan gambar. Bila semua kriteria [cocok 100% dengan bukti lengkap](verifikasi-tugas.md#kapan-agen-langsung-melanjutkan), worker langsung melapor tanpa meminta persetujuan cek ulang. Buka **Board → Detail tugas → Linimasa** untuk melihat hasil langkah dan lokasi laporan.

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
| `expect_cell` | `selector`, `row`, `column`, `text` | Pilih tabel. Cocokkan teks sel pada baris di `tbody` dan posisi anak dalam baris. Keduanya bilangan bulat mulai dari 1 sampai 10000. |
| `scroll_into_view` | `selector` | Gulir ke elemen bila perlu. Gunakan `expect_in_viewport` sesudahnya untuk memeriksa posisi. |
| `expect_in_viewport` | `selector` | Seluruh kotak elemen terlihat di dalam batas tampilan saat ini |
| `layout` | Tidak ada | Lebar konten halaman tidak melebihi lebar area tampilan |
| `screenshot` | Tidak ada | PNG area tampilan tersimpan, maksimal tiga langkah eksplisit |

Pilih satu elemen dengan selector CSS sederhana hingga 200 karakter. Gunakan tag, ID, kelas atau satu atribut bernilai, misalnya `button`, `#nama`, `.pesan` atau `input[name="nama"]`. Batas `value` adalah 1024 karakter dan `text` 300 karakter. Keduanya harus berisi teks. Ork menolak kolom tambahan, kunci JSON ganda, skrip sebagai aksi, serta nama file keluaran dari rencana.

Gunakan URL HTTP atau HTTPS hingga 2048 karakter dengan host persis `127.0.0.1`, `localhost` atau `[::1]`, tanpa nama pengguna dan kata sandi. Ork membatasi permintaan browser ke skema, host dan port awal, termasuk saat pengalihan. Port API yang berbeda, CDN atau WebSocket menyebabkan `FAIL` dengan `blocked=true`. Sajikan aset dan API dari origin yang sama. Ork memblokir service worker, menolak unduhan dan memakai konteks browser baru untuk setiap eksekusi.

## Membaca bukti

Ork memvalidasi ID tugas dan seluruh rencana sebelum membuka browser. CLI keluar dengan kode 0 untuk `PASS` dan 2 untuk hasil lain setelah pengukuran. Kesalahan validasi menghasilkan kode 1 tanpa laporan. Jika Playwright atau browser tidak tersedia, periksa langkah `browser` pada laporan kegagalan.

Dengan `--server`, `report_path` menunjuk ke hasil verifikasi. Buka `qa_report` untuk melihat rincian browser dan [bandingkan kedua identitas build](verifikasi-tugas.md#memeriksa-qa-dengan-hasil-prasyarat).

Laporan browser memuat `task_id`, `origin`, `viewport`, `timeout_ms`, `state`, `blocked`, `steps`, `screenshots` dan `report_path`. Tiap langkah memuat `action`, `state`, `expected`, `actual` dan `selector` bila ada. Untuk `expect_text` dan `expect_cell`, `actual` menampilkan hingga 300 karakter pertama dari elemen. Ork tidak menyalin `value` dari rencana ke langkah `fill` atau `select`.

Ork memeriksa respons HTTP awal lewat `open` dan menjalankan `layout` di akhir jika langkah terakhir belum memeriksanya. Pemeriksaan tampilan mengukur posisi dan ukuran. Gunakan PNG untuk menilai warna, isi dan elemen yang saling menutupi.

Pada kegagalan pertama, Ork menghentikan langkah rencana. Ork tetap mencoba mengambil tangkapan layar akhir jika halaman tersedia. Buka `report_path` untuk membaca JSON dan `screenshots` untuk melihat jalur PNG hingga 16 MiB per gambar. Setiap eksekusi memakai folder baru `$ORK_HOME/qa-<ID tugas>-<acak>/` dengan izin `0700`. File `report.json` dan `layar-*.png` memakai izin `0600`. Lokasi data bawaan adalah `~/.local/share/ork`.

Untuk memeriksa runner dari root Ork, jalankan `python3.12 -B -m unittest -v tests.test_qa`. Tes browser memakai server loopback sementara dan browser sungguhan. Jika dependensi opsional tidak tersedia, kelas browser dilewati. Tes validasi dan simulasi Playwright yang tidak tersedia tetap berjalan.
