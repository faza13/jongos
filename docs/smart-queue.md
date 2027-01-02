# Smart Queue dan review dependensi

[Indeks](README.md) · [Panduan penggunaan](panduan-penggunaan.md) · [Perubahan lokal](local-write.md) · [Pemulihan](recovery.md)

Untuk menjalankan pemeriksaan berulang, gunakan [Jadwal berkala](jadwal-berkala.md). Setiap periode yang memenuhi syarat menghasilkan tugas baca tersendiri di Smart Queue. Perintah `ork schedule` di bawah mengatur satu revisi tugas.

[QA terpisah](verifikasi-tugas.md#menggunakan-worker-qa-terpisah) memerlukan ruang untuk penulis dan QA. Ork mempertahankan satu slot agar QA yang ditunjuk bisa mulai sesudah `ready_for_qa`. Turunan biasa tetap menunggu review dependensi. Jika review tertahan, periksa `ork verify status ID_TUGAS` dan ulangi cek wajib yang tercantum.

## Menjalankan tugas berurutan

Misalnya proyek `api` dan `ui` sama-sama memakai `states.json`. Kirim satu permintaan ke Claudia.

> Tambahkan status cancelled di states.json proyek api. Setelah hasil BE diperiksa, minta FE di proyek ui menyesuaikan states.json dengan hasil BE. Jalankan keduanya dalam satu permintaan dengan prioritas 80. Beri tahu saya saat keduanya siap diuji bersama.

1. Claudia membuat dua tugas dengan `request_id` yang sama, mencantumkan ID BE di `depends_on` milik FE, lalu menjadwalkan keduanya. Masing-masing mendapat salinan dan cakupan sendiri.
2. Di **Herdr → Ork → Board → Detail tugas** milik FE, periksa **Smart Queue · Prioritas 80** dan **Dependensi**. FE masih `queued` saat BE bekerja.
3. Claudia membuka laporan BE dan memeriksa bukti, perubahan serta tes sebelum memanggil `review_dependency`. Ork mencatat **Review dependensi**. BE tetap `review`. Laporan bermasalah, cek gagal atau dilewati, dan perubahan di luar cakupan tidak dapat lolos.
4. Begitu ada slot, FE mulai. Penugasan FE memuat lokasi salinan BE di `dependency_results` sebagai rujukan baca saja. FE mengubah salinannya sendiri. Perubahan isi BE sesudah pemeriksaan bisa menahan FE atau menggagalkan pemeriksaan gabungan.
5. Setelah kedua laporan siap, Claudia menjadwalkan satu [agen tes gabungan](tes-gabungan.md#agen-pelaksana-tes-gabungan) dengan prioritas 50 untuk BE dan FE sekaligus. Jika slot penuh, tugas `INTEGRATION` menunggu di antrean. Setelah lulus, [mode reviewer](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer) menjadwalkan satu tugas baca per proyek yang memerlukan reviewer. Untuk perubahan Git, Claudia [melanjutkan ke review akhir dan PR atau MR](tes-gabungan.md#dari-tes-gabungan-ke-pr). Untuk folder biasa tanpa delegasi, periksa **Board → Tes gabungan siap dikonfirmasi → Konfirmasi hasil ini**. Claudia dapat menyelesaikan review kedua tugas. Status `done` tidak memindahkan perubahan ke proyek sumber. Gunakan [Lihat diff](diff.md) untuk menerima atau menolak hasil.

Untuk alur bercabang, buka **Board → Alur kerja dan templat**. [Workflow](workflow.md) memakai antrean dan pemeriksaan dependensi yang sama. Jika [review kode otomatis](review.md) diaktifkan, tunggu hasil reviewer sebelum menyetujui dependensi. Periksa [kapasitas reviewer](#kapasitas-reviewer).

Jika hanya ada satu slot, FE perlu menunggu sampai slot BE bebas. Setelah **Review dependensi** tercatat dan terminal BE siaga, kamu dapat menjalankan `ork release ID_SESI_BE` dari terminal kontrol. Ambil `workers[].session_id` dari `ork status`. Salinan dan laporan tetap tersedia. Untuk beberapa tugas tulis independen yang menunggu slot dalam satu permintaan, hasil yang sudah diperiksa juga dapat dilepas dengan cara ini. Worker independen tidak menerima salinan satu sama lain.

## Menyesuaikan rencana saat tugas masih antre

Misalnya QA sudah dibuat untuk menguji normalisasi teks. DOCS kemudian menemukan bahwa kontrak mewajibkan pemeriksaan tab. Claudia bisa menambahkan pemeriksaan BE sebagai prasyarat QA tanpa mengganti ID tugas QA. Contoh argumen MCP `replan_task` untuk tugas manual dengan ID contoh berikut memakai revisi terakhir dari `status`.

```json
{"task_id":"tQA","revision":1,"reason":"Kontrak baris 1 mencakup tab. Periksa kasus itu sebelum audit.","add_dependencies":["tBE"]}
```

Di **Board → Detail tugas → Dependensi**, periksa ID BE. Tugas QA tetap manual dengan revisi 2. Jika pelaksanaan sudah diminta, Claudia memanggil `schedule` dengan revisi baru. Walaupun QA dijadwalkan lebih dulu, QA menunggu BE memenuhi [syarat dependensi](#urutan-dan-izin). Laporan baca tidak otomatis disalin ke brief QA.

- Hanya Claudia bisa menyesuaikan tugas biasa berstatus `queued` yang belum diambil. `add_dependencies` menambah ID dari permintaan yang sama. Ork menolak ID berulang, tugas gagal atau dibatalkan, siklus langsung maupun tidak langsung dan revisi usang. Prasyarat lama, tujuan, peran, file, salinan dan pemeriksaan wajib tetap berlaku.
- Jika sudah terjadwal, tugas tetap terjadwal. Claudia bisa memberikan `priority` dari 0 sampai 100, sendiri atau bersama prasyarat baru. Tugas manual atau dijeda tetap menunggu penjadwalan tersendiri. Ada pemeriksaan ulang kapasitas dan dependensi sebelum peluncuran.
- Untuk draf dan workflow tersimpan gunakan [alur workflow](workflow.md). Pasangan QA khusus, reviewer otomatis, tugas integrasi, investigasi otomatis dan tugas berkala mengikuti alurnya sendiri. Jika `queue_error` terisi, [periksa penyebabnya](recovery.md#memulihkan-smart-queue).
- Jalankan `ork timeline R1` dengan ID permintaan dari Board. Pada event `task_replanned`, lihat `detail.reason`, `revision`, `previous_dependencies`, `dependencies`, `previous_priority` dan `priority`. Jika respons hilang, baca linimasa dan revisi terbaru sebelum mencoba lagi. Tugas yang sudah berjalan tidak dijadwalkan ulang.

## Bantuan investigasi

Jika bukti kurang, Claudia memanggil MCP `investigate_report(task_id, report_id, job, brief)`. Misalnya, setelah QA melaporkan formulir menghilang, Claudia meminta FE menguji state formulir dan BE membandingkan kegagalan sesi dengan kegagalan menu. Setiap brief menjelaskan hipotesis berbeda dan cara membuktikannya. Bila baru ada kegagalan tes gabungan tanpa laporan investigasi, Claudia dapat memulai tugas baca melalui `create_task` dan `schedule`.

Hanya Claudia dapat memakai alat ini. Ork mencocokkan laporan pada percobaan terkini untuk tugas `review`, `blocked` atau tugas baca `done`. Pembuatan dan penjadwalan worker baca berlangsung dalam satu transaksi di proyek dan permintaan yang sama. Tugas baru memakai prioritas 50, menunggu slot biasa dan hanya memeriksa sumber proyek. Worker tidak mendapat izin tulis atau salinan penulis. Lihat peristiwa `investigation` lewat `ork timeline R1`.

Satu kombinasi laporan dan `job` menghasilkan satu tugas. Ulangi dengan argumen identik untuk melihat status. Pengulangan tidak membatalkan jeda atau mengulang kegagalan peluncuran. Jika `queue_error` terisi, ikuti [pemulihan antrean](recovery.md#memulihkan-smart-queue). Claudia membandingkan hasil sebelum menentukan tindakan berikutnya. Hindari mengulang hipotesis yang sama tanpa bukti baru.

## Urutan dan izin

- Pembuatan tugas lewat `create_task` atau `ork queue` hanya memasukkan tugas ke antrean manual. Claudia memanggil `schedule` untuk pekerjaan yang diminta agar berjalan. Izin tulis mengikuti daftar file masing-masing. Tugas lama, ide dan referensi Inbox tidak ikut dijadwalkan.
- Smart Queue mendahulukan reviewer baca yang siap. Dalam masing-masing kelompok, Ork mengambil tugas siap dengan angka prioritas terbesar terlebih dahulu, dari 0 sampai 100. Bawaan 50. Untuk nilai sama, tugas yang dibuat lebih awal mendapat giliran lebih dahulu. Tugas yang menunggu prasyarat tidak menghalangi tugas siap lainnya. Menaikkan prioritas tidak menghentikan worker yang sedang berjalan.
- Setiap prasyarat harus selesai (`done`) atau berupa hasil tulis berstatus `review` yang sudah diperiksa khusus dalam permintaan yang sama. Hanya tugas yang bergantung langsung pada hasil tersebut yang menerima lokasinya. Prasyarat dari permintaan lain harus `done`.
- Ork memeriksa antrean setelah penjadwalan, review dependensi, review akhir, kenaikan batas worker atau pelepasan slot. MCP Claudia yang terverifikasi juga memeriksa pekerjaan yang terlewat saat siaga. Tidak perlu layanan tambahan. Pemeriksaan ulang revisi dan kapasitas saat reservasi mencegah dua pemicu mengambil tugas yang sama.
- Satu worker yang masih hidup memakai satu slot meski tugasnya sudah `done`. Saat Herdr Core mengonfirmasi [terminal worker sudah berhenti](monitor.md#saat-terminal-worker-berhenti) (`finished`) dan identitasnya cocok, Ork otomatis membebaskan slot untuk semua provider. Ini berlaku juga saat **Lepas otomatis** nonaktif. Bila pekerjaan terputus sebelum worker melapor, tugas menjadi `blocked` dan tugas yang bergantung padanya tetap menunggu.

## Kapasitas reviewer

Saat membuat tugas tulis baru lewat MCP `create_task`, Claudia mendapat [review otomatis untuk DEV, BE dan FE](review.md) jika tiga slot masih tersedia, atau dua saat **Lepas otomatis** aktif. Periksa `code_review_enabled` pada hasil. Ambang ini menentukan pemilihan awal. Saat menjadwalkan, Ork memeriksa kapasitas lagi sesuai aturan berikut.

Smart Queue menghitung kebutuhan dari tugas terjadwal yang prasyaratnya siap. Reviewer independen dari review kode otomatis mendapat giliran pertama. Setelah itu, tugas baca dengan `job=REVIEW` berjalan sebelum pekerjaan biasa. Tugas berlabel itu tidak dapat memakai slot khusus reviewer independen. Selama pelaksana dengan review kode aktif masih bekerja, Ork menyisakan satu slot tambahan untuk reviewer jika tersedia. Setelah reviewer mengambil slotnya dan tidak ada lagi laporan yang ditunggu, pekerjaan lain dapat memakai sisa kapasitas. Ork memeriksa kapasitas lagi dalam transaksi reservasi, termasuk saat dispatch manual.

Jika batas worker dua atau lebih dan hanya ada satu slot kosong, pelaksana baru dengan review kode menunggu dua slot. Jika batas hanya satu, pelaksana dapat berjalan tetapi reviewer menunggu penambahan kapasitas. Buka **Monitor → Atur batas** dan sediakan dua slot untuk pasangan ini. Ork mempertahankan semua sesi yang aktif.

Untuk [penulis dengan QA terpisah](verifikasi-tugas.md#menggunakan-worker-qa-terpisah), kedua slot harus tersedia sebelum penulis mulai. Jika batas diturunkan dari dua ke satu saat tugas masih antre, `ready` tetap menghitung tugas yang prasyaratnya siap. `waiting_for_pair` dan `waiting_for_qa` bernilai `true` saat penulis menunggu pasangan, dan `next_tasks` melewati penulis tersebut. Tugas lain yang cukup dengan satu slot masih bisa berjalan. Naikkan batas melalui **Monitor → Atur batas** bila kapasitas tersedia. Smart Queue mencoba lagi tanpa membuat tugas baru.

Periksa `queue_plan` di `ork status`. `ready` menghitung tugas dengan prasyarat siap sebelum pemeriksaan file. `next_tasks` memperkirakan giliran berikutnya. `reserved_for_review` menunjukkan slot kosong yang disisihkan untuk reviewer. Secara bawaan, [lepaskan sesi siaga melalui Monitor](monitor.md#saat-slot-penuh). Jika [Lepas otomatis](monitor.md#melepas-sesi-secara-otomatis) aktif, MCP Claudia memeriksa worker pada tugas `done`, `failed` dan `cancelled`, termasuk saat semua slot penuh. Smart Queue dapat langsung mengisi slot yang bebas. Tugas manual tetap menunggu instruksi. Review dependensi saja belum cukup untuk melepas sesi otomatis. Jika sesi Codex tertinggal, [Claudia dapat menilai dan melepasnya](monitor.md#penilaian-claudia-saat-worker-macet) secara terpisah. Slot kembali tersedia tanpa meluluskan tugas atau membuka dependensi yang belum siap.

## Dari terminal kontrol

Contoh ini membuat dua tugas baru pada alias Git yang sudah terdaftar. Sesuaikan nama file dengan proyek latihan. Ganti ID dan revisi dengan nilai dari keluaran perintah atau `ork status`.

```sh
ork queue R1 api be 'Tambahkan status cancelled dan uji JSON' --job BE --path states.json
ork queue R1 ui fe 'Sesuaikan dengan hasil BE dan uji JSON' --job FE --path states.json --depends-on ID_BE
ork schedule ID_FE REVISI_FE --priority 80
ork schedule ID_BE REVISI_BE --priority 80
ork status
```

Ulangi `--depends-on` untuk beberapa prasyarat. BE dapat langsung masuk `starting`. FE menunjukkan `state=queued`, `auto_dispatch=true` dan `priority=80`. Saat Ork mengambil tugas, jadwal itu terpakai dan `attempt_id` terisi. Periksa riwayat melalui **History**.

Untuk mengubah prioritas tugas yang masih antre, jalankan `ork schedule ID_TUGAS REVISI --priority 90`. Untuk kembali ke antrean manual, jalankan `ork schedule ID_TUGAS REVISI --pause`. Setiap perubahan memperbarui `revision`. Baca revisi terbaru sebelum mengubahnya lagi. Perintah `ork dispatch ID_TUGAS REVISI` tetap tersedia untuk peluncuran manual langsung.

Jika kamu menangani review dari terminal, baca laporan BE dan periksa salinannya dahulu. Gunakan `ork review-dependency ID_BE ID_LAPORAN_BE 'Kontrak dan tes BE diperiksa'` setelah verifikasi. Untuk review akhir, tunggu laporan FE dan [catat tes gabungan yang benar-benar lulus](local-write.md#terminal-kontrol-opsional). Selesaikan tiap tugas dengan `ork review ID_TUGAS ID_LAPORAN 'Hasil dan bukti diperiksa'`.

## Jika tugas tetap antre

| Kondisi di `ork status` | Tindakan |
|---|---|
| `auto_dispatch=false`, tanpa `queue_error`, status `queued` | Tugas manual. Jadwalkan hanya pekerjaan yang ingin dijalankan. Untuk `approval=needs_scope`, [lengkapi file tugas lama](local-write.md#tugas-tulis-lama-tanpa-daftar-file). |
| `auto_dispatch=true` | Cek `depends` dan `limits.available_workers`. Setelah gangguan, `ork run-queue` memeriksa ulang tugas terjadwal yang siap. Keluaran `started` hanya berisi peluncuran oleh perintah itu. |
| `queue_error` terisi | Board menampilkan **Smart Queue dijeda** beserta prioritasnya. Periksa penyebab, salinan dan basis. Pertahankan bukti. Setelah masalah diperbaiki, jadwalkan ulang ID yang sama dengan revisi terkini. Jangan menimpa hasil yang sudah diperiksa. |
| `attempt_id` terisi tetapi peluncuran belum terkonfirmasi | Jangan mengulang peluncuran. Ikuti [pemulihan sesi](recovery.md) mulai dari `ork recover --preview`. |
