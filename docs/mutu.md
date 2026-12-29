# Aturan arsitektur, mutu dan kapasitas lokal

[Indeks](README.md) · [Monitor](monitor.md) · [Linimasa](kolaborasi.md#linimasa-permintaan) · [Model](model.md)

## Meninjau aturan Python

Buat `aturan.json` di luar proyek. Contoh ini melarang impor `infra` dari folder `domain/`, memeriksa penonaktifan lint dan menampilkan kandidat duplikasi. Ganti `ADR-1` dengan rujukan keputusan tim. Untuk proyek yang sudah memiliki aturan, sertakan juga seluruh aturan yang perlu dipertahankan. Perintah `rules` mengganti daftar aturan proyek untuk rencana baru.

```json
[
  {
    "id": "design",
    "kind": "architecture",
    "expected": "Tanpa impor lintas lapisan atau penonaktifan lint baru",
    "reason": "Perubahan kode Python",
    "required": true,
    "paths": ["*.py"],
    "rules": [
      {"id": "layers", "kind": "import", "scope": "domain/", "forbidden": "infra", "required": true, "source": "ADR-1"},
      {"id": "lint", "kind": "lint", "required": true},
      {"id": "helpers", "kind": "duplicate"}
    ]
  }
]
```

Setelah meninjau isi file, jalankan dari terminal kontrol untuk alias contoh `api`.

```sh
ork verify rules api aturan.json
ork verify preview api --job BE --path domain/orders.py
```

Periksa keberadaan `design` sebelum membuat tugas tulis. Setelah worker menerima dan mengakui tugas, ganti `ID_TUGAS` dengan ID dari Board.

```sh
ork verify run ID_TUGAS design
ork verify status ID_TUGAS
```

Ork membandingkan sumber dasar dan salinan uji tanpa mengimpor modul proyek atau mengubah kode. Setiap temuan di `findings` memuat aturan, rujukan, file, baris, subjek dan saran. `change=existing` menandai temuan lama meski barisnya bergeser. Impor yang sama dua kali dihitung dua kali. Temuan baru dengan `severity=error` menghasilkan `FAIL` dan kode keluar 2. Review tertahan bila skenario itu wajib. Aturan di dalam skenario bersifat opsional kecuali diberi `required=true`.

- `scope` membatasi awalan jalur relatif. Gunakan garis miring penutup untuk folder. Tanpa awalan, cakupannya seluruh proyek.
- `import` memeriksa nama modul dan submodul statis termasuk impor relatif menurut jalur file. Impor dinamis tidak tercakup.
- `lint` memeriksa komentar seperti `# noqa`, `# type: ignore` dan `# pylint: disable`. Perubahan baris yang memuat penonaktifan perlu ditinjau lagi.
- `duplicate` hanya menandai kandidat. Ork membandingkan struktur fungsi dengan minimal dua pernyataan, mengabaikan nama fungsi dan docstring. Perbedaan argumen, konstanta atau operasi dipertahankan. Aturan ini tidak bisa diwajibkan dan tidak menggabungkan fungsi.
- Tambahkan misalnya `"exceptions": [{"path": "domain/legacy.py", "subject": "infra.auth", "reason": "Adaptor lama sampai migrasi selesai"}]` pada aturan impor. Pengecualian berlaku untuk pasangan file dan subjek tersebut pada aturan itu. Temuan beserta alasan tetap tampil.
- Pemindaian mencakup `.py` UTF-8 di luar `.git`, `.venv`, `__pycache__` dan `node_modules`. Batas per versi 2 MB per file, 50 MB total dan 5.000 temuan. Kesalahan baca atau sintaks, batas terlampaui atau tidak ada berkas yang cocok untuk aturan wajib di kedua versi menghasilkan `ERROR`.

## Membaca hasil tugas

```sh
ork quality report
ork quality report --project api --since 2026-12-01 --until 2027-01-01 --compare-at 2026-12-15
```

Claudia dapat memakai MCP `quality_report` dengan parameter opsional `project`, `since`, `until` dan `compare_at`. Laporan membaca catatan lokal tanpa menyegarkan pemakaian, menyinkronkan Inbox atau menjalankan tes.

Periode memilih tugas menurut event `queued` pertama, dari awal inklusif hingga akhir eksklusif. Tanggal ISO 8601 tanpa zona memakai UTC. Ork membaca seluruh riwayat tugas tersebut sampai `cohort.as_of`. Tugas tanpa tanggal pembuatan dikecualikan dan dihitung di `missing_creation`. `groups` memisahkan proyek, pekerjaan, mode baca atau tulis, peran dan kombinasi versi alat terpakai. Skenario bawaan memakai penanda `@plan-` untuk versi aturan. Pergantian worker mempertahankan satu ID tugas.

| Kolom | Cara membaca |
|---|---|
| `tasks`, `requests` | Jumlah ID tugas berbeda dan daftar permintaan. Buka `ork timeline ID_PERMINTAAN` untuk memeriksa urutan kejadian. |
| `first_pass` | `rate = passed / measured`. Semua hasil pertama skenario otomatis wajib harus lulus untuk isi, percobaan, arahan dan rencana yang sama. Kegagalan terukur ikut penyebut. Tanpa cek otomatis wajib atau masih menunggu hasil tanpa kegagalan, tugas masuk `missing`. Hasil manual tidak menggantikan tes otomatis. |
| `repairs` | Putaran perbaikan tugas tunggal, temuan reviewer yang dikembalikan ke penulis dan perbaikan gabungan yang tercatat pada tugas pengganti. |
| `queue_ms`, `verification_ms` | Dari antre pertama sampai reservasi pertama termasuk penundaan manual, serta total durasi tes otomatis satu tugas termasuk pengulangan. Event antrean memiliki resolusi detik. Durasi yang belum lengkap dikecualikan. |
| `tokens` | Jumlah token terukur untuk semua sesi tugas bila sampel lengkap. `sessions_without_latest_usage` menghitung sesi tanpa pengukuran terbaru. `recorded_tokens_including_partial` juga mencakup nilai terakhir yang masih tersedia. |
| `models`, `reopened` | Model yang diminta dan yang teramati menurut bukti sesi. Daftar ID tugas dengan hasil lulus yang kemudian menerima temuan reviewer atau dikembalikan lewat revisi workflow. |

Untuk setiap besaran, `sum` dan `mean` memakai `measured` tugas dengan nilai tersedia. `missing` menunjukkan jumlah yang dikecualikan. Tanpa pengukuran nilainya `null`. Bandingkan dengan `lifetime_budgets` untuk [anggaran kumulatif](monitor.md#anggaran-token) terkait. Anggaran permintaan dapat mencakup proyek lain dan periode di luar filter.

`--compare-at` membagi tugas menurut tanggal adopsi yang kamu masukkan. `comparisons` hanya memasangkan pekerjaan pada proyek, peran, mode tugas, skenario, jenis tes dan cara eksekusi yang sama di kedua periode. Periksa `tool_versions`, ukuran sampel, beban dan data yang hilang sebelum menilai manfaat. Hasil ini deskriptif. Verifikasi kelayakan penerapan tetap memakai bukti terkini di `ork verify status`.

## Meninjau usulan alat

`patterns` mengelompokkan eksekusi otomatis selesai menurut proyek, fitur, skenario, jenis cek, penyebab atau hasil serta simulasi atau eksekusi langsung. Bila ID fitur kosong, Ork memakai ID skenario. Lima percobaan dalam satu tugas memberi `runs=5`, `tasks=1`, `repeat_runs=4`, tanpa usulan. `duration_ms` memakai jumlah eksekusi terukur. Contoh hanya memuat ID, waktu dan hasil tanpa log atau argumen.

Jika ada sedikitnya dua tugas berbeda, periksa kebutuhan, alat yang dapat dipakai ulang, perubahan minimum dan cara mengukurnya di `proposal`. Pilih salah satu perintah berikut dengan ID usulan.

```sh
ork quality decide ID_USULAN review
ork quality decide ID_USULAN reject
```

Keputusan tersimpan untuk pola itu dan terlihat di laporan berikutnya. Keputusan tidak membuat tugas, mengubah kebijakan atau menjalankan alat.

## Membandingkan kapasitas lokal

```sh
ork quality capacity --workers 2 1 4
ork quality capacity --workers 2 4 --workload beban.json
```

Angka pertama menjadi batas acuan. Simulasi menerima 2–32 pilihan berbeda dalam rentang 1–32 worker. Contoh `beban.json` berikut memakai milidetik.

```json
[
  {"id":"api","work_ms":4000,"review_ms":3000,"decision_ms":2000},
  {"id":"docs","work_ms":2000,"review_ms":1000},
  {"id":"ui","depends_on":["api"],"work_ms":3000,"review_ms":2000},
  {"id":"qa","depends_on":["ui","docs"],"work_ms":2000,"review_ms":1000}
]
```

Tanpa file, contoh di atas dipakai. Gunakan 1–500 tugas, ID unik, waktu kerja positif dan tiap durasi maksimal satu hari. Semua tugas masuk bersama. Simulasi mengikuti waktu siap lalu urutan masukan. Slot diasumsikan dilepas segera setelah review dan tetap ditempati saat menunggu keputusan. Model ini tidak mereproduksi prioritas dan reservasi khusus Smart Queue. Durasi tunggu dijumlahkan lintas tugas sehingga bisa melampaui waktu selesai.

| Slot | Selesai | Dependensi | Slot penuh | Reviewer | Pengguna |
|---|---:|---:|---:|---:|---:|
| 1 | 20 dtk | 26 dtk | 12 dtk | 7 dtk | 2 dtk |
| 2 | 17 dtk | 23 dtk | 0 dtk | 7 dtk | 2 dtk |
| 4 | 17 dtk | 23 dtk | 0 dtk | 7 dtk | 2 dtk |

**Keputusan untuk contoh ini — pertahankan kapasitas lokal.** Dua slot sudah cukup. Tambahan dua slot tidak mempercepat alur. Hanya jika waktu menunggu slot melebihi separuh seluruh waktu tunggu acuan dan lebih banyak slot mempercepat simulasi, Ork menyarankan uji lokal (`trial_local`). Perintah ini tidak mengubah pengaturan atau mengirim pekerjaan ke luar mesin. Biaya dan kegagalan aktual tidak dapat ditentukan dari simulasi. Eksekusi jarak jauh belum tersedia.

### Mengulang eksperimen

Dari root Ork jalankan `python3 -B -m tests.local_capacity` untuk mengukur empat tahap yang sama dengan waktu kerja dan penantian buatan dipercepat 100 kali. [Eksperimen](../tests/local_capacity.py) menggunakan SQLite, folder, reservasi, pemeriksaan arsitektur dan review lokal sungguhan di direktori sementara. Pelaku dan interaksi pengguna disimulasikan, tanpa proses Codex atau biaya layanan eksternal. Batas empat thread, waktu tunggu hasil 15 detik per tahap. Pada satu pengujian lokal, 1, 2 dan 4 slot menyelesaikan empat tugas dalam 321, 284 dan 293 ms, masing-masing tanpa kegagalan. Untuk dua slot, penantian kumulatif mencakup 370 ms dependensi, 110 ms review, 31 ms pengguna serta 1 ms antre dan peluncuran. Durasi berubah menurut mesin.

Untuk memeriksa variasi, lima putaran lokal memakai urutan 1, 2 lalu 4 slot dalam setiap putaran. Semua 60 tugas contoh selesai tanpa kegagalan. Mesin memiliki 10 inti logis dan juga menjalankan pemeriksaan lain. Hasil dalam milidetik berikut mencakup biaya persiapan dan penantian buatan pada contoh.

| Slot | Lima waktu selesai | Median |
|---|---|---:|
| 1 | 334, 327, 336, 327, 318 | 327 |
| 2 | 288, 292, 290, 271, 284 | 288 |
| 4 | 288, 284, 285, 285, 311 | 285 |

Rentang dua dan empat slot bertumpang tindih. Selisih median 3 ms belum membuktikan manfaat empat slot pada proyek nyata. Batas lokal pengguna tidak diubah. Untuk mengulang percobaan, jalankan dari root proyek.

```sh
python3 -B - <<'PYTHON'
from tests.local_capacity import trial
for _ in range(5):
    for limit in (1, 2, 4):
        result = trial(limit)
        assert result["passed"] == 4 and result["failures"] == 0
        print(limit, result)
PYTHON
```

Jalankan `python3 -B -m unittest tests.test_quality -v` untuk [regresi mutu dan kapasitas](../tests/test_quality.py). Uji dua worker Git memakai salinan dan artefak terpisah. Satu hasil sengaja gagal, satu lulus. Isi berubah membuat hasil sebelumnya usang. Koneksi Herdr putus saat pembatalan disimulasikan. Pengiriman ulang tidak membuat tugas atau sesi ganda.
