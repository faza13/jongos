# Menyusun dan menjalankan workflow

[Indeks](README.md) · [Smart Queue](smart-queue.md) · [Izin per file](local-write.md) · [Pemulihan](recovery.md)

Gunakan terminal kontrol terpisah. Contoh ini memakai alias `api` dan `ui`. Gunakan proyek tepercaya karena worker Codex berjalan dengan Full Access.

## Membuat alur dari Board

1. Buka **Board → Alur kerja dan templat**. Isi ID permintaan baru, misalnya `R1`, lalu pilih templat. Periksa proyek awal yang ditampilkan.
2. Pilih **Edit** pada setiap tahap. Tentukan alias, pekerjaan worker, instruksi, dependensi, file dan prioritas. Pisahkan ID tahap atau jalur file dengan koma. Jika nama file mengandung koma, pakai larik JSON di kolom file, misalnya `["a,b.txt"]`. Kosongkan file untuk tugas baca. Klik **Simpan tahap**. Gunakan **Tambah tahap** jika perlu. Lepas dependensi dari tahap lain sebelum memilih **Hapus**.
3. Klik **Pratinjau** dan periksa urutan, cabang paralel serta cakupan tulis. Garis aksen di sisi kiri kartu tahap menandai status aktif atau penghambat, dengan daftar penghambat dikelompokkan terpisah di bawah rincian tahap. Pilih **Edit draf** untuk memperbaiki atau **Buat tugas** untuk menyimpan alur dan menyiapkan salinan. Worker masih menunggu.
4. Jika perlu, [aktifkan review kode](review.md) pada tugas tulis. Buka lagi alur dari **Alur tersimpan**. Klik **Jadwalkan tahap baru** untuk menjalankan tahap yang siap. Pilih **Segarkan alur** bila status atau revisi berubah. Gunakan perintah `revise` di bagian 4 untuk mengembalikan tahap.

![Pratinjau cabang BE dan FE di kiri dan contoh diff di kanan](workflow.png)

Tangkapan layar Herdr memakai data simulasi. Panel kiri menunjukkan urutan kerja. Panel kanan menunjukkan [diff](diff.md) dari contoh tugas terpisah.

Untuk [verifikasi per tugas](verifikasi-tugas.md), isi **ID skenario opsional** saat mengedit tahap. Pisahkan ID dengan koma. Kolom kosong memilih semua yang cocok. Ketik `[]` untuk memilih hanya kriteria wajib. Di JSON, gunakan `"scenarios": []`. Pratinjau menampilkan versi, alasan, harapan dan kriteria yang dikecualikan. Panel menyertakan `plan_hash` saat membuat tugas. Untuk CLI, salin `verification.hash` ke `plan_hash` pada tahap penulis agar perubahan sesudah pratinjau ditolak.

