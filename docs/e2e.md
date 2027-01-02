# Verifikasi checkout dari browser sampai API

[Indeks](README.md) · [Katalog](katalog-proyek.md#izin-tes-gabungan) · [Tes gabungan](tes-gabungan.md) · [Uji satu halaman](evaluasi-otonomi.md#fase-sembilan-checkout-dari-browser-sampai-api) · [Uji reservasi di Herdr](evaluasi-otonomi.md#fase-sepuluh-reservasi-dan-regresi)

Gunakan pemeriksaan `e2e` jika dua penulis mengubah aplikasi web dan backend yang harus bekerja bersama. Misalnya, pengguna membeli tiga buku seharga 1.200 sen per buku dan memilih pengiriman ekspres seharga 350 sen. Bila API dan layar sama-sama menunjukkan 3.925 sen, pemeriksaan antarkomponen saja bisa lulus. Rumus yang disetujui pemilik produk menghasilkan 3.950 sen sehingga Ork menahan konfirmasi.

## Prasyarat aplikasi

- Pakai [Playwright Python dan Chromium atau Chrome lokal](qa-browser.md#menyiapkan-lingkungan-uji) di lingkungan Python yang menjalankan Ork. Browser memakai profil baru untuk setiap masukan. Sesi Chrome pribadi tidak diperlukan.
- Gunakan dua alias tepercaya. Contoh ini memakai `api` dan `web`. Harus ada file yang berubah pada kedua alias dalam permintaan yang sama. Gunakan data fiktif. Pengiriman formulir menjalankan kode aplikasi sungguhan. Pembatasan jaringan browser tidak membatasi proses server.
- Di akar `api`, sediakan `openapi.json` yang tidak diubah worker. Gunakan operasi POST JSON dengan respons 200. Contoh satu halaman memakai `operationId` bernama `cartQuote` pada `/api/quote`. Ikuti [batas skema](tes-gabungan.md#skenario-otomatis-lintas-bahasa). Masukan `quantity` adalah integer 1–5 dan `express` boolean. Respons memiliki objek `summary` serta array `items` berisi dua objek. Setiap nominal wajib bertipe integer.
- Server aplikasi dijalankan dari salinan `api`. Baca `ORK_QA_ORIGIN` untuk alamat dan port sementara di `127.0.0.1`. Baca aset dari `ORK_INTEGRATION_ROOT/web`. `ORK_TEST_ROOT` menunjuk salinan backend. Jawab HEAD untuk halaman awal dengan HTTP 2xx. Sertakan header `X-Ork-Build` bernilai `ORK_QA_BUILD` pada **semua** respons, termasuk HTML, aset dan POST. Hindari pengalihan.
- Halaman awal harus memuat kontrol HTML dengan `name` persis sesuai properti masukan. Gunakan isian untuk integer, checkbox untuk boolean, dan select untuk enum string. Sediakan satu tombol yang mengirim satu POST JSON melalui fetch atau XHR ke rute kontrak pada origin yang sama. Tampilkan nilai skalar sebagai teks terlihat, misalnya `3950` di `#total`. Letakkan simbol mata uang di luar elemen yang diperiksa.

## Mendeteksi konfigurasi

Dari direktori di luar kedua proyek, buat draf untuk backend `api` dan frontend `web`. Pastikan dahulu kedua alias merujuk ke sumber tepercaya.

```sh
ork catalog list api
ork catalog list web
ork catalog e2e api web > api.json
ork catalog approve api api.json --preview
```

Perintah `e2e` hanya membaca berkas. Hasilnya berupa dokumen berisi `project`, revisi saat ini dan semua `tools` perintah backend. Tinjau `tools[].e2e` dan `argv`. Pratinjau yang berhasil menunjukkan `saved=false`. Setelah memeriksa isinya, ikuti [langkah persetujuan](#menyetujui-perintah-dan-rumus). Frontend tetap memerlukan alat integrasi sendiri. Jika sudah ada `e2e`, Ork menolak menimpanya. Claudia dapat meminta draf lewat `project_catalog(action="e2e", project="api", frontend="web")`. Izin tetap diberikan oleh operator.

Ork mencari pola berikut di sumber asli. Setiap berkas yang dibaca untuk deteksi harus berupa berkas biasa UTF-8 hingga 128 KiB.

- Backend memiliki `openapi.json` dan tepat satu titik masuk di akar, yaitu `server.py`, `server.js` atau `server.mjs`. Ork memakai suite integrasi yang ada. Jika belum ada dan tersedia `test_*.py` di akar, Ork mengusulkan `python3 -B -m pytest -q`. Tinjau interpreter dan batas waktu.
- Di `web/index.html`, gunakan satu `<form method="post" action="/api/quote">` dengan kontrol bernama dan satu tombol submit ber-ID. Nilai `action` harus sama dengan rute OpenAPI. JavaScript aplikasi tetap perlu mengirim JSON. Deteksi tidak menjalankan skrip atau menebak isi komponen yang baru dirender saat aplikasi berjalan.
- Gunakan `<output id="totalCents"></output>` untuk properti unik `totalCents`. Nama otomatis mengabaikan kapitalisasi dan garis bawah. Untuk jalur eksplisit, pakai `<output id="total" name="summary.totalCents"></output>` atau `<span id="books" data-field="items[0].amountCents"></span>`.
- Setiap halaman boleh memiliki satu tautan seperti `<a id="review" href="/confirm.html">Tinjau</a>`. Pada halaman terakhir hilangkan tautan. Jika formulir, tombol, tautan, operasi atau pemetaan ambigu, periksa sumber atau tulis konfigurasi secara manual.
- Bila operasi POST memuat `"x-ork-rules": {"totalCents": "quantity * 1200 + (350 if express else 0)"}`, draf menyalinnya ke `rules`. Tinjau kebenarannya dengan pemilik aturan. Jika ekstensi tidak ada, draf menampilkan `"schema_only": true` dan `"rules": {}` pada halaman tersebut. Mode ini memeriksa kiriman, respons dan tampilan. **Nominal yang sama-sama salah di API dan UI bisa lulus.** Untuk memeriksa tarif, hapus `schema_only` dan isi `rules` yang disepakati sebelum persetujuan.

## Menguji beberapa halaman

Contoh berikut adalah isi `e2e` untuk alur berbeda dari contoh satu halaman di bawah. Pada halaman awal, `cartQuote` menerima `quantity` berupa integer 1–4 dan `express` berupa boolean, lalu mengembalikan `quoteId` serta `totalCents`. Di halaman kedua, `reserveOrder` meminta `quoteId` dan mengembalikan `orderTotal`.

```json
{
  "frontend": "web",
  "server": ["python3", "-B", "server.py"],
  "page": "/",
  "operation": "cartQuote",
  "submit": "#calculate",
  "display": {"totalCents": "#totalCents"},
  "rules": {"totalCents": "quantity * 1200 + (350 if express else 0)"},
  "steps": [{
    "via": "#review",
    "page": "/confirm.html",
    "operation": "reserveOrder",
    "carry": {"quoteId": "quoteId"},
    "submit": "#reserve",
    "display": {"orderTotal": "#orderTotal"},
    "rules": {"orderTotal": "quantity * 1200 + (350 if express else 0)"}
  }]
}
```

Gunakan maksimal tiga entri `steps` setelah halaman awal. Halaman harus berbeda dan berada pada origin yang sama. Ork mengisi formulir awal, lalu mengeklik `via` pada halaman sebelumnya dan menunggu navigasi ke `page` di tab yang sama. Aplikasi bertanggung jawab mempertahankan sesi, misalnya melalui `sessionStorage`. Ork mengeklik `submit` pada halaman tujuan dan memeriksa POST yang benar-benar dikirim. Kegagalan menghentikan alur untuk masukan tersebut.

Kunci `carry` adalah properti permintaan baru. Nilainya adalah jalur skalar respons tepat sebelumnya. Kolom tanpa `carry` harus mengikuti nilai dan skema masukan awal dengan nama sama. Deteksi memprioritaskan nama masukan awal dan mencari kolom unik dari respons sebelumnya untuk nama lain. Isi jalur array secara eksplisit. Semua rumus, termasuk di halaman terakhir, mengacu pada masukan awal. Dengan begitu perhitungan dapat mengungkap kesalahan yang diteruskan dari satu layanan ke layanan lain.

## Menyetujui perintah dan rumus

Contoh berikut untuk dua katalog kosong. Jalankan `ork catalog list api` dan `ork catalog list web`. Bila sudah ada alat, gunakan revisi saat ini, pertahankan alat lain dan sesuaikan entri integrasi yang ada. Simpan berkas persetujuan di luar kedua proyek.

Simpan konfigurasi backend sebagai `api.json`. Sesuaikan `server` dengan perintah aplikasi lokal yang sudah ditinjau dan tersedia di lingkungan tes.

```json
{
  "project": "api",
  "revision": 0,
  "tools": [{
    "id": "release",
    "required": true,
    "integration": true,
    "argv": ["python3", "-B", "-m", "pytest", "-q"],
    "timeout": 60,
    "expected": "Suite API dan checkout lulus",
    "e2e": {
      "frontend": "web",
      "server": ["python3", "-B", "server.py"],
      "operation": "cartQuote",
      "page": "/",
      "submit": "#calculate",
      "display": {
        "summary.totalCents": "#total",
        "items[0].amountCents": "#books",
        "items[1].amountCents": "#shipping"
      },
      "rules": {
        "summary.totalCents": "quantity * 1200 + (350 if express else 0)",
        "summary.deliveryCents": "350 if express else 0",
        "items[0].amountCents": "quantity * 1200",
        "items[1].amountCents": "350 if express else 0"
      }
    }
  }]
}
```

Simpan konfigurasi frontend sebagai `web.json`.

```json
{
  "project": "web",
  "revision": 0,
  "tools": [{
    "id": "release",
    "required": true,
    "integration": true,
    "argv": ["node", "--test"],
    "timeout": 60,
    "expected": "Suite frontend lulus"
  }]
}
```

Periksa kedua pratinjau dari terminal kontrol. Pastikan perintah server, aturan bisnis, satuan dan kolom tampilan sesuai sebelum menyetujui. Persetujuan mengganti katalog dan bisa langsung menjadwalkan tes.

```sh
ork catalog approve web web.json --preview
ork catalog approve api api.json --preview
ork catalog approve web web.json
ork catalog approve api api.json
```

Izin ini menambahkan proses server pada tes gabungan otomatis. Katalog lama dan rencana CLI manual tidak memulainya. Untuk mengizinkan konfirmasi terdelegasi pada folder biasa, ikuti [panduan reviewer per revisi](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer) untuk kedua alias.

**Aturan bisnis.** `rules` menghubungkan jalur respons ke rumus yang hanya membaca masukan. Gunakan 1–8 jalur dengan indeks array mulai dari nol. Tersedia literal integer, string dan boolean Python, operasi integer `+`, `-`, `*`, `//`, `%`, perbandingan tunggal `==`, `!=`, `<`, `<=`, `>`, `>=` dan bentuk `a if kondisi else b`. Ork memeriksa sintaks dan menghitung sendiri tanpa mengeksekusi kode rumus. Panggilan fungsi dan akses atribut tidak diizinkan. Setiap rumus dibatasi 256 karakter dan 64 simpul sintaks. Bila kebijakan harga belum jelas, tetapkan dahulu bersama pemilik produk.

**Pemeriksaan layar.** `display` menghubungkan 1–8 jalur respons ke selector CSS sederhana. Ork mencocokkan teks terlihat setelah spasi di awal dan akhir dibuang. Gunakan teks yang sama dengan nilai JSON, termasuk `true` dan `false` untuk boolean. Semua jalur yang dipilih harus tersedia pada setiap kasus. Rumus dan tampilan boleh menguji kolom berbeda.

## Membaca hasil

Minta Claudia mengerjakan kedua proyek dan menjalankan integrasi. Setelah laporan dan review siap, Ork menyiapkan pasangan salinan terpisah, menjalankan server, lalu mengisi dan mengirim formulir. Generator memilih maksimal 16 masukan deterministik dari domain OpenAPI, termasuk titik sekitar batas yang dikenali pada rumus. Contoh satu halaman menghasilkan seluruh 10 kombinasi. Contoh dua halaman menghasilkan delapan kombinasi. Batas waktu alat berlaku untuk tahap browser, termasuk penyiapan server, dan secara terpisah untuk perintah suite. Ork menghentikan grup proses server dan membuang salinan sementara setelah pengukuran.

```sh
ork integration status CART9
ork timeline CART9
ork metrics --request CART9
```

Ganti `CART9` dengan ID permintaan. Lihat `runs[].e2e.api` pada status. Untuk contoh yang benar, harapkan `state=PASS`, `cases=10`, `mismatches=0` dan `examples=[]`. Pastikan cek per proyek dan [syarat konfirmasi](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer) juga terpenuhi.

| Bukti | Cara membaca |
|---|---|
| `contract`, `inputs`, `expected` | Operasi, urutan masukan dan hasil perhitungan acuan pada indeks yang sama |
| `steps`, `completed_steps` | Kontrak dan acuan halaman lanjutan serta jumlah langkah yang lulus. Delapan masukan melalui dua halaman memerlukan 16 langkah lulus |
| `failed_indexes`, `regressions` | Indeks masukan yang gagal dan pemetaan kasus regresi aktif bila tersedia |
| `targets` | File tiap alias dan ID tugas penulis untuk diagnosis |
| `plan_sha256` | Sidik jari konfigurasi, kontrak, masukan dan nilai acuan yang dipertahankan pada tes ulang biasa |
| `build_id`, `outputs_sha256` | Sidik jari salinan aplikasi serta ringkasan hasil pengukuran. Respons mentah dan tangkapan layar tidak disimpan oleh jalur ini |
| `examples` | Contoh pertama per jenis masalah, maksimal enam jenis. `mismatches` menghitung jumlah masukan bermasalah |
| `behavior_check` | Event dengan `detail.e2e=true` dan `detail.generated=true`. Setiap putaran terukur menambah `coordination.e2e_checks` |

Pada alur beberapa halaman, `examples[].step` mulai dari satu. Periksa juga `page` dan `operation`. Pada `FAIL`, periksa `examples[].kind`, `path` dan `input`. `interaction` berarti langkah formulir atau tampilan tidak selesai. `request` menandai masalah POST atau isi JSON. `http` menandai status atau tipe konten. `schema` menunjukkan jalur respons yang keliru. `business` berarti hasil API menyimpang dari rumus. `display` berarti teks halaman berbeda dari nilai API. Cocokkan dengan diff sebelum memperbaiki tahap. Satu masukan bisa memicu beberapa jenis masalah.

Jika kontrak atau rumus tidak dapat dipakai, periksa konfigurasi sebelum menjalankan ulang. Pada `ERROR` cek Playwright, kesiapan HEAD, header build, waktu, koneksi dan perubahan file. Browser hanya mendukung pemuatan aset GET satu origin dan satu POST per halaman. Service worker, WebSocket, autentikasi nyata, aplikasi multi-origin dan navigasi tanpa respons dokumen baru berada di luar cakupan ini. Jangan menurunkan aturan agar lolos. Untuk perubahan katalog, ikuti [penyegaran izin](tes-gabungan.md#saat-katalog-berubah).

Untuk mengulang pengujian dari sumber Ork, jalankan `python3.12 -B -m unittest -v tests.test_e2e tests.test_e2e_flow` di lingkungan QA. [Tes satu halaman](../tests/test_e2e.py) dan [tes alur reservasi](../tests/test_e2e_flow.py) menyediakan contoh server dan formulir minimal. Tes browser dilewati jika Playwright atau browser lokal tidak tersedia.

## Menyimpan dan mengulang regresi

Sesudah perbaikan tahap, Ork menyimpan kasus yang gagal saat integrasi yang sudah lulus **dikonfirmasi**. Ork menelusuri rantai perbaikan dengan rencana identik sampai batas penyegaran izin. Semua indeks gagal ikut disimpan, termasuk yang tidak muncul di `examples`. Putaran gagal saja, hasil lulus yang belum dikonfirmasi, atau konfirmasi manual tanpa ID putaran tidak menambah kasus.

```sh
ork catalog regressions api
ork integration status BOOK10B
```

Gunakan ID permintaan baru sebagai pengganti `BOOK10B`. Perintah pertama menampilkan `cases` berisi `id`, `input`, `expected` per halaman, `operations`, `failed_run` dan `confirmed_run`. Claudia dapat membacanya lewat `project_catalog(action="regressions", project="api")`. Event `e2e_regressions` mencatat ID baru. Kasus tersimpan di metadata basis data Ork setempat dan bertahan lintas sesi. Simpan basis data ini bersama cadangan Ork. Ork tidak menulis tes ke repositori aplikasi.

Pada tes gabungan otomatis berikutnya, Ork mencocokkan identitas kedua proyek, konfigurasi E2E dan kontrak operasi. Perubahan pada salah satunya memisahkan kasus lama dari rencana baru. Periksa `runs[].e2e.api.regressions` untuk melihat pemetaan ID kasus yang aktif ke indeks dalam `inputs` mulai dari nol. Lihat `failed_indexes` untuk mengetahui apakah kasus itu kembali gagal. Jika generator sudah memilih masukan yang sama, Ork menjalankannya sekali. Jika terlewat, Ork menambahkan masukan dan acuan tersimpan. Batas total 32 kasus. Bila acuan berubah tanpa perubahan konfigurasi atau batas terlampaui, Ork menghentikan persiapan. Selidiki penyebabnya sebelum memperbarui izin.
