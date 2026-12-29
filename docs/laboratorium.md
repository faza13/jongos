# Uji API lokal, reproduksi laporan dan regresi

[Indeks](README.md) · [Peta fitur](katalog-proyek.md) · [QA browser](qa-browser.md) · [Perubahan lokal](local-write.md)

Pilih laporan dan proyek yang ingin kamu periksa. Lab menjalankan aplikasi tepercaya di salinan sementara dengan data fiktif. Memilih ID laporan, membuka Inbox atau meminta draf tidak menyinkronkan akun, menjalankan perintah, membuat tugas atau memberikan izin perbaikan.

## Dari laporan ke reproduksi

Misalnya, laporan `BUG-1` menyebut status tetap “Belum tersimpan” setelah pengguna masuk. Pada tugas yang memiliki fitur `save` di `ork-features.json`, jalankan perintah berikut dengan ID tugas sebenarnya.

```sh
ork lab draft TASK save BUG-1 --scenario save.status
```

Claudia juga bisa memakai MCP `lab_draft`. Periksa `base_sha`, `changes`, prasyarat, data, langkah dan harapan. Gunakan hanya ID laporan berupa huruf, angka, titik, garis bawah atau tanda hubung. Isi tiket tetap data. Draf mengambil petunjuk dari peta fitur versi kerja. Jika belum ada peta, pengguna tetap bisa menyiapkan rencana operator sendiri.

Berikut contoh `uji.json` untuk [aplikasi contoh](../tests/lab_adapter.py) yang disalin sebagai `app.py` dalam proyek percobaan dan membaca `status.txt`. Simpan rencana di luar proyek. Pilih jalur Python yang tersedia di lingkungan uji dan periksa semua argumen sebelum menjalankan.

```json
{
  "report": "BUG-1",
  "feature_id": "save",
  "scenario_id": "save.regression",
  "migrate": ["python3", "-I", "app.py", "migrate"],
  "seed": ["python3", "-I", "app.py", "seed"],
  "start": ["python3", "-I", "app.py", "start"],
  "steps": [
    {"path": "/login", "post": {"name": "Rani"}, "expect": "Masuk"},
    {"path": "/status", "expect": "Tersimpan"}
  ],
  "observed": "Belum tersimpan",
  "timeout": 30,
  "single_instance": false
}
```

Dari terminal kontrol, uji versi awal. Perintah kedua dan ketiga memakai `run_id` dari hasil pertama.

```sh
ork lab run TASK uji.json --base
ork lab show RUN_AWAL
ork lab repeat RUN_AWAL
```

Tanpa `--base`, tugas tulis memakai perubahan yang diizinkan dalam salinan kerjanya. Tugas baca selalu memakai sumber. Lab memerlukan basis bersih untuk Git. Simpan salinan dan basis selama ingin mengulang versi itu. `repeat` memeriksa kecocokan proyek, versi isi dan rencana. `show` memeriksa integritas laporan. MCP `lab_history` menyediakan riwayat untuk Claudia dan bukti tugas sendiri untuk worker.

| Hasil | Arti dan tindak lanjut |
|---|---|
| `REPRODUCED` | Prasyarat lulus dan langkah terakhir menghasilkan gejala persis seperti `observed`. Periksa `steps` dan `report_path`. |
| `NOT_REPRODUCED` | Semua hasil cocok dengan `expect` pada kondisi uji ini. |
| `BLOCKED` | Periksa `phase` dan `reason`, misalnya migrasi gagal, akun tidak ditemukan, build berbeda, gejala lain atau waktu habis. |
| `STALE` | Versi atau percobaan berubah. Periksa salinan dan ulangi. |
| `CANCELLED` | Eksekusi dibatalkan. Ulangi saat siap. |

Untuk `run` dan `repeat`, kode keluar 0 menandakan semua harapan terpenuhi. Hasil lainnya mengembalikan 2, kesalahan validasi 1. Berkas privat `$ORK_HOME/lab-RUN_ID.json` memuat versi, hash rencana, hasil langkah dan waktu. SQLite menyimpan rencana agar bisa diulang. Jangan memasukkan rahasia di argumen, data masukan atau respons. Laporan tidak menyertakan isi POST dan keluaran proses.

## Meninjau dan memakai kembali skenario

Periksa akar masalah. Jika kesalahan ada di data atau pemeriksaan, catat kriteria yang terlewat dengan `ork lab review RUN_AWAL data 'Akun uji salah'` atau `ork lab review RUN_AWAL check 'Belum memeriksa status'`. Kedua pilihan hanya mencatat diagnosis.

Untuk cacat aplikasi, gunakan tugas tulis dengan izin file yang sesuai. Setelah perbaikan, jalankan kembali rencana yang sama. Periksa bukti sebelum menyetujui skenario.

```sh
ork lab run TASK_PERBAIKAN uji.json
ork lab review RUN_AWAL application 'Status setelah login harus Tersimpan' --fixed RUN_PERBAIKAN
ork catalog list ALIAS
```

Review memerlukan gejala yang terbukti di basis dan seluruh asersi yang lulus pada isi berbeda dengan basis, masukan dan harapan yang sama. Perubahan teks harapan, langkah yang hilang, respons kosong dan perbedaan proyek tidak diterima. Bila perlu mengusulkan file tes proyek, tambahkan `--test-path tests/status.py`. Di luar izin, hasilnya `BLOCKED` dengan usulan tugas terpisah. Perintah ini tidak menulis file proyek.

