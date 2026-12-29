# Meminta review kode otomatis

[Indeks](README.md) · [Perubahan lokal](local-write.md) · [Smart Queue](smart-queue.md) · [Pemulihan](recovery.md)

Aktifkan review independen untuk setiap tugas tulis yang ingin kamu periksa. Tugas lain mengikuti alur biasa. Siapkan dua slot untuk pelaksana dan reviewer. [Smart Queue](smart-queue.md#kapasitas-reviewer) mencadangkan satu slot selama menunggu laporan pelaksana. Dengan batas satu worker, naikkan batas agar reviewer bisa mulai. Sesi yang selesai tetap memakai slot sampai dilepas.

Reviewer dapat membaca [riwayat verifikasi](verifikasi-tugas.md#menguji-dan-membaca-hasil) penulis dengan `verification_status` dan mengulang skenario yang diizinkan lewat `run_scenario`. Jika tes ulang gagal, reviewer tetap bisa membaca `assignment`, mencoba lagi atau melaporkan `ISSUES` dengan file, baris dan temuan. Hasil otomatis wajib tetap diperiksa saat mengirim `PASS` dan saat review akhir. Setelah temuan mengubah arahan atau isi, ulangi tes sebelum mengirim laporan lulus.

## Aktifkan sebelum laporan pertama

Di **Board → Detail tugas**, pilih **Aktifkan review kode** sebelum laporan pertama. Pada kartu **Review kode otomatis**, lihat putaran terkini dan pilih **Lihat tugas reviewer** untuk membuka detailnya. Kamu juga dapat meminta Claudia mengaktifkannya sebelum penjadwalan lewat MCP `enable_code_review` dan memeriksa hasil dengan `code_review_status`.

Untuk terminal kontrol, ikuti langkah berikut.

1. Buat tugas tulis. Contoh ini memakai alias Git `api` dan file `states.json`.

   ```sh
   ork queue R1 api be 'Tambahkan status cancelled dan uji JSON' --job BE --path states.json
   ```

2. Ganti `ID_BE` dan `REVISI` dengan `id` dan `revision` dari hasil perintah. Aktifkan review sebelum menjadwalkan tugas.

   ```sh
   ork code-review enable ID_BE REVISI
   ork schedule ID_BE REVISI
   ```

   Hasil `enable` memuat `enabled=true` dan `rounds=[]`. Perintah ini mempertahankan revisi, cakupan file dan jadwal yang sudah ada. Pengulangan tidak membuat reviewer tambahan. Jika tugas sudah berjalan, gunakan revisi terkini dari `ork status` sebelum pelaksana melapor.

3. Pantau pelaksana dan reviewer dari terminal kontrol.

   ```sh
   ork code-review status ID_BE
   ork status
   ```

   Setelah pelaksana mengirim `PASS` dengan semua cek lulus dan daftar perubahan sesuai, Ork menjadwalkan satu tugas baca `REVIEW` dengan prioritas 50. Lihat `rounds[].review_task_id` dan `review_state`. Gunakan ID pelaksana untuk melihat seluruh riwayat.

## Periksa hasil tiap putaran

Reviewer bekerja di salinan pelaksana dengan `mode=read` dan `paths=[]`. Di `assignment.code_review`, periksa `checkout`, `base_sha`, `changed_files`, `report` dan `previous_findings`. Cocokkan perubahan dengan tugas dan jalankan pemeriksaan terpisah. Simpan keluaran tes di luar salinan. Mode baca adalah instruksi kerja. Codex tetap memiliki Full Access.

Untuk laporan reviewer, isi `changed_files=[]`. Masukkan nama dan hasil pemeriksaan ke `checks`. Gunakan `ISSUES` untuk temuan yang perlu diperbaiki. Setiap entri `evidence` harus menunjuk baris yang ada di file yang berubah. Untuk file yang dihapus, gunakan nomor baris sebelum penghapusan. Ork mencocokkannya dengan blob Git atau sumber folder pada basis yang diverifikasi. Nomor baris dimulai dari satu. Contoh ini menunjuk baris keempat.

```json
[
  {"path": "states.json", "line": 4, "finding": "Status canceled harus ditulis cancelled sesuai kontrak API."}
]
```

| Hasil reviewer | Tindakan |
| --- | --- |
| `ISSUES` | Ork mengembalikan tugas tulis ke `running`. Pelaksana yang sama membaca `assignment.code_review.findings`, memanggil `ack` untuk revisi baru, memperbaiki file dalam `paths`, menguji ulang lalu mengirim laporan dengan ID baru. Setiap laporan perbaikan yang lulus memulai putaran baru dengan tugas reviewer baru. |
| `BLOCKED` | Periksa `review_report` dan ikuti [pemulihan tugas baca](recovery.md). Jika sesi sudah dilepas dan kendala teratasi, gunakan `ork retry-read ID_REVIEW REVISI`, lalu `ork schedule ID_REVIEW REVISI_BARU`. |
| `PASS` | Reviewer harus menyertakan setidaknya satu cek dan semua cek harus lulus. Pelaksana tetap berstatus `review`. Periksa laporan terbaru dan lanjutkan review oleh Claudia. |

Ork menyelesaikan tugas reviewer saat menerima `PASS` atau `ISSUES` yang valid. Status reviewer `done` saja belum berarti hasil pelaksana lulus. Baca `outcome` pada putaran terakhir. Riwayat menyimpan ID percobaan, laporan pelaksana dan reviewer, temuan serta `digest` tiap putaran. Ork memakai kembali salinan yang sama untuk perbaikan. Riwayat tidak menyimpan salinan file lama.

## Selesaikan review pelaksana

Gunakan `report_id` pelaksana dari putaran terakhir. Ork memeriksa ulang basis, daftar file, izin file dan isi perubahan terhadap laporan dan `digest` yang direkam saat pengiriman. Jika isi berubah, periksa penyebabnya dan pertahankan bukti sebelum memulihkan hasil yang diperiksa.

- Jika tugas lain menunggu hasil atau slot, ikuti [review dependensi](smart-queue.md). Perintah `ork review-dependency ID_BE ID_LAPORAN_BE 'Kontrak dan tes diperiksa'` memerlukan putaran terakhir yang lulus.
- Untuk beberapa tugas tulis dalam satu permintaan, jalankan dan [catat tes gabungan](local-write.md#terminal-kontrol-opsional) setelah semua hasil siap. Review kode tidak mencatat kelulusan tes gabungan.
- Jika semua pemeriksaan lulus, Claudia bisa menyelesaikan tugas tulis. Perintah terminal yang setara adalah `ork review ID_BE ID_LAPORAN_BE 'Perubahan dan tes diperiksa'`.

## Jika reviewer masih menunggu

- Jika slot penuh, periksa `ork limits`. Lepas sesi lain yang sudah selesai jika tidak diperlukan. Bila batasnya satu, pengguna perlu menyediakan slot kedua untuk reviewer. Pertahankan sesi pelaksana untuk menerima temuan.
- Jika `review_state=queued` dan ada slot, periksa `auto_dispatch` serta `queue_error` pada tugas reviewer di `ork status`. Ikuti [pemulihan Smart Queue](smart-queue.md#jika-tugas-tetap-antre). Jika peluncuran belum terkonfirmasi dan `review_attempt_id` terisi, periksa `ork recover --preview` sebelum bertindak.
- Jika sesi pelaksana berakhir sebelum temuan diterima, tugas tulis menjadi `blocked`. Baca riwayat dan periksa salinan lama sebelum [menyerahkan perbaikan kepada worker pengganti](serah-terima.md). Temuan tetap terikat pada putaran sebelumnya. Hasil perbaikan harus melalui review independen lagi.

## Uji alur secara lokal

Jalankan `python3 -B -m unittest -v tests.test_reviews` dari root Ork. Tes memakai Git worktree, salinan folder dan basis data SQLite sementara. Peluncuran worker disimulasikan. Tes ini tidak membuka sesi Herdr.
