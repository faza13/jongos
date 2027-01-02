# Pemulihan sesi dan kendali pengguna

Untuk menyiapkan cadangan dan mencoba pemulihan di lokasi terpisah, lihat [uji pemulihan](kesiapan-operasional.md#3-cadangkan-dan-uji-pemulihan).

## Memeriksa pendaftaran proyek

Jika hasil **Simpan proyek** belum terkonfirmasi, klik **Segarkan** lalu buka pemilih proyek di **Ork → Board**. Periksa juga `ork project list` dan `ork project info ALIAS` dari terminal kontrol. Jika alias, lokasi dan jenisnya sudah benar, gunakan alias itu. **Explorer** hanya menampilkan proyek yang punya worker. Filter Board tetap pada pilihan sebelumnya setelah pendaftaran.

Jika proyek belum ada, periksa folder dengan `ork project inspect PATH`. Jika hasilnya memuat `parent`, pilih **Gunakan folder utama** di [formulir pendaftaran](panduan-penggunaan.md#menambahkan-proyek-di-herdr). Untuk proyek yang pernah dinonaktifkan, alias, lokasi dan jenis harus sama dengan pendaftaran semula.

## Memeriksa perubahan alias

Jika hasil [Edit alias](panduan-penggunaan.md#mengubah-alias-proyek) belum jelas, klik **Segarkan** lalu jalankan `ork project list`. Cocokkan `root` dan `kind` dengan proyek yang dimaksud. Jika `ork project info latihan-api` sudah menampilkan folder yang benar, gunakan alias baru itu. Untuk mengganti kembali namanya, jalankan `ork project rename latihan-api latihan` selama `latihan` masih tersedia.

Jika alias lama masih terdaftar, periksa tugas di **Board** dan sesi di **Monitor**. Tunggu pengiriman Git selesai dan tuntaskan pemulihan perubahan yang terputus sebelum mencoba lagi. Jika alias tujuan terikat ke proyek nonaktif, pilih nama lain. Bila folder di daftar berubah, buka ulang pemilih proyek dan periksa lokasinya.

## Mengaktifkan kembali proyek

Jika hasil **Hapus proyek** belum jelas, klik **Segarkan** lalu periksa `ork project list` di terminal kontrol. Alias yang sudah dinonaktifkan tidak muncul di sana. File dan riwayat tetap ada.

Untuk mengaktifkan kembali `latihan`, buka [Tambah proyek](panduan-penggunaan.md#menambahkan-proyek-di-herdr), pilih folder asal dan pertahankan alias lama yang disarankan. Pastikan jenisnya sama, lalu klik **Simpan proyek**. Periksa hasilnya dengan `ork project info latihan`. Alias dan folder lama tetap terikat sehingga keduanya tidak bisa dipasangkan dengan proyek lain.

## Saat pemeriksaan awal gagal

Baca `ork verify status TASK` lalu periksa `preflight.scenarios` dan `runs[].environment`. Saat `port_busy`, Ork sudah memilih port pengganti. `restart_after_exit_75` mencatat keputusan memulai ulang server. Lihat `attempts` untuk memastikan hasilnya. Jangan mematikan proses pemilik port lama.

Jika `prepare_state` gagal, periksa skrip [persiapan yang disetujui](lingkungan-development.md#mengizinkan-pemulihan-untuk-satu-alat), program dan data uji. Untuk SQLite rusak, hentikan pemulihan otomatis dan periksa sumber data fiktif. Jangan mengubah data nyata atau mematikan validasi sertifikat. Jika pemeriksaan awal terputus, pertahankan batas bukti `unmeasured` dan uji hasil akhir dengan `ork verify run TASK SCENARIO`. Revisi katalog baru memerlukan rencana tugas yang sesuai.

## Memulihkan tes yang terputus

1. Baca `ork verify status TASK` dan cari `run_id` yang masih `RUNNING`. Periksa terminal yang menjalankan tes.
2. Jika ingin menghentikannya, jalankan `ork verify cancel RUN`. Ork meminta pembatalan pada pelaksana yang aktif. Jika proses pelaksana sudah mati dan kunci file sudah lepas, perintah ini menyimpan bukti `CANCELLED` dengan durasi tidak diketahui. Periksa ulang status. Pembatalan tidak meluluskan kriteria.
3. Sebelum mengulang, pastikan proses pembantu dari tes yang terhenti paksa sudah selesai. Penghentian paksa dapat meninggalkan salinan `probe-...` atau proses aplikasi. Jangan menghentikan proses lain atau menghapus salinan yang belum diketahui pemiliknya. Gunakan perintah `retry` pada kriteria setelah lingkungan siap.

## Menelusuri pekerjaan lintas tahap

Jalankan `ork verify status ID_TUGAS`. Jika arahan, salinan atau worker berubah, ikuti `retry` setelah `ack` terbaru. Sesudah sambung ulang, periksa `repairs.history` sebelum meminta perbaikan. [Satu hasil gagal hanya bisa digunakan sekali](verifikasi-tugas.md#mengizinkan-perbaikan-satu-tugas). Untuk lab yang terputus, [periksa proses dan data sementara](laboratorium.md#kontrak-aplikasi-uji).

- Jika pesan teknis belum terbaca, periksa `runtime_current` dan status peserta. Minta Claudia mengambil `messages` dengan ID permintaan dan nomor event terakhir. Pertanyaan keputusan tetap masuk ke **Inbox**.
- Jika satu sesi menampilkan `STALE` dengan pesan “Build atau PNG tidak cocok” sedangkan CLI menampilkan `PASS`, bandingkan ID percobaan dan versi alat. Sesi lama dapat membandingkan build gabungan dengan isi satu tugas. Periksa [kedua identitas](verifikasi-tugas.md#memeriksa-qa-dengan-hasil-prasyarat), gambar dan prasyarat. Perbarui hanya sesi lama yang siaga lalu baca ulang hasilnya. Bila hasil tetap usang, selidiki berkas atau dependensi yang berubah.
- Jika hasil belum bisa ditinjau, lihat `ork code-review status ID_TUGAS`. Pertahankan sesi pelaksana agar dapat menerima temuan dan periksa slot reviewer. Untuk [workflow](workflow.md), baca `ork workflow status ID_PERMINTAAN` dan alasan pada `blockers` sebelum menjadwalkan lagi.
- Jika tes gagal atau terputus, periksa `ork integration status ID_PERMINTAAN`. Baca [riwayat perbaikan](tes-gabungan.md#mengizinkan-perbaikan-terbatas) sebelum meminta putaran baru.
- Jika penerapan sudah berhasil dan ingin dibatalkan, pilih **Lihat diff → Tinjau pemulihan**. [Periksa semua file](diff.md#restaurasi-setelah-penerapan) sebelum mengonfirmasi.
- Jika penerapan atau pemulihan file terputus, jalankan `ork diff ID_TUGAS --rollback`. Periksa `interrupted` dan `committed` sebelum [memulihkan file atau membereskan sisa cadangan](diff.md#jika-penerapan-terhenti). Simpan cadangan yang belum terverifikasi.
- Jika pembuatan tugas atau workflow terhenti, jalankan [`ork cleanup --preview`](cleanup.md). Ulangi permintaan yang sama setelah penyebab kegagalan selesai. Pertahankan entri `preparing` dan `unregistered` sampai pemilik dan isinya jelas.
- Jika worker dicoba ulang, buka **Board → Detail tugas → Linimasa**. Bandingkan ID sesi pada setiap aktivitas. Nama tampilan dapat dipakai ulang.
- Jika nama branch sudah ada di remote, periksa `ork delivery show R1 api`. Minta Claudia memakai `change_pr_branch` atau ambil alih dari terminal dengan [`ork delivery rebranch`](pengiriman-git.md#jika-nama-branch-berbenturan). Pada status `committed`, SHA tetap sama dan branch lokal lama dipertahankan.
- Jika pengiriman Git terputus, minta Claudia membaca `pr_status` atau jalankan `ork delivery show R1 api` dengan ID permintaan dan alias proyek yang benar. Pada status `pushing`, `publishing` atau `uncertain`, [periksa keadaan remote](pengiriman-git.md#jika-pengiriman-terputus) untuk mencegah pengiriman ganda.

## Mengganti provider atau model

Periksa `ork models` dan **Monitor → Pengaturan tugas → Model agen → Atur model**. Pengaturan Claudia berlaku untuk sesi baru. **Bawaan provider** memakai provider Claudia aktif dengan model dan penalaran bawaan CLI itu. Jika worker Codex memakai penalaran utama meskipun `[agents]` berbeda, periksa [konfigurasi subagen](model.md#bawaan-subagen-codex), pilihan tugas atau peran dan versi sesi. Perbarui Claudia lama saat siaga sebelum menjadwalkan tugas baru. Pilihan sesi yang sudah dicadangkan tetap tersimpan. Pilih **Ikuti Claudia** untuk mengikuti seluruh konfigurasi peluncuran Claudia. Mengubah pilihan untuk sesi berikutnya tidak memindahkan percakapan yang sudah berjalan.

- Untuk mengganti Claudia, simpan draf, tunggu sampai siaga dan catat pekerjaan yang perlu dilanjutkan. Akhiri sesi Claudia di tabnya, lalu jalankan `ork start` dari terminal kontrol. Pilihan **Perbarui Claudia** khusus untuk melanjutkan percakapan Codex. Riwayat percakapan tidak berpindah antarprovider.
- Jika hanya satu tugas yang perlu model lain, pilih **Board → Detail tugas → Model tugas → Atur model** saat tugas masih mengantre. Klik **Simpan** sebelum worker mulai. Selesaikan sesi yang sudah aktif sesuai alur tugasnya. Jika proses terhenti, periksa status sebelum mempertimbangkan [serah terima](serah-terima.md).
- Jika CLI tidak ditemukan, periksa instalasi dan `PATH`. Masuk ke akun di CLI provider yang dituju. Untuk memperbarui daftar AGY, pilih **Muat model AGY** atau **Segarkan model AGY**, atau jalankan `ork models discover agy`. Pilih model dan tingkat penalaran yang tersedia di [pengaturan agen](model.md).
- Jika AGY belum menerima tugas, periksa [Hubungkan MCP AGY](model.md#menghubungkan-agy-sekali), status login dan dialog pada terminal. Koneksi AGY tidak menggunakan server bersama.
- Jika MCP lama mencoba meluncurkan worker dengan provider yang salah atau menyalin model Claudia tanpa pilihan **Ikuti Claudia**, Ork menahan reservasi. Ini bisa terjadi saat Claudia menjadwalkan tugas atau saat worker memicu antrean setelah melapor. Jika `queue_error` berisi `IntegrityError` setelah pembaruan, periksa dahulu sesi lama, ID tugas, revisi, alias dan cakupan file. [Perbarui sesi Codex](#memperbarui-claudia-tanpa-kehilangan-percakapan) saat siaga. Jika tugas masih `queued`, tidak memiliki percobaan aktif dan penyebabnya sudah teratasi, jalankan `ork schedule ID_TUGAS REVISI --priority PRIORITAS` dengan nilai terbaru.

Jika Ork gagal membuat [profil penalaran](model.md#profil-penalaran-saat-peluncuran), periksa izin tulis di `$CODEX_HOME` atau `~/.codex`. Jika muncul `Profil Codex … tidak sesuai`, periksa jalur pada pesan. Ork menerima pilihan kepercayaan yang disimpan Codex dalam `projects` untuk jalur absolut. Tautan simbolis, tingkat penalaran yang berbeda dan pengaturan lain tetap ditolak. Simpan berkas pribadi dengan nama lain sebelum mencoba lagi. Ork tidak menimpa berkas yang bentrok.

Jika peluncuran berhenti sebelum ada terminal, periksa `queue_error` di `ork timeline ID_PERMINTAAN`. Untuk kesalahan provider yang diketahui, Ork mencatat penyebabnya. Setelah memperbaiki profil, jalankan `ork recover --preview`. Jika tugas sudah `blocked` dan percobaan berhenti, gunakan [serah terima](serah-terima.md) pada tugas yang sama. Jika balasan Core hilang, periksa identitas terminal lebih dahulu agar tidak ada worker ganda.

Jika Codex menampilkan `Combined user instructions` dan `Loaded only`, bandingkan ukuran instruksi proyek dengan `project_doc_max_bytes`. Jalankan `wc -c AGENTS.md` di akar proyek. Jika instruksi perlu dipertahankan, tetapkan misalnya `project_doc_max_bytes = 65536` di bagian atas `~/.codex/config.toml` sebelum tabel pertama. Nilai ini berlaku untuk semua proyek pengguna. Ork tidak mengaturnya otomatis. Buka sesi baru atau lanjutkan percakapan saat siaga. Tekan **F2** untuk memeriksa peringatan.

## Perawatan Ork oleh Claudia

Izin perawatan tersimpan untuk instalasi lokal yang ditunjuk peluncur dan lokasi data utama. Operator mengaturnya lewat `ork maintenance enable`, `ork maintenance status` dan `ork maintenance disable`. Izin awalnya nonaktif. Memindahkan sumber atau mengganti peluncur bisa membuat izin tidak berlaku. Periksa `enabled` dan `source` setelah memasang ulang.

Claudia membaca `maintenance.enabled` lewat MCP `status`. Jika aktif dan ada gangguan Ork, ia dapat memakai `ork_maintenance` dengan tindakan berikut tanpa meminta persetujuan per langkah.

| Tindakan | Hasil yang diperiksa |
|---|---|
| `diagnose` | Pemeriksaan SQLite, hasil pencocokan sesi, kapasitas dan rencana antrean. |
| `repair` | Lepas reservasi worker yang sudah `finished`, cocokkan tanda terima arahan dan coba jalankan tugas terjadwal yang siap. Periksa `retired`, `receipts` dan `started`. Terminal yang meragukan tetap memerlukan pemeriksaan operator. |
| `prepare` | Siapkan salinan berkas dalam `SHA256SUMS` untuk sesi Claudia ini. Claudia mengedit kode, tes, dokumentasi dan checksum di `checkout`. Pemanggilan ulang pada sesi dan basis yang sama memakai salinan yang sama. |
| `install` | Uji salinan dengan Python, Node, `herdr-app check` dan `shasum -a 256 -c SHA256SUMS`. Setelah seluruh tes lulus, termasuk tanpa tes yang dilewati, periksa ulang izin, sesi, salinan dan sumber. Terapkan hanya berkas yang diuji dan pasang ke Herdr. Hasil sukses memuat `installed=true`, `checks` dan `changed_files`. |

Contoh untuk sesi yang sudah mengenal alat baru adalah `ork_maintenance(action="diagnose")`. MCP lama memuat daftar alat saat mulai. Tanpa menutup sesi lama, Claudia yang terdaftar dan terverifikasi dapat memakai `ork maintenance diagnose`, `ork maintenance repair`, `ork maintenance prepare` dan `ork maintenance install` dari terminalnya jika diminta pengguna. Untuk memuat instruksi dan alat MCP baru, [perbarui Claudia saat siaga](#memperbarui-claudia-tanpa-kehilangan-percakapan).

Perawatan tidak mengizinkan menutup sesi hidup, memulai ulang Core, mengubah proyek lain, melakukan commit, push atau deploy. Izin ini mengatur perilaku Ork pada proses yang sudah berjalan dengan Full Access. Jika pemasang, aturan izin atau pemeriksaan pemasangan perlu diubah, lakukan dari terminal kontrol. Salinan kerja tetap tersedia saat tes gagal. Jika izin dicabut selama tes, hasilnya tidak dipasang. Jika pemasangan sudah berjalan, tunggu hingga selesai lalu ulangi pencabutan. Jika proses terputus, periksa sumber, `SHA256SUMS` dan berkas terpasang sebelum mencoba kembali.

## Saat pekerjaan tampak berhenti

1. Buka Board dan tekan **Segarkan**. Periksa tab dengan status terhambat. Periksa dialog login, kepercayaan folder dan izin di tab masing-masing agen. Setujui hanya jika sesuai. Gunakan Inbox untuk pertanyaan bisnis.
2. Jalankan `ork status`, `ork inbox` dan `ork recover --preview`. Status tugas dan proses berbeda. Selesainya satu giliran agen tidak mengesahkan laporan.
3. Setelah yakin data cocok, jalankan `ork recover --apply`. Perintah ini mencocokkan sesi. Jika Ork melepas reservasi worker yang prosesnya berakhir, Smart Queue dapat mengisi slot itu dengan tugas terjadwal yang siap. Pratinjau tidak mengubah sesi.

| Hasil | Arti dan tindakan |
|---|---|
| `keep` | Identitas terminal dan proses provider cocok. Lanjutkan lewat tab yang sama. |
| `cancel_pending` | Permintaan berhenti tersimpan. Pratinjau tidak mengirim perintah. Saat diterapkan, Ork melanjutkan pembatalan dan mempertahankan slot selama proses belum dipastikan berhenti. |
| `refresh_pending` | Proses worker sedang diganti atau pembaruan terputus. Jika pembaruan sudah berhenti, pilih **Lanjutkan pembaruan**. `recover --apply` mempertahankan slot dan penugasan. |
| `starting` | Program sedang mulai. Tunggu CLI provider aktif dan ulangi pemeriksaan. |
| `attach` | Ada satu terminal berlabel yang cocok dengan reservasi. Pulihkan ikatan itu. Pengiriman tetap membutuhkan proses dan MCP yang terverifikasi. |
| `retire` | Core mencatat proses sudah berakhir. Lepas reservasi. Tugas yang belum melapor akan terhambat. |
| `quarantine` | Ada ketidakcocokan identitas, beberapa kandidat, atau proses menghilang. Hentikan penanganan otomatis dan periksa secara manual. |

Tutup dan buka kembali tampilan dengan `herdr-app do layout.switch --name main` lalu `herdr-app do layout.switch --name ork-codex`. Tab yang sudah hidup tetap milik Core. Jangan restart Core bersama hanya untuk memulihkan satu pekerjaan.

## Saat slot worker penuh

Lihat **Ork → Monitor** atau `ork limits` untuk memeriksa kapasitas. Jika `active_workers` lebih besar dari `max_workers` setelah batas diturunkan, sesi lama tetap berjalan. Tunggu sampai jumlah sesi aktif di bawah batas, atau lepaskan sesi yang sudah selesai dan sudah ditinjau saat tidak diperlukan lagi. Untuk satu slot dan beberapa tugas tulis, kamu juga bisa melepas worker yang sudah siaga setelah **Review dependensi**. Slot yang dilepas dapat langsung dipakai [Smart Queue](smart-queue.md). Tugas manual tetap menunggu instruksi. [Panduan Monitor](monitor.md).

Untuk worker Claude Code atau AGY yang sudah selesai, simpan draf dan periksa terminal sebelum memilih **Lepas sesi → Ya, lepas**. Semua provider memakai slot yang sama.

Jika [Lepas otomatis](monitor.md#melepas-sesi-secara-otomatis) belum membebaskan slot worker Codex, periksa `auto_release` melalui `ork limits`. Jalankan `ork status` dan periksa `coordinator.verified` serta `coordinator.runtime_current`. Jalankan `ork start` bila Claudia belum aktif. Jika versinya lama, [perbarui Claudia saat siaga](#memperbarui-claudia-tanpa-kehilangan-percakapan). Minta Claudia membaca status melalui MCP Ork agar sesi terdaftar.

Periksa status tugas di Board. Pemeriksaan berkala mempertahankan tugas `review` dan `blocked`. Jika status tugas tertinggal sementara terminal Codex siaga, [Claudia bisa menilai dan melepas sesi itu](monitor.md#penilaian-claudia-saat-worker-macet). Periksa alasan pada **Linimasa**. Bila tugas masih berjalan saat sesi dilepas, periksa hasil parsial dan gunakan [serah terima](serah-terima.md). Untuk tugas `done`, `failed` atau `cancelled`, selesaikan pesan, dialog dan pembaruan yang masih tertunda. Simpan draf dan kosongkan kotak input. Jika versi atau tata letak Codex tidak menampilkan penanda kosong yang dikenali, periksa terminal sendiri sebelum memilih **Lepas sesi → Ya, lepas**. Bila Core sudah melaporkan `finished`, [pembersihan slot](monitor.md#saat-terminal-worker-berhenti) berjalan meski **Lepas otomatis** nonaktif. Jalankan `ork monitor --reap-finished` dari terminal kontrol untuk memeriksa sekarang. Jika slot tetap terpakai, periksa `ork recover --preview` sebelum [menerapkan pemulihan](#saat-pekerjaan-tampak-berhenti).

Jika Claudia lama tetap memakai empat slot walaupun batas dinaikkan, ikuti langkah pembaruan di bawah. Peringatan disk dan CPU hanya memberi informasi. Ork tidak menghapus salinan kerja, mematikan proses atau melepas sesi karena peringatan tersebut.

## Memulihkan Smart Queue

Lihat **Board → Detail tugas** dan `ork status`. Jika ada `attempt_id`, cocokkan sesi melalui `ork recover --preview` sebelum bertindak. Respons peluncuran yang hilang bisa berarti worker sudah berjalan. Ork mempertahankan reservasinya.

Untuk tugas terjadwal tanpa percobaan, pastikan dependensi siap dan ada slot. `ork run-queue` memeriksa ulang tugas terjadwal. Jika ada `queue_error`, baca **History → Kendala antrean**, periksa sumber dan salinan tanpa menimpa perubahan. Setelah masalah teratasi, pakai `ork schedule ID_TUGAS REVISI --priority 80` dengan revisi terkini dan prioritas yang diinginkan. Tugas yang dibatalkan, dijeda atau dikembalikan lewat `retry-read` tidak otomatis dijalankan lagi.

## Jika tes gabungan berhenti

Jika [uji end-to-end](e2e.md#membaca-hasil) terhenti, pastikan kedua alias memiliki perubahan dan `openapi.json` asli tersedia di backend. Periksa Playwright pada interpreter Ork serta dukungan HEAD, `ORK_QA_ORIGIN` dan header `X-Ork-Build` pada halaman, aset dan respons JSON. `ERROR` karena lingkungan atau build tidak boleh dipakai untuk menyimpulkan ada perbedaan tarif. Jika aturan produk berubah, minta keputusan sebelum memperbarui izin katalog. Pada alur multihalaman, periksa `examples[].step`, tautan `via`, penyimpanan sesi dan `carry`. Jika kasus lama tidak lagi dijalankan, cocokkan [riwayat regresi](e2e.md#menyimpan-dan-mengulang-regresi) dengan identitas kedua proyek, kontrak dan konfigurasi saat ini.

Untuk [skenario otomatis](tes-gabungan.md#skenario-otomatis-lintas-bahasa), periksa `runs[].generated_scenarios`. Periksa `invalid_responses` jika kedua fungsi mengembalikan hasil sama tetapi bentuk atau tipe respons salah. Bila `suite_size` tidak mencapai dua, periksa apakah runner menemukan tes asli dan modul tambahan serta menghasilkan ringkasan lengkap tanpa tes dilewati. Jika perbaikan menghilangkan fungsi atau mengubah parameter, runner, kontrak atau cara pemetaan masukan, Ork menolak tes ulang biasa. Periksa perubahan terhadap tugas asli. Jika perilaku yang diharapkan berubah, minta keputusan produk sebelum melanjutkan.

Periksa [hasil perbandingan perilaku](tes-gabungan.md#memeriksa-perilaku-lintas-worker) di `ork integration status R1`. Untuk `FAIL` dengan selisih, cocokkan masukan dengan acuan produk dan gunakan perbaikan tahap. Jika bukti hilang atau `ERROR`, periksa format keluaran, nama target, izin katalog dan apakah perintah mengubah file yang diuji. Jangan mengganti penilaian laporan untuk melewati tes.

Periksa **Board → Detail tugas → Tes gabungan** dan `ork integration status R1`. Ganti `R1` dengan ID permintaan. Jika belum ada hasil, periksa [izin tiap proyek](katalog-proyek.md#izin-tes-gabungan), laporan dan reviewer. Setelah Claudia diperbarui, antrean melanjutkan tes otomatis yang siap. Jika agen belum dijadwalkan, `ork integration auto R1` menjalankan tes secara langsung dari terminal kontrol.

Jika status memuat `runner`, periksa `task_id`, `task_state` dan `queue_error`. Untuk **Agen tes gabungan dijadwalkan**, periksa kapasitas dan [Smart Queue](smart-queue.md). Jangan menjadwalkan agen kedua. Untuk **Agen tes gabungan terhambat**, baca laporan tugas dan periksa izin katalog, revisi penulis serta sesi. Perbarui izin yang berubah sebelum meminta Claudia menjadwalkan ulang. Jika tugas baca terhambat karena lingkungan, selesaikan penyebabnya lalu ikuti pemulihan tugas baca. Saat `runs` menunjukkan `RUNNING`, biarkan sesi agen aktif meski terminal terlihat siaga. Ork menahan pelepasan oleh Claudia dan pembaruan worker selama proses tes berjalan.

Untuk [perubahan Git yang lulus seluruh tes katalog](tes-gabungan.md#dari-tes-gabungan-ke-pr), periksa `required_reviewers` dan `confirmed`. Jika `confirmed=true`, periksa apakah seluruh penulis aktif sudah `done`. Cari `delivery_ready` di `ork timeline R1`. Jika belum ada tautan, minta Claudia memeriksa `pr_status` pada permintaan yang sama. Jika draf sudah ada, gunakan `ork delivery show R1 api` dan ikuti [pemulihan pengiriman](pengiriman-git.md#jika-pengiriman-terputus). Jangan mengulang publikasi yang belum pasti.

Untuk `PASS` dengan [delegasi konfirmasi](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer), periksa `delegated`, `reviewers` dan `confirmed` di `ork integration status R1`. Jika `delegated=true` dan daftar reviewer kosong, periksa versi Claudia dan minta ia memanggil `run_integration` untuk permintaan yang sama. Jika reviewer masih `queued`, periksa kapasitas dan `queue_error`. Untuk `BLOCKED`, ikuti pemulihan tugas baca. Bila ada `ISSUES`, `SKIP` atau `gaps`, periksa temuan dan Inbox bersama Claudia. Jika izin katalog berganti, periksa referensi baru sebelum mengaktifkan kembali delegasi.

Jika laporan baca selesai dengan `ISSUES` atau `gaps` dan tes otomatis proyek itu masih `FAIL`, Ork mengirim `integration_follow_up` ke Claudia saat kelompok hasil masih cocok, belum ada revisi tahap dan belum ada konfirmasi. Periksa `ork timeline R1`. Claudia memeriksa bukti dan tindakan yang sudah berjalan. Untuk menutup pengingat melalui `ack_event`, Claudia mengisi `follow_up_id` dengan ID tugas lanjutan yang sudah dijadwalkan atau keputusan Inbox. Linimasa mencatat `investigation_continued` atau `investigation_decision`. Jika putaran sudah berganti atau dikonfirmasi, pengingat lama dapat ditutup langsung.

Jika tidak ada langkah aman atau pilihan yang bisa diputuskan pengguna, Claudia mencatat hambatan teknis melalui `stop_reason` dan linimasa menampilkan `investigation_stopped`. Untuk bukti yang masih kurang, Claudia [meminta bantuan](smart-queue.md#bantuan-investigasi) sebelum menyimpulkan ada hambatan.

Jika muncul **Izin tes gabungan berubah**, periksa `ork catalog list aplikasi` untuk alias terkait. Setelah operator menyetujui perintah baru, gunakan [pembaruan izin tes gabungan](tes-gabungan.md#saat-katalog-berubah). Jika alat belum muncul, [perbarui Claudia saat siaga](#memperbarui-claudia-tanpa-kehilangan-percakapan). Bila muncul **Tes worker belum lulus**, periksa ID tugas dan laporan dalam pesan. Satu cek tambahan `SKIP` juga menahan tes. Minta Claudia [meminta revisi laporan](#meminta-revisi-saat-tugas-ditinjau) dengan bukti baru.

Jika `run_integration` mengembalikan ID tes lama dengan `FAIL` dan `repairs_left=0`, periksa diagnosis dan keputusan Inbox. Pada tes otomatis, Claudia dapat memanggil `allow_integration_repair` setelah memeriksa penyebab atau kebutuhan diagnostik spesifik dan izin file. Jika alat belum muncul, [perbarui Claudia](#memperbarui-claudia-tanpa-kehilangan-percakapan) lalu minta ia melanjutkan permintaan yang sama. Jika ingin memberi jatah sendiri, pilih **Board → Detail tugas → Tes gabungan → Izinkan satu perbaikan lagi** atau jalankan `ork integration allow R1 ID_TES` dari terminal kontrol. Periksa [syarat dan hasil izin tambahan](tes-gabungan.md#jika-jatah-otomatis-habis). Jika izin file sudah diberikan, Claudia bisa melanjutkan tugas sesuai keputusan itu. Hasil tetap `FAIL` sampai tes ulang berjalan. Tidak perlu menghapus laporan atau memulai permintaan baru.

Jika `FAIL` sudah memiliki `repair`, periksa tugas pengganti di `ork workflow status R1` dan slot di **Monitor**. Bila temuan melampaui [kewenangan teknis Claudia](local-write.md#perubahan-skrip-tes-oleh-claudia), periksa pertanyaan di **Inbox**. Jangan mencatat hasil lulus untuk mengatasi antrean. Jika proses berhenti saat `RUNNING`, pastikan proses tes sudah berakhir dan periksa salinan sementara sebelum memulai [rangkaian manual](tes-gabungan.md#menjalankan-tes-dengan-rencana-manual).

## Memperbarui Claudia tanpa kehilangan percakapan

Sesudah [memasang ulang panel](../README.md#instalasi-ulang-dan-data), jalankan `ork doctor` dan `ork status` dari terminal kontrol. Panel yang baru tidak mengganti proses MCP yang sudah berjalan. Periksa `coordinator.runtime_current` dan `workers[].runtime_current` satu per satu.

| Nilai | Arti dan tindakan |
|---|---|
| `true` | Terminal terverifikasi. Konfigurasi peluncuran, kode dan panduan peran cocok dengan instalasi saat ini. MCP sudah mendaftar dari sesi tersebut. |
| `false` | Versi atau konfigurasi berbeda, bukti versi tidak lengkap, atau pembaruan worker masih tertunda. Label `mp4` dan `registered=true` saja belum cukup. Simpan draf dan tunggu sesi siaga. |
| `null` | Terminal belum terverifikasi atau peluncuran baru masih menunggu registrasi. Periksa tab agen dan segarkan status. Jika terminal sudah terverifikasi, minta Claudia membaca `status` atau worker membaca `assignment` lewat MCP Ork. |

Gunakan hasil CLI terbaru untuk memeriksa proses lama yang masih memakai cara deteksi sebelumnya. Perubahan pada panduan khusus worker hanya memengaruhi worker. Perubahan kode bersama memengaruhi kedua peran. [Lihat hasil pengujian](verification.md#deteksi-versi-mcp).

Untuk memperbarui Claudia **Codex**, tunggu `coordinator.status` bernilai `idle` atau `done`. Pastikan kotak pesan kosong dan periksa `coordinator.refresh_target`. Untuk mengikat pembaruan ke giliran itu, jalankan `ork start --refresh --refresh-target SESI/GILIRAN` dengan nilai persis dari status. Jika berubah, periksa ulang sebelum melanjutkan. Setelah tersambung, ID terminal dan ID sesi Ork dapat berubah. Pastikan percakapan Codex yang sama dilanjutkan dan `verified`, `registered` serta `runtime_current` bernilai `true`.

Jika ingin mempertahankan semua proses, biarkan sesi tersebut berjalan. `ork start` biasa hanya memfokuskan Claudia yang aktif. Gunakan pembaruan Claudia saat siaga bila perlu memuat alat baru ke percakapan tersebut. Tindakan ini mengganti proses Claudia dan mempertahankan worker. Perbarui Claudia lebih dulu agar peluncuran worker berikutnya mencatat versi panduan dan alat yang dipakai. Periksa setiap worker yang sudah berjalan secara terpisah.

Jika tugas tulis tertahan dengan pesan lama “Data tidak ditemukan”, lihat **Board → Koordinator global**. Bila ada peringatan versi lama, simpan draf yang belum dikirim dan tunggu sampai Claudia siaga. Segarkan dengan **↻** bila perlu. Pilih **Perbarui Claudia → Lanjutkan** atau gunakan `ork start --refresh`. Jangan membuat tugas baru. Setelah sesi diperbarui, minta Claudia [melanjutkan tugas tulis lama](local-write.md) berdasarkan ID yang sudah ada.

Ork memeriksa label, PID, direktori, proses Codex aktif, registrasi MCP dan giliran. Ork memakai `lsof` untuk mencocokkan satu percakapan CLI yang sedang dibuka oleh proses itu dengan riwayat lokal di `CODEX_HOME/sessions` atau `~/.codex/sessions`. Proses yang sibuk, menunggu dialog, berubah identitas atau tidak bisa dipastikan tetap dipertahankan. Tombol di Board hanya berlaku untuk sesi dan giliran yang ditampilkan.

Ork menyimpan acuan percakapan sebelum menutup proses lama. Jika peluncuran pengganti gagal setelah sesi dilepas, jalankan `ork start` tanpa `--cwd`. Ork mempertahankan referensi percakapan yang belum berhasil dilanjutkan. Jika hasil peluncuran meragukan, ikuti pemeriksaan karantina di atas. Bila kamu memilih memulai percakapan baru, gunakan `/exit` di tab lama yang sudah siaga lalu jalankan `ork start`. Riwayat tugas dan worker tetap terpisah dari percakapan.

## Memperbarui worker tanpa kehilangan percakapan

Langkah ini khusus worker Codex dan mempertahankan konfigurasi peluncurannya. Setelah memasang Ork terbaru, buka **Herdr → Ork → Board → Agen** atau **Monitor → Worker aktif**. Pilih worker bertanda **Versi lama**, simpan draf yang belum dikirim, lalu pilih **Perbarui worker → Lanjutkan**. Tombol juga tersedia di **Board → Detail tugas → Agen**. Pilih **Batal** untuk membiarkan proses lama berjalan. Sesi pengganti memakai Full Access sesuai pengaturan peluncuran Ork.

Dari terminal kontrol, ambil `workers[].session_id` dan `workers[].refresh_target` dari worker yang sama. Ganti `ID_SESI` dan `TARGET` dengan kedua nilai itu. Jika target belum tersedia, tunggu hingga worker siap dan periksa lagi.

```sh
ork status
ork refresh-worker ID_SESI --refresh-target TARGET
ork status
```

- Pastikan worker siaga, giliran terakhir sudah selesai, dan semua arahan serta pesan sudah dikonfirmasi. Pertanyaan **Tanya lagi** yang masih mengantre dapat menunggu pembaruan worker. Selesaikan dialog yang tertunda di tab asal. Ork menolak penutupan jika identitas terminal, giliran, tugas, revisi, model yang diminta atau percakapan lokal tidak dapat dipastikan. Panel mengirim `--refresh-target` sesuai snapshot yang dikonfirmasi.
- Ork mencocokkan log CLI yang dibuka proses melalui `lsof`, menyimpan ID percakapan sebelum menutup terminal dan menjalankan `codex resume` di folder asal. Alamat terminal dan PID berubah. ID sesi Ork, percobaan, tugas, cakupan, bukti, laporan dan slot tetap sama. Riwayat yang sudah tersimpan ikut dilanjutkan. Simpan sendiri draf yang masih ada di kotak input.
- Ork meminta worker membaca `assignment` untuk menyambungkan MCP. Hasil `refreshed` berarti MCP sudah terdaftar. Bila hasilnya `resumed`, tunggu sebentar lalu segarkan. Jika `awaiting_registration=true` tetap muncul, buka tab worker dan minta “Baca assignment sekali saja, lalu berhenti”. Periksa `verified=true` dan `runtime_current=true` serta pastikan pesan menunggu sambungan hilang.
- Jika peluncuran terputus, jalankan `ork recover --preview`. Untuk `refresh_pending`, periksa dialog pada tab pengganti lalu pilih **Lanjutkan pembaruan → Lanjutkan** atau ulangi `ork refresh-worker ID_SESI`. Ork memeriksa apakah pengganti sudah berjalan sebelum memulai proses. Bila identitas meragukan, biarkan sesi dan salinan tetap ada. Hindari melepas worker atau membuat tugas kedua.

Tugas yang sedang ditinjau tetap berstatus `review`. Berikan [arahan revisi](#meminta-revisi-saat-tugas-ditinjau) hanya jika pekerjaan perlu diubah. Untuk percobaan yang telah berakhir dan tugas terhambat, ikuti [serah terima](serah-terima.md).

## Koordinator berhenti

Jika koordinator sudah selesai dan ingin diganti, tutup dari terminal kontrol dengan `ork release ID_SESI_KOORDINATOR`. Jika sudah keluar sendiri, jalankan `ork start` dari direktori mana pun. Ork memeriksa identitas sesi dan mengganti koordinator hanya jika Herdr mencatatnya selesai. Koordinator aktif yang terverifikasi akan difokuskan kembali tanpa menerima prompt baru. Gunakan `ork recover --preview` jika proses dikarantina. Ork mengalihkan event yang belum dikonfirmasi. Worker dijalankan dengan `--outlive-parent`. Pulihnya proses sesudah restart Core tetap harus diverifikasi.

Jika proses **sudah dipastikan berhenti**, hilang dari Core, dan tidak ada peluncuran lain yang berjalan, `ork forget-missing ID_SESI --confirmed-stopped` menonaktifkan ikatan lama. Perintah ditolak bila terminal masih terdaftar. Periksa dulu menggunakan `hc ls --json --all` dan status lokal. Tugas baca yang terhambat dapat dikembalikan ke antrean dengan `ork retry-read ID_TUGAS REVISI`. Untuk melanjutkan tugas baca atau tulis beserta progresnya, pertahankan folder kerja dan ikuti [serah terima](serah-terima.md).

## Melanjutkan tugas terhambat

Saat worker berhenti, periksa dahulu [pemulihan otomatis oleh Claudia](serah-terima.md#pemulihan-oleh-claudia). Jika perlu serah terima manual dan sesi lama sudah dilepas, pilih **Board → Detail tugas → Serah terima**. Isi langkah tersisa dan pilih **Tinjau serah terima**. Setelah memeriksa perubahan, pilih **Jalankan pengganti**. Ork memeriksa ulang basis dan cakupan file. Periksa ID sesi pengganti di **Linimasa**. Jika basis atau daftar file harus berubah, buat tugas baru dan pertahankan salinan lama untuk ditinjau.

## Steering melalui MCP

Hanya Claudia memiliki alat `steer`. Untuk tugas `running` yang sudah menerima penugasan awal, kirim arahan tanpa `report_id`. Untuk tugas `review`, sertakan [ID laporan aktif](#meminta-revisi-saat-tugas-ditinjau). Baca `task_id` dan `attempt_id` dari `status`. Gunakan `message_id` yang sama untuk memeriksa kembali satu arahan. Contoh argumen

```json
{
  "task_id": "t0123456789abcdef",
  "attempt_id": "a0123456789abcdef",
  "message_id": "mobile-check-01",
  "message": "Periksa juga tabel di layar ponsel dan sertakan hasilnya dalam laporan."
}
```

Ork memeriksa identitas sesi dan membuat revisi instruksi dalam transaksi SQLite. Isi pesan disimpan dalam basis data lokal. Jangan sertakan rahasia. Teks pengguna tidak ditempel ke terminal. Herdr hanya mengirim notifikasi untuk membaca `assignment` melalui MCP. Saat agen bekerja, notifikasi ini menggunakan `hc send --if working`, termasuk pada giliran pertama. Untuk terminal siaga, Ork memeriksa ulang status dan memakai `--if idle`. Ork tidak mengirim Escape, Ctrl+C atau `--force`.

Periksa `workers[].steering`, `brief_revision` dan `acknowledged_revision` pada status. Jika pengiriman tidak pasti, jangan mengganti ID untuk mencoba lagi. Panggil `steer` dengan argumen yang sama untuk membaca bukti tersimpan tanpa mengirim pesan kedua. ID yang sama dengan isi berbeda ditolak. Ork menunggu konfirmasi sebelum menerima arahan lain untuk worker yang sama.

Worker memanggil `assignment` kemudian `ack` untuk revisi terbaru. Laporan dengan revisi yang belum dikonfirmasi ditolak. Claudia menerima satu event `steer_ack` melalui `next_events` lalu mengonfirmasinya dengan `ack_event`. Ork tetap menyimpan laporan dan keputusan secara terpisah. Arahan tambahan tidak mengubah mode baca, cakupan file, basis, atau izin penerbitan. Konfirmasikan keputusan di Inbox. Ork mengantrekan `follow_up` otomatis untuk worker asal.

### Meminta revisi saat tugas ditinjau

Untuk [laporan baca](verifikasi-tugas.md#bukti-laporan-baca) lama yang sudah tersimpan tetapi gagal ditinjau karena bukti kosong, gunakan alur revisi berikut selama sesi dan basis masih sesuai. Bila pengiriman ditolak sebelum laporan disimpan dan tugas masih `running`, worker dapat memperbaiki bukti langsung.

Jika muncul “Worker tujuan tidak sedang bekerja”, periksa status tugas. Worker yang siaga bisa saja sudah melapor. Untuk revisi atas permintaan pengguna, Claudia membaca `status` dan `report(task_id)`. Ketika statusnya `review`, Claudia memanggil `steer` dengan ID laporan aktif. Jika alat belum menerima `report_id`, [perbarui Claudia](#memperbarui-claudia-tanpa-kehilangan-percakapan).

```json
{
  "task_id": "t0123456789abcdef",
  "attempt_id": "a0123456789abcdef",
  "report_id": "laporan-tabel-01",
  "message_id": "revisi-tabel-01",
  "message": "Perbaiki tabel pada layar ponsel dalam file yang sudah diizinkan. Ulangi tes dan laporkan hasilnya."
}
```

Ork memeriksa laporan, sesi, basis, salinan dan izin. Tunggu pembaruan sesi atau tes yang masih berjalan. Jika hasil sudah terikat review dependensi, putaran review kode, QA terpisah atau tes gabungan, ikuti alur itu. Perubahan di luar cakupan membutuhkan tugas tersendiri.

Setelah arahan tercatat, tugas kembali ke `running`. Worker mengakui revisi baru, mengulang tes wajib dan menyerahkan laporan lengkap dengan ID baru. Laporan terdahulu tetap tersedia melalui `report(task_id, report_id)` dengan ID dari `timeline`. Laporan lama tidak dapat dipakai untuk menyetujui revisi baru. Ulangi permintaan dengan argumen yang sama bila perlu mengecek tanda terima. `send_message` tetap untuk diskusi teknis.

Jika integrasi tertahan dengan pesan `assess_semantics`, lihat `ork status` dan `ork timeline R1`. Minta Claudia melanjutkan [perbandingan pada pasangan aktif](kolaborasi.md#membandingkan-perilaku-tanpa-kunci). Untuk kutipan yang ditolak, baca ulang laporan sesuai urutan pertama dan kedua. Untuk ID usang, gunakan pasangan pengganti dari `semantic_pairs`. Jika tertahan pada `uncertain`, gunakan hasil investigasi yang lebih baru atau keputusan relevan yang sudah diterima. Jika keduanya melaporkan perilaku berbeda yang terbukti, perbaiki komponen yang menyimpang sesuai acuan. Pada audit baca saja, pertahankan temuan dan batas tugas. Jangan mengubah kode untuk meluluskan audit.

Saat muncul `semantic_conflict` atau `contract_conflict`, bandingkan kedua laporan terkini di `ork status` dan `ork timeline R1`. Tunggu review kode aktif. Setelah `PASS` independen, hanya konflik terdeteksi pada pasangan yang sesuai dapat membuka kembali laporan penulis yang sudah ditinjau lewat `resolve_conflict`. Tetap pertahankan ikatan dependensi, QA dan integrasi. Bila pekerja masih `running` setelah `partial_report`, periksa kemajuan tes yang tersisa sebelum mencoba pemulihan.

Untuk [koreksi atas dua laporan](kolaborasi.md#menyelesaikan-konflik-antar-worker), cari `conflict_revision` di `ork timeline R1`. Jika revisi ditolak, periksa kedua ID laporan, status sesi dan perubahan salinan. Jika revisi sudah diterima, tunggu laporan baru. Pertahankan bukti lama dan gunakan investigasi terarah bila masih berbeda. Jika [penyesuaian rencana](smart-queue.md#menyesuaikan-rencana-saat-tugas-masih-antre) ditolak karena revisi usang, baca `ork status` dan linimasa sebelum melanjutkan. Jangan membuat tugas pengganti hanya untuk mengulang penjadwalan.

### Pemulihan worker oleh Claudia

Jika penulis masih `review` dan ada event `code_review_paused`, periksa [jeda perbaikan](review.md#saat-perbaikan-dijeda). Periksa `adaptive_available` di `ork code-review status ID_TUGAS`. Jika Claudia sudah memulai perbaikan tambahan, tunggu laporan berikutnya. Gunakan **Board → Detail tugas → Review kode otomatis → Izinkan satu perbaikan** hanya bila masih dijeda dan ada langkah baru. Jika sesi penulis berhenti saat jeda, Ork memindahkan tugas ke `blocked` dan mempertahankan temuan untuk [serah terima](serah-terima.md). Periksa salinan dan laporan reviewer sebelum melanjutkan.

Saat worker melaporkan `BLOCKED`, Ork memberi tahu Claudia. Untuk permintaan yang sedang berjalan, Claudia membaca laporan aktif, bukti, linimasa dan hasil percobaan sebelumnya. Jika ia bisa mengatasi hambatan dalam cakupan tugas, ia memanggil MCP `resume_blocked`. Ini berlaku untuk tugas baca dan tulis, termasuk QA. Contoh argumen setelah memeriksa laporan dan memastikan data uji memang termasuk dalam tugas awal

```json
{
  "task_id": "t0123456789abcdef",
  "attempt_id": "a0123456789abcdef",
  "report_id": "riwayat-01",
  "diagnosis": "API mengembalikan nol entri karena tes baru membuka detail. Periksa pesan kosong, buat satu perubahan sah di data uji lokal lalu cocokkan nilai pada baris riwayat. Pastikan nilai yang salah membuat tes gagal."
}
```

Jika usulan mengubah kriteria yang kamu tetapkan, Claudia [mengaitkan keputusan Inbox dengan laporan](kolaborasi.md#keputusan-untuk-laporan-terhambat). Konfirmasikan pilihan sekali. Opsi lanjut mengirim arahan ke worker. Opsi tunda mempertahankan laporan. Untuk jawaban bebas, Claudia membaca maksudnya sebelum meneruskan. Tidak perlu membuka Monitor.

Ork mencocokkan ID tugas, sesi aktif, laporan, giliran terminal yang siaga, basis, berkas dan izin. Dialog terminal, pesan tertunda, perubahan salinan atau ikatan hasil yang menghalangi [revisi](#meminta-revisi-saat-tugas-ditinjau) tetap menghalangi pemulihan. Jika sesi sudah berhenti, gunakan [serah terima](serah-terima.md). Jika alat belum tersedia, [perbarui Claudia saat siaga](#memperbarui-claudia-tanpa-kehilangan-percakapan).

Di **Board → Detail tugas → Linimasa**, cari **pemulihan Claudia** dan tanda terima worker. Satu laporan menghasilkan paling banyak satu revisi. Memanggil alat dengan argumen identik mengembalikan tanda terima. Jika worker kembali terhambat, Claudia harus memeriksa bukti baru. Ork menolak diagnosis identik yang sudah dicoba pada sesi itu. Status `acked` berarti worker menerima arahan. Tetap tunggu hasil pengujian dan laporan baru sebelum review.

### Membatalkan tugas baca terhambat

Claudia dapat menutup kartu yang sedang dibahas atau termasuk dalam permintaan aktif tanpa konfirmasi tambahan. Contoh permintaan

> Claudia, periksa apakah tugas baca t0123456789abcdef masih diperlukan setelah formulir baru dirilis.

Claudia memeriksa `status`, `timeline` dan laporan bila ada. Hanya koordinator yang mendapat alat MCP `cancel_blocked`. Bila kamu sudah meminta pembatalan, Claudia langsung memprosesnya. Claudia juga boleh memutuskan sendiri jika tujuan dan versi tugas lama cocok dengan pekerjaan pengganti yang selesai dan teruji, serta tidak ada kriteria aktif yang ditinggalkan. Cantumkan bukti pengganti dalam alasan. Usia kartu, sesi yang berakhir atau PR yang digabung saja belum cukup.

Jika kamu meminta agar kartu dipertahankan atau dilanjutkan, Claudia mengikuti arahan itu. Jika bukti kurang, Claudia menyelidiki lebih dulu. Bila pembatalan akan menghilangkan persyaratan yang masih berlaku, keputusan tetap ada padamu. Perubahan ini mengatur cara Claudia memilih alat. Kartu lama di luar permintaan tidak disapu otomatis.

```json
{
  "task_id": "t0123456789abcdef",
  "attempt_id": "a0123456789abcdef",
  "revision": 7,
  "report_id": "formulir-qa-01",
  "reason": "Analisis hanya untuk formulir lama. Tugas t1111111111111111 mengganti formulir dan tes antarmuka run-123 lulus. Tidak ada kriteria aktif yang bergantung pada analisis ini."
}
```

Gunakan revisi tugas dan ID percobaan terakhir. Sertakan ID laporan `BLOCKED` jika ada. Hilangkan `report_id` bila worker berhenti sebelum melapor. Alasan wajib diisi, maksimal 400 karakter tanpa rahasia. Ork memeriksa semuanya dalam satu transaksi, termasuk saat ada serah terima bersamaan.

- Tugas harus berstatus `blocked`, bermode `read`, dan sesi worker sudah berakhir. Pembatalan ini tidak melepas terminal atau menjalankan worker baru.
- Ork menolak revisi atau laporan yang berubah, tugas tulis, pembaruan worker tertunda, keputusan terkait yang masih menunggu, verifikasi berjalan, hasil dependensi terikat atau tugas lain yang masih bergantung padanya. Alur khusus seperti workflow, tugas berkala, investigasi, reviewer otomatis, integrasi dan QA pasangan juga dikecualikan.
- Di **Kanban → Selesai**, periksa label **Dibatalkan**. Status tugas menjadi `cancelled` dan revisinya naik satu. Laporan asli tetap tersedia dengan hasil semula. Pembatalan bersifat final dan tidak meluluskan QA. Lihat alasan di **Board → Detail tugas → Linimasa** atau `ork timeline ID_PERMINTAAN`. Event `cancelled` dari Claudia mencatat koordinator dan ID laporan bila ada.

Jika respons hilang, baca status sebelum mengulang. Jika kamu masih memerlukan pemeriksaan itu, gunakan [serah terima](serah-terima.md) sebelum membatalkan. Untuk sesi Claudia lama yang belum mengenali alat ini, [perbarui saat siaga](#memperbarui-claudia-tanpa-kehilangan-percakapan).

### Melanjutkan laporan BLOCKED pada sesi QA yang sama

Sebagai cadangan manual untuk laporan QA yang belum terikat keputusan Inbox, periksa `ork status`, laporan terakhir dan diff. Ork membandingkan daftar file dengan laporan. Laporan tulis baru juga menyimpan sidik isi salinan. Jika salinan tidak dapat dibaca saat pelaporan, pemulihan ditahan. Untuk laporan lama tanpa sidik isi, cocokkan sendiri isi berkas dengan bukti worker.

Di **Ork → Monitor → Worker aktif**, cari worker QA bertanda **Terhambat**. Sesudah kendalanya diatasi, pilih **Lanjutkan QA → Ya, lanjutkan** untuk mengulang QA dalam cakupan dan izin semula. Tunggu tanda terima di **Linimasa**. Jika kamu memilih **Lepas sesi → Ya, lepas**, laporan tetap tersimpan dan kelanjutan pekerjaan memerlukan [serah terima](serah-terima.md). Pergantian terminal, giliran atau laporan membatalkan pilihan lama. Jika tombol tidak muncul, periksa status siaga, laporan aktif, pesan, verifikasi, keputusan dan pembaruan yang tertunda.

Untuk memberi arahan khusus dari terminal kontrol terpisah, ganti ID tugas, ID laporan aktif, ID pesan baru dan arahan berikut.

```sh
ork resume-qa t0123456789abcdef laporan-qa-01 ulang-qa-01 'Periksa build terbaru dan ulangi rencana QA semula.'
```

Perintah ini khusus operator. Tugas harus berstatus `blocked` dengan laporan `BLOCKED` dari sesi QA terverifikasi. Dialog terminal, perubahan basis, konflik cakupan dan ikatan hasil yang menghalangi [revisi](#meminta-revisi-saat-tugas-ditinjau) juga menghalangi pemulihan. Bila sesi lama sudah berhenti, ikuti [serah terima](serah-terima.md).

Tugas kembali ke `running` dengan ID tugas, sesi, folder dan izin yang sama. Ulangi perintah dengan argumen identik untuk membaca tanda terima tanpa mengirim arahan kedua. Tunggu `acked`. Worker perlu membaca `assignment`, mengakui revisi baru, [mengulang cek wajib](verifikasi-tugas.md) dan menyerahkan laporan lengkap dengan ID baru. Laporan lama tetap tersedia melalui `report(task_id, report_id)`. Pemulihan tidak menambah jatah perbaikan atau mengonfirmasi [tes gabungan](tes-gabungan.md).

## Pesan dan pembatalan

Periksa `runtime_current` di `ork status` untuk memastikan sesi memakai alat terbaru. Pembaruan panel tidak memulai ulang agen. Sesi lama tetap memakai kode MCP saat prosesnya diluncurkan. Untuk versi yang mendahului dukungan beberapa provider, [perbarui sesi Codex Claudia](#memperbarui-claudia-tanpa-kehilangan-percakapan) dan [worker Codex](#memperbarui-worker-tanpa-kehilangan-percakapan) saat masing-masing siaga.

Label sesi lama memuat riwayat dukungan fitur. Bagian `-qa2` menandai pemeriksaan bukti gabungan dan kesiapan server saat [cek ulang QA](verifikasi-tugas.md#memeriksa-qa-dengan-hasil-prasyarat). Bagian `-pr2-release` pada Claudia mencakup [koreksi nama branch](pengiriman-git.md#jika-nama-branch-berbenturan) dan [pelepasan otomatis worker Codex](monitor.md#melepas-sesi-secara-otomatis). Akhiran `-maint` menandai dukungan [perawatan Ork](#perawatan-ork-oleh-claudia) dan pemeriksaan slot terminal yang sudah berhenti. Sesi Full Access v8, v9 dan v10 tetap dapat bertukar pesan Inbox meski `runtime_current=false`.

Peluncur Codex hanya menonaktifkan `multi_agent`. [Periksa aplikasi dan plugin di terminal masing-masing](pstack.md#aplikasi-plugin-dan-server-mcp-codex). Jika alat bawaan melaporkan `The browser access host is unavailable`, coba `ork_browser` pada halaman uji. Untuk `ork_chrome`, periksa profil dan izin Playwright Extension secara terpisah. Jika Node berpindah atau paket MCP kehilangan berkas, pastikan Node.js 20+ dan pnpm tersedia, lalu jalankan kembali [`install.py --playwright-mcp`](qa-browser.md#memulihkan-paket-playwright-mcp) dengan Python instalasi Ork. Periksa kembali profil dan hasil `ork doctor`.

Jika hanya akses browser yang gagal, [pilih jalur browser sesuai kebutuhan](qa-browser.md#memilih-browser-di-herdr). Untuk aplikasi lokal, minta worker QA menjalankan `browser_qa`. Bila `@Chrome` sudah bekerja di Desktop, tidak perlu memasang ulang ekstensi hanya karena Codex CLI gagal menemukan host.

Pertanyaan lanjutan disimpan sampai sesi mendukung alat diskusi. Ork memeriksa ulang sesi dan menunggu terminal yang siap. Sesi yang sibuk, sedang berganti proses atau menampilkan dialog tetap dipertahankan. Jika Claudia belum aktif, jalankan `ork start`. Percakapan global yang belum selesai tersedia bagi Claudia pengganti.

1. Klik **Segarkan** atau jalankan `ork inbox` dan `ork status`. Periksa ID pertanyaan, agen, tugas dan [status percakapan](panduan-penggunaan.md#memeriksa-status-percakapan). Jika keputusan sudah tersimpan, jangan mengonfirmasi ulang.
2. Jika pengiriman belum pasti, periksa tab agen yang sesuai. Untuk `waiting_agent`, minta agen membaca `decision_thread` dengan ID pertanyaan dan menjawab lewat `reply_decision` hanya jika pertanyaan masih menunggu. Worker juga bisa melihat `inbox_decision_id` di `assignment` selama pertanyaan terbuka.
3. Untuk `decided`, minta worker membaca `assignment` dan mengakui revisi terbaru, atau minta Claudia memeriksa `next_events` dan `decision_thread` untuk keputusannya sendiri sebelum `ack_decision`. Jika sudah `resumed`, periksa perkembangan tugas tanpa mengulangi tindakan. Ork tidak mengirim ulang pemberitahuan diskusi yang sudah terkirim atau belum pasti secara otomatis.

- `pending` menunggu giliran. `sending` sedang mengirim. `sent` menunggu ACK. `uncertain` berarti hasil pengiriman tidak diketahui. Tinjau sesi dan event sebelum meminta koordinator membaca `next_events`, atau worker membaca `assignment`. Jangan mengirim ulang tugas yang sama.
- Pemberitahuan Inbox membawa ID event, ID keputusan bila diperlukan dan instruksi tetap. Teks pengguna dibaca lewat MCP. Core 0.1.23 menandai turn selesai sebagai dibaca ketika `hc read --lines 1` berhasil. Ork membuang keluarannya, memeriksa ulang identitas, lalu hanya mengirim pada kondisi `idle`. Tidak ada `--force`.
- `ork ask ID_KEPUTUSAN REVISI -- 'Pertanyaanmu'` membuka diskusi. `ork answer ID_KEPUTUSAN REVISI ID_OPSI` mengonfirmasi pilihan. Gunakan [format jawaban sendiri](kolaborasi.md#bertanya-dan-memutuskan-dari-terminal-kontrol) jika perlu. Jika revisi sudah berubah, baca kembali percakapan. Pertanyaan lama tetap bisa dijawab. `ork idea 'Teks tanpa rahasia'` menyimpan usulan.
- `ork cancel ID_TUGAS REVISI` menyimpan pembatalan tugas dan permintaan berhenti untuk percobaan aktif dalam satu transaksi. Saat terminal terpasang, Ork memeriksa identitasnya. Worker yang bekerja menerima interupsi. Worker siaga dengan giliran yang valid dan tanpa dialog dapat ditutup. Tidak ada reset, stash, atau pembersihan worktree otomatis.
- Jika hasil pembatalan memuat `stop_pending=true`, slot masih terpakai. Periksa dialog di terminal. Setelah Core pulih atau worker siaga, periksa `ork recover --preview` lalu jalankan `ork recover --apply` jika sesi cocok. Ulangi pemeriksaan setelah interupsi. Ork menunggu konfirmasi `finished` dari terminal yang sama. Jika terminal hilang, ikuti [langkah pemulihan](#saat-pekerjaan-tampak-berhenti) dan pastikan proses benar-benar berhenti sebelum menggunakan `forget-missing`.
- Untuk tugas lama yang sudah `cancelled` tetapi sesinya masih aktif, jalankan kembali `ork cancel ID_TUGAS REVISI` dengan revisi terbaru dari `ork status`. Pengulangan tidak menaikkan revisi atau mengirim ulang interupsi yang sudah dikonfirmasi pada giliran yang sama. Jika tugas itu QA wajib yang belum pernah berjalan, ikuti [pemulihan QA](verifikasi-tugas.md#menggunakan-worker-qa-terpisah).

## Kembali ke Herdr biasa

Jalankan `herdr-app do layout.switch --name main`. Untuk [PStack mandiri](pstack.md#memilih-mode-pstack), periksa `pstack-herdr --doctor` jika worker Herdr tidak muncul atau `pstack --doctor` untuk mode native Codex. Periksa terminal yang sudah ada sebelum mengulangi tugas. Ork tidak menambahkan daemon. Jika kamu pernah memilih **Hubungkan MCP AGY**, [pendaftaran global AGY](model.md#menghubungkan-agy-sekali) tetap tersimpan saat berpindah layout. Riwayat disimpan di `~/.local/share/ork`. Hindari menghapus database atau checkout saat ada proses aktif.