Sesudah review, kasus tersimpan sebagai alat opsional `lab.RUN_AWAL`, muncul pada fitur terkait dan dapat dipilih untuk tugas baru yang menyentuh file perbaikan. Review baru atas ID skenario yang sama menggantikan revisi alat. Tugas lama tetap memakai rencana yang dibekukan. Review lab tidak memutuskan review akhir tugas dan tidak menerapkan perubahan.

## Kontrak aplikasi uji

- Rencana JSON hingga 32.768 karakter setelah serialisasi memuat `start`, serta `migrate` dan `seed` bila dibutuhkan. Setiap perintah berupa larik argumen tanpa ekspansi shell. Adapter mengelola migrasi, penyemaian dan sesi masuk sendiri. Gunakan proyek tepercaya karena proses tetap memiliki akses akun lokal dan jaringan.
- Mulai dari direktori data kosong. Gunakan `ORK_DATABASE` untuk basis data sementara, `ORK_PROFILE` untuk profil pengguna dan `TMPDIR` untuk berkas sementara. `HOME` diarahkan ke profil, `ORK_TEST=1`. Jalankan server di proses depan memakai soket loopback yang sudah mendengarkan pada `ORK_LISTEN_FD` dan `ORK_PORT`. Hindari daemon yang melepaskan diri dari grup proses.
- Setiap respons harus memakai HTTP 200 dan header `X-Ork-Build` berisi `ORK_BUILD`. Sebelum dan sesudah pengujian, `GET /__ork` harus mengembalikan JSON `pid` proses server, `port` berupa angka, `build` sesuai `ORK_BUILD` dan `nonce` sesuai `ORK_NONCE`. Gunakan endpoint ini hanya untuk pengujian lokal.
- Gunakan 1 sampai 24 langkah GET atau POST dengan jalur lokal. Kehadiran `post` memilih POST JSON. Balas dengan objek JSON berisi `result` berupa teks, misalnya `{"result":"Tersimpan"}`. Tidak ada pengalihan atau penerusan cookie. Adapter contoh menyimpan sesi masuk di profil khusus.
- Setiap eksekusi mendapat port, salinan, profil dan basis data sendiri. Dengan `single_instance: true`, eksekusi menunggu giliran untuk alias yang sama di lokasi data Ork ini. `queue_ms` memisahkan waktu antre dari batas eksekusi `timeout` 1–300 detik, bawaan 30. Gunakan Ctrl+C untuk membatalkan. Setelah lulus, gagal, dibatalkan atau waktu habis, Lab menghentikan grup proses miliknya dan membuang direktori sementara. Jika mesin mati mendadak atau proses menerima SIGKILL, periksa sisa proses dan direktori sebelum membersihkan secara manual.

## Mengukur latensi API

Tambahkan objek berikut sebagai kolom `performance` di rencana yang langkah terakhirnya berupa GET aman untuk diulang.

```json
{"metric":"api_latency","unit":"ms","direction":"lower","samples":10,"warmup":2,"threshold_pct":10,"max_cv":0.2}
```

Jalankan `ork lab compare TASK uji.json` pada tugas tulis ketika beban mesin sebanding. Lab menjalankan basis lalu kandidat dengan kondisi uji dan data yang sama. Setiap versi menjalani 1–20 permintaan pemanasan kemudian 3–100 pengukuran. Hasil menyertakan kedua build, lokasi laporan, sampel mentah, median, koefisien variasi (simpangan baku populasi dibagi rata-rata) dan persentase perubahan median terhadap dasar. Buka `trace_uri` pada laporan tiap versi untuk melihat waktu tiap permintaan dari sisi klien di bagian `trace`.

Pada contoh ini kenaikan minimal 10% menghasilkan `REGRESSION`, penurunan minimal 10% `FASTER`, selebihnya `STABLE`. Jika koefisien variasi melebihi 0,2, jumlah sampel kurang atau identitas mesin dan kondisi tidak cocok, hasilnya `INCONCLUSIVE`. Gejala laporan yang muncul selama pengukuran menghasilkan `FAIL` walaupun respons lebih cepat. Dua hasil yang diterima dengan kode keluar 0 ialah `FASTER` dan `STABLE`. Ulangi dengan rencana dan revisi yang sama. Hindari menyimpulkan penghematan dari satu percobaan.

## Memeriksa contoh

Dari root Ork jalankan `python3.12 -B -m unittest -v tests.test_lab`. [Tes lab](../tests/test_lab.py) menjalankan proses Python, SQLite, HTTP loopback dan Git sungguhan dengan aplikasi serta data fiktif. Pengujian mencakup dua eksekusi paralel, antrean satu instance, build salah, kegagalan login, batas waktu, pembatalan CLI dengan SIGTERM, simulasi interupsi, pengulangan oleh worker baru dan pengukuran API. Penggolongan lebih cepat, lebih lambat dan belum meyakinkan juga diuji dengan sampel buatan yang tetap. Angka sampel buatan tidak menggambarkan performa proyek pengguna.
