# Backlog pengembangan Ork

[Indeks dokumentasi](README.md) · [Riwayat pengembangan](riwayat-pengembangan.md) · [Hasil verifikasi](verification.md)

Per 29 Desember 2026, **26 fitur sudah diimplementasikan** dan **tidak ada usulan tersisa**. ORK-007 [dikeluarkan dari daftar](riwayat-pengembangan.md#perubahan-sebelumnya). Nomor dan ID tetap mengikuti daftar awal.

## Empat fitur lanjutan yang sudah tersedia

Lihat [hasil dan batas pengujian](verification.md#empat-fitur-lanjutan) untuk membedakan pengujian langsung dan simulasi.

| No. | ID | Fitur | Kriteria selesai |
|---|---|---|---|
| 13 | ORK-024 | [Scheduled Agent](jadwal-berkala.md) | Pengguna dapat menjadwalkan pemeriksaan dependensi, audit kualitas kode atau laporan mingguan, menjeda jadwal dan melihat hasil setiap pelaksanaan. |
| 14 | ORK-025 | [Desktop Notifications](notifikasi.md) | macOS memberi tahu pengguna saat tugas selesai, gagal, terhambat atau membutuhkan keputusan. Notifikasi menyebut proyek dan tugas serta membuka detail yang sesuai di Ork. |
| 15 | ORK-026 | [Session Handoff](serah-terima.md) | Worker pengganti menerima ringkasan konteks, progres, keputusan, file terkait dan langkah tersisa. Ia dapat melanjutkan tugas dari hasil terakhir dengan cakupan izin yang sama. |
| 16 | ORK-027 | [Multi-Model Support](model.md) | Pengguna dapat memilih model yang tersedia secara terpisah untuk perencana, pelaksana, reviewer dan QA. Detail tugas mencatat model yang benar-benar digunakan oleh setiap peran. |

## Enam prioritas sedang yang sudah tersedia

| No. | ID | Fitur dan panduan | Kriteria selesai |
|---|---|---|---|
| 7 | ORK-018 | [Agent Live Timeline](kolaborasi.md#linimasa-permintaan) | Pengguna dapat mengikuti urutan aktivitas seluruh worker dalam satu permintaan, termasuk file yang dikerjakan, tes, diskusi dan kendala. Setiap entri menunjukkan waktu, worker dan tugas asal. |
| 8 | ORK-019 | [Project Knowledge Graph](peta-proyek.md) | Ork memetakan hubungan antar-repo, layanan, endpoint dan basis data. Saat sebuah endpoint berubah, Claudia dapat menunjukkan kandidat pemanggil yang terdampak beserta rujukan ke kode sumber. |
| 9 | ORK-020 | [Browser QA Agent](qa-browser.md) | Worker QA membuka aplikasi uji lokal lewat Playwright, mencoba alur formulir dan memeriksa tampilan. Laporan memuat langkah, hasil yang diharapkan, hasil aktual dan tangkapan layar. |
| 10 | ORK-021 | [Git Delivery Center](pengiriman-git.md) | Ork menyiapkan branch, pesan commit dan draf PR/MR yang memuat perubahan serta hasil tes. Pengguna dapat menyunting draf dan menentukan kapan melakukan push atau menerbitkan PR/MR. |
| 11 | ORK-022 | [Token Budget Management](monitor.md#anggaran-token) | Pengguna dapat menetapkan anggaran token per permintaan, proyek atau worker. [Monitor](monitor.md) memperingatkan mulai 80% dan menandai penggunaan yang belum terukur. |
| 12 | ORK-023 | [Reusable Worker Profiles](pstack.md#profil-worker) | Pengguna dapat menyimpan dan memakai ulang profil spesialis seperti Go Backend, Laravel, Nuxt, DBA, QA dan UI Designer. Setiap profil memuat instruksi dan daftar skill yang dapat ditinjau sebelum penugasan. |

## Enam prioritas tinggi yang sudah tersedia

| No. | ID | Fitur dan panduan | Kriteria selesai |
|---|---|---|---|
| 1 | ORK-012 | [AI Project Planner](workflow.md#merencanakan-pekerjaan-dengan-claudia) | Dari satu permintaan, Claudia menyusun draf [workflow](workflow.md) berisi pembagian tugas, proyek, worker, dependensi, perkiraan kebutuhan slot dan rencana tes. Pengguna dapat mengedit draf sebelum menjalankannya. |
| 2 | ORK-013 | [Automatic Integration Testing](tes-gabungan.md) | Ork menggabungkan hasil beberapa worker di lingkungan sementara, menjalankan tes BE dan FE, lalu menampilkan perintah, hasil dan revisi yang diuji. Pengguna memeriksa bukti sebelum mengonfirmasi [tes gabungan](local-write.md). |
| 3 | ORK-014 | [Conflict Detection](workflow.md#memeriksa-konflik-file) | Sebelum worker mulai, Ork membandingkan daftar file tugas tulis pada sumber yang sama. Jika jalur bertumpang tindih, pratinjau menunjukkan file dan tugas terkait agar pengguna dapat membagi ulang pekerjaan. |
| 4 | ORK-015 | [Self-Healing Workflow](tes-gabungan.md#mengizinkan-perbaikan-terbatas) | Saat tes gagal, Claudia menelusuri penyebabnya, mengembalikan temuan ke worker terkait dan menguji ulang perbaikan. Saat batas percobaan tercapai, Ork berhenti dan menampilkan riwayat kegagalan. |
| 5 | ORK-016 | [Smart Worker Management](smart-queue.md#kapasitas-reviewer) | [Smart Queue](smart-queue.md) menyesuaikan pembagian slot dengan kebutuhan tahap berikutnya, menyisakan kapasitas untuk reviewer dan menawarkan pelepasan sesi siaga yang sudah selesai. Pelepasan memerlukan persetujuan pengguna. |
| 6 | ORK-017 | [Checkpoint & Rollback](diff.md#restaurasi-setelah-penerapan) | Sebelum [menerapkan diff](diff.md), Ork menyimpan kondisi file yang terdampak. Pengguna dapat meninjau dan mengonfirmasi pemulihan. Ork memperingatkan jika ada suntingan yang lebih baru dan melindunginya dari penimpaan. |

## Delapan fitur lanjutan

Delapan fitur berikut sudah tersedia bersama ORK-001 dan ORK-002. Lihat [hasil dan batas pengujian](verification.md#delapan-fitur-lanjutan) untuk membedakan pemeriksaan langsung dan simulasi.

### Prioritas tinggi

| ID | Fitur | Status | Kriteria selesai |
|---|---|---|---|
| ORK-003 | Komunikasi antar-worker | [Tersedia](kolaborasi.md) | FE dapat menanyakan kontrak API kepada BE dalam satu permintaan. Claudia dapat melihat, menanggapi, dan menelusuri jawabannya. Pesan tidak mengubah izin atau menggantikan keputusan pengguna di Inbox. |
| ORK-004 | Review kode otomatis | [Tersedia](review.md) | Setelah implementasi, reviewer independen memeriksa perubahan dan tes. Temuan dengan lokasi file kembali ke pelaksana untuk diperbaiki. Hasil revisi diperiksa lagi sebelum review akhir. |
| ORK-005 | Workflow Builder | [Tersedia](workflow.md) | Tampilkan tahapan, dependensi, cabang paralel, dan penyebab tugas tertahan. Uji alur BE dan FE → QA → review → dokumentasi, termasuk pengembalian revisi. Gunakan ORK-001 dan ORK-002 untuk mengatur urutannya. |
| ORK-006 | Diff Viewer | [Tersedia](diff.md) | Tampilkan perubahan per file dan tandai pelanggaran cakupan. Pengguna dapat menerima atau menolak perubahan. Sebelum menerapkan hasil, periksa ulang basis dan cegah penimpaan perubahan lokal. Uji repo Git dan folder biasa. |
| ORK-008 | Project Memory | [Tersedia](kolaborasi.md) | Pengguna dapat meninjau, menyunting, dan menghapus keputusan arsitektur, aturan bisnis, dan kontrak API per proyek. Worker berikutnya hanya menerima catatan yang disetujui untuk proyek tersebut. |

### Prioritas sedang

| ID | Fitur | Status | Kriteria selesai |
|---|---|---|---|
| ORK-009 | Workflow Templates | [Tersedia](workflow.md) | Sediakan templat perbaikan bug, implementasi fitur, review MR, RCA, dan audit UI. Pengguna dapat menyesuaikan tahapan dan pekerja di ORK-005 sebelum memulai. |
| ORK-010 | Resource Monitor | [Tersedia](monitor.md) | Lengkapi rincian per worker dengan durasi, jumlah tugas, dan pemakaian sumber daya yang dapat dikaitkan ke prosesnya. Tampilkan biaya hanya bila ada sumber tarif dan data penggunaan yang memadai. Tandai data yang belum tersedia. |
| ORK-011 | Workspace Cleanup | [Tersedia](cleanup.md) | Tampilkan pratinjau sesi selesai, worktree atau salinan lama, serta ruang yang bisa dibebaskan. Lindungi sesi aktif dan hasil yang belum diamankan. Bersihkan hanya pilihan yang dikonfirmasi pengguna. |

## Pekerjaan sebelumnya

### ORK-001 · Tugas tulis BE dan FE saling menunggu

- [x] Claudia dapat memeriksa hasil BE sebelum FE berjalan. Hanya hasil tulis yang lulus dan masih sesuai pemeriksaan dapat dipakai. Review akhir untuk beberapa tugas tulis tetap memerlukan bukti tes gabungan dari pengguna. [Tes regresi](../tests/test_dependencies.py).

### ORK-002 · Smart Queue

- [x] Saat ada slot, tugas terjadwal yang siap berjalan sesuai prioritas dan urutan pembuatan. Reservasi serentak tetap mematuhi batas worker dan tidak menggandakan tugas. Sesi aktif dipertahankan. [Panduan](smart-queue.md) · [Tes gabungan dengan ORK-001](../tests/test_scheduler.py) · [Hasil verifikasi](verification.md#smart-queue-dan-review-dependensi).

### Monitor

Empat hasil berikut sudah tercatat dalam [panduan Monitor](monitor.md) dan [hasil pengujian](verification.md#monitor-dan-kapasitas-worker).

- [x] **Batas worker paralel** dapat diatur dari 1 sampai 32 dengan nilai awal 4. Penurunan batas mempertahankan sesi yang sedang aktif.
- [x] **Pelacakan penggunaan Codex** menampilkan kuota lokal, waktu reset bila tersedia, token per percakapan Ork yang terukur, dan total tercatat.
- [x] **Peringatan disk** muncul saat volume data Ork mencapai ambang pemakaian. Nilai awal 90%.
- [x] **Peringatan CPU** muncul saat beban seluruh komputer mencapai ambang secara berkelanjutan. Nilai awal 90% selama sekitar 20 detik.
