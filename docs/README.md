# Dokumentasi Ork

Ork menjalankan agen Codex, Claude Code dan AGY di Herdr. **Claudia** adalah koordinator yang menerima permintaanmu. Ia membagi pekerjaan kepada agen pelaksana (worker), memeriksa laporan mereka, lalu merangkum hasilnya. Secara bawaan, pelaksana, reviewer dan QA memakai provider Claudia dengan model dan tingkat penalaran bawaan provider itu. Untuk Codex, Ork mengutamakan pengaturan subagen di `[agents]` dalam `config.toml`. Satu permintaan bisa mencakup beberapa proyek.

| Saya ingin… | Buka |
|---|---|
| Menyiapkan development, memeriksa versi sesi dan menguji cadangan | [Kesiapan operasional](kesiapan-operasional.md) |
| Mengetahui perubahan terbaru dan rilis sebelumnya | [Riwayat pengembangan dan batas pengujian](riwayat-pengembangan.md) |
| Mengetahui tes yang sudah gagal sebelum perubahan dan memulihkan server uji | [Pemeriksaan awal](lingkungan-development.md) · [Fase 12 di Herdr](evaluasi-otonomi.md#fase-dua-belas-diskon-dan-server-uji) |
| Memeriksa pemulihan dan pertanyaan berulang | [Fase 11 di Herdr](evaluasi-otonomi.md#fase-sebelas-reservasi-stok-dan-pemulihan) · [Penyaringan keputusan](kolaborasi.md#penyaringan-dan-penggunaan-ulang-keputusan) · [Serah terima oleh Claudia](serah-terima.md#pemulihan-oleh-claudia) |
| Menilai otonomi Claudia saat memperbaiki backend dan widget | [Uji tiga fase](evaluasi-otonomi.md) · [Konflik literal](evaluasi-otonomi.md#fase-empat-dua-paket-dengan-kontrak-berbeda) · [Konflik semantik](evaluasi-otonomi.md#fase-lima-konflik-semantik-tanpa-kunci) · [Perilaku aktual](evaluasi-otonomi.md#fase-enam-verifikasi-perilaku-lintas-worker) · [Skenario otomatis](evaluasi-otonomi.md#fase-tujuh-skenario-otomatis) · [Backend dan frontend lintas bahasa](evaluasi-otonomi.md#fase-delapan-backend-dan-frontend-lintas-bahasa) |
| Meninjau usulan satu Claudia per proyek di T3 Code | [Rangkuman dan mockup](t3-code.md) · [Backlog ORK-048 sampai ORK-059](backlog.md#claudia-per-proyek-di-t3-code) |
| Memeriksa kriteria selesai ORK-028 sampai ORK-047 | [Backlog PStack dan Build the Lever](backlog.md#pstack-dan-build-the-lever) |
| Menentukan tes wajib, membandingkan bukti atau mengizinkan satu perbaikan | [Verifikasi tugas](verifikasi-tugas.md) · [Kapan QA lanjut tanpa persetujuan](verifikasi-tugas.md#kapan-agen-langsung-melanjutkan) |
| Menemukan alat, skenario dan fitur proyek | [Katalog proyek](katalog-proyek.md) · [Peta Ork](../ork-features.json) · [Skill verifikasi Ork](../ork-verification.md) |
| Mereproduksi bug, menguji regresi atau mengukur latensi API | [Laboratorium lokal](laboratorium.md) |
| Memeriksa arsitektur, mutu hasil agen, pola berulang dan kapasitas worker | [Mutu dan kapasitas](mutu.md) |
| Menelusuri fitur yang sudah selesai dan panduan terkait | [Riwayat backlog Ork](backlog.md#empat-fitur-lanjutan-yang-sudah-tersedia) |
| Mendaftarkan repo Git atau folder biasa dari panel Ork | [Tambah proyek di Herdr](panduan-penggunaan.md#menambahkan-proyek-di-herdr) |
| Mengganti alias proyek tanpa memindahkan folder | [Edit alias di Herdr](panduan-penggunaan.md#mengubah-alias-proyek) · [Periksa hasil](recovery.md#memeriksa-perubahan-alias) |
| Menghapus proyek dari daftar tanpa menghapus file | [Hapus proyek di Herdr](panduan-penggunaan.md#menghapus-proyek-dari-daftar) · [Aktifkan kembali](recovery.md#mengaktifkan-kembali-proyek) |
| Memasang Ork dan mencoba tugas pertama | [Panduan penggunaan dari awal sampai review](panduan-penggunaan.md) |
| Menemukan pesan, ide, referensi dan tugas di Herdr | [Inbox dan Kanban di bilah atas](panduan-penggunaan.md#inbox-dan-kanban-di-bilah-atas) · [Pemeriksaan tampilan](../design-qa.md) |
| Memeriksa plugin Codex dan akses aplikasi | [Konfigurasi per sesi](pstack.md#aplikasi-plugin-dan-server-mcp-codex) · [Hasil uji langsung](verification.md#inbox-kanban-dan-alat-codex-di-herdr) |
| Bertanya kepada Claudia atau worker sebelum mengonfirmasi pekerjaan | [Diskusi dan keputusan di Inbox](panduan-penggunaan.md#membandingkan-pilihan-jawaban) · [Status percakapan](panduan-penggunaan.md#memeriksa-status-percakapan) · [CLI dan MCP](kolaborasi.md#keputusan-pengguna-di-inbox) |
| Melihat agen di Explorer dan menyaring tugas di panel Ork | [Tampilan kedua sidebar](sidebar-ork.png) · [Filter Board dan riwayat](panduan-penggunaan.md#menyaring-tugas-dan-membaca-riwayat) · [Melipat bagian sidebar](panduan-penggunaan.md#melipat-bagian-sidebar) |
| Memahami cara Claudia menangani laporan `BLOCKED` dan meneruskan pilihan Inbox | [Pemulihan worker oleh Claudia](recovery.md#pemulihan-worker-oleh-claudia) · [Keputusan untuk laporan terhambat](kolaborasi.md#keputusan-untuk-laporan-terhambat) |
| Melanjutkan tugas terhambat dari salinan terakhir | [Serah terima tugas worker](serah-terima.md) |
| Menutup kartu baca lama yang masih terhambat setelah sesi berakhir | [Pembatalan melalui Claudia](recovery.md#membatalkan-tugas-baca-terhambat) |
| Membuka tugas dari pemberitahuan di macOS | [Notifikasi tugas](notifikasi.md) |
| Menjadwalkan audit dan laporan rutin | [Jadwal berkala](jadwal-berkala.md) |
| Mengatur provider, model dan tingkat penalaran per peran atau per tugas | [Model agen](model.md) |
| Meninjau draf Claudia, memeriksa konflik file atau mengedit tahapan dan templat | [Workflow dari Board dan CLI](workflow.md) |
| Mendeteksi konfigurasi E2E, menguji beberapa halaman dan menyimpan regresi | [Panduan end-to-end](e2e.md) · [Uji dua halaman di Herdr](evaluasi-otonomi.md#fase-sepuluh-reservasi-dan-regresi) |
| Menguji hasil gabungan dan meminta perbaikan terbatas | [Agen pelaksana tes gabungan](tes-gabungan.md#agen-pelaksana-tes-gabungan) · [Skenario lintas bahasa](tes-gabungan.md#skenario-otomatis-lintas-bahasa) · [Perilaku lintas-worker](tes-gabungan.md#memeriksa-perilaku-lintas-worker) · [Konfirmasi otomatis dengan reviewer](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer) |
| Menguji halaman dari perubahan DEV dan QA atau melanjutkan tugas QA terhambat | [Server uji sementara](qa-browser.md#menjalankan-server-untuk-salinan-gabungan) · [Lanjutkan sesi QA](recovery.md#melanjutkan-laporan-blocked-pada-sesi-qa-yang-sama) |
| Mengirim pertanyaan teknis dan menyimpan keputusan yang disetujui | [Pesan antar-worker dan memori proyek](kolaborasi.md) |
| Menyesuaikan urutan setelah mendapat bukti baru | [Perubahan rencana tugas](smart-queue.md#menyesuaikan-rencana-saat-tugas-masih-antre) |
| Menangani dua laporan yang bertentangan | [Perbandingan tanpa kunci](kolaborasi.md#membandingkan-perilaku-tanpa-kunci) · [Koreksi teknis antar-worker](kolaborasi.md#meminta-koreksi-teknis) |
| Memeriksa perbaikan otomatis dan menangani temuan berulang | [Review kode otomatis](review.md) · [Jeda perbaikan](review.md#saat-perbaikan-dijeda) |
| Menghitung pertanyaan pengguna, waktu tunggu dan putaran review | [Interupsi Inbox](kolaborasi.md#mengukur-interupsi-inbox) |
| Memeriksa perubahan, menerapkan, menolak atau memulihkan hasil | [Diff per tugas dan gabungan](diff.md) |
| Memeriksa ruang dan menghapus salinan yang aman | [Pembersihan salinan](cleanup.md) |
| Menjalankan BE lalu FE, mengatur prioritas atau menjeda jadwal | [Smart Queue dan review dependensi](smart-queue.md) |
| Membersihkan slot terminal `finished` dan mengizinkan Claudia memperbaiki Ork | [Pemeriksaan otomatis](monitor.md#saat-terminal-worker-berhenti) · [Izin perawatan](recovery.md#perawatan-ork-oleh-claudia) |
| Menangani worker macet meski status tugas masih berjalan | [Penilaian Claudia](monitor.md#penilaian-claudia-saat-worker-macet) · [Melanjutkan sesi QA](recovery.md#melanjutkan-laporan-blocked-pada-sesi-qa-yang-sama) |
| Membebaskan slot worker Codex secara otomatis setelah tugas selesai | [Lepas otomatis di Monitor dan CLI](monitor.md#melepas-sesi-secara-otomatis) · [Jika sesi masih aktif](recovery.md#saat-slot-worker-penuh) |
| Mengatur jumlah worker dan peringatan, melihat kuota Codex dan token | [Monitor, kapasitas dan penggunaan](monitor.md) |
| Menyimpan instruksi spesialis dan meninjau skill sebelum penugasan | [Profil worker](pstack.md#profil-worker) |
| Melihat aktivitas worker lintas proyek untuk satu permintaan | [Linimasa permintaan](kolaborasi.md#linimasa-permintaan) |
| Menerima peringatan penggunaan per permintaan, proyek atau worker | [Anggaran token](monitor.md#anggaran-token) |
| Menemukan pemanggil endpoint dengan rujukan file dan baris | [Peta proyek](peta-proyek.md) |
| Menggunakan browser terpisah per worker atau profil Chrome yang sudah login | [Pasang Playwright MCP](qa-browser.md#playwright-mcp-di-herdr) · [Uji langsung di Herdr](verification.md#playwright-mcp-di-herdr) |
| Menguji formulir lokal atau mengatasi host browser yang tidak tersedia | [Pilihan browser di Herdr](qa-browser.md#memilih-browser-di-herdr) · [Hasil uji perbandingan](verification.md#perbandingan-akses-browser-pada-30-desember-2026) |
| Meninjau PR atau MR dari Claudia atau mengatur pengiriman sendiri | [Pengiriman Git](pengiriman-git.md) · [Nama branch berbenturan](pengiriman-git.md#jika-nama-branch-berbenturan) |
| Memilih PStack native, PStack Herdr atau Claudia | [Perintah dan mode PStack](pstack.md#memilih-mode-pstack) · [Skill untuk Claudia dan worker](pstack.md#panduan-awal) |
| Memahami izin per file, worktree Git, salinan folder dan tes gabungan | [Perubahan lokal](local-write.md) |
| Mengambil daftar PR, MR atau tugas pribadi | [Sinkronisasi GitHub, GitLab dan ClickUp](connectors.md) |
| Memperbarui satu worker Codex tanpa kehilangan progres atau percakapan | [Perbarui worker](recovery.md#memperbarui-worker-tanpa-kehilangan-percakapan) |
| Meminta revisi pada worker yang sudah melapor | [Arahan saat tugas ditinjau](recovery.md#meminta-revisi-saat-tugas-ditinjau) |
| Melanjutkan tugas macet, memperbarui Claudia atau memeriksa sesi yang hilang | [Pemulihan sesi](recovery.md) |
| Memeriksa siklus impor dan transaksi Ork | [Pemisahan modul dan uji paralel](verification.md#pemisahan-modul-dan-uji-paralel) · [Angka tiap tahap dan hasil worker](struktur-checks.json) |
| Menguji ulang pemulihan diff, salinan, laporan baca, kapasitas QA dan Board | [Regresi arsitektur lokal](verification.md#regresi-arsitektur-lokal) · [Uji ulang P0 dan P2](verification.md#uji-ulang-p0-dan-p2-pada-30-desember-2026) · [Uji langsung Claudia dengan empat worker](verification.md#uji-langsung-claudia-dengan-empat-worker) |
| Menelusuri bukti uji dan alasan perubahan | [Regresi QA, pemasangan, Git dan Inbox](verification.md#regresi-qa-pemasangan-git-dan-inbox) · [Verifikasi per versi](verification.md) · [Log keputusan](decisions.tsv) |
| Memperbarui dokumentasi saat mengubah fitur | [Aturan kerja Ork](../AGENTS.md) |

## Jika Ork sudah terpasang

Claudia dan worker baru memakai **Full Access**, termasuk saat menganalisis proyek. Gunakan proyek tepercaya.

Di terminal biasa, jalankan `ork project list` lalu `ork start`. Pilih alias dari daftar untuk menggantikan `aplikasi` dalam contoh pesan ini. Jika daftar masih kosong, ikuti [latihan dengan satu file](panduan-penggunaan.md).

> Claudia, periksa proyek `aplikasi` tanpa mengubah file. Temukan cara menjalankan tes dari dokumentasi dan konfigurasi proyek. Tunjukkan file dan baris yang mendukung jawabanmu.

Di Herdr, pilih nama agen pada **Explorer** di kiri untuk membuka terminalnya. Di kanan atas, klik **Inbox** untuk menjawab pertanyaan, **Kanban** untuk memeriksa antrean atau **Ork → Board** untuk membaca laporan.

Untuk tugas tulis, lihat lokasi hasil di **Board → Detail tugas → Folder kerja**. Pada repo Git yang didukung, Claudia [membuka PR atau MR](pengiriman-git.md) dari salinan yang sudah ditinjau. Untuk menyalin hasil ke folder asal, pilih **Lihat diff → Terima → Terapkan ke sumber**.

[Hasil uji Claudia dan dua worker](team-checks.json) · [Letak Inbox, Kanban dan Ork](navigation.png) · [Referensi utama proyek](../README.md)
