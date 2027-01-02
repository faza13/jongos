# Pemeriksaan awal lingkungan development

[Indeks](README.md) · [Katalog](katalog-proyek.md) · [Verifikasi tugas](verifikasi-tugas.md) · [Pemulihan](recovery.md#saat-pemeriksaan-awal-gagal)

Saat worker menerima revisi pertama tugas tulis melalui `ack`, Ork memeriksa lingkungan sebelum worker mengedit file. Tujuannya agar Claudia tahu apakah sebuah tes sudah gagal pada versi awal. **Perintah langsung wajib yang cocok dari katalog kini dapat berjalan satu kali tambahan.** Untuk perintah yang mahal atau tidak aman diulang, tetapkan `"preflight": false` pada alat tersebut sebelum membuat tugas. Tes akhir tetap wajib.

## Yang berjalan otomatis

1. Ork mencari manifest di akar salinan dan memeriksa ketersediaan program di PATH. Contohnya `pyproject.toml` atau `requirements.txt` untuk Python, `package.json` untuk Node dan `pnpm-lock.yaml` untuk pnpm. Ork juga mengenali Composer, Go, Cargo, Gemfile dan Maven. Ini pemeriksaan keberadaan program, bukan jaminan versi cocok atau semua paket terpasang.
2. Jika tidak ada perintah yang memenuhi syarat, hasil awal `unmeasured`. Ork tidak menjalankan skrip dari manifest atau draf. Tes opsional, simulasi, aturan manual, QA browser, lab, arsitektur dan tes gabungan tidak menjadi tes awal.
3. Ork memeriksa izin, revisi, basis dan isi salinan. Setiap perintah memakai salinan sementara tersendiri tanpa metadata Git. Anggaran waktu bersama untuk memulai proses dan menjalankan tes awal adalah 45 detik. Penyalinan, pemeriksaan file dan penghentian proses dapat menambah waktu. `ack` berulang dan serah terima pada ID tugas yang sama tidak mengganti hasil awal.
4. Worker tetap menjalankan `run_scenario` pada hasil akhir. Skenario yang memakai `preflight` juga mendapat persiapan lingkungan pada pengujian akhir dan pengujian reviewer. Bukti awal disimpan terpisah dari `verification_runs` dan tidak memenuhi kriteria kelulusan.

## Mengizinkan pemulihan untuk satu alat

Misalnya proyek `pricing` sudah memiliki `sample.json`, `prepare.py`, `server.py` dan tes Python. Tinjau skrip terlebih dahulu. Simpan contoh ini di luar proyek sebagai `alat.json`. Sesuaikan revisi dan pertahankan seluruh alat lain yang masih diperlukan karena persetujuan mengganti daftar.

```json
{
  "project": "pricing",
  "revision": 0,
  "tools": [
    {
      "id": "amount",
      "required": true,
      "expected": "Diskon berlaku untuk seluruh pesanan dengan pembulatan akhir.",
      "argv": ["python3", "-B", "-m", "unittest", "-v"],
      "timeout": 10,
      "preflight": {
        "config": ["sample.json"],
        "requires": ["discount_rules.py"],
        "sqlite": "prices.sqlite",
        "prepare": ["python3", "-B", "prepare.py"],
        "server": {
          "argv": ["python3", "-B", "server.py"],
          "port": 8765,
          "timeout": 4
        }
      }
    }
  ]
}
```

```sh
ork catalog list pricing
ork catalog approve pricing alat.json --preview
ork catalog approve pricing alat.json
ork verify preview pricing --job BE --path price.py
```

Setiap kolom di dalam `preflight` bersifat opsional. Gunakan hanya perintah tepercaya yang aman dijalankan berulang kali dengan data fiktif. **Salinan sementara tidak mengisolasi akun atau jaringan.** Skrip tetap memiliki akses lokal seperti perintah katalog lain. Jangan menyertakan kredensial, koneksi produksi, pemasangan global atau migrasi data nyata.

- `config` memeriksa keberadaan file. Ork juga membaca sintaks JSON dan TOML hingga 1 MiB tanpa menyimpan isinya dalam laporan. Gunakan nama file relatif, tanpa tautan atau `..`.
- `requires` memeriksa file dependensi. `sqlite` menunjuk satu file SQLite uji mandiri yang bisa dibuka hanya-baca dan lulus `quick_check`. Hindari basis data aktif atau yang bergantung pada WAL.
- `prepare` boleh berjalan sekali per salinan bila dependensi atau basis data uji **hilang**. Pada contoh ini skrip membuat modul aturan diskon dan basis data sementara. Batasnya 30 detik atau `timeout` alat jika lebih pendek. Ork memeriksa ulang prasyarat dan menolak perubahan file masukan. Ork tidak memilih perintah pemasangan sendiri atau membangun ulang basis data rusak.
- `server.argv` harus menjalankan server di `ORK_QA_ORIGIN` pada `127.0.0.1`. Server membaca `ORK_TEST_ROOT` dan mengembalikan `X-Ork-Build` sama dengan `ORK_QA_BUILD` untuk `HEAD /` berstatus 2xx. Tes juga menerima tiga variabel itu. Tanpa `port`, Ork memilih port dinamis. Jika port pilihan 1024–65535 sibuk, Ork mencari port kosong dan membiarkan proses lama berjalan. Batas kesiapan server 1–30 detik, bawaan 10 detik. Ork menghentikan grup proses server yang dibuatnya setelah percobaan.

## Kapan Ork mengulang tes

Tes yang memang mengenali putusnya server sementara dapat keluar dengan kode `75`. Ork hanya mengulang bila proses server miliknya juga sudah berhenti, tes menghasilkan `FAIL` dengan penyebab `unknown`, masukan masih utuh dan izin tetap berlaku. Setelah memeriksa ulang file yang disiapkan, Ork memulai server di port dinamis dan memeriksa kembali identitas build. Maksimal satu pengulangan dalam salinan uji yang sama. Jangan memetakan kegagalan asersi ke kode 75. Kegagalan perilaku, batas waktu, pembatalan atau server dengan identitas keliru tidak memicu mekanisme ini.

Setelah tes lulus, Ork menyimpan sidik jari lingkungan dan apakah port dinamis berhasil mengatasi benturan, per proyek dan alat. Pemeriksaan berikutnya dapat langsung memilih port dinamis. Identitas proyek, revisi katalog, program, manifest, lockfile, berkas yang disebut di argumen dan konfigurasi yang diperiksa ikut menentukan kecocokan. Cantumkan konfigurasi lain yang memengaruhi tes di `config`. Perubahan dependensi transitif di luar berkas itu tidak selalu terdeteksi. Catatan ini tidak memberikan izin baru dan tidak menggantikan pemeriksaan prasyarat atau tes.

## Membaca hasil

Jalankan `ork verify status TASK` dengan ID tugas tulis dan `ork timeline PRICE12` dengan ID permintaan. Claudia memakai `verification_status`. Periksa `preflight.scenarios` per alat. Status `measured` berarti sedikitnya satu skenario menghasilkan `PASS` atau `FAIL`. Skenario lain bisa saja gagal disiapkan. `environment` mencatat ketersediaan program, file yang hilang, tindakan, percobaan server dan status pengetahuan proyek (`new`, `matched`, `invalidated`).

| `runs[].baseline_comparison` | Arti pada skenario yang sama |
|---|---|
| `fixed` | Gagal sebelum perubahan dan lulus setelahnya |
| `stable` | Lulus pada kedua pengukuran |
| `regression` | Baru gagal atau muncul nama kasus gagal yang baru |
| `preexisting` | Nama kasus yang gagal sekarang juga gagal sebelumnya. Akar masalah bisa berbeda |
| `unresolved` | Kedua hasil gagal dan nama kasus tidak cukup untuk membedakannya |
| `unmeasured` | Bukti kurang, lingkungan berubah, atau hasil tidak dapat dibandingkan |

Selalu periksa `state` dan `blockers` terbaru. Bahkan `preexisting` tetap menghalangi kelulusan tes wajib. Jika perbaikannya memerlukan perubahan lingkup atau aturan bisnis, Claudia perlu meminta keputusan pengguna. Lihat [contoh langsung di Herdr](evaluasi-otonomi.md#fase-dua-belas-diskon-dan-server-uji).