Untuk QA sebelum review, isi **Tahap penulis untuk QA terpisah** dengan ID tahap tulis dalam proyek yang sama. Kolom JSON-nya `qa_for`. Pilih pekerjaan `QA` tanpa file tulis dan hanya satu dependensi langsung pada penulis. Siapkan sedikitnya dua slot dan [ikuti urutan penulis dan QA](verifikasi-tugas.md#menggunakan-worker-qa-terpisah). Tahap QA biasa pada contoh di bawah tetap menunggu review dependensi.

## 1. Pilih templat dan edit draf

Simpan draf di luar proyek sumber agar repo Git tetap bersih.

```sh
ork project list
ork workflow templates
ork workflow template feature R1 api > R1.json
```

Perintah `template NAMA REQUEST_ID PROYEK` mencetak satu draf JSON. Semua tahap awal memakai alias yang sama dan hanya membaca. Pilih templat sesuai kebutuhan.

| Nama | Urutan tahap |
|---|---|
| `bugfix` | Reproduksi, perbaikan, uji regresi |
| `feature` | BE dan FE paralel, QA, review, dokumentasi |
| `mr-review` | Pemeriksaan perubahan MR dan tes secara paralel, lalu rangkuman |
| `rca` | Kronologi, analisis penyebab, laporan |
| `ui-audit` | Tampilan dan aksesibilitas secara paralel, lalu laporan |

Edit `R1.json`. Tentukan proyek dan pekerjaan worker lewat `project` dan `job`. Sesuaikan instruksi di `brief`. Sebagai contoh, gunakan draf berikut jika kedua proyek memakai `states.json` dan panduan ada di proyek `api`.

```json
{
  "request_id": "R1",
  "stages": [
    {"id":"be","project":"api","job":"BE","brief":"Tambahkan status cancelled pada API dan uji JSON.","depends_on":[],"paths":["states.json"],"priority":80},
    {"id":"fe","project":"ui","job":"FE","brief":"Tambahkan status cancelled pada UI dan uji JSON.","depends_on":[],"paths":["states.json"],"priority":80},
    {"id":"qa","project":"api","job":"QA","brief":"Periksa status cancelled pada kedua salinan.","depends_on":["be","fe"]},
    {"id":"review","project":"api","job":"REVIEW","brief":"Periksa perubahan status dan bukti uji.","depends_on":["qa","be","fe"]},
    {"id":"docs","project":"api","job":"DOCS","brief":"Dokumentasikan status cancelled.","depends_on":["review"],"paths":["guide.md"]}
  ]
}
```

- Gunakan `request_id` baru untuk setiap workflow. Beri setiap tahap `id` unik dalam permintaan itu.
- Isi `depends_on` dengan ID tahap langsung. Gunakan `[]` untuk tahap awal. Urutan baris boleh berbeda dari urutan eksekusi.
- Pilih [profil worker](pstack.md#profil-worker) saat mengedit tahap atau tambahkan `"profile":"go@1"` pada JSON. Periksa revisinya dengan `ork profile list`. Jika profil berubah sebelum **Buat tugas**, pilih revisi baru dan ulangi pratinjau. Revisi tugas yang sudah dibuat mempertahankan profil semula.
- Tambahkan `paths` hanya jika worker perlu mengubah file. Cantumkan setiap nama file relatif secara tepat. Ork menolak daftar kosong, direktori, glob, symlink, `..` dan metadata Git. Tanpa `paths`, tahap memakai mode `read`.
- Jika perlu, atur `priority` dengan bilangan bulat 0 sampai 100. Nilai awal 50. Angka lebih besar mendapat giliran lebih dahulu saat prasyarat siap.
- Hanya dependensi langsung yang bisa memberikan referensi salinan hasil tulis melalui `dependency_results`. Karena itu, `review` juga merujuk `be` dan `fe`. Laporan tugas baca tidak otomatis masuk ke instruksi worker berikutnya.

## 2. Periksa urutan dan buat tugas

```sh
ork workflow preview R1.json
```

Periksa `levels`. Untuk contoh ini hasilnya `[["be","fe"],["qa"],["review"],["docs"]]`. Tahap dalam satu tingkat bisa berjalan paralel jika tersedia slot. Setiap tahap mengikuti dependensinya sendiri. Lihat `level` mulai dari 1, `depends_on`, `blocked_by` dan alasan di `blockers`. Pratinjau tidak membuat tugas, salinan atau jadwal.

Perbaiki alias yang belum terdaftar, ID yang berulang, dependensi yang hilang atau siklus. Periksa kembali `mode` dan `paths` sebelum membuat tugas. **Saat `create`, Ork menyiapkan salinan dan izin tulis otomatis untuk semua tahap yang memiliki `paths`.**

```sh
ork workflow create R1.json
ork workflow status R1
```

Kedua perintah menampilkan ID tugas di `task_id`, ID tugas prasyarat di `depends`, serta `state=queued` dan `auto_dispatch=false` untuk tugas baru. `preview` dan `create` juga membaca JSON dari stdin jika nama file dihilangkan atau diisi `-`.

Ulangi `create` dengan draf yang sama bila respons hilang. Ork memakai kembali tugas yang tersimpan, termasuk hasil revisi. Untuk mengubah draf setelah pembuatan, gunakan `request_id` baru. Jika persiapan salah satu tahap gagal, seluruh tugas baru, izin dan event workflow tetap belum terbit. Saat revisi atau perbaikan tes gabungan gagal, tugas lama tetap berlaku.

Ork mencatat lokasi persiapan lalu menyiapkan semua salinan tanpa menahan kunci tulis SQLite. Sebelum menyimpan seluruh graf dalam satu transaksi, Ork memeriksa kembali proyek, basis, konflik dan syarat tahap. Jika proses terputus, jalankan [`ork cleanup --preview`](cleanup.md) untuk melihat salinan berstatus `preparing`. Perbaiki penyebab kegagalan lalu ulangi perintah semula. Salinan yang masih cocok dan bersih bisa dipakai lagi. Bila salinan berubah atau tidak lengkap, Ork berhenti dan mempertahankan isinya.

## 3. Mulai dan periksa hasil

```sh
ork workflow start R1
ork workflow status R1
```

`start` menjadwalkan tugas baru melalui Smart Queue bersama. Dengan dua slot tersedia, BE dan FE dapat masuk `starting`. QA masih `queued` dengan `auto_dispatch=true` dan `blocked_by=["be","fe"]`. Periksa `state`, `summary`, `attempt_id`, `report_id` dan `outcome` setiap tahap.

1. Baca laporan dan periksa perubahan serta tes BE dan FE. Jika lulus, jalankan `ork review-dependency ID_TUGAS ID_LAPORAN 'Perubahan dan tes diperiksa'` untuk masing-masing tugas tulis. Ganti ID sesuai keluaran `status`.
2. Pastikan `dependency_reviewed=true`. Hasil tetap berstatus `review`. QA bisa mulai saat kedua hasil siap dan tersedia slot. Sesi siaga tetap memakai slot sampai dilepas. Ikuti [cara melepas sesi](smart-queue.md).
3. Setelah memeriksa laporan QA yang lulus, jalankan `ork review ID_QA LAPORAN_QA 'Bukti QA sesuai'`. Worker `REVIEW` mulai saat ada slot. Ia menjalankan tugas baca biasa. Jika perlu perbaikan, kembalikan tahap terkait sebelum menyelesaikan review.
4. Setelah laporan reviewer lulus dan kamu memeriksanya, jalankan `ork review ID_REVIEW LAPORAN_REVIEW 'Hasil diperiksa'`. Tahap dokumentasi kini bisa mulai.
5. Setelah semua laporan tulis siap, tunggu [agen pelaksana tes gabungan](tes-gabungan.md#agen-pelaksana-tes-gabungan). Tugas pelaksana tidak masuk tahap perbaikan. Jika delegasi aktif, Claudia memeriksa laporan reviewer sebelum mengonfirmasi. Untuk perubahan Git, sesudah tes katalog dan reviewer wajib lulus, Claudia [melanjutkan ke review akhir dan PR atau MR](tes-gabungan.md#dari-tes-gabungan-ke-pr). Untuk folder biasa tanpa delegasi atau rencana manual, pilih **Board → Tes gabungan siap dikonfirmasi → Konfirmasi hasil ini**. Claudia dapat menyelesaikan review. Pastikan semua tahap aktif mencapai `done`. Perubahan tetap di salinan kerja. Tinjau dan [terapkan bersama](diff.md) hasil BE dan dokumentasi pada alias `api`. Tinjau hasil FE pada alias `ui` secara terpisah.

## 4. Kembalikan tahap untuk revisi

Jika [review kode otomatis](review.md) aktif, tunggu sampai tugas reviewer independen berakhir. Selama hasilnya belum tersedia, `blockers` menampilkan ID dan status reviewer. Tugas pengganti tetap memerlukan review kode. Reviewer otomatis memeriksa setiap hasil pelaksana. Tahap `review` dalam templat adalah tugas baca tersendiri untuk menilai hasil lintas tahap.

Misalnya reviewer menemukan masalah pada BE. Ambil `task_id` dan `revision` dari tahap `be` di `ork workflow status R1`. Ganti `ID_BE` dan `REVISI_BE` dengan nilai tersebut.

```sh
ork workflow revise R1 be ID_BE REVISI_BE 'Samakan ejaan cancelled dengan kontrak UI'
ork workflow status R1
ork workflow start R1
```

Target harus berstatus `review` atau `blocked`. Tunggu laporan tahap turunan yang masih berjalan. Ork menolak penggantian jika turunannya dibatalkan, gagal, atau berupa tugas tulis yang sudah selesai.

- Ork membuat tugas manual baru untuk BE, QA, review dan dokumentasi. Tugas FE tetap dipakai. Periksa pemetaan ID lama di `returns[].replaced` sebelum menjalankan `start`.
- Tugas tulis pengganti memakai daftar file yang sama dan salinan baru dari basis saat ini. Instruksi BE memuat alasan revisi dan lokasi salinan lama untuk dibaca. Perubahan lama tidak disalin otomatis.
- Ork mempertahankan laporan, salinan, sesi lama dan riwayat tugas baca yang sudah selesai. Tugas lama yang diganti dan belum selesai menjadi `cancelled`. Lepaskan sesi siaga sesuai kebutuhan.
- Ulangi `revise` dengan argumen identik jika respons hilang. Ork mengembalikan status terkini. Untuk revisi berikutnya, gunakan ID dan revisi tugas terbaru.

Setelah revisi, periksa hasil BE baru sebelum QA dan reviewer menguji ulang. Gunakan ID terbaru untuk semua pemeriksaan dan tes gabungan.

Jika Claudia menambahkan skrip tes sesudah workflow dibuat, [perbaikan otomatis berikutnya](tes-gabungan.md#mengizinkan-perbaikan-terbatas) menyertakan tugas tambahan dalam pemetaan tahap. Ork memakai ID tugas tambahan sebagai ID tahap, memetakan dependensi ke nama tahap yang sudah ada dan mempertahankan riwayat revisi. Periksa `tasks[].stage` lewat `ork integration status R1`.

## Jika antrean terputus

Ulangi `ork workflow start R1` untuk melanjutkan penjadwalan. Perintah ini mempertahankan percobaan lama, jeda manual dan `queue_error`. Jika ada `attempt_id` tanpa konfirmasi peluncuran, mulai dengan `ork recover --preview`. Jangan meluncurkan ulang worker yang sama. Untuk tugas yang dijeda atau memiliki `queue_error`, ikuti [panduan Smart Queue](smart-queue.md#jika-tugas-tetap-antre).

[Uji CLI](../tests/test_workflow.py) memakai SQLite dan folder sementara. Peluncuran worker serta laporan disimulasikan. Jalankan `python3 -B -m unittest -v tests.test_workflow` dari root proyek.

## Memeriksa konflik file

Di **Board → Alur kerja dan templat → Pratinjau** atau `ork workflow preview R1.json`, periksa `conflicts`. Misalnya, jika tahap `be` dan `docs` pada proyek yang sama menulis `schema.json`, pratinjau menyebut kedua tahap dan file itu. Pilih **Edit draf** dan tetapkan satu penulis. Ork juga memeriksa perbedaan huruf besar, jalur induk dan anak, serta penulis yang sedang berjalan. Pembuatan tugas menunggu konflik selesai.

Untuk tugas manual, periksa `ork status` atau **Board → Detail tugas**. Peringatan juga mencakup antrean dan hasil yang menunggu review. Saat reservasi, Ork menolak benturan dengan penulis yang masih bekerja, tahap yang masih bisa dibuka kembali oleh reviewer otomatis dan laporan tulis lulus dalam permintaan yang sama. Jika Smart Queue menjeda tugas, periksa kembali cakupan sebelum menjadwalkannya. Pemeriksaan diff gabungan tetap berlaku.

## Merencanakan pekerjaan dengan Claudia

Kirim satu permintaan di tab Claudia. Contoh berikut memakai dua alias terdaftar.

> Buat draf R2 untuk menambahkan status cancelled di states.json pada api dan ui. Bagi pekerjaan BE dan FE, lalu periksa kesesuaian hasil lewat QA. Sertakan rencana tes dan kebutuhan slot. Tunggu saya meninjau draf.

Claudia memilih proyek dan peran worker sesuai permintaan, menyusun tahapan serta dependensinya, lalu memanggil `plan_workflow`. Ork memeriksa alias, jalur file, urutan dan konflik. Draf belum membuat tugas, izin, salinan atau jadwal.

1. Buka **Board → Alur kerja dan templat → Draf Claudia → R2**. Periksa instruksi dan file tiap tahap. Edit **Rencana tes** dan tahapan sesuai kebutuhan.
2. Klik **Pratinjau**. Dua tahap paralel yang diikuti QA menghasilkan `slot_estimate.by_level=[2,1]` dan `peak=2`. Ini perkiraan jumlah worker per tingkat. Sesi yang dipertahankan dan reviewer tambahan juga memerlukan slot. Perintah tes tetap ditentukan pengguna saat [menjalankan tes gabungan](tes-gabungan.md).
3. Pilih **Edit draf** bila masih ada perubahan. **Buat tugas** menyimpan draf yang sedang ditinjau sebagai workflow. Gunakan **Jadwalkan tahap baru** saat siap.

Di terminal kontrol, jalankan `ork workflow plan R2 > R2.json` di luar proyek sumber sebelum membuat tugas. Edit `test_plan` dan `stages` di file itu. Pertahankan `plan_revision`. Bila Claudia memperbarui draf selama penyuntingan, pembuatan tugas berhenti. Buka kembali versi terbaru dan cocokkan suntinganmu. Jalankan `ork workflow preview R2.json`, lalu `ork workflow create R2.json` setelah memeriksa hasilnya. Gunakan `ork workflow status R2` untuk melihat rencana yang sudah dibuat.
