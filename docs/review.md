# Meminta review kode otomatis

[Indeks](README.md) · [Perubahan lokal](local-write.md) · [Smart Queue](smart-queue.md) · [Pemulihan](recovery.md)

Saat Claudia membuat tugas tulis baru melalui MCP `create_task` dengan peran `DEV`, `BE` atau `FE`, Ork mengaktifkan review independen jika ada setidaknya tiga slot kosong. Dengan [Lepas otomatis](monitor.md#melepas-sesi-secara-otomatis) aktif, ambangnya dua slot. Penghitungan dilakukan sekali saat membuat tugas. Slot ketiga memberi ruang bagi reviewer berikutnya ketika sesi lama dipertahankan. Ini tidak menjamin ketersediaan slot pada putaran berikutnya.

Contoh pesan untuk proyek dengan alias `api` berikut mengizinkan Claudia memilih cara pemeriksaan.

> Claudia, perbaiki normalisasi spasi di kode.py proyek api sesuai kontrak. Jalankan `python3 -B test_kode.py`. Kerjakan lokal saja.

Untuk mewajibkan reviewer, tambahkan “Gunakan review kode independen”. Jika ingin membatasi pekerja, tambahkan “Tanpa reviewer tambahan”. Claudia dapat memilih `code_review=true` untuk meminta review atau `false` untuk menonaktifkan pemilihan otomatis saat membuat tugas. Jika argumen dihilangkan, Ork memakai aturan kapasitas. Periksa `code_review_enabled` pada hasil tugas tulis. Mengulang pembuatan tugas mempertahankan pilihan awal. Tugas baca, peran lain, tugas lama, pembuatan lewat CLI dan workflow tidak otomatis diikutkan. Kewajiban review yang sudah ada tetap berlaku.

Siapkan dua slot untuk pelaksana dan reviewer. [Smart Queue](smart-queue.md#kapasitas-reviewer) mencadangkan satu slot selama menunggu laporan pelaksana. Dengan batas satu worker, naikkan batas agar reviewer bisa mulai. Sesi yang selesai tetap memakai slot sampai dilepas.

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

[Laporan sementara](verifikasi-tugas.md#bukti-sementara-dan-hasil-akhir) tidak memulai putaran. [Perbandingan semantik](kolaborasi.md#membandingkan-perilaku-tanpa-kunci) dapat menemukan perbedaan meskipun setiap reviewer meluluskan paketnya. Jika dua laporan penulis lulus tes paket tetapi kontraknya berbeda, Ork tetap menjalankan review independen. Bila reviewer mengirim `ISSUES`, ikuti loop otomatis. Jika keduanya lulus dan konflik tetap ada, Claudia dapat [mengembalikan satu laporan](kolaborasi.md#menyelesaikan-konflik-antar-worker) yang belum terikat konsumen. Periksa `rounds` untuk memastikan reviewer baru memeriksa ID laporan pengganti.

Jika laporan dan review kode lulus tetapi [perbandingan eksekusi](tes-gabungan.md#memeriksa-perilaku-lintas-worker) gagal, gunakan perbaikan tahap tes gabungan. Periksa keluaran kasus yang sama setelah revisi sebelum mengonfirmasi.

Untuk [tes end-to-end](e2e.md), reviewer memeriksa `assignment.integration_review.e2e`. Cocokkan operasi, nilai acuan, cakupan, `plan_sha256`, `build_id` dan `outputs_sha256` dengan putaran terbaru. Hasil perintah lokal saja belum cukup.

Reviewer gabungan dapat membaca `assignment.integration_review.generated_scenarios` bila tersedia. Periksa kecocokan masukan dan fungsi dengan tujuan proyek. Untuk OpenAPI, cocokkan `contract` dan `bindings` dengan operasi yang diminta. Periksa `invalid_responses` walaupun `mismatches=0`. [Skenario otomatis](tes-gabungan.md#skenario-otomatis-lintas-bahasa) dapat mengungkap perbedaan setelah semua reviewer lokal lulus.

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
| `ISSUES` | Selama [batas perbaikan](#saat-perbaikan-dijeda) belum tercapai, Ork mengembalikan tugas tulis ke `running`. Pelaksana yang sama membaca `assignment.code_review.findings`, memanggil `ack` untuk revisi baru, memperbaiki file dalam `paths`, menguji ulang lalu mengirim laporan dengan ID baru. Setiap laporan perbaikan yang lulus memulai putaran baru dengan tugas reviewer baru. |
| `BLOCKED` | Periksa `review_report` dan ikuti [pemulihan tugas baca](recovery.md). Jika sesi sudah dilepas dan kendala teratasi, gunakan `ork retry-read ID_REVIEW REVISI`, lalu `ork schedule ID_REVIEW REVISI_BARU`. |
| `PASS` | Reviewer harus menyertakan setidaknya satu cek, semua cek harus lulus dan `gaps` harus kosong. Pelaksana tetap berstatus `review`. Periksa laporan terbaru dan lanjutkan review oleh Claudia. |

Ork menyelesaikan tugas reviewer saat menerima `PASS` atau `ISSUES` yang valid. Status reviewer `done` saja belum berarti hasil pelaksana lulus. Baca `outcome` pada putaran terakhir. Riwayat menyimpan ID percobaan, laporan pelaksana dan reviewer, temuan serta `digest` tiap putaran. Ork memakai kembali salinan yang sama untuk perbaikan. Riwayat tidak menyimpan salinan file lama.

## Saat perbaikan dijeda

Ork memberi dua kesempatan perbaikan awal kepada penulis per tugas. Jika reviewer masih melaporkan `ISSUES` pada putaran ketiga, `paused` menjadi `limit`. Jeda lebih awal terjadi dengan `unchanged` jika dua laporan berturut-turut memiliki sidik isi salinan yang sama dan reviewer kembali menemukan masalah. Mengganti ID laporan tidak mengubah sidik isi. Saat dijeda, tugas penulis tetap `review`. Linimasa mencatat `code_review_paused` dan hasil belum dapat meluluskan dependensi atau review akhir. Jeda ini tidak otomatis membuat pertanyaan Inbox.

Khusus jeda `limit` pada putaran ketiga, periksa `adaptive_available` di `ork code-review status ID_BE` atau MCP `code_review_status`. Satu kesempatan tambahan tersedia jika dua laporan reviewer terakhir pada percobaan penulis yang sama berstatus `ISSUES` tanpa `gaps`, isi salinan berubah dan semua temuan tersisa merupakan bagian dari daftar sebelumnya dengan jumlah lebih sedikit. Ork membandingkan file, nomor baris dan teks temuan tanpa membedakan kapital. Temuan baru, bergeser atau ditulis ulang dapat membuat pemeriksaan ini gagal.

Claudia memeriksa diagnosis dan langkah pembuktian baru. Ia memakai `adaptive_review_fix(task_id, review_report_id, diagnosis, retest)` hanya bila perbaikan berada dalam izin semula. Ork memeriksa ulang laporan, dependensi dan salinan, mencatat `adaptive_repair`, lalu mengirim arahan pada penulis yang sama. Reviewer baru tetap harus lulus. Putaran keempat yang gagal atau jeda `unchanged` tidak memberi kesempatan otomatis lagi. Jalur manual tetap tersedia saat dijeda.

Periksa **Board → Detail tugas → Review kode otomatis → Lihat tugas reviewer**. Jika ada pendekatan baru dalam cakupan semula, kembali ke tugas penulis dan pilih **Izinkan satu perbaikan**. Dari terminal kontrol, gunakan ID laporan reviewer terbaru dari `rounds[-1].review_report_id` pada hasil `status`.

```sh
ork code-review status ID_BE
ork code-review resume ID_BE ID_LAPORAN_REVIEWER
```

Ork memeriksa kembali sesi penulis, dependensi, basis, isi salinan dan laporan. Perintah yang berhasil mengembalikan tugas ke `running` tanpa menambah izin file. Setiap laporan perbaikan yang lulus tetap diperiksa reviewer baru. Satu izin tidak mengatur ulang jatah otomatis. Jika sesi penulis berhenti saat jeda, tugas menjadi `blocked`. Periksa temuan dan gunakan [serah terima](serah-terima.md) untuk melanjutkan. Jika data berubah, baca status terbaru sebelum mengambil tindakan. Untuk keputusan produk atau perubahan cakupan, gunakan [Inbox](kolaborasi.md#keputusan-pengguna-di-inbox).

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
