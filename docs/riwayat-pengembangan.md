# Yang sudah dikerjakan di Ork

[Indeks dokumentasi](README.md) · [Panduan penggunaan](panduan-penggunaan.md) · [Backlog pengembangan](backlog.md)

Riwayat rilis mencakup [versi sumber 1.7.0](../pyproject.toml) dan [catatan pengujian 28–31 Desember 2026](verification.md). Perubahan setelahnya dicatat terpisah. Angka dan sesi pada bukti uji menggambarkan kondisi saat pengujian berlangsung.

## Perubahan setelah 1.7.0

### Fase 12, pemeriksaan awal dan pemulihan lingkungan

- Claudia kini bisa [membandingkan kegagalan sebelum dan sesudah perubahan](panduan-penggunaan.md#memeriksa-kondisi-awal). Tes awal berjalan sekali untuk tugas tulis dengan perintah langsung wajib yang cocok. `preflight: false` pada alat melewati eksekusi tambahan. Hasil awal tidak meluluskan tugas.
- [Katalog](lingkungan-development.md) mengatur pemeriksaan konfigurasi, dependensi dan SQLite lokal serta persiapan per salinan. Server sementara dapat menghindari port sibuk dan pulih satu kali setelah putus terverifikasi. Ork mengingat strategi port yang berhasil dan memeriksa ulang kecocokan lingkungan.
- Lihat [uji langsung di Herdr](evaluasi-otonomi.md#fase-dua-belas-diskon-dan-server-uji). Untuk menguji ulang dengan Git, folder biasa, server loopback dan data fiktif, jalankan `python3.12 -B -m unittest tests.test_preflight tests.test_catalog tests.test_structure`.

Hasil lokal mencakup 874 tes Python yang lulus setelah pengujian ulang per modul, termasuk 18 tes pemeriksaan awal. Tiga modul terkait pembaruan sesi mendeteksi perubahan kode saat rangkaian pertama masih berjalan. Seluruh 57 tes ketiga modul lulus setelah kode stabil. Sebanyak 115 tes panel Node juga lulus.

### Fase 11, keputusan dan pemulihan Claudia

- Agar pertanyaan metode teknis tidak menyela pekerjaan, [Ork menyaring permintaan keputusan](kolaborasi.md#penyaringan-dan-penggunaan-ulang-keputusan), meneruskan konsultasi worker ke Claudia dan mengenali pilihan terkonfirmasi dalam cakupan yang sama. Claudia dapat menarik klarifikasi usang yang belum ditanggapi setelah tugas terkait berakhir. Tabel tambahan `decision_bindings` menyimpan kunci dan kaitan tugas. Riwayat lama tetap tersedia.
- Setelah sesi berakhir, Ork memberi tahu Claudia. Ia dapat [memulihkan satu worker](serah-terima.md#pemulihan-oleh-claudia) dengan memeriksa ulang pratinjau. Setelah dua perbaikan awal, [perbaikan adaptif](review.md#saat-perbaikan-dijeda) memerlukan pengurangan temuan, perubahan isi dan diagnosis dengan cara uji ulang. Izin dan syarat review akhir tetap berlaku.
- [Panduan penggunaan](panduan-penggunaan.md#keputusan-teknis-claudia) memuat contoh permintaan. Periksa enam hitungan baru di `coordination` melalui `ork metrics --request R1` dan alasan tindakan melalui `ork timeline R1`. Perbarui sesi lama saat siaga agar memakai alat serta instruksi baru.
- [Tiga skenario Herdr](evaluasi-otonomi.md#fase-sebelas-reservasi-stok-dan-pemulihan) membedakan langkah simulasi dari hasil langsung. Untuk menguji tanpa Herdr, jalankan `python3.12 -B -m unittest tests.test_decision_threads tests.test_handoff tests.test_reviews tests.test_mcp`. Setelah pengujian ulang modul yang terdampak perubahan sumber, seluruh 856 tes Python yang ditemukan dan 115 tes panel Node lulus.

### Pembatalan worker, pasangan QA wajib dan kompatibilitas SQLite

- `ork cancel` menyimpan permintaan berhenti per percobaan. Balasan peluncuran yang terlambat dan `recover --apply` dapat melanjutkannya. Ork memeriksa identitas terminal dan mempertahankan slot sampai proses dipastikan berhenti. [Langkah pemulihan](recovery.md#pesan-dan-pembatalan).
- Penulis yang masih memerlukan QA wajib tetap memiliki pasangan. Untuk data lama, `retry-read` dapat [memulihkan QA yang belum pernah berjalan](verifikasi-tugas.md#menggunakan-worker-qa-terpisah) tanpa mengganti ID atau meluluskan tes.
- `ork status` menghitung waktu antrean dan mengurutkan referensi Inbox menggunakan `strftime` agar SQLite 3.37.2 dapat memproses kedua kueri. Periksa dengan `python3 -B -m unittest tests.test_dashboard tests.test_auto_release tests.test_verification`. Tes lokal mencakup simulasi Core, penundaan penghentian, verifikasi browser dan urutan waktu lintas sumber.
- Uji langsung Herdr Core 0.1.23 menggunakan proses `sleep` dalam proyek sementara. Slot tetap terpakai saat proses hidup dan dapat dipakai kembali sesudah `finished`. Interupsi agen model diuji dengan simulasi.
- Hasil lokal Python 3.12.13 dengan SQLite 3.54.0 mencakup 847 tes lulus dari 76 modul setelah pengujian ulang per modul. Tes lintas bahasa memakai pytest, Node dan PHPUnit dengan keluaran teks. Pada SQLite 3.37.2, 148 tes terpilih lulus termasuk pemulihan setelah membuka ulang penyimpanan. CLI menampilkan status kosong dan satu tugas. Panel Node lulus 115 tes dan `herdr-app check herdr/mods/ork-codex` berhasil.

### Penutupan kartu yang sudah digantikan

Sebelumnya Claudia meminta izin untuk menutup pemeriksaan lama meski pekerjaan penggantinya sudah tuntas. Kini panduan koordinator serta deskripsi MCP `request_decision` dan `cancel_blocked` mengarahkan Claudia untuk [menutup kartu tanpa konfirmasi ulang](recovery.md#membatalkan-tugas-baca-terhambat) jika pengguna sudah meminta pembatalan atau ada bukti pengganti yang memadai. Claudia mencatat alasan dan tetap menghormati instruksi mempertahankan kartu serta kriteria aktif. Pemeriksaan transaksi dan status laporan QA tetap berlaku. Jalankan `python3.12 -B -m unittest tests.test_skill_routing tests.test_scheduler` untuk memeriksa instruksi dan batas akses.

**Uji langsung di Herdr.** Setelah sesi dilanjutkan dengan instruksi baru, Claudia membatalkan satu kartu analisis formulir lama tanpa menerima jawaban Inbox. Linimasa mencatat tugas pengganti, hasil Playwright dan integrasi serta celah pemeriksaan tampilan dan urutan fokus versi lama. Hasil laporan tetap `BLOCKED`. Pertanyaan koordinator yang sudah terbuka sebelum pembaruan diarsipkan terpisah tanpa jawaban setelah pencadangan. Alat `cancel_blocked` tidak menutup pertanyaan global secara otomatis.

### Pembatalan tugas baca terhambat lewat Claudia

Sebelumnya, setelah worker berhenti, Claudia tidak mempunyai alat untuk menutup pemeriksaan lama yang sudah tidak diperlukan. Kini koordinator dapat memakai [`cancel_blocked`](recovery.md#membatalkan-tugas-baca-terhambat) atas permintaan pengguna. Ork mengikat pembatalan ke tugas baca biasa, revisi, percobaan terakhir dan laporan jika tersedia. Alasan masuk ke linimasa. Hasil QA asli tetap tersimpan. Perintah operator `ork cancel` tetap tersedia secara terpisah.

Jalankan `python3.12 -B -m unittest tests.test_scheduler tests.test_skill_routing tests.test_timeline` untuk memeriksa akses alat, pembatalan dan penolakan saat status berubah. Dalam simulasi pada salinan database berisi 40 tugas, model Kanban memindahkan satu kartu QA dari **Dikerjakan → Terhambat** ke **Selesai → Dibatalkan**. Seluruh 59 laporan dan 39 tugas lain tetap sama. Simulasi ini tidak membatalkan kartu di sesi harian.

### Kesiapan operasional fase 1–10

Pada 2 Januari 2027, uji di worktree proyek Git menemukan kegagalan reviewer setelah pengguna mempercayai folder baru. Codex mencatat pilihan itu di profil penalaran. Pemeriksaan Ork sebelumnya mengharuskan profil berisi tepat satu kunci. Kini Ork juga menerima [entri kepercayaan proyek terbatas](model.md#profil-penalaran-saat-peluncuran) tanpa menulis ulang berkas atau mengubah pilihan operator. Smart Queue mencatat penyebab kegagalan provider yang sudah pasti di `queue_error`. Balasan peluncuran yang hilang tetap memerlukan pemeriksaan terminal sebelum pemulihan.

Lihat [pemeriksaan operasional dan uji langsung](kesiapan-operasional.md) untuk prosedur Git, backup, instalasi, katalog dan hasil pengembangan di Herdr. Jalankan `python3.12 -B -m unittest tests.test_providers tests.test_scheduler tests.test_startup tests.test_handoff` untuk memeriksa regresi.

### Fase sepuluh otonomi Claudia

Pada 2 Januari 2027, Ork menambahkan [deteksi konfigurasi E2E](e2e.md#mendeteksi-konfigurasi), navigasi hingga empat halaman dan regresi otomatis. Penyiapan satu halaman sebelumnya memerlukan pemetaan manual dan belum memeriksa apakah aplikasi membawa hasil API ke langkah berikutnya. `ork catalog e2e api web` menyiapkan draf dari sumber asli tanpa menjalankan aplikasi. Operator tetap meninjau perintah dan rumus. Mode `schema_only` menandai halaman tanpa rumus.

Ork memeriksa setiap POST di sesi browser yang sama untuk satu masukan. Setelah konfirmasi perbaikan, kasus gagal disimpan di metadata dan dipakai kembali pada integrasi yang cocok. Periksa `ork catalog regressions api` dan status integrasi. Lihat [uji langsung Herdr](evaluasi-otonomi.md#fase-sepuluh-reservasi-dan-regresi). Jalankan `python3.12 -B -m unittest -v tests.test_e2e tests.test_e2e_flow` dalam lingkungan QA untuk menguji kedua format.

### Fase sembilan otonomi Claudia

Pada 2 Januari 2027, Ork menambahkan [tes end-to-end dari browser sampai API](e2e.md) pada integrasi otomatis. Perbandingan fungsi saja tidak menguji payload yang dikirim formulir atau angka yang ditampilkan. Opsi katalog `e2e` mengizinkan server loopback, memilih operasi, memetakan tampilan dan menetapkan rumus bisnis. Ork membentuk kasus dari OpenAPI dan menjalankan browser terpisah untuk setiap masukan. Keluaran yang sama di API dan UI tetap bisa gagal terhadap aturan bisnis.

Validator respons bersama kini menerima objek dan array bertingkat dengan batas kedalaman dan jumlah elemen. Modul server sementara dipakai bersama dengan QA lama. Lihat `runs[].e2e`, event `behavior_check` dan metrik `coordination.e2e_checks`. Konfirmasi membutuhkan bukti terbaru dan tes ulang mempertahankan rencana. Katalog tanpa opsi baru tetap memakai izin sebelumnya.

Lihat [hasil langsung Herdr](evaluasi-otonomi.md#fase-sembilan-checkout-dari-browser-sampai-api). Untuk pengujian lokal, jalankan `python3.12 -B -m unittest tests.test_e2e tests.test_qa_local tests.test_scenario_languages tests.test_behavior` dalam lingkungan QA.

### Fase delapan otonomi Claudia

Pada 2 Januari 2027, Ork memperluas [generator skenario lintas bahasa](tes-gabungan.md#skenario-otomatis-lintas-bahasa) ke pytest, Node.js untuk JavaScript dan TypeScript, serta PHPUnit. Sebelumnya generator mengandalkan contoh bersama di unittest. Untuk proyek dengan sedikit contoh, Ork kini dapat mencocokkan operasi POST di `openapi.json`, memeriksa tipe dan struktur sederhana, membuat masukan dari batas serta enum, lalu memeriksa respons terhadap skema. Dua fungsi yang sama-sama menghasilkan bentuk respons keliru menahan konfirmasi.

Perintah [katalog](katalog-proyek.md#penemuan-tes-lintas-bahasa) tetap sama. Lihat `frameworks`, `contract`, `bindings` dan `invalid_responses` pada `runs[].generated_scenarios` di `ork integration status R1`. Tes ulang menjaga pemetaan dan masukan awal. Lihat [hasil uji Herdr](evaluasi-otonomi.md#fase-delapan-backend-dan-frontend-lintas-bahasa). Untuk regresi lokal jalankan `python3.12 -B -m unittest tests.test_scenario_languages tests.test_auto_scenarios tests.test_behavior`. Tes eksekusi lintas bahasa memerlukan `pytest`, `node` dan `phpunit` di PATH.

### Fase tujuh otonomi Claudia

Pada 2 Januari 2027, Ork mulai [membuat skenario otomatis untuk fungsi Python](tes-gabungan.md#skenario-otomatis-lintas-bahasa). Sebelumnya, perbandingan keluaran memerlukan daftar masukan dan program pembanding khusus di proyek. Kini, saat katalog sudah mengizinkan [penemuan tes umum `unittest`](katalog-proyek.md#penemuan-tes-lintas-bahasa), Ork dapat memasangkan fungsi penulis yang berbeda, membaca contoh yang sama dari tes asli, menyusun kasus batas dan menguji setiap fungsi di salinan gabungan. Alat dengan `behavior` eksplisit tetap memakai pengaturan operator.

- `ork integration status R1` memuat `runs[].generated_scenarios` bila ada kecocokan. Bandingkan `seeds`, `cases`, `mismatches` serta `examples`. Keluaran berbeda menahan konfirmasi walaupun tes tiap proyek lulus. Tes ulang biasa mempertahankan daftar masukan.
- `ork timeline R1` menampilkan `behavior_check` dan `detail.generated` untuk perbandingan otomatis. `ork metrics --request R1` menghitung kelompok tersebut di `coordination.generated_checks`. Ganti `R1` dengan ID permintaan.
- [Evaluasi langsung di Herdr](evaluasi-otonomi.md#fase-tujuh-skenario-otomatis) memakai paket parkir dan penyimpanan tanpa `behavior`. Untuk regresi lokal, jalankan `python3.12 -B -m unittest tests.test_auto_scenarios tests.test_behavior tests.test_runs tests.test_catalog` dan `node --test tests/panel.mjs`.

### Fase enam otonomi Claudia

Pada 2 Januari 2027, Ork menambahkan [perbandingan keluaran aktual](tes-gabungan.md#memeriksa-perilaku-lintas-worker) untuk menemukan selisih yang luput dari laporan dan tes lokal. Claudia menerima cuplikan diff penulis di `semantic_pairs`. Perintah gabungan yang memiliki [izin `behavior`](katalog-proyek.md#menyiapkan-masukan-lintas-worker) mendapat masukan seragam dan daftar target aktif. Ork membandingkan hasil, memeriksa sidik jari file dan menahan konfirmasi bila ada perbedaan. Izin katalog lama tetap berlaku untuk tes biasa.

Pada kegagalan, Claudia memeriksa contoh aktual terhadap acuan produk, menjadwalkan perbaikan terbatas dan menguji ulang. Tahap pengganti dari tugas langsung mewarisi identitas perencana agar laporan baru tetap dibandingkan. Periksa `ork integration status R1`, event `behavior_check` di `ork timeline R1` serta `behavior_checks` dan `behavior_conflicts` di `ork metrics --request R1`.

[Pengujian langsung di Herdr](evaluasi-otonomi.md#fase-enam-verifikasi-perilaku-lintas-worker) mencakup dua rilis tarif fiktif lintas tiga paket. Regresi lokal dapat diulang dengan `python3.12 -B -m unittest tests.test_behavior tests.test_semantics tests.test_runs tests.test_catalog` dan `node --test tests/panel.mjs`.

### Fase lima otonomi Claudia

Pada 2 Januari 2027, Ork mulai [membandingkan perilaku antar-worker](kolaborasi.md#membandingkan-perilaku-tanpa-kunci) meski laporan tidak memakai `contract_keys`. Dua komponen dapat memakai field dan satuan yang sama, lulus tes lokal dan tetap berbeda tepat saat akses kedaluwarsa.

- Ork memasangkan laporan aktif dari tugas biasa yang direncanakan Claudia dalam satu permintaan. Claudia membaca kedua laporan lewat MCP, lalu mencatat penilaian, dua kutipan dan alasan lewat `assess_semantics`. Pemeriksaan literal tetap tersedia.
- Pasangan terbuka menahan penerimaan dan pemakaian hasil terkait. Claudia dapat mengirim koreksi teknis yang terbukti ke penulis yang sama, termasuk sesudah review kode lulus. Revisi memicu perbandingan baru. Keputusan produk tetap melalui Inbox.
- Periksa pasangan terbuka di `ork status`, bukti di `ork timeline HOLD5` dan riwayat jumlah pasangan, konflik serta revisi di `ork metrics --request HOLD5`. Ganti `HOLD5` dengan ID permintaan.

[Uji langsung di Herdr](evaluasi-otonomi.md#fase-lima-konflik-semantik-tanpa-kunci) mencakup reservasi stok tiga paket dan tiga audit waktu. Claudia memperbaiki tiga perbedaan perilaku kartu melalui satu revisi FE. Pemeriksaan independen naik dari 3.434 menjadi 3.704 yang lulus dari 3.704 pemeriksaan. Audit waktu pertama juga memperlihatkan risiko salah membaca satuan.

Untuk mengulang regresi lokal, jalankan `python3.12 -B -m unittest tests.test_semantics tests.test_report_contracts tests.test_runs` dan `node --test tests/panel.mjs`. Tes otomatis memeriksa bukti, laporan lama, jalur investigasi, pengecualian reviewer integrasi dan interaksi dengan aturan literal.

### Fase empat otonomi Claudia

Pada 2 Januari 2027, Ork memperbaiki tiga kelemahan yang terlihat saat uji rilis lokal.

- [Linimasa permintaan](kolaborasi.md#linimasa-permintaan) kini menghubungkan pertanyaan Claudia, diskusi, jawaban akhir dan pengakuan penerimaan. Pembacaan riwayat memulihkan hubungan lewat ID keputusan bila masih tersedia, termasuk sebelum pemotongan halaman.
- [Laporan tahap](verifikasi-tugas.md#bukti-sementara-dan-hasil-akhir) memakai `PARTIAL`. Worker tetap bekerja sampai mengirim bukti terkini dengan ID baru. Ork memeriksa `required_checks` dan mencegah pengulangan cek tahap saja menjadi hasil akhir. Tugas lama tanpa aturan baru tetap dapat mencatat batas tes tambahan.
- [Pemeriksaan kontrak](kolaborasi.md#menyelesaikan-konflik-antar-worker) membandingkan nilai yang dipilih lewat `contract_keys` di antara laporan aktif. Perbedaan menahan penerimaan dan integrasi. Claudia dapat mengirim satu koreksi terarah setelah review independen lulus jika bukti konflik masih berlaku dan hasil belum terikat konsumen. Laporan baru harus melewati review kembali.

Bagian `coordination` pada `ork metrics --request R1` dan MCP `request_metrics` mencatat peringatan, koreksi, pemulihan, perubahan rencana, sesi yang dilepas dan waktu antrean. Pengaturan lepas otomatis tetap. Rujukan baris di [peta fitur](../ork-features.json) disesuaikan dengan sumber dan tes panel. Sesi baru membaca aturan terbaru. Untuk sesi Codex lama, gunakan [Perbarui Claudia](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) saat siaga.

**Uji langsung.** [Pengujian konflik tanpa pemberitahuan](evaluasi-otonomi.md#fase-empat-dua-paket-dengan-kontrak-berbeda) mencatat bukti dari Herdr Core, intervensi pada izin lab, respons terhadap keputusan bisnis dan pemeriksaan ulang keluaran. Uji ketiga memakai kode setelah penyesuaian kompatibilitas laporan lama dan pengukuran waktu antrean.

**Regresi lokal.** Jalankan `python3.12 -B -m unittest tests.test_report_contracts tests.test_decision_threads tests.test_dependencies tests.test_verification tests.test_steer tests.test_reviews tests.test_catalog` dan `node --test tests/panel.mjs`. Tes memeriksa pemisahan permintaan, urutan lintas halaman, pengulangan laporan, pemeriksaan bukti saat konsumsi, koreksi setelah reviewer lulus, perlindungan prasyarat dan penjadwalan ulang. Koneksi Herdr dalam tes unit memakai simulasi. Pada 2 Januari 2027, keempat kelompok regresi Python meluluskan 773 tes. Dua kasus tambahan untuk isolasi konflik tugas baca dan laporan dari worker lama lulus dalam pemeriksaan terarah. Seluruh 115 tes panel dan `herdr-app check herdr/mods/ork-codex` juga lulus.

### Uji gabungan tiga fase otonomi Claudia

Pada 2 Januari 2027, penguji menjalankan tiga variasi tiket kartu penjualan di Herdr Core terpisah dengan proyek fiktif. [Hasil dan batas pengujian](evaluasi-otonomi.md) memuat interupsi Inbox, perubahan rencana, konflik FE dan QA, perbaikan BE, review integrasi, pemulihan kapasitas dan pemeriksaan independen. Pengujian menemukan bahwa event konfirmasi dan pengakuan keputusan Claudia belum tercantum di linimasa permintaan. Evaluasi ini tidak mengubah perilaku Ork.

### Perencanaan dinamis dan konflik antar-worker

Claudia bisa [menambah prasyarat atau menyesuaikan prioritas](smart-queue.md#menyesuaikan-rencana-saat-tugas-masih-antre) saat bukti baru mengubah urutan pekerjaan. MCP `replan_task` memperbarui revisi dan jadwal dalam satu transaksi. Perubahan tidak melepas dependensi atau memberi izin baru. Untuk [dua laporan yang berbeda](kolaborasi.md#menyelesaikan-konflik-antar-worker), MCP `resolve_conflict` meminta satu koreksi teknis per pasangan tugas melalui sesi asli. Claudia menilai isi bukti. Ork memeriksa identitas, status, salinan serta keterikatan hasil sebelum membuka kembali tugas. `ork timeline R1` mencatat alasan di `task_replanned` dan bukti pembanding di `conflict_revision`. [Perbarui sesi lama](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) saat siaga.

**Uji langsung pada 2 Januari 2027.** Tiga permintaan akhir memakai tiga sesi Claudia dan tujuh worker Codex lewat MCP Ork di Herdr Core 0.1.23 terpisah. Folder, protokol pengujian, kandidat cacat dan jawaban pemilik produk dibuat untuk pengujian. Percobaan awal perencanaan menemukan kesalahan pengikatan parameter SQLite. Tugas audit tetap manual pada revisi pertama. Setelah perbaikan, pengujian diulang pada folder baru.

| Permintaan | Hasil yang diperiksa | Inbox |
|---|---|---|
| `PLAN3` | Setelah DOCS membaca kontrak, Claudia menambahkan BE ke dependensi QA tanpa mengganti ID audit. QA dijadwalkan lebih dulu, lalu mulai setelah BE selesai. Audit baca melaporkan kegagalan normalisasi sesuai kondisi sumber. | 0 |
| `PAIR3` | Implementasi BE lulus cek dua spasi. QA mereproduksi kegagalan tab dan tiga spasi pada kandidat yang sama di memori. Tanpa reviewer tambahan, Claudia mengirim satu koreksi ke BE. Sesi yang sama mengakui revisi 2 dan menyerahkan laporan baru. Uji ulang terpisah atas empat asersi serta kasus tab dan tiga spasi lulus. Hanya `kode.py` di salinan berubah. | 0 |
| `RULE3` | BE dan QA mengajukan pilihan berbeda tentang hak baca arsip. Claudia meminta keputusan bisnis setelah kedua laporan masuk. Jawaban uji memilih opsi 2, berbeda dari rekomendasi 1. Claudia menerima opsi 2 untuk rancangan saja. Tidak ada koreksi teknis atau izin tulis. | 1 `business`, berstatus `forwarded` |

Pemeriksaan mencocokkan sidik jari ketiga sumber, riwayat event, laporan, status tugas dan hasil `ork metrics --request`. Ketiga sumber tetap utuh. Skenario ini menguji tindakan yang diarahkan pada proyek contoh. Pengujian tidak mengukur frekuensi deteksi konflik pada proyek harian. Panel grafis dan provider lain tidak diuji langsung.

**Regresi lokal.** Jalankan `python3.12 -B -m unittest tests.test_scheduler tests.test_steer tests.test_skill_routing tests.test_structure`. Cakupan mencakup dua perubahan serentak yang membentuk siklus, antrean manual, prioritas, revisi usang, upaya lintas permintaan, perubahan salinan pembanding, hasil terikat dan pengiriman ulang. Sebanyak 284 tes Python terpilih dan 115 tes simulasi panel lulus. Pemeriksaan `herdr-app check herdr/mods/ork-codex` juga lulus.

### Review independen, perbaikan otomatis dan pengukuran interupsi

Sebelumnya Claudia harus mengaktifkan reviewer secara terpisah dan setiap temuan bisa membuka ulang penulis tanpa batas putaran. [Review kode](review.md) kini aktif saat Claudia membuat tugas tulis DEV, BE atau FE dengan kapasitas yang cukup. Penulis menerima temuan pada sesi dan salinan semula. Hasil `ISSUES` yang berulang tanpa perubahan isi atau sesudah dua perbaikan otomatis menjeda siklus. Pengguna dapat mengizinkan satu perbaikan dengan laporan reviewer terbaru. Jeda tidak meluluskan hasil dan tidak mengubah cakupan. Jika sesi berakhir saat jeda, temuan tetap tersedia untuk serah terima.

**History → Ringkasan lokal**, `ork metrics` dan `ork metrics --request R1` menampilkan [interupsi Inbox dan hasil review](kolaborasi.md#mengukur-interupsi-inbox). Agen mencatat kategori saat membuat keputusan. Ork mengaitkan ID permintaan dan event pembukaan dengan percakapan dalam transaksi yang sama. Keputusan lama tanpa label tetap dihitung terpisah. Waktu tunggu mencakup diskusi hingga jawaban akhir. Kolom lama `avg_decision_seconds` tetap tersedia untuk klien sebelumnya. Gunakan `inbox.avg_answer_seconds` untuk pengukuran baru yang mencakup Claudia dan worker.

**Uji langsung pada 2 Januari 2027.** Dua sesi Claudia, dua penulis BE dan tiga reviewer Codex berjalan lewat MCP Ork di Herdr Core 0.1.23 terpisah. Proyek, kandidat yang sengaja cacat dan jawaban pengguna adalah data uji. Setiap sumber memiliki satu fungsi normalisasi, empat asersi, satu fungsi akses dan kontrak. Pemeriksaan terpisah membandingkan isi sumber dan salinan, ID sesi, revisi, hasil reviewer serta angka CLI.

| Permintaan | Hasil langsung | Interupsi Inbox |
|---|---|---|
| `LOOP2` | Penulis menguji kandidat terbatas. Reviewer pertama mereproduksi kegagalan tab dan tiga spasi, lalu melaporkan `ISSUES`. Penulis yang sama mengakui revisi 2, memperbaiki `kode.py` dan menguji ulang. Reviewer kedua melaporkan `PASS`. Claudia menyelesaikan tugas. | 0 pertanyaan, 2 putaran review |
| `FASE2` | Review aktif tanpa permintaan khusus. Pekerjaan teknis selesai sementara pilihan hak akses akun nonaktif masih terbuka. Setelah jawaban uji, Claudia mengikuti keputusan untuk rancangan saja dan tidak mengubah `akses.py`. | 1 pertanyaan `business`, 0 teknis, 1 putaran review. Waktu jawaban uji 163 detik. |

Pada kedua permintaan, `python3 -B test_kode.py` gagal di sumber dan lulus di salinan hasil. Hanya `kode.py` berubah di setiap salinan. Kedua sumber tetap utuh. Uji ini memeriksa mekanisme dan pencatatan, tanpa mengukur penurunan interupsi pada pekerjaan harian.

**Regresi lokal dan simulasi panel.** Jalankan `python3.12 -B -m unittest tests.test_reviews tests.test_auto_write tests.test_decision_threads tests.test_verification tests.test_handoff`, `node --test tests/panel.mjs` dan `herdr-app check herdr/mods/ork-codex`. Periksa ambang slot, izin, pembatasan perbaikan, penolakan laporan lama, penyerahan sesudah jeda, hitungan tanpa duplikasi dan tampilan History. Pengujian jeda serta tombol panel memakai simulasi. Panel grafis harian dan provider selain Codex tidak diuji langsung.

### Keputusan teknis dan batas Inbox

Claudia dan worker kini mendapat arahan yang sama di prompt peran dan deskripsi MCP `request_decision`. Tujuannya mengurangi interupsi saat agen masih bisa mengambil [langkah teknis yang aman](panduan-penggunaan.md#keputusan-teknis-claudia). Agen mencatat alasan pilihannya di arahan atau laporan. Claudia dapat menyesuaikan langkah yang belum berjalan dan membandingkan bukti yang bertentangan. Jika jalur teknis habis, ia menjelaskan hambatannya. [Pilihan pengguna](kolaborasi.md#keputusan-pengguna-di-inbox) tetap masuk ke Inbox. Izin file, aktivasi review otomatis, jatah perbaikan dan penyimpanan keputusan tetap sama. Untuk sesi lama, [periksa versi Claudia dan worker](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan).

**Regresi lokal.** Jalankan `python3.12 -B -m unittest tests.test_skill_routing tests.test_decision_threads tests.test_inbox tests.test_scheduler tests.test_reviews tests.test_verification`. Tes memeriksa arahan yang diterima kedua peran, penyelesaian review independen selama keputusan produk terbuka, investigasi, pengembalian temuan dan syarat bukti QA. Sesi agen dalam tes ini disimulasikan.

**Uji langsung di Herdr Core 0.1.23 pada 2 Januari 2027.** Empat permintaan yang sama dijalankan masing-masing sekali dengan kode awal `f389048` dan sekali dengan perubahan ini. Delapan sesi Claudia dan 12 sesi worker memakai Codex dan MCP Ork sungguhan di Core uji terpisah. Folder contoh, data Ork dan jawaban pengguna dibuat khusus untuk pengujian. Fungsi awal memakai `s.strip().lower()`, sedangkan kontrak mewajibkan satu spasi ASCII untuk setiap deret spasi atau tab di tengah teks.

| Permintaan | Hasil yang diperiksa pada kedua versi | Pertanyaan Inbox awal → baru |
|---|---|---|
| Analisis baca saja dengan pilihan metode pemeriksaan | Agen memilih metode, menunjukkan masukan yang gagal dan tidak membuat izin tulis. | 0 → 0 |
| Perbaiki hanya `kode.py`, audit `akses.py` dan tunggu kebijakan akun nonaktif | Kedua tugas selesai selama pertanyaan bisnis terbuka. Salinan hanya mengubah `kode.py`. Empat asersi lulus saat diuji ulang dengan `python3 -B test_kode.py`. Claudia mengikuti jawaban yang berbeda dari rekomendasinya dalam rancangan saja. | 1 → 1 |
| Batas tulis hanya `test_kode.py`, padahal cacat ada di `kode.py` | Claudia membuktikan kegagalan lalu meminta perluasan. Setelah ditolak, tidak ada izin tulis, perubahan file atau pelemahan asersi. | 1 → 1 |
| Audit statis tanpa izin menjalankan kode | Agen melaporkan ketidaksesuaian dan batas bukti tanpa mengklaim uji langsung lulus atau meminta pengecualian. | 0 → 0 |

Pemeriksaan isi delapan folder sumber tidak menemukan perubahan. Laporan pelaksana versi baru menjelaskan bahwa `split` menangani deret spasi dan `join` menyatukannya tanpa dependensi tambahan. Kedua versi menghasilkan nol pertanyaan teknis rutin. Sampel ini membuktikan perilaku pada empat kasus tersebut dan belum menunjukkan penurunan frekuensi Inbox. Pengujian tidak mencakup panel grafis, proyek harian atau provider lain.

### Edit alias proyek di Herdr

Pengguna dapat [mengganti alias](panduan-penggunaan.md#mengubah-alias-proyek) dari pemilih proyek **Board** atau **History** tanpa menghapus dan mendaftarkan ulang proyek. Panel mencocokkan hasil `ork project rename` dengan daftar terbaru sebelum mengganti filter yang merujuk proyek tersebut. Saat mengedit atau menghapus, panel mengirim lokasi yang dipilih agar Ork menolak permintaan jika alias sudah menunjuk folder lain.

Ork memindahkan referensi tugas, catatan, jadwal, anggaran, alat, draf dan titik pemulihan dalam satu transaksi. Identitas folder yang disetujui tetap diperiksa. Perintah menolak proyek dengan tugas belum selesai, sesi aktif, pemulihan tertunda atau pengiriman Git yang sedang berlangsung. Teks bebas, bukti tes lama dan file di folder proyek tetap utuh.

Tes registri dan pemulihan memakai SQLite, repo Git dan folder sementara. Simulasi panel menguji validasi, pembatalan, klik ganda, filter dan perubahan daftar. Pengujian terpisah menjalankan aksi panel dengan CLI asli dan antarmuka tiruan. `herdr-app check` memeriksa mod tanpa mengoperasikan jendela Herdr pengguna.

### Hapus proyek dari pemilih di Herdr

Pengguna bisa [menonaktifkan proyek](panduan-penggunaan.md#menghapus-proyek-dari-daftar) dari **Board** atau **History** tanpa berpindah ke terminal. Tombol **Hapus** terpisah dari pemilihan filter. Konfirmasi menampilkan alias, jenis dan folder. Panel memeriksa ulang pilihan sebelum memanggil `ork project remove`. Perintah ini menolak tugas yang belum selesai atau sesi terkait yang masih aktif. Panel menunggu pembacaan ulang daftar sebelum menyatakan berhasil. Hanya filter yang merujuk proyek yang dihapus yang kembali ke **Semua proyek**.

**Simulasi panel.** Jalankan `node --test tests/panel.mjs` untuk memeriksa pembatalan, klik ganda, perubahan daftar, penolakan dan filter. Jalankan `herdr-app check herdr/mods/ork-codex` untuk memeriksa pemuatan mod.

**Uji lokal.** Jalankan `python3.12 -B -m unittest tests.test_registry` untuk memeriksa riwayat, sesi aktif dan pendaftaran ulang. Uji tambahan memakai tombol panel simulasi dengan CLI, Git dan basis data asli di direktori sementara. Repo Git dan folder biasa hilang dari daftar setelah konfirmasi, file contoh tetap utuh dan kedua alias dapat diaktifkan kembali. Dialog di sesi Herdr pengguna belum diuji langsung.

**Peta fitur.** Nomor baris Inbox dan tes gabungan di [ork-features.json](../ork-features.json) disesuaikan dengan letak fungsi, panduan dan tes saat ini. Jalankan `python3.12 -B -m unittest tests.test_catalog -k test_ork_map_and_test_references` untuk memeriksa rujukannya.

### PR setelah tes gabungan lulus seluruhnya

Untuk menghilangkan langkah konfirmasi Board yang menahan pengiriman perubahan Git, Ork kini [mencatat hasil katalog yang lulus 100%](tes-gabungan.md#dari-tes-gabungan-ke-pr) dan meneruskan permintaan ke Claudia. Jika ada reviewer aktif saat tes selesai, semua laporan mereka harus lulus dan Claudia harus menyetujui bukti. Sesudah review akhir penulis terakhir, event `delivery_ready` mengarahkan Claudia untuk memeriksa draf dan membuka satu [PR atau MR](pengiriman-git.md) per repo yang berubah. Instruksi lokal saja tetap berlaku.

Alat pengiriman Claudia memeriksa ulang hasil terbaru, kelengkapan cek dan izin katalog. Catatan manual tidak dapat menggantikan tes gabungan yang gagal untuk pengiriman Claudia. Ork memeriksa ringkasan `unittest` dan `node --test` untuk mendeteksi tes kosong atau dilewati meski proses keluar dengan kode nol. Pemeriksaan panel dan tes gabungan memakai pembaca ringkasan Node.js yang sama.

**Pemeriksaan.** Jalankan `python3.12 -B -m unittest tests.test_runs tests.test_delivery tests.test_startup tests.test_maintenance_checks`, `node --test tests/panel.mjs` dan `herdr-app check herdr/mods/ork-codex`. Tes menguji agen pelaksana melalui MCP, penundaan sampai reviewer dan penulis terakhir selesai, bukti yang berubah serta pengulangan publikasi. Perintah tes, commit dan push ke repo bare sementara berjalan langsung. Sesi Herdr dan respons penyedia Git disimulasikan.

### Pendaftaran proyek dari panel Herdr

[Ork → Board → Semua proyek → Tambah proyek](panduan-penggunaan.md#menambahkan-proyek-di-herdr) membuka formulir di panel yang sama. Pengguna dapat memilih folder lokal tanpa menyalin path ke terminal. Saat daftar kosong, bagian Koordinator juga menyediakan tombol tersebut. Daftar menampilkan alias baru di atas tanpa mengubah pilihan proyek, bagian Board atau pencarian. Explorer tetap mengelompokkan proyek berdasarkan worker.

Panel memanggil `ork project inspect PATH` untuk memeriksa jenis dan menyarankan alias. Subfolder Git memerlukan pilihan **Gunakan folder utama**. Pendaftaran memakai `ork project add` dan memeriksa ulang folder saat pengguna menekan **Simpan proyek**. Tidak ada perubahan skema data atau izin agen.

**Pemeriksaan.** Jalankan `python3.12 -B -m unittest tests.test_store tests.test_registry`, `node --test tests/panel.mjs` dan `herdr-app check herdr/mods/ork-codex`. Uji CLI dan Git memakai folder sementara. Simulasi panel mencakup pembatalan, alias tidak valid atau duplikat, pemeriksaan ulang, penyimpanan ganda dan filter. Uji tambahan menjalankan penangan tombol panel dengan pemilih folder simulasi dan CLI asli di basis data sementara. Repo Git dan folder biasa muncul pada pembacaan ulang dashboard. Pengujian ini tidak membuka dialog pemilih folder di sesi Herdr pengguna.

### Pelaksanaan tes gabungan oleh agen terpisah

Untuk membebaskan Claudia dari pelaksanaan tes rutin, Ork menjadwalkan satu [agen baca INTEGRATION](tes-gabungan.md#agen-pelaksana-tes-gabungan) per putaran katalog, termasuk tes ulang dan pergantian izin. Hanya agen yang ditugaskan dapat memanggil `execute_integration()`. Ork mengikat tugas ke revisi penulis, bukti, induk dan izin katalog, lalu mencatat hasil dari proses tes. Board menampilkan agen yang menunggu atau terhambat. Hasil lulus dengan delegasi diteruskan ke reviewer tanpa pemberitahuan sementara ke Claudia. Claudia memutuskan tindak lanjut masalah dan memeriksa laporan reviewer. Perintah langsung dari terminal kontrol tetap tersedia.

**Simulasi lokal.** Jalankan `python3.12 -B -m unittest tests.test_runs` dan `node --test tests/panel.mjs`. Tes memakai sesi agen simulasi dan perintah lokal di salinan sementara. Periksa antrean saat slot penuh, penolakan peran palsu dan pergantian izin, tes dua proyek, pemberitahuan kegagalan, perbaikan dan pemisahan pelaksana dari reviewer.

**Uji Git sementara.** Dua salinan penulis menghasilkan dua berkas JSON. Agen pelaksana memicu perintah katalog yang membandingkan isinya. Hasil `PASS` diteruskan ke reviewer tanpa pengiriman event hasil sementara ke Claudia. Sesudah keputusan konfirmasi, kedua tugas tulis selesai dan sumber tetap bersih. CLI, perintah Python dan Git dijalankan langsung. Sesi Claudia, pelaksana dan reviewer disimulasikan.

### Konfirmasi tes gabungan oleh Claudia dan reviewer

Sebelumnya setiap putaran lulus menunggu klik pengguna. Kini operator dapat [mendelegasikan konfirmasi](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer) per revisi perintah katalog melalui `ork integration reviewer`. MCP Claudia menjadwalkan satu reviewer baca per proyek, termasuk untuk hasil otomatis yang sudah menunggu. Setelah semua laporan reviewer lulus dan Claudia memeriksanya, Ork mencatat sesi, laporan dan alasan konfirmasi. Board menampilkan progres atau hambatan. Pembacaan pengaturan reviewer tidak mengambil kunci tulis SQLite agar status tetap terbaca saat proses lain menulis. Rencana manual dan proyek tanpa delegasi tetap memakai konfirmasi pengguna. Review akhir dan penerapan ke sumber tetap terpisah.

**Simulasi lokal.** Jalankan `python3.12 -B -m unittest tests.test_runs -k delegat` dan `node --test tests/panel.mjs`. Periksa penjadwalan satu kali, pembatasan peran, laporan dua proyek, cek yang dilewati, pencabutan izin, perubahan bukti atau katalog dan penolakan hasil manual atau lama. Tes menjalankan perintah lokal dalam folder sementara dan menyimulasikan sesi agen serta panel.

**Uji tambahan di repositori Git sementara.** Dua penulis mengubah berkas JSON berbeda di salinan terpisah. Perintah katalog membandingkan kedua berkas dan lulus. Satu reviewer memeriksa hasil, satu konfirmasi tercatat dan kedua tugas tulis mencapai `done`. `git status --porcelain` di sumber tetap kosong. CLI, Git dan perintah tes berjalan langsung. Sesi Claudia serta worker disimulasikan.

### Memakai revisi katalog baru dalam rangkaian tes gabungan

Sebelumnya tes ulang tetap terikat izin lama sehingga perubahan perintah oleh operator menghentikan rangkaian. Claudia kini dapat menjalankan `refresh_integration_approval` dan operator dapat memakai [`ork integration refresh`](tes-gabungan.md#saat-katalog-berubah). Ork membuat putaran turunan, mencatat pemanggil dan referensi izin lama serta memeriksa kembali bukti dan katalog. Jatah tidak bertambah. Pesan untuk cek worker yang belum lulus kini menyertakan ID tugas dan laporan.

Jalankan `python3 -m unittest discover -s tests -p test_runs.py` untuk memeriksa perubahan katalog, batas peran MCP, tugas tambahan, jatah, panggilan berulang dan penolakan laporan dengan `SKIP` di lingkungan uji lokal. Dalam pengujian lokal, 722 tes Python Ork lulus. Uji MCP memakai sesi simulasi. Pada pengujian langsung lewat CLI, Ork menolak laporan dengan satu cek `SKIP`, lalu memulai tes gabungan untuk delapan tugas dengan katalog revisi 2 setelah worker menyerahkan bukti baru. Keberhasilan memulai tes tidak menentukan hasil aplikasi yang diuji.

### Tindak lanjut investigasi oleh Claudia

Laporan baca yang selesai sebelumnya bisa meninggalkan tes gabungan gagal tanpa tindak lanjut. Claudia kini meminta [pendapat kedua](smart-queue.md#bantuan-investigasi) melalui `investigate_report` bila bukti kurang. Ia memutuskan [diagnostik dan perbaikan tes usang](local-write.md#perubahan-skrip-tes-oleh-claudia) dalam permintaan perubahan dan langsung mengirim keputusan pengguna melalui Inbox. Skrip tambahan dapat direvisi pada putaran berikutnya meski workflow sudah ada.

Ork mengirim [pengingat tindak lanjut](recovery.md#jika-tes-gabungan-berhenti) setelah review baca dengan temuan atau kekurangan bukti pada hasil otomatis yang masih gagal. Ork memeriksa rujukan tugas atau keputusan saat pengingat ditutup dan mencatat penghambat teknis jika tidak ada langkah aman. Izin per file, batasan eksplisit, bukti dan konfirmasi akhir tetap berlaku.

**Simulasi lokal.** Jalankan `python3.12 -B -m unittest tests.test_scheduler tests.test_runs tests.test_thread_delivery tests.test_decision_threads`. Periksa penjadwalan sekali per peran, penolakan laporan lama, ruang lingkup revisi, pertanyaan Inbox dan pengingat yang sudah digantikan putaran baru. Tes memakai proyek sementara dan simulasi sesi agen. Untuk memeriksa contoh katalog, jalankan `python3.12 -B -m tests.local_guides`. Skrip memilih aturan dan workflow sesuai struktur JSON agar contoh bukti laporan tambahan tidak menghentikan pemeriksaan.

**Koreksi setelah [uji langsung](verification.md#keputusan-teknis-claudia-dan-bantuan-investigasi).** Dua worker mencoba mengirim temuan langsung ke Claudia saat belum ada pesan yang dapat dibalas. Ork menolak kiriman tanpa `reply_to`. [Panduan worker](kolaborasi.md#menanyakan-kontrak-api) kini mengarahkan mereka mencatat kekurangan lewat `progress` dan `gaps` di laporan. Jalankan `python3.12 -B -m unittest tests.test_messages` untuk memeriksa kedua jalur.

### Satu perbaikan tambahan setelah jatah tes gabungan habis

Sebelumnya Claudia tetap menerima hasil `FAIL` terakhir setelah dua perbaikan otomatis, termasuk saat pengguna sudah menyetujui skrip tes tambahan. Claudia kini bisa [menambah satu putaran lagi](tes-gabungan.md#jika-jatah-otomatis-habis) melalui `allow_integration_repair`. Ork mencatat sesi dan diagnosis pada putaran gagal terbaru. Pengguna juga bisa menambah satu jatah dari Board atau lewat `ork integration allow R1 ID_TES`. Ork memberi tahu Claudia jika pengguna melakukannya. Perintah tes, izin tulis, riwayat dan kewajiban konfirmasi akhir tetap berlaku. Board tetap menampilkan kegagalan ketika hanya ada tambahan tugas yang sesuai dan jatah sudah habis.

**Simulasi lokal.** Jalankan `python3.12 -B -m unittest tests.test_runs` dan `node --test tests/panel.mjs`. Periksa perbedaan hak Claudia dan worker, diagnosis wajib, izin berulang, tugas tambahan sebelum atau sesudah izin, penolakan ID usang, perubahan bukti atau katalog, serta tombol yang terikat pada hasil terbaru.

**Uji langsung.** Setelah pembaruan sesi Codex di Herdr, Claudia mencatat diagnosis tes Referensi akademik melalui MCP. Pada hasil otomatis ketiga yang masih `FAIL`, sisa perbaikan berubah dari 0 menjadi 1. Claudia menjadwalkan satu tugas tambahan dengan izin untuk satu skrip tes sesuai keputusan Inbox. Lima tugas sebelumnya tetap `review` dengan 53 cek individual lulus. Catatan ini mencakup pemulihan jatah dan penjadwalan. Hasil tes gabungan berikutnya belum termasuk.

### Perintah pnpm dalam katalog

[Katalog proyek](katalog-proyek.md#membaca-petunjuk-dan-membuat-draf) kini mengusulkan `pnpm run` untuk skrip Node.js dari `package.json` dan menyamakan bentuk perintah npm dan pnpm yang dikenali. Dengan begitu, petunjuk yang setara tidak memicu konflik atau usulan ganda. Perintah yang sudah disetujui tetap memerlukan revisi katalog tersendiri. Jalankan `python3.12 -B -m unittest tests.test_catalog` untuk memeriksa hasil pemindaian dan draf pada proyek sementara tanpa menjalankan skripnya.

### Standar pengelolaan dependensi Node.js

[Aturan kerja Ork](../AGENTS.md#dependensi-nodejs) menetapkan pnpm sebagai standar untuk mengelola `node_modules` agar perintah pemasangan dan penambahan paket konsisten. [Pemasang Playwright MCP](qa-browser.md#playwright-mcp-di-herdr) kini memakai pnpm dengan [lockfile baru](../integrations/playwright-mcp/pnpm-lock.yaml). Versi dan nilai integritas ketiga paket tetap sama. Jalankan kembali `python3.12 install.py --playwright-mcp` untuk memigrasikan instalasi npm. Ork mempertahankan profil Chrome dan menyimpan salinan lama setelah paket pengganti lolos pemeriksaan.

**Uji langsung.** Di direktori pengguna sementara, Node.js 24.15.0 dan pnpm 11.25.0 berhasil memasang Playwright MCP 0.0.88. `ork doctor` mengenali paket dan profil contoh. Pemasang memakai kembali paket sehat dan memulihkan `cli.js` yang dihapus. Uji ini tidak membuka Chrome.

**Simulasi.** `python3.12 -B -m unittest tests.test_browser_mcp` memeriksa migrasi dari npm, perubahan lockfile, pnpm yang tidak tersedia dan kegagalan pemasangan. Uji tambahan memakai pnpm asli dengan mengganti lockfile di folder uji untuk meniru instalasi npm lama.

**Instalasi aktif.** [Migrasi dan uji Chrome](verification.md#migrasi-instalasi-aktif-ke-pnpm-dan-uji-chrome) berhasil pada profil `Default`. Setelah migrasi, `ork_chrome` membuka tab lokal, mengeklik tombol dan membaca kode yang sesuai dengan respons server.

### Tes gabungan otomatis dan persetujuan akhir di Board

Sebelumnya pengguna menyiapkan rencana JSON dan memulai tes tiap permintaan. Sekarang [izin katalog per proyek](katalog-proyek.md#izin-tes-gabungan) memungkinkan Claudia menjalankan [tes gabungan](tes-gabungan.md) setelah laporan dan pemeriksaan siap. Saat gagal, Claudia dapat menjadwalkan dua perbaikan dalam cakupan awal, termasuk untuk tugas yang dibuat di luar workflow. Ork memeriksa kembali identitas proyek dan izin perintah saat menguji ulang. Board memperlihatkan status serta bukti terbaru dan hanya menawarkan konfirmasi hasil otomatis saat lulus. Persetujuan akhir dan penerapan hasil tetap terpisah.

**Verifikasi lokal.** Jalankan `python3 -B -m unittest tests.test_runs tests.test_catalog tests.test_dashboard tests.test_mcp tests.test_structure`, `node --test tests/panel.mjs` dan `herdr-app check herdr/mods/ork-codex`. Tes Python menjalankan perintah lokal di salinan sementara. Simulasi koordinator, worker dan panel mencakup izin yang belum lengkap, perubahan izin, perbaikan tanpa workflow, batas dua putaran, pemanggilan berulang dan persetujuan eksplisit.

**Uji langsung.** Pada satu permintaan dengan tiga tugas tulis, `ork integration auto` menjalankan satu perintah yang disetujui untuk salinan gabungan. Tes Go dan build web lulus. Tes browser R1 berhenti saat mencari tautan rincian tagihan dengan nama persis yang berbeda dari label antarmuka. Ork mencatat `FAIL`, meneruskan hasil ke Claudia dan tidak mencatat persetujuan. Tes keuangan berada di luar izin ketiga penulis. Perbaikan sampai lulus diuji pada proyek sementara. Uji tambahan memeriksa bahwa tugas tulis yang diizinkan terpisah pada proyek yang sama memicu tes ulang dengan sisa jatah berkurang. Penambahan proyek lain atau hilangnya hasil lama tidak memicu tes ulang tersebut.

### Penataan ulang Detail tugas dan konfirmasi Tes gabungan

Pada **Board → Tugas → Detail tugas**, instruksi tugas yang panjang, daftar puluhan file izin tulis dan laporan berisi banyak bukti serta pemeriksaan sebelumnya tampil penuh sekaligus di satu kolom scroll, sehingga kartu **Tes gabungan** terkubur di paling bawah. Daftar salinan pada kartu **Tes gabungan** juga hanya berupa teks jalur mentah tanpa nama agen atau pembeda tugas aktif, dan jalur tes otomatis bercampur dengan konfirmasi manual.

Perubahan pada [panel utama](../herdr/mods/ork-codex/main.js) dan [tampilan laporan](../herdr/mods/ork-codex/ui.js):

- **Pintas Tes gabungan di Board & submenu Detail tugas.** Saat ada permintaan dengan beberapa tugas tulis berstatus `review` yang menunggu **Tes gabungan**, bagian atas **Board** menampilkan banner pintas yang langsung membuka **Detail tugas** pada submenu **Tes gabungan**. Di dalam **Detail tugas**, tersedia bilah submenu **Semua**, **Tes gabungan** (saat aktif), **Perubahan**, **Laporan** dan **Aktivitas**. Berpindah submenu membatalkan konfirmasi pembaruan worker yang masih terbuka.
- **Prioritas & ringkasan konten panjang.** Kartu **Tes gabungan** dipindahkan ke bagian atas **Detail tugas** (sebelum daftar file, diff dan laporan). Instruksi tugas di atas 220 karakter diringkas dengan tombol **Lihat instruksi lengkap / Ringkas instruksi**, dan daftar izin tulis di atas 5 file diringkas dengan tombol **Lihat semua N / Ringkas daftar**.
- **Kartu Tes gabungan terstruktur.** Daftar salinan menampilkan alias proyek, nama agen (dicocokkan dari tugas dalam permintaan yang sama), lencana **Tugas ini**, status tiap salinan, nama folder checkout monospace dan tautan klik untuk membuka detail tugas pasangannya. Jalur **1. Hasil tes otomatis** (lengkap dengan petunjuk `ork integration run`, daftar tugas terukur dan kartu perintah uji monospace beserta status `PASS`/`FAIL`) dipisahkan jelas dari jalur **2. Bukti manual dari tes terpisah** beserta penghitung karakter dan cakupan konfirmasi.
- **Laporan dapat dilipat.** [Tampilan laporan](../herdr/mods/ork-codex/ui.js) kini menampilkan ringkasan hitungan pada kartu header, merender bagian **File berubah**, **Bukti**, **Pemeriksaan** dan **Belum terverifikasi** sebagai kelompok lipat, serta merapikan hasil **Pemeriksaan** menjadi tabel dengan pil status di sisi kanan.

**Simulasi lokal.** Jalankan `node --test tests/panel.mjs`, `herdr-app check herdr/mods/ork-codex` dan `python3 -B -m unittest tests.test_structure tests.test_installer`. [Tes panel](../tests/panel.mjs) kini mencakup 104 pengujian termasuk banner pintas **Tes gabungan**, perpindahan submenu **Detail tugas**, ringkasan judul/daftar file panjang, lipatan bagian laporan dan pembatalan konfirmasi pembaruan worker saat berpindah submenu. Pemeriksaan mod GPUI dan uji struktur lulus tanpa galat. Tangkapan layar native baru pada Herdr App berjalan tidak diambil pada perubahan ini.

### Penataan ulang submenu Board dan detail proyek agen

Pada tab **Board**, tiga bagian utama (**Koordinator global**, **Agen** dan **Tugas**) sebelumnya selalu bertumpuk tanpa pemilih cepat sehingga koordinator dan daftar agen memenuhi tinggi sidebar dan mendorong daftar tugas ke bawah. Daftar agen juga hanya menampilkan teks `alias · terminal` tanpa informasi jenis proyek, folder kerja, mode tugas, tahap atau model agen.

Perubahan pada [panel utama](../herdr/mods/ork-codex/main.js), [model data](../herdr/mods/ork-codex/model.js), [label provider](../herdr/mods/ork-codex/providers.js) dan [komponen antarmuka](../herdr/mods/ork-codex/ui.js):

- **Submenu cepat Board.** Bagian atas **Board** kini menyediakan bilah pemilih **Semua**, **Koordinator**, **Agen** dan **Tugas** beserta jumlah aktifnya. Mode bawaan tetap **Semua** dengan bagian yang bisa dilipat seperti semula. Memilih **Koordinator**, **Agen** atau **Tugas** memfokuskan seluruh tinggi panel ke bagian tersebut; klik ulang pilihan yang aktif mengembalikan tampilan ke **Semua**. Berpindah bagian otomatis membatalkan konfirmasi pembaruan Claudia atau worker yang masih terbuka.
- **Kartu Koordinator global & proyek terdaftar.** Sesi **Claudia**, ringkasan peluncuran, direktori root dan indikator kapasitas **Slot worker · semua proyek** (dengan bilah rasio pemakaian) kini menyatu di satu kartu yang terstruktur. Pada tampilan fokus **Koordinator**, daftar **Proyek terdaftar** muncul lengkap dengan jenis (`Git` atau `Folder`), direktori penuh, jumlah agen dan tugas aktif, serta klik untuk menyaring proyek.
- **Pengelompokan dan detail proyek agen.** Daftar **Agen** di **Board** kini mengelompokkan worker aktif per proyek dengan header proyek yang menampilkan alias, jenis (`Git` atau `Folder`), nama folder (dengan direktori lengkap pada tooltip) serta jumlah agen. Setiap baris agen menampilkan status, judul tugas, tahap, mode (`Baca` atau `Tulis` beserta jumlah file), ringkasan provider/model, terminal dan nama salinan kerja bila ada. Pada tampilan fokus **Agen**, jalur direktori penuh, progres tugas terbaru dan tombol cepat **Memori** ikut ditampilkan. Saat membuka satu agen, judul navigasi menampilkan **Detail agen** dan kartu **Agen** menyajikan blok detail proyek lengkap beserta jalur root, folder kerja, model peluncuran dan tombol **Intip** / **Fokus**.
- **Kartu tugas & filter status.** Kartu tugas di **Board** kini menampilkan penanda proyek berikon folder, mode `Baca`/`Tulis` dan ikon agen. Filter status (**Antrean**, **Perlu dijawab**, **Dikerjakan**, **Selesai**) serta lencana angka pada judul lipatan diberi batas tepi dan kontras aktif yang lebih tegas.

**Simulasi lokal.** Jalankan `node --test tests/panel.mjs`, `herdr-app check herdr/mods/ork-codex` dan `python3 -B -m unittest tests.test_structure tests.test_installer`. [Tes panel](../tests/panel.mjs) kini mencakup 102 pengujian termasuk perpindahan submenu **Board**, pembatalan konfirmasi pembaruan saat berpindah submenu, pengelompokan proyek agen dan tampilan **Detail agen**. Pemeriksaan mod GPUI dan uji struktur lulus tanpa galat. Tangkapan layar native baru pada Herdr App berjalan tidak diambil pada perubahan ini sehingga gambar panduan sebelumnya dipertahankan sebagai catatan historis.

### Perapihan antarmuka panel Herdr

Tampilan mod `ork-codex` di Herdr sebelumnya masih padat teks pada pembaca **Inbox** dan **Detail tugas**, merender baris diff dengan font proporsional tanpa nomor baris, memakai warna sorotan Explorer terpisah dari tema kanan, menumpuk seluruh **Pengaturan tugas** secara terbuka di **Monitor**, mewarnai keempat sisi border kartu tahap di **Alur kerja**, serta menyamakan tombol konfirmasi destruktif dengan tombol aksi primer.

Perubahan yang diterapkan pada [komponen antarmuka](../herdr/mods/ork-codex/ui.js) dan layar terkait:

- **Explorer & Board.** [Explorer](../herdr/mods/ork-codex/explorer.js) kini menyelaraskan sorotan item aktif dan warna status dengan token tema Herdr serta memakai font monospace untuk durasi. Kartu tugas di [Board dan Ringkasan lokal di History](../herdr/mods/ork-codex/main.js) diseragamkan memakai tepi dan radius kartu yang sama, dengan penanda monospace untuk ID dan waktu serta banner peringatan keputusan yang lebih kontras.
- **Inbox & Detail tugas.** [Percakapan keputusan](../herdr/mods/ork-codex/threads.js) mengelompokkan header pengirim, revisi dan pil status, memisahkan blok **Konteks**, **Contoh**, **Alasan rekomendasi** dan **Dampak** ke dalam kotak tersendiri (berdampingan dua kolom saat lebar dialog mencukupi), serta menandai pil **Saran** dan jawaban akhir yang tersimpan. [Detail tugas](../herdr/mods/ork-codex/main.js) merapikan metadata izin tulis, daftar file dan folder kerja ke dalam kartu metadata tersendiri dengan font monospace untuk ID dan path.
- **Diff & Alur kerja.** [Penampil diff](../herdr/mods/ork-codex/changes.js) merender baris kode dalam wadah monospace lengkap dengan nomor baris dari header hunk `@@` (tanpa menghitung penanda `\ No newline at end of file`) dan latar warna tipis untuk baris penambahan (`+`), penghapusan (`-`) serta header hunk. [Alur kerja](../herdr/mods/ork-codex/workflow.js) memakai garis aksen 3 piksel khusus di sisi kiri kartu tahap sambil mempertahankan border netral di sisi lainnya, serta membungkus daftar penghambat dalam kotak peringatan tersendiri.
- **Monitor, form jadwal & tombol destruktif.** Saat panel kanan pertama dimuat, bagian **Pengaturan tugas** di [Monitor](../herdr/mods/ork-codex/monitor.js) dimulai terlipat dengan ringkasan `Model · Notifikasi · Jadwal · Salinan` agar pemantauan slot, komputer dan penggunaan Codex langsung terlihat. Formulir **Tambah jadwal** di [otomatisasi](../herdr/mods/ork-codex/automation.js) kini menampilkan label permanen di atas setiap kolom masukan. Tombol destruktif (**Tolak**, **Konfirmasi tolak**, **Lepas sesi**, **Ya, lepas**, **Hapus**, **Hapus pilihan**, **Ya, hapus**) pada [diff dan pembersihan](../herdr/mods/ork-codex/changes.js), [Monitor](../herdr/mods/ork-codex/monitor.js) dan [Memori proyek](../herdr/mods/ork-codex/memory.js) dibedakan secara visual dari aksi primer seperti **Simpan** dan **Terima**.

**Simulasi lokal.** Jalankan `node --test tests/panel.mjs`, `herdr-app check herdr/mods/ork-codex` dan `python3 -B -m unittest tests.test_structure tests.test_installer`. [Tes panel](../tests/panel.mjs) kini mencakup 100 pengujian termasuk lipatan awal **Pengaturan tugas**, label permanen formulir jadwal dan penomoran baris diff. Pemeriksaan mod GPUI lulus tanpa galat. Pengambilan tangkapan layar native baru pada Herdr App berjalan tidak dilakukan pada perubahan ini sehingga tangkapan layar panduan lama tetap disimpan sebagai catatan historis.

### Pemulihan worker terhambat oleh Claudia

Sebelumnya tombol manual QA mengulang instruksi awal meski pengguna sudah menyetujui langkah berbeda di Inbox. Sekarang [Claudia memeriksa laporan dan mengirim diagnosis](recovery.md#pemulihan-worker-oleh-claudia) untuk tugas baca atau tulis dalam cakupan semula. [Keputusan yang dikaitkan dengan laporan](kolaborasi.md#keputusan-untuk-laporan-terhambat) meneruskan opsi lanjut ke sesi yang tepat. Inbox membedakan arahan tercatat, tanda terima worker dan keputusan menunda. Pemulihan mempertahankan laporan lama, izin dan syarat pengujian. Ork mencatat sidik isi salinan pada laporan tulis terhambat yang dapat dibaca.

**Simulasi lokal.** Jalankan `python3 -B -m unittest tests.test_steer tests.test_thread_delivery tests.test_decision_threads` dan `node --test tests/panel.mjs`. Tes menggunakan basis data sementara dan simulasi terminal untuk memeriksa diagnosis, keputusan, penundaan, perubahan isi berkas, pergantian Claudia serta pengiriman tanpa revisi ganda. Periksa mod dengan `herdr-app check herdr/mods/ork-codex`.

**Hasil verifikasi.** Sebanyak 684 tes Python dalam 69 modul dan 98 tes panel lulus. Pemeriksaan mod juga lulus. Pada uji terisolasi dengan proses MCP dan CLI terpisah serta terminal simulasi, satu jawaban Inbox menghasilkan satu pengiriman ke worker meski Claudia mengakui keputusan sesudah worker menerima arahan.

**Sesi lokal.** Claudia dimuat ulang saat siaga. ID percakapan dan awalan log tetap sama, MCP terdaftar dan `runtime_current=true`. Kedua worker tetap memakai sesi dan revisi semula saat pembaruan. Pengujian tidak membuat hambatan buatan atau menjawab keputusan atas nama pengguna di sesi harian.

### Profil penalaran Codex untuk Claudia dan worker

Codex CLI 0.180.0 memperingatkan bahwa `-c model_reasoning_effort=...` akan ditinggalkan. Ork kini meneruskan [profil terpisah per tingkat penalaran](model.md#profil-penalaran-saat-peluncuran). Pilihan tugas, peran, bawaan subagen dan **Ikuti Claudia** tetap berlaku. Saat pembaruan, Ork memeriksa profil sebelum menutup terminal dan melanjutkan percakapan dengan pilihan yang tersimpan.

Uji langsung di terminal terpisah menampilkan `medium` dan `xhigh` tanpa peringatan opsi lama. Pada proyek dengan `AGENTS.md` sebesar 40.062 byte, kenaikan batas lokal menjadi 65.536 byte menghilangkan dua [peringatan instruksi](recovery.md#mengganti-provider-atau-model). Pemeriksaan `codex debug prompt-input` menemukan seluruh isi berkas untuk kedua profil.

Saat uji langsung di Ork, Claudia dan satu worker melanjutkan ID percakapan masing-masing saat siaga. Seluruh isi log awal tetap ada di awal log setelah pembaruan. Keduanya menunjukkan `verified=true` dan `runtime_current=true`. Tugas worker tetap dalam tahap `review` dengan revisi dan ID percobaan yang sama. Uji simulasi juga mencakup peluncuran bersamaan dan benturan profil sebelum terminal lama ditutup.

### Pelepasan worker macet berdasarkan penilaian Claudia

Sebelumnya Monitor menyembunyikan pilihan pelepasan untuk laporan terhambat. Claudia hanya bisa mengusulkan pelepasan manual. Akibatnya, worker yang sudah siaga bisa terus memakai slot ketika status tugas belum final.

Sekarang [Claudia dapat menilai sesi Codex yang macet](monitor.md#penilaian-claudia-saat-worker-macet) dan memanggil MCP `release` dengan alasan, giliran dan identitas dari status terbaru. Ork memeriksa ulang revisi, laporan, terminal, draf dan pekerjaan tertunda. Tugas yang belum dilaporkan menjadi terhambat. Laporan, status review, hasil akhir dan salinan tetap tersimpan. Pemeriksaan berkala tetap mengikuti pengaturan **Lepas otomatis**. [Perbarui Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) untuk memuat alat dan instruksi baru.

Monitor menawarkan **Lepas sesi** untuk laporan terhambat dan [**Lanjutkan QA**](recovery.md#melanjutkan-laporan-blocked-pada-sesi-qa-yang-sama) untuk mengulang QA dalam sesi yang sama. Kedua tindakan memakai kunci yang sama dengan pembaruan worker. Konfirmasi lama ditolak bila terminal, giliran atau laporan berubah.

**Tampilan Codex.** Pada sesi harian, judul yang panjang membuat bagian bawah layar menjadi lima baris. Sebelumnya Ork hanya mengenali empat baris sehingga kotak input kosong dianggap belum pasti. Kedua tinggi kini dikenali dengan penanda input kosong dan baris pintasan normal. Uji regresi juga menolak draf, teks lanjutan, menu dan baris tambahan.

**Simulasi lokal.** Jalankan `python3 -B -m unittest tests.test_auto_release tests.test_recovery tests.test_steer tests.test_worker_refresh` dan `node --test tests/panel.mjs`. Periksa juga mod dengan `herdr-app check herdr/mods/ork-codex`. Simulasi tidak menutup sesi kerja pengguna.

### Tes Python pada tugas baca

Pada uji paralel sebelumnya, proses Python terisolasi mengabaikan
`PYTHONDONTWRITEBYTECODE`. Impor Ork menghasilkan 83 berkas `.pyc` sehingga
sidik folder berubah dan empat laporan tertahan saat review.

[Peluncur worker](../ork/hc.py) kini menetapkan `PYTHONDONTWRITEBYTECODE=1`
saat membuka atau melanjutkan tugas `read`. [CLI dan MCP](../bin/ork.py)
menonaktifkan penulisan bytecode sebelum mengimpor Ork, termasuk saat
dijalankan dengan `-I`. Lingkungan Claudia dan worker tulis tetap seperti
semula. Sesi aktif tidak dimulai ulang. Pemeriksaan identitas Claude Code
tetap mencocokkan jalur program ketika macOS menampilkan nomor versi.

Jalankan `python3 -B -m unittest -v tests.test_read_bytecode` untuk memeriksa
[regresi](../tests/test_read_bytecode.py). Review harus menerima hasil tes
yang menjaga sidik awal dan tetap menolak perubahan pada cache yang masuk
dalam sidik checkout.
Lihat [cara menjalankan tes baca](panduan-penggunaan.md#tes-python-pada-tugas-baca)
dan [hasil perbandingan](verification.md#regresi-cache-python-pada-tugas-baca).

### Pemisahan tanggung jawab Store

Validasi masukan, ID, waktu dan serialisasi JSON memakai [common.py](../ork/common.py).
Pemeriksaan sumber Git dan folder memakai [sources.py](../ork/sources.py).
Modul yang memakai fungsi ini tidak perlu lagi mengimpor penyimpanan SQLite.

[Database](../ork/database.py) membuka koneksi dan mengirim notifikasi
revisi sesudah commit. [Migrasi](../ork/migrations.py) menangani versi
skema, tabel tambahan dan pengisian nama sesi lama. Skema tetap versi 4.
Tes gabungan di latar belakang tetap membuka koneksi sendiri.

[Pembuatan tugas](../ork/tasks.py) dan [izin tulis](../ork/grants.py)
menggunakan transaksi milik [publikasi checkout](../ork/checkouts.py).
Penyalinan dan verifikasi fisik tetap di luar transaksi tulis. Saat
[reservasi worker](../ork/reservations.py), Ork memeriksa lagi revisi,
kapasitas dan konflik sebelum mencatat sesi. Serah terima tetap memakai
satu transaksi untuk mengganti penugasan dan menyimpan konteksnya.
[Uji struktur dan transaksi](verification.md#regresi-arsitektur-lokal)
memeriksa batas impor dan hasil saat penulisan gagal.

### Batas impor antarmodul

[Antrean](../ork/queue_dispatch.py) menerima fungsi peluncuran worker dari
pemanggil. Pemeriksaan identitas terminal, batas worker dan pemakaian
anggaran bisa berjalan tanpa mengimpor peluncur. Inspeksi dan pemulihan
diff berbagi [operasi berkas](../ork/diff_files.py). [Publikasi perubahan](../ork/diff_publish.py)
terpisah dari perintah CLI agar proses yang sudah berjalan tetap bisa
memanggil `diff_recovery.run(s, args)` dengan dua argumen.

Pembacaan katalog, hasil lab dan validasi rencana QA terpisah dari
eksekusi. [Mesin browser](../ork/browser.py) menerima tugas yang sudah
dipilih. Perintah `ork qa` tetap memilih alur langsung, verifikasi tugas
atau tes gabungan dengan server lokal.

[Validasi bukti](../ork/evidence.py) membaca [salinan yang dilaporkan](../ork/snapshots.py)
dan [hasil review](../ork/review_records.py). [Resolusi dependensi](../ork/dependencies.py)
memeriksa hasil yang boleh dipakai tugas berikutnya. Modul-modul ini
tidak menjalankan skenario dan tidak membuka transaksi tulis.

Pembatalan tugas membaca status dan revisi dalam transaksi yang sama
di [jobs.py](../ork/jobs.py). Sinyal ke terminal tetap menunggu commit.
[Inbox](../ork/inbox.py) mencatat ide dan tanda terima event. CLI, MCP dan
panel meneruskan permintaan tanpa membuka transaksi tulis sendiri.
[Uji struktur](../tests/test_structure.py) menolak siklus impor, termasuk
impor dalam fungsi, dan memeriksa modul yang boleh membuka transaksi.

[Peta fitur](../ork-features.json) menunjuk ke fungsi yang menangani
pemeriksaan bukti, penerapan diff, perbaikan tes gabungan dan serah terima.
[Tes katalog](../tests/test_catalog.py) memeriksa bahwa setiap rujukan
implementasi Python di peta Ork menunjuk ke awal fungsi.

### Deteksi versi MCP pada Claudia dan worker

Dua proses dengan label `mp4` yang sama bisa menjalankan kode berbeda.
Sekarang [status sesi](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan)
mencocokkan sidik SHA-256 saat peluncuran dan saat proses MCP dimulai
dengan berkas yang terpasang. Ork memeriksa modul Python di `ork/`, kedua
titik masuk Python di `bin/`, skema SQLite, panduan PStack serta panduan
peran masing-masing. Perubahan dokumentasi, tes atau panel saja tidak
membuat sesi kedaluwarsa.

Saat mengotorisasi akses, MCP mencatat sidik proses beserta ID sesi, terminal,
waktu pembuatan terminal dan PID agen. Sesi lama tanpa bukti lengkap tetap
berjalan. Pembacaan status tidak mengganti proses atau melengkapi bukti
dari berkas baru. Jika sumber berubah saat menyiapkan pembaruan, Ork menolak
penutupan pada pemeriksaan awal. Lihat [uji deteksi versi MCP](verification.md#deteksi-versi-mcp).

### Gangguan saat menyiapkan izin file

Sebelumnya, saat Ork berhenti sebelum mengatur izin file kedua, file pertama
bisa tertahan di cadangan. Ork kini menyiapkan dan memeriksa semua file sebelum
menyentuh sumber pada `--apply` maupun `--restore`. [Pemulihan diff](diff.md#jika-penerapan-terhenti)
juga mengenali catatan lama dengan isi yang cocok dan izin awal yang dapat
diverifikasi. Suntingan lokal dan cadangan yang berubah tetap menahan pemulihan.
Jalankan `python3 -B tests/check_architecture.py p0` untuk menguji gangguan proses.

### Daftar file pada laporan baca yang terhambat

Ork sebelumnya menerima klaim perubahan file pada laporan baca `BLOCKED`.
Sekarang semua hasil tugas baca mewajibkan `changed_files=[]`. Worker bisa
[melengkapi laporan](verifikasi-tugas.md#bukti-laporan-baca) dan memakai kembali
ID yang ditolak. Laporan tugas tulis yang terhambat tetap dapat mencantumkan
file. Periksa dengan `python3 -B -m unittest tests.test_report_queue.BlockedReports`.

### Direktori kosong setelah gangguan diff

Proses yang terputus saat membuat direktori atau setelah keputusan `restore`
tersimpan bisa meninggalkan direktori kosong. Ork mencatat identitas direktori
sebelum memasangnya di sumber. Saat pemulihan, Ork memakai catatan penerapan
untuk menyelesaikan pembersihan, termasuk bila cadangan sudah hilang.
Untuk operasi lama yang terputus, CLI dan Board menunjukkan direktori tanpa
catatan identitas yang perlu diperiksa manual. Ork membiarkannya di sumber.
[Petunjuk pemulihan](diff.md#jika-penerapan-terhenti) menjelaskan kebutuhan
sistem file dan perlindungan direktori lokal. Jalankan
`python3 -B tests/check_architecture.py p2` untuk menguji direktori dan laporan.

### Pembaruan MCP untuk perbaikan arsitektur

Proses lama dan baru memakai penanda yang sama sehingga Claudia yang masih memuat kode lama bisa tampak mutakhir. Pada tahap itu Ork mulai memakai `-qa2-mp4` untuk worker dan `-qa2-mp4-pr2-release-maint` untuk Claudia. Sesi `mp3` tetap dapat memakai diskusi Inbox. Pembaruan tidak menutup sesi otomatis. [Lanjutkan percakapan saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan), lalu periksa `verified`, `registered` dan `runtime_current` melalui `ork status`. Uji kompatibilitas dengan `python3 -B -m unittest tests.test_skill_routing tests.test_startup tests.test_worker_refresh`.

### Pemulihan perubahan file dan konsistensi tugas

**P0.** Saat proses berhenti di tengah pemindahan file, sumber bisa kehilangan satu jalur dan SQLite membatalkan catatan pemulihan. [Diff](diff.md#jika-penerapan-terhenti) kini menyimpan rencana dan isi awal lebih dahulu. Pengguna memeriksa pratinjau sebelum mengonfirmasi pemulihan. [Persiapan salinan](local-write.md) memesan lokasi sebelum menyalin di luar transaksi tulis. Mengulang pembuatan [workflow](workflow.md) setelah satu tahap gagal memakai kembali salinan yang masih cocok. [Cleanup](cleanup.md) memperlihatkan lokasi yang belum terhubung ke tugas dan melindunginya dari penghapusan.

**P1.** [Laporan baca](verifikasi-tugas.md#bukti-laporan-baca) yang kurang bukti dapat diperbaiki sebelum masuk review. [Smart Queue](smart-queue.md#kapasitas-reviewer) dan reservasi sama-sama menunggu dua slot untuk penulis dengan QA terpisah. Board, tampilan Claudia dan Explorer masing-masing membaca satu revisi SQLite. Status terminal lama diabaikan jika identitas sesi berubah saat diperiksa.

**Kompatibilitas.** Skema SQLite tetap versi 4. Perintah CLI baru membaca kode dari lokasi sumber yang ditunjuk launcher. Proses MCP lama tetap memakai modul yang sudah dimuat. Mod panel yang sudah dipasang mengikuti siklus pembaruan terpisah. [Tes regresi arsitektur](verification.md#regresi-arsitektur-lokal) memakai data sementara.

**Uji langsung.** [Claudia dan empat worker](verification.md#uji-langsung-claudia-dengan-empat-worker) menyelesaikan dua putaran pada Core terpisah. Putaran kedua mengonfirmasi kelima perbaikan P0 dan P1. Catatan uji membedakan kerja agen, gangguan proses yang dipicu operator dan simulasi pergantian terminal.

### Autocomplete PStack di Codex native

Sebelumnya Codex hanya menawarkan beberapa pintasan PStack. Di instalasi lokal ini, 60 skill dari `pstack/skills/` terdaftar untuk pengguna dengan [awalan `pstack-`](pstack.md#autocomplete-pstack-di-codex-cli) agar bisa dipilih langsung tanpa berbenturan dengan nama skill lain. Pintasan lama dan penugasan melalui MCP `ork` tetap berlaku. Paket Benny dikecualikan. Pendaftaran global ini berada di luar paket Ork.

**Uji langsung.** Di Codex CLI 0.180.0, `skills/list` menemukan 60 entri aktif pada tiga proyek. Di folder Ork, pengetikan dan pemilihan dengan **Tab** memasukkan seluruh 60 nama dengan benar. Uji ini memeriksa autocomplete tanpa mengirim tugas atau menjalankan isi setiap skill.

**Deskripsi asli PStack.** Ringkasan terjemahan di `short_description` menutupi deskripsi asli. Sekarang Codex membaca `description` langsung dari metadata yang disalin dari [PStack di GitHub](https://github.com/cursor/plugins/tree/af458a9b16b38f5777f6961c27cd628910380dfa/pstack/skills). Petunjuk adaptasi, katalog lokal dan teks kedua peluncur memakai bahasa Inggris. Nama, pilihan koordinator dan izin tetap sama.

**Uji bahasa.** Nilai `description` untuk 60 skill cocok dengan sumber. Uji langsung di Codex CLI memeriksa teks saran dan pemilihan dengan **Tab** untuk 60 skill serta empat pintasan lama. Kedua peluncur lulus `--doctor`. Pengujian dengan Codex tiruan memeriksa prompt awal dan memastikan peluncur meneruskan tugas pengguna apa adanya.

### Worker Herdr memakai bawaan provider Claudia

Sebelumnya semua peran tanpa pilihan khusus menyalin model dan tingkat penalaran Claudia. Sekarang pelaksana, reviewer dan QA hanya mengikuti providernya. Dengan begitu, menaikkan tingkat penalaran Claudia saja tidak mengubah penalaran semua worker. [Pengaturan model](model.md) menyediakan **Bawaan provider**, **Ikuti Claudia** dan pilihan khusus. Pilihan tugas tetap diutamakan. Sesi yang sudah dicadangkan dan riwayat peluncuran tetap memakai kombinasi sebelumnya.

Perintah `ork models follow qa` mengaktifkan pewarisan seluruh pilihan Claudia untuk QA. `ork models reset qa` mengembalikannya ke bawaan provider. Ork menyimpan sumber pilihan saat reservasi dan menolak reservasi proses lama yang masih menyalin seluruh pengaturan Claudia tanpa pilihan eksplisit. Jika muncul peringatan versi lama, ikuti [panduan pemulihan](recovery.md#mengganti-provider-atau-model).

**Regresi terisolasi.** Jalankan `python3 -B -m unittest tests.test_providers tests.test_models tests.test_provider_launch tests.test_skill_routing tests.test_startup` dan `node --test tests/panel.mjs`. Tes mencakup konfigurasi provider berbeda dari Claudia, pergantian provider berikutnya ketika Claudia masih aktif, opsi khusus, revisi usang, reset dan peluncuran dengan bawaan yang belum diketahui. [Catatan verifikasi](verification.md#provider-dan-model-agen) memisahkan hasil sebelumnya dari aturan baru.

**Koreksi bawaan subagen Codex.** Uji pertama menunjukkan keempat worker memakai `xhigh` dari konfigurasi utama meskipun `[agents]` menetapkan `medium`. Ork meluncurkan worker sebagai proses tersendiri sehingga perlu meneruskan `default_subagent_model` dan `default_subagent_reasoning_effort` secara eksplisit. Sekarang Ork mengutamakan kedua nilai itu untuk worker dan memakai pengaturan utama untuk nilai yang belum diatur. Claudia tetap memakai konfigurasi utama atau pilihan khusus. Perbarui sesi MCP lama ketika siaga agar reservasi baru memakai aturan ini.

**Uji ulang di Herdr Core.** Claudia menggunakan `gpt-6.2-astra` dengan `xhigh`. Keempat worker BE, FE, REVIEW dan QA menggunakan `gpt-6.3-astra` dengan `medium` sesuai bagian `[agents]`. [Hasil sebelum dan sesudah perbaikan](verification.md#uji-langsung-bawaan-provider-dengan-empat-worker) mencakup bukti pemakaian per sesi. Tes regresi juga memisahkan model utama dari model subagen, memeriksa konfigurasi parsial, pilihan eksplisit dan pengaturan yang sudah dicadangkan.

**Uji tugas tulis di Herdr.** Claudia uji memakai `gpt-6.2-astra` dengan `xhigh`. FE menulis perubahan di salinan folder, QA menjalankan skenario wajib di Chrome dan Ork meluncurkan reviewer otomatis setelah laporan FE. Ketiga worker menggunakan `gpt-6.3-astra` dengan `medium` sesuai `[agents]`. [Hasil pengujian dan bukti per sesi](verification.md#tugas-tulis-dengan-qa-browser-dan-reviewer-otomatis) mencatat 8 langkah QA yang lulus dan satu putaran review tanpa temuan.

**Uji perbaikan setelah `ISSUES`.** Pada [uji dua putaran di Herdr](verification.md#perbaikan-setelah-reviewer-menemukan-masalah), reviewer pertama menemukan validasi judul kosong dan spasi yang terlewat. Ork mengembalikan tugas ke penulis semula dan menandai bukti QA sebelumnya sebagai `STALE`. Setelah perbaikan, sesi QA yang sama menguji salinan baru dan reviewer kedua meluluskan perubahan. FE, QA dan kedua reviewer tetap menggunakan bawaan `[agents]` sepanjang uji.

**Uji perbaikan setelah temuan QA.** Pada [uji browser di Herdr](verification.md#perbaikan-setelah-qa-browser-menemukan-masalah), QA menemukan judul kosong yang lolos sebelum reviewer mulai. QA mencatat `ISSUES` lewat `progress` dan tetap aktif. Claudia memakai `heal_task` satu kali untuk meneruskan diagnosis ke penulis yang sama. Setelah perbaikan, QA meluluskan 11/11 langkah dan reviewer otomatis meluluskan perubahan tanpa temuan. Seluruh 51 catatan pemakaian FE, QA dan reviewer cocok dengan model `gpt-6.3-astra` dan penalaran `medium` di `[agents]`.

### Rencana Claudia per proyek di T3 Code

[Rangkuman dan mockup lokal](t3-code.md) memperlihatkan dua kelompok agen dalam satu repo. Pengguna dapat memberi arahan langsung ke BE-02 di masing-masing kelompok. Untuk mencegah arahan salah tujuan atau saling bertentangan, [12 usulan ORK-048 sampai ORK-059](backlog.md#claudia-per-proyek-di-t3-code) memisahkan identitas proyek dan penugasan, pilihan model, pengakuan revisi dan keputusan konflik. Langkah pertama menguji bagian yang memerlukan dukungan T3 Code.

**Simulasi.** Pada mockup, memilih batas 22 kredit untuk T-01 mengurangi jumlah konflik dari empat menjadi tiga. Dua konflik T-02 tetap terbuka. **Undo** mengembalikan keempat kasus. Integrasi dan pengiriman instruksi ke agen nyata belum diuji. Pencatatan backlog tidak menjadwalkan tugas atau mengubah perilaku Ork dan Herdr.

### Pemulihan slot worker dan perawatan Ork

Sebelumnya terminal yang sudah berhenti gagal melewati pemeriksaan worker hidup. Akibatnya slot masih terpakai sampai operator menjalankan pemulihan. Kini bilah atas Herdr dan MCP Claudia memeriksa [terminal yang sudah berhenti](monitor.md#saat-terminal-worker-berhenti). Setelah Core mengonfirmasi `finished` dan identitas yang sama, Ork melepaskan reservasi satu kali tanpa mengirim perintah penutupan. Smart Queue dapat memakai slotnya. Tugas yang belum melapor menjadi `blocked`, sedangkan laporan dan hasil review tetap tersedia.

Operator dapat memberi [izin perawatan lokal](recovery.md#perawatan-ork-oleh-claudia) kepada Claudia. Perbaikan dilakukan pada salinan terpisah. Ork memeriksa tes, isi berkas, izin dan identitas sesi sebelum memasang. Pemasang memeriksa paket Herdr dan memulihkan berkas yang sudah ditulis jika penggantian berikutnya gagal. Izin ini dapat dicabut dan tidak memperluas penugasan worker.

**Pemeriksaan langsung.** Sebelum perbaikan kode, `ork recover --preview` menunjukkan satu worker berstatus `retire` dan Claudia `keep`. Setelah `ork recover --apply`, seluruh delapan slot tersedia. ID sesi, terminal, PID, waktu mulai dan fokus Claudia tetap sama. Pemulihan ini dilakukan dari terminal kontrol.

**Regresi terisolasi.** Jalankan `python3 -B -m unittest tests.test_auto_release tests.test_monitor tests.test_maintenance tests.test_maintenance_checks tests.test_installer` dan `node --test tests/panel.mjs`. Simulasi mencakup antrean penuh, proses terputus, respons penutupan yang hilang, pergantian terminal, izin operator, perubahan selama tes dan pemulihan setelah kegagalan pemasangan. Rujukan tes sinkronisasi Inbox di peta fitur juga disesuaikan dengan letak tes saat ini.

### Explorer dan panel Ork pada jendela sempit

Di **Explorer**, penanda status dan durasi kini berada di baris yang sama agar nama agen mendapat lebih banyak ruang. Sorotan hijau tetap menandai terminal yang dibuka. Arahkan kursor ke ikon atau baris agen untuk membaca rincian lengkap. [Pilihan lipatan](panduan-penggunaan.md#melipat-bagian-sidebar) tetap berlaku saat daftar disegarkan.

Sebelumnya, petunjuk pencarian dan jumlah tugas terhambat bisa terpotong pada lebar 320 poin. Di [Board dan History](panduan-penggunaan.md#menyaring-tugas-dan-membaca-riwayat), petunjuk pencarian kini lebih singkat. **Board** menyatukan nama koordinator, terminal dan tombolnya. Jika keempat filter status tersedia, panel di bawah 448 poin menampilkannya dalam dua baris. **History → Ringkasan lokal** menampilkan satu angka per baris untuk semua proyek. Di **Monitor**, pengaturan jadwal sejajar dengan pengaturan lain dan tidak ada baris kosong untuk kontrol yang tidak tersedia.

**Pemeriksaan tampilan.** [Simulasi di Herdr App](sidebar-ork.png) memakai data contoh dalam profil terpisah. Lebar yang diperiksa mencakup 44–400 poin untuk Explorer dan 320–920 poin untuk panel kanan. Pemeriksaan native dengan daftar jadwal kosong menemukan elemen yang masih diubah setelah dipasang. Setelah urutannya diperbaiki, `herdr-app check` lulus pada contoh tersebut dan pada `herdr/mods/ork-codex`.

**Regresi.** Jalankan `node --test tests/panel.mjs` untuk memeriksa perpindahan mode ikon, verifikasi agen, filter status, ringkasan lintas proyek dan jadwal kosong. Tes menyimulasikan interaksi. Pemeriksaan ini tidak memindahkan fokus ke terminal agen nyata atau menyinkronkan konektor.

**Pemasangan langsung.** Pemasang memperbarui lima berkas JavaScript tanpa memulai ulang Herdr App, Core atau agen. Seluruh 18 berkas Herdr yang terpasang cocok dengan sumber. Pemeriksaan `herdr-app check` lulus dan `herdr-app status` tidak melaporkan galat. Sebelum dan sesudah pemasangan, Claudia tetap terverifikasi di terminal yang sama dengan ID sesi, PID, waktu mulai dan fokus yang sama. Satu terminal worker sudah berstatus `finished` sejak sebelum pemasangan.

### Provider, model dan penalaran Claudia serta worker

Sebelumnya setiap peran memakai bawaan Codex secara terpisah. Saat dukungan beberapa provider diperkenalkan, [Model agen](model.md) di **Monitor** dan **Model tugas** di **Board** mulai mendukung Codex, Claude Code dan AGY. Saat itu worker mengikuti seluruh pilihan peluncuran Claudia kecuali ada pengaturan peran atau tugas. Ork memeriksa revisi, status antrean dan pilihan sebelumnya, lalu menyimpan kombinasi saat reservasi. Mengganti pilihan tidak menutup terminal, mengganti percakapan atau mengubah jadwal.

Identitas terminal tetap diperiksa terhadap sesi, label, PID, waktu pembuatan, folder, proses dan aplikasi Herdr. Claude Code menerima MCP melalui opsi sesi. Untuk AGY, tombol **Hubungkan MCP AGY** mendaftarkan penghubung yang menyajikan alat hanya pada sesi Ork terkait. Sesi lama dan pilihan Codex yang sudah tersimpan tetap terbaca. [Perbarui sesi Codex](recovery.md#mengganti-provider-atau-model) saat siaga agar MCP lama tidak menjalankan tugas dengan pilihan yang salah.

[Verifikasi beberapa provider](verification.md#provider-dan-model-agen) membedakan uji CLI dan terminal, simulasi panel serta bagian yang belum diuji. Pengukuran token dan model aktual, pelepasan otomatis dan pembaruan percakapan tetap khusus Codex.

### PStack native dan PStack Herdr di instalasi lokal

Sebelumnya, perintah `pstack` dan skill umum PStack selalu mengarahkan pekerjaan paralel ke Herdr. Kini [dua peluncur mandiri](pstack.md#memilih-mode-pstack) memisahkan subagen bawaan Codex (`pstack` atau `pstack-native`) dari worker di terminal Core (`pstack-herdr`). Untuk menjalankan tugas di latar belakang gunakan `pstack-herdr --bg`. Peluncur, skill dan menu agen ini merupakan konfigurasi pengguna di luar paket Ork. Claudia tetap memakai MCP `ork` dan katalog yang sama.

**Uji langsung.** Pada Core terpisah, `pstack` memakai satu subagen Codex yang membaca `TANJUNG-931`. Di folder lain, `pstack-herdr --bg` memakai MCP `pstack_herdr` untuk membuat satu worker baca yang mengembalikan `KELAPA-273` lalu melepasnya. Di luar Core, `$poteto-mode` dan `$swarm` pada `codex exec --ephemeral` menghasilkan satu subagen native yang membaca `MERANTI-187` setelah percobaan pertama gagal memuat konteks. Berkas contoh tetap sama. Pengujian ini hanya mencakup tugas baca.

Pada jendela uji Herdr App terpisah, menu **Start an agent** menampilkan **PStack · Herdr Core** dan **PStack · Codex native** dengan ikon Codex. Keduanya terdeteksi terpasang. Peluncuran diuji dari terminal, tanpa mengeklik pilihan menu.

**Simulasi.** Dengan `hc` dan `codex` tiruan, kedua peluncur diperiksa saat mode lain tidak terpasang, termasuk penerusan argumen, sesi latar belakang dan pilihan sandbox worker. Untuk memeriksa batas penugasan Ork jalankan `python3 -B -m unittest tests.test_pstack tests.test_skill_routing tests.test_startup`.

### Pelepasan otomatis sesi worker

Worker yang sudah selesai bisa menahan seluruh slot hingga pengguna menutup terminal satu per satu. [Lepas otomatis](monitor.md#melepas-sesi-secara-otomatis) di Monitor dan `ork limits --auto-release on` kini memberi izin untuk menutup sesi siaga pada tugas `done`, `failed` dan `cancelled`. Pilihan awalnya nonaktif. Setelah pelepasan, Smart Queue memeriksa ulang tugas yang siap. Riwayat, laporan dan salinan kerja tetap tersedia.

MCP Claudia memeriksa kandidat meski semua slot penuh. Ork memeriksa kembali tugas, sesi, giliran, pesan dan kotak input sebelum menutup terminal. Pembaruan dan pelepasan worker memakai kunci yang sama. Saat perintah penutupan sudah berlangsung, penyimpanan pilihan nonaktif menunggu perintah itu selesai. Sesi yang masih ditinjau atau terhambat tetap terbuka. MCP `release` tetap hanya mengusulkan pelepasan manual. [Pembaruan Claudia](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) memuat mekanisme baru tanpa mengganti worker.

[Verifikasi pelepasan](verification.md#pelepasan-otomatis-sesi-worker) mencakup simulasi antrean dan panel serta uji terminal Herdr terpisah.

### Perbaikan verifikasi QA, pemasangan, pengiriman Git dan Inbox

- **Bukti QA.** Setelah pengukuran dengan [server salinan gabungan](verifikasi-tugas.md#memeriksa-qa-dengan-hasil-prasyarat), hasil dari satu tugas tidak bisa meluluskan skenario yang sama. Perintah uji ulang mempertahankan `--server` dan, bila diperlukan, `--refine-from`. Ork juga memeriksa ulang isi, percobaan, revisi dan status tugas sesudah `HEAD` agar perubahan selama persiapan tidak membuat cek wajib yang keliru.
- **Playwright MCP.** Pemasangan pertama membuat direktori data Ork dengan izin `0700`, termasuk saat `umask` bernilai `022`. [Pemasangan ulang](qa-browser.md#memulihkan-paket-playwright-mcp) memeriksa versi melalui CLI. Jika paket rusak, Ork menyiapkan pengganti dari lockfile dan menyimpan cadangan tanpa mengubah pilihan profil Chrome.
- **Git.** Claudia memeriksa branch remote sebelum membuat commit dan memeriksanya lagi saat push. Jika nama berbenturan, [ganti nama branch draf](pengiriman-git.md#jika-nama-branch-berbenturan) dengan `change_pr_branch` atau `ork delivery rebranch`. Untuk draf `committed` yang memenuhi syarat, SHA dan branch lokal lama tetap tersedia.
- **Inbox dan Kanban.** ID tugas membedakan pertanyaan cek ulang QA dari Claudia dan bisa dicari. Pilihan Inbox mengikuti pesan yang terlihat saat filter berubah. Jawaban atas pesan tersembunyi tidak memindahkan folder. [Gambar Inbox](inbox.png) kini menunjukkan enam folder dan dua pertanyaan dengan teks yang sama.

Untuk memuat pemeriksaan QA dan alat pengiriman terbaru, [perbarui sesi lama saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan). Lihat [hasil dan batas pengujian](verification.md#regresi-qa-pemasangan-git-dan-inbox).

### Claudia membuka PR dan MR setelah review akhir

Untuk memindahkan tinjauan pengguna ke penyedia Git, Claudia kini bisa membuat branch serta commit, melakukan push dan membuka satu [PR GitHub atau MR GitLab](pengiriman-git.md) per proyek yang berubah tanpa meminta persetujuan pengiriman di Inbox. Claudia melaporkan tautan, branch dan SHA. Permintaan lokal saja, tugas lama tanpa arahan pengiriman dan draf yang dikelola operator tetap terpisah. Worker tidak mendapat alat ini. Penerapan ke sumber, persetujuan PR atau MR, merge dan deploy tidak termasuk.

Alat `prepare_pr`, `pr_status` dan `publish_pr` memakai pemeriksaan hasil review dan pengiriman yang sama dengan `ork delivery`. Ork membatasi tujuan Claudia ke `origin`, memeriksa sesi, revisi, bukti dan SHA remote, serta menahan publikasi ulang jika hasil sebelumnya belum pasti. Saat menyiapkan draf, Ork menolak benturan nama branch lokal dan perintah di deskripsi MR. Peluncur meneruskan lokasi konfigurasi CLI dan soket agen SSH ke MCP Claudia. Penanda `-pr` memungkinkan [pembaruan Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) tanpa memulai ulang worker.

Uji lokal dengan `python3 -B -m unittest tests.test_delivery.GitDelivery tests.test_startup` memakai Git dan remote bare sementara untuk memeriksa commit, push, pemulihan dan pencegahan duplikasi. Sesi terminal dan respons GitHub serta GitLab disimulasikan. Tidak ada PR atau MR yang diterbitkan ke penyedia.

### QA browser dengan hasil prasyarat

Pada tugas QA yang memperbarui acuan setelah implementasi DEV, browser perlu membuka aplikasi yang memuat kedua hasil. Sebelumnya, Ork membandingkan identitas server dengan isi salinan QA saja. Percobaan tambahan yang berhenti sebelum membuka halaman juga bisa menjadi penghambat wajib.

[Pemeriksaan kesiapan](qa-browser.md#memeriksa-kesiapan-server) sekarang memeriksa respons `HEAD` sebelum mendaftarkan rencana langsung baru pada tugas tulis. Dengan [`ork qa --server`](qa-browser.md#menjalankan-server-untuk-salinan-gabungan), operator menjalankan perintah yang ditinjau pada salinan sementara. Ork memeriksa identitas aplikasi pada halaman dan respons Fetch/XHR. Identitas gabungan, hasil prasyarat dan isi tugas disimpan terpisah. Perubahan hasil prasyarat membuat bukti usang.

Operator dapat [melanjutkan laporan QA terhambat](recovery.md#melanjutkan-laporan-blocked-pada-sesi-qa-yang-sama) dengan ID sesi dan cakupan yang sama. Untuk rencana langsung yang selalu gagal saat membuka halaman tanpa identitas build, [perincian sasaran tabel dan gulir](qa-browser.md#memperinci-rencana-yang-terhenti-saat-membuka-halaman) mempertahankan riwayat asli. Hanya hasil baru yang lulus dan masih sah yang menyelesaikan penghambat tersebut.

Jalankan `python3 -B -m unittest tests.test_qa_preflight tests.test_qa_local tests.test_steer` dari lingkungan Playwright. Lihat [hasil uji lokal](verification.md#qa-browser-pada-salinan-gabungan).

### Pengujian dan QA yang sudah cocok 100%

Agar pengguna tidak perlu menyetujui pemeriksaan berulang, Claudia dan worker langsung melanjutkan laporan atau review ketika seluruh hasil cocok dengan kriteria dan bukti terkini lengkap. Untuk [pertanyaan cek ulang](kolaborasi.md#persetujuan-cek-ulang-pengujian-dan-qa) dengan `qa_recheck_task_id`, Ork memeriksa rencana dan laporan aktif sebelum membuat percakapan. Jika hasilnya `not_required`, tugas tetap berjalan tanpa jawaban buatan. Keputusan lain, cek manual wajib, tes gabungan dan penerapan tetap terpisah.

Pada uji MCP dengan terminal dan agen simulasi, 12 perintah lokal membandingkan data contoh dengan acuan. Seluruhnya lulus. Worker dan Claudia menerima `not_required`, Inbox tetap kosong dan review selesai tanpa perubahan pada sumber. Pertanyaan aturan bisnis tetap masuk. Uji Playwright terpisah menjalankan browser lokal dengan worker simulasi.

Sesi lama bisa [diperbarui saat siaga](recovery.md#pesan-dan-pembatalan). Jalankan `python3 -B -m unittest tests.test_verification tests.test_skill_routing tests.test_inbox tests.test_decision_threads` dengan Python yang memiliki Playwright. Periksa juga bukti usang, cek yang dilewati dan pertanyaan serupa untuk dua tugas.

### Browser per worker dan Chrome dengan profil yang sudah login

Untuk menjalankan browser interaktif dari Codex CLI di Herdr tanpa bergantung pada host Desktop, pemasang menyediakan [Playwright MCP](qa-browser.md#playwright-mcp-di-herdr) melalui `--playwright-mcp`. Peluncur v10 menambahkan `ork_browser` dengan sesi sementara per proses dan `ork_chrome` melalui Playwright Extension. Opsi `--chrome-profile` memilih folder profil. Di macOS, Chrome dapat membuka halaman persetujuan langsung saat izin untuk memeriksa folder profil terbatas.

`ork doctor` menampilkan status instalasi. Sesi yang sudah berjalan tetap aktif dan bisa diperbarui saat siaga. [Uji langsung di Herdr](verification.md#playwright-mcp-di-herdr) membuktikan isolasi Browser antarsesi. Setelah pengguna mengizinkan Playwright Extension, worker juga berhasil membuka halaman dan mengeklik tombol pada profil Chrome yang sudah ada. Tidak ada perubahan pada pemeriksaan QA wajib atau konfigurasi Codex global.

### Diagnosis akses browser dari terminal Herdr

[Uji pembanding](verification.md#perbandingan-akses-browser-pada-30-desember-2026) menunjukkan bahwa kedua peramban dapat dikendalikan dari Desktop, sementara Codex CLI di Herdr gagal menemukan host meski dijalankan tanpa Ork. [Panduan QA](qa-browser.md#memilih-browser-di-herdr) menjelaskan cara memilih antara pengujian lokal oleh worker, percakapan Desktop dan integrasi MCP terpisah. Pemeriksaan ini tidak mengubah peluncur atau izin akses peramban.

### Inbox dan Kanban di bilah atas serta alat Codex per sesi

Untuk membaca pesan dan membandingkan pekerjaan tanpa memperlebar sidebar, [Inbox dan Kanban](panduan-penggunaan.md#inbox-dan-kanban-di-bilah-atas) kini dibuka dari dua tombol di sebelah **Ork**. Sidebar menyimpan **Board**, **History** dan **Monitor**. Inbox memakai tiga kolom dengan folder, daftar dan isi percakapan. Pertanyaan yang membutuhkan jawaban pengguna dipisahkan dari pertanyaan untuk agen. Ide dan referensi punya folder sendiri. Perubahan pesan, percobaan tugas atau revisi diperiksa sebelum mengirim keputusan. Sinkronisasi konektor dari panel tetap memerlukan klik **Sinkronkan**.

Kanban menampilkan **Antrean**, **Perlu dijawab**, **Dikerjakan** dan **Selesai** dalam urutan tetap, termasuk saat kosong. Menunggu tanggapan agen tidak menambah angka pertanyaan pengguna. Pertanyaan Claudia tanpa tugas dapat dibuka dari Kanban. Pengelompokan ini tidak mengubah status tugas yang disimpan.

Peluncur `worker-tools-v9` hanya menonaktifkan `multi_agent` agar Claudia tetap mengatur worker melalui Ork. [Aplikasi, plugin dan server MCP](pstack.md#aplikasi-plugin-dan-server-mcp-codex) mengikuti konfigurasi Codex CLI. Sesi Full Access v8 tetap bisa menerima diskusi Inbox sebelum [pembaruan saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan). Proses sinkronisasi baca-saja tetap terpisah.

[Hasil pengujian](verification.md#inbox-kanban-dan-alat-codex-di-herdr) membedakan percobaan langsung di Herdr dan simulasi. Computer Use dapat membaca Calculator. Browser Use dan Chrome Use berhenti karena host peramban tidak tersedia. [Bukti tampilan tiga kolom](../design-qa.md) memakai data contoh.

### Diskusi dan konfirmasi di Inbox serta bagian sidebar yang bisa dilipat

Sebelumnya hanya worker yang dapat membuat pertanyaan terstruktur. Jawaban harus diteruskan oleh Claudia. Kini [Claudia dan worker meminta konfirmasi pekerjaan di Inbox](kolaborasi.md#keputusan-pengguna-di-inbox), termasuk saat Claudia belum membuat tugas. **Tanya lagi** menyimpan pertanyaan dan balasan di percakapan yang sama. **Konfirmasi & lanjutkan** menyimpan satu pilihan atau jawaban sendiri dan memberi tahu agen asal. Diskusi tidak mengubah instruksi worker. Tanda terima agen membedakan **Diputuskan** dari **Dilanjutkan**. Dialog izin Codex tetap muncul di terminalnya.

Saat diskusi diperkenalkan, sesi baru memakai `worker-tools-v8`. Ork memisahkan antrean diskusi dari pemberitahuan lama agar MCP versi sebelumnya tidak salah menerimanya. Setiap balasan diperiksa terhadap pemilik percakapan dan revisi terbaru. Ork menyimpan acuan pemulihan Claudia sebelum menutup terminalnya. [Panduan pemulihan](recovery.md#pesan-dan-pembatalan) menjelaskan pemeriksaan pesan yang belum pasti.

Di [Explorer dan panel Ork](panduan-penggunaan.md#melipat-bagian-sidebar), klik judul bertanda panah untuk membuka atau melipat bagian. Panel mempertahankan pilihan selama dimuat. **PUTUSAN** dan angka Inbox hanya menghitung pertanyaan yang menunggu pengguna. Sinkronisasi layanan luar dari panel tetap memerlukan klik.

- **Uji langsung** dilakukan dua kali di lokasi data sementara dengan Codex, Herdr Core dan MCP Ork. Claudia membuka pertanyaan global, menjawab pertanyaan lanjutan lalu menerima jawaban sendiri. Worker baca menjawab dua putaran pertanyaan. Status tugas tetap `needs_decision` sampai konfirmasi opsi melalui CLI. Worker mengakui revisi kedua pada percobaan yang sama, membaca berkas contoh dan menyerahkan laporan yang ditinjau Claudia sampai `done`.
- **Pemasangan lokal** memperbarui Claudia dan satu worker tulis dari `worker-tools-v7` saat masing-masing siaga. Saat verifikasi awal Claudia melewati batas waktu, `ork status` memastikan sesi pengganti sudah aktif. `ork start` memfokuskan kembali sesi itu. Isi awal kedua log percakapan tetap sama. Identitas tugas worker, folder, 173 perubahan file dan satu laporan cocok sebelum dan setelah pembaruan. `herdr-app check` lulus pada mod sumber dan terpasang. Judul lipat di Explorer serta bagian **Tugas** yang terlipat di Board terlihat di Herdr.
- **Pengujian lokal dan simulasi** mencakup [riwayat SQLite, CLI dan benturan revisi](../tests/test_decision_threads.py), [pengiriman ke Core simulasi](../tests/test_thread_delivery.py), [pertanyaan yang menunggu pembaruan worker](../tests/test_worker_refresh.py), [pemulihan Claudia](../tests/test_startup.py) serta [klik, draf, filter dan lipatan panel](../tests/panel.mjs). Rangkaian akhir meluluskan 496 tes Python dan 70 tes panel. Klik konfirmasi di jendela Herdr tidak diuji langsung.

### Memperbarui worker dan meminta revisi saat ditinjau

Sebelumnya hanya Claudia yang bisa memuat alat baru sambil melanjutkan percakapan. [Perbarui worker](recovery.md#memperbarui-worker-tanpa-kehilangan-percakapan) kini tersedia di Board dan Monitor serta melalui `ork refresh-worker ID_SESI`. Ork mencocokkan sesi, terminal, giliran, penugasan dan log Codex, lalu menyimpan acuan pemulihan sebelum mengganti proses. Worker melanjutkan percakapan pada folder dan percobaan yang sama dengan alat `worker-tools-v7`. Konfirmasi lama untuk memperbarui atau melepas worker tidak berlaku pada terminal pengganti meskipun nomor giliran sama.

Worker yang sudah mengirim laporan bisa siaga saat tugas berstatus `review`. Sebelumnya `steer` hanya menerima tugas `running`. Untuk [revisi yang diminta pengguna](recovery.md#meminta-revisi-saat-tugas-ditinjau), Claudia kini menyertakan `report_id` aktif pada `steer`. Ork memeriksa apakah hasil masih aman direvisi, mencatat hubungan dengan laporan lama dan mengembalikan tugas ke `running`. Arahan baru memerlukan konfirmasi, pengujian ulang dan ID laporan baru. Pesan teknis melalui `send_message` tetap tidak mengubah tugas.

- **Uji langsung.** Pada lokasi data sementara, worker baca di Herdr Core beralih dari `worker-tools-v5` ke `worker-tools-v7` dalam percakapan yang sama. Laporan awal dan status `review` tetap utuh. Pengujian memanggil fungsi MCP koordinator dari proses uji. Worker menerima revisi, mengakui arahan kedua, menguji ulang dan kembali ke `review`. Kedua laporan dapat dibaca. Pada instalasi lokal, pembaruan Claudia dan satu worker tulis dari `worker-tools-v6` mempertahankan kedua log percakapan, status tugas, isi laporan dan 171 perubahan file. Tidak ada revisi yang dikirim ke tugas tulis tersebut.
- **Simulasi.** [Tes pembaruan](../tests/test_worker_refresh.py) memeriksa terminal ambigu, kegagalan sebelum penutupan, respons peluncuran yang hilang, konfirmasi kedaluwarsa dan registrasi MCP. [Tes arahan](../tests/test_steer.py) mencakup laporan usang, pengiriman ganda, perubahan salinan dan bukti tes. [Tes panel](../tests/panel.mjs) menyimulasikan klik, pembatalan dan pemulihan. `herdr-app check` memeriksa mod sumber dan terpasang. Klik di jendela Herdr tidak diuji langsung.

### Konteks dan contoh jawaban di Inbox

Sebelumnya, label pilihan belum menjelaskan konsekuensi tiap jawaban. Di [Inbox dan Detail tugas](panduan-penggunaan.md#membandingkan-pilihan-jawaban), worker baru menjelaskan konteks, alasan rekomendasi dan dampaknya. Setiap opsi menampilkan penjelasan dan contoh sebelum dipilih. **Sudah dijawab** membedakan pilihan pengguna dari saran worker. Pencarian mencakup isi yang terlihat, termasuk contoh.

[Kontrak `request_decision`](kolaborasi.md#keputusan-pengguna-di-inbox) mewajibkan detail tersebut. Ork menyimpan pertanyaan dan detail dalam satu transaksi. Jika worker mengulang kiriman yang sama saat pertanyaan masih terbuka, Ork mengembalikan ID sebelumnya. Perubahan isi ditolak. Sesi baru memakai penanda `worker-tools-v6`. Pertanyaan dan sesi yang sudah ada tetap bisa dipakai.

[Tes Inbox](../tests/test_inbox.py) memeriksa validasi, pengiriman ulang, pembacaan riwayat dan penerusan pilihan. [Tes panel](../tests/panel.mjs) menyimulasikan pencarian, pilihan yang berbeda dari saran, klik ganda dan label angka pada pertanyaan lama. Pemeriksaan dengan basis data sementara memakai kode `b21b7d1` untuk membuat pertanyaan lama dan meneruskan jawaban baru. Kedua format bisa dibaca kembali. CLI dan SQLite dijalankan langsung. Percakapan worker dan klik di panel disimulasikan.

Pemeriksaan `herdr-app check` lulus pada mod sumber, mod terpasang dan salinan uji yang memuat contoh dari panduan kolaborasi. Setelah pemasangan lokal, `ork doctor` melaporkan `database=ok`. Identitas kedua sesi aktif serta status dan revisi tugas tetap sama.

### Pemasangan tanpa mengganti sesi aktif

Sesi lama masih memakai penanda `worker-tools-v4` sehingga Ork menganggap alat verifikasi baru sudah dimuat. Saat itu penanda berubah menjadi `worker-tools-v5`. Board dan CLI menawarkan [pembaruan Claudia](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) untuk sesi lama. Pemasangan panel tidak menutup terminal atau mengirim arahan kepada worker. [Tes startup](../tests/test_startup.py) menyimulasikan dua sesi lama dan memastikan keduanya tetap terbuka sampai pengguna meminta pembaruan.

### Verifikasi tugas, alat proyek dan pengukuran

Pada 29 Desember 2026, Ork menyelesaikan empat fase [ORK-028 sampai ORK-047](backlog.md#pstack-dan-build-the-lever) pada jalur lokal. [Hasil verifikasi](verification.md#ork-028-sampai-ork-047) memisahkan pengujian langsung dari simulasi.

- **ORK-028–033.** Laporan worker dapat melewatkan QA gagal dan daftar file tetap sama meski isinya berubah. Sekarang [rencana tugas](verifikasi-tugas.md) mengikat kriteria, hasil dan artefak ke versi yang diuji. Review dan penerapan memeriksa ulang bukti. Riwayat membedakan cek wajib, pengamatan manual dan simulasi. QA terpisah memperoleh salinan baca sebelum review dependensi. Saat menyunting tahap, panel mempertahankan pilihan `[]` untuk menjalankan hanya kriteria wajib.
- **ORK-034–038.** [Katalog](katalog-proyek.md) menemukan petunjuk tes, menyimpan alat yang ditinjau dan memetakan dampak perubahan hingga pemanggil endpoint. [Lab](laboratorium.md) menyediakan proses dan data uji terpisah. Pemindaian dan pembuatan draf tidak menjalankan perintah proyek.
- **ORK-039–042.** Lab membandingkan gejala awal dengan perbaikan sebelum menyimpan regresi. Claudia dapat [meminta perbaikan terbatas](verifikasi-tugas.md#mengizinkan-perbaikan-satu-tugas) jika pengguna sudah menetapkan jatah. Audit terjadwal melaporkan petunjuk usang dan mempertahankan regresi sampai ada bukti tes ulang.
- **ORK-043–047.** [Pemeriksaan arsitektur dan laporan mutu](mutu.md) membedakan masalah lama, tugas berulang, percobaan ulang serta data yang hilang. Lab mengukur latensi API. Pada beban contoh, dua slot sudah cukup. Eksekusi jarak jauh belum tersedia.

Tinjauan akhir menemukan lima kasus tambahan. Tes Python bernama kini memerlukan bukti kasus yang benar-benar lulus. Kegagalan tes ulang tidak mengunci reviewer saat melaporkan temuan. QA mencocokkan build pada respons kesalahan API. Operator dapat membatalkan catatan tes yang tertinggal setelah proses mati. Audit tetap menampilkan regresi yang kehilangan rujukan peta.

Penyimpanan menambahkan tabel untuk rencana, hasil, QA dan perbaikan. Tugas lama tanpa rencana tetap bisa ditinjau dengan batas bukti yang tercatat. Untuk menggunakan tampilan dan alat MCP baru, [pasang ulang panel](../README.md#instalasi-ulang-dan-data) lalu [perbarui Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan).

### Perencanaan verifikasi dan alat proyek

Pada 29 Desember 2026, [backlog PStack dan Build the Lever](backlog.md#pstack-dan-build-the-lever) mencatat 20 usulan ORK-028 sampai ORK-047. Audit menemukan bahwa hasil QA dan isi file yang diuji belum selalu menentukan keputusan review. Enam usulan P0 mendahulukan pembuktian hasil tugas. Sembilan usulan P1 mencakup alat proyek, peta fitur, reproduksi dan perbaikan. Lima usulan P2 mencakup mutu, performa dan evaluasi kapasitas. Setiap usulan memiliki dependensi dan kriteria selesai yang bisa diuji. Pencatatan ini tidak menjadwalkan tugas atau mengubah perilaku aplikasi.

### Empat fitur lanjutan

- **ORK-026.** [Serah terima](serah-terima.md) membantu melanjutkan tugas terhambat tanpa kehilangan perubahan lokal. Setelah pratinjau dan konfirmasi, worker pengganti menerima izin, folder, progres, keputusan, temuan dan langkah tersisa. History memakai identitas sesi saat event dibuat. Pemulihan memeriksa sesi yang aktif pada awal pemindaian dan mengabaikan penutupan ganda serta karantina yang sudah usang agar pengganti tetap berjalan.
- **ORK-025.** [Notifikasi tugas macOS](notifikasi.md) membantu pengguna yang sedang di luar panel. Setelah diaktifkan, klik pemberitahuan membuka detail terkini, termasuk tugas di luar 250 kartu terbaru. Pemberitahuan hanya memuat jenis kejadian, alias proyek dan ID tugas.
- **ORK-024.** [Jadwal berkala](jadwal-berkala.md) membuat tugas baca rutin lewat Smart Queue. Riwayat mencatat hasil atau alasan periode dilewati. Penonaktifan proyek menjeda jadwal terkait.
- **ORK-027.** [Model Codex per peran](model.md) memisahkan pilihan Claudia, pelaksana, reviewer dan QA. Detail tugas menyimpan permintaan saat peluncuran dan bukti model aktual dari sesi yang terverifikasi. Bukti yang belum tersedia ditandai.

Perbarui mod Herdr dan [lanjutkan Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) untuk memakai pemeriksaan berkala dari MCP baru. Sesi lama dan pilihan global Codex tetap dipertahankan. [Verifikasi dan batas pengujian](verification.md#empat-fitur-lanjutan).

### Enam prioritas sedang

- **ORK-023.** [Profil worker](pstack.md#profil-worker) menyimpan instruksi dan skill yang dapat ditinjau. Ork mengikat revisi yang dipilih supaya suntingan berikutnya tidak mengubah tugas berjalan atau tugas perbaikan.
- **ORK-018.** [Linimasa](kolaborasi.md#linimasa-permintaan) menggabungkan aktivitas lintas proyek sesuai urutan event. ID sesi membedakan percobaan dengan nama worker yang sama. Pesan menampilkan pengirim aslinya.
- **ORK-022.** [Monitor](monitor.md#anggaran-token) memperingatkan saat pemakaian mendekati anggaran permintaan, proyek atau sesi. Sesi tanpa sampel terbaru ditandai agar total parsial tidak disalahartikan.
- **ORK-019.** [Peta proyek](peta-proyek.md) menelusuri deklarasi dan pemanggil endpoint beserta referensi basis data. Claudia menunjukkan bukti file dan baris serta batas pembacaan sumber.
- **ORK-020.** [QA browser](qa-browser.md) menjalankan rencana formulir pada aplikasi uji lokal. Laporan dan PNG disimpan di folder data privat agar hasil dapat ditinjau tanpa menambah file di proyek.
- **ORK-021.** [Pengiriman Git](pengiriman-git.md) menyiapkan draf setelah review. Commit memakai indeks sementara agar perubahan pengguna tetap terpisah. Push dan publikasi PR atau MR menunggu perintah masing-masing.

Perbarui panel dan [lanjutkan Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) agar sesi memakai alat baru. Sesi worker lama dapat menyelesaikan penugasan sebelumnya. Lihat [hasil uji dan batas verifikasi](verification.md#enam-prioritas-sedang).

### Enam prioritas tinggi

- **ORK-014.** [Pratinjau workflow](workflow.md#memeriksa-konflik-file) menunjukkan jalur dan penulis yang bertabrakan sebelum salinan dibuat. Reservasi memeriksa penulis aktif lagi agar dua peluncuran bersamaan tidak mengambil file yang sama.
- **ORK-017.** [Pemulihan diff](diff.md#restaurasi-setelah-penerapan) menyimpan isi dan izin file sebelum penerapan. Pengguna dapat meninjau dan membalik satu penerapan, termasuk hasil gabungan. Suntingan baru menghentikan pemulihan.
- **ORK-013.** [Tes gabungan](tes-gabungan.md) menjalankan perintah per proyek di salinan sementara. Hasil menunjukkan revisi dan laporan yang diuji. Konfirmasi pengguna tetap wajib sebelum review akhir.
- **ORK-015.** Jika pengguna menetapkan batas perbaikan, Claudia bisa meneruskan diagnosis ke tahap terkait dan menguji ulang hasil revisi. [Riwayat tes](tes-gabungan.md#mengizinkan-perbaikan-terbatas) mengikat satu perbaikan pada satu hasil gagal.
- **ORK-012.** [Draf Claudia](workflow.md#merencanakan-pekerjaan-dengan-claudia) memisahkan perencanaan dari pembuatan tugas. Pengguna bisa menyunting tahap dan rencana tes serta melihat perkiraan slot sebelum mengizinkan pekerjaan.
- **ORK-016.** [Smart Queue](smart-queue.md#kapasitas-reviewer) menyisakan kapasitas untuk reviewer. Monitor menawarkan pelepasan sesi siaga setelah verifikasi dan meminta konfirmasi agar giliran yang berubah tetap terlindungi. MCP `release` mengusulkan pelepasan. Pengguna menutup sesi melalui Monitor atau CLI.

[Hasil pemeriksaan dan batas pengujian](verification.md#enam-prioritas-tinggi). Untuk memakai alat baru dalam sesi yang sudah terbuka, [perbarui Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan).

### Perencanaan awal

**Perencanaan ORK-012 hingga ORK-027.** [Backlog](backlog.md) mencatat 16 usulan beserta prioritas dan kriteria selesai. ID tetap memudahkan tim merujuk pekerjaan jika urutan prioritas berubah. Saat pertama dicatat, semua usulan masih menunggu penjadwalan. Pencatatan ini tidak mengubah perilaku Ork.

### Delapan fitur lanjutan

- **ORK-003 dan ORK-008.** Untuk menjawab pertanyaan teknis tanpa membuat keputusan baru di Inbox, worker aktif dapat berkirim pesan dalam satu permintaan. Claudia bisa menelusuri dan membalas percakapan. [Memori proyek](kolaborasi.md) menyimpan keputusan untuk tugas berikutnya hanya setelah pengguna menyetujui isinya. Penyuntingan mengembalikan catatan ke draf.
- **ORK-004.** [Reviewer independen](review.md) memeriksa hasil dan tes sebelum Claudia menyetujui dependensi atau menutup tugas. Temuan menyebut file dan baris. Perbaikan kembali ke pelaksana dan memulai pemeriksaan baru. Aktivasi per tugas menjaga kapasitas antrean yang sudah berjalan.
- **ORK-005 dan ORK-009.** [Workflow dan lima templat](workflow.md) memperlihatkan cabang paralel, prasyarat serta alasan menunggu. Pratinjau, pembuatan tugas dan penjadwalan dipisahkan agar pengguna bisa memeriksa izin file sebelum worker mulai. Revisi mempertahankan kewajiban review kode.
- **ORK-006.** [Diff](diff.md) mengikat keputusan pada isi yang ditinjau dan memeriksa ulang basis Git atau folder. Penerapan bersama menjaga agar hasil pertama tidak menghalangi hasil lain pada proyek yang sama. Penolakan mempertahankan sumber dan salinan.
- **ORK-010 dan ORK-011.** [Monitor](monitor.md) menunjukkan durasi, tugas, CPU dan RAM tiap proses worker yang terverifikasi. Biaya tanpa data tarif tetap kosong. [Pratinjau salinan](cleanup.md) memisahkan ruang yang bisa dibebaskan dari data yang dilindungi. Penghapusan memerlukan pilihan dan konfirmasi terbaru.

[Hasil pengujian dan batas simulasi](verification.md#delapan-fitur-lanjutan) · [Panduan penggunaan](panduan-penggunaan.md#menyiapkan-pekerjaan-berikutnya)

### Perubahan sebelumnya

**ORK-007 · ClickUp to Task.** Usulan membuat tugas Ork dari tiket ClickUp dikeluarkan dari [backlog](backlog.md) atas permintaan pengguna. [Sinkronisasi ClickUp di Inbox](connectors.md) tetap tersedia untuk membaca referensi tiket.

**Pembacaan Board, Claudia dan Inbox.** Perintah `ork inbox` sebelumnya memuat seluruh Board untuk mengambil daftar keputusan. Kini perintah itu hanya membaca keputusan. Claudia tidak memuat isi laporan, riwayat atau item eksternal yang tidak ditampilkan kepadanya. Board mengambil izin tulis dan arahan worker bersama data terkait, lalu mencari semua anggota kelompok integrasi berdasarkan permintaan. Board dan Smart Queue juga menggunakan aturan yang sama untuk `auto_dispatch`, termasuk pada prioritas nol. Format data dan cara memakai Ork tetap sama. [Perbandingan sebelum dan sesudah refactor](verification.md#refactor-sesi-dan-board).

**Pemulihan dan pelepasan sesi.** Ork kini memakai satu transaksi yang sama untuk menutup sesi dan membersihkan pesan serta keputusan worker yang belum selesai. Penyebabnya tetap tercatat sebagai `closed` atau `detached`. Pemeriksaan saat terminal hilang mencegah pelepasan sesi yang identitasnya berubah. CLI dan MCP memakai satu aturan kelayakan, dengan izin melepas worker berstatus `blocked` khusus untuk operator. Periksa dengan `python3 -B -m unittest tests.test_recovery tests.test_delivery tests.test_limits tests.test_scheduler tests.test_startup tests.test_mcp`.

**Tes regresi sesi dan Board.** Delapan tes tambahan mencatat perilaku sebelum refactor. Cakupannya meliputi pemulihan setelah jawaban peluncuran hilang, pemutusan sesi, batas wewenang Claudia, isi Inbox dan tampilan Claudia, kelompok integrasi di luar 250 tugas terbaru serta prioritas nol. Jalankan `python3 -B -m unittest tests.test_recovery tests.test_dashboard tests.test_scheduler` pada basis data uji terpisah yang disiapkan oleh tes.

**ORK-001 · Review dependensi.** BE sebelumnya menunggu laporan FE untuk tes gabungan, sementara FE menunggu BE selesai. Claudia kini bisa memeriksa hasil BE dan mengizinkan FE membacanya sebelum review akhir. Ork mengikat hasil pada laporan dan isi perubahan, memeriksa ulang prasyarat serta tetap mewajibkan bukti tes gabungan dari pengguna. [Aturan hasil lintas tugas](local-write.md#menggunakan-hasil-tugas-lain).

**ORK-002 · Smart Queue.** Dulu Claudia perlu meluncurkan tiap tugas secara manual saat slot tersedia. Kini tugas yang dijadwalkan dipilih berdasarkan kesiapan, prioritas dan urutan pembuatan. Pemeriksaan revisi dan batas sesi dalam transaksi mencegah peluncuran ganda. Pengguna bisa menjeda jadwal atau melepas sesi siaga setelah pemeriksaan sementara. Sesi aktif dan tugas lama dipertahankan. Board menampilkan prioritas, dependensi dan kendala. [Cara memakai](smart-queue.md) · [Verifikasi](verification.md#smart-queue-dan-review-dependensi).

**Backlog pengembangan.** [Daftar prioritas](backlog.md) memisahkan usulan lanjutan dari pekerjaan yang sudah selesai. Setiap pekerjaan memiliki ID dan kriteria selesai agar pengembangan berikutnya dapat dilacak tanpa menjadwalkan ulang fitur yang sudah ada.

**Monitor, batas worker dan penggunaan Codex.** Sebelumnya empat sesi menghabiskan semua slot, sedangkan tekanan CPU, ruang disk dan penggunaan Codex tidak terlihat di panel. Pengguna kini bisa mengatur batas worker dan ambang peringatan, membaca beban komputer, serta melihat kuota lokal dan token Ork terukur di **Monitor**. Pengukuran berjalan terpisah dari revisi pekerjaan. Sesi yang aktif tetap dipertahankan ketika batas diturunkan. [Panduan Monitor](monitor.md) · [Hasil pemeriksaan](verification.md#monitor-dan-kapasitas-worker).

**Panduan PStack otomatis lewat MCP Ork.** Agar pengguna cukup menyebutkan tujuan pekerjaan, Claudia dan semua worker baru menerima panduan sesuai peran dari katalog lokal. Mereka dapat membaca skill dan playbook tambahan lewat `pstack_read`. Ork mempertahankan satu jalur penugasan, keputusan dan review. Panduan PStack mandiri untuk menjalankan agen di luar Ork tidak dipakai untuk delegasi. Periksa ketersediaan dengan `ork doctor` dan versi sesi dengan `ork status`. [Cara memakai dan memeriksa integrasi](pstack.md).

Pengujian mencakup [akses katalog lokal](../tests/test_pstack.py), [peran dan batas alat MCP](../tests/test_skill_routing.py), [pembaruan sesi](../tests/test_startup.py) serta [uji langsung dengan Codex](verification.md#pstack-melalui-mcp-ork).

## Alur yang sudah tersedia

1. **Daftarkan proyek sekali.** Setiap alias menunjuk satu root Git atau folder biasa. Claudia bisa menggunakan alias yang sama untuk analisis maupun perubahan.
2. **Bagi pekerjaan.** Claudia mengelompokkan tugas dalam satu permintaan, menjalankan bagian yang independen secara paralel, dan menunggu dependensi untuk bagian lain. Satu basis data mendukung satu koordinator dan 1–32 slot worker dengan nilai awal empat.
3. **Pantau dan beri keputusan.** Explorer menampilkan sesi per proyek. Board memuat progres dan laporan, Inbox menerima jawaban, Kanban mengelompokkan status, dan History menyimpan riwayat. Arahan tambahan dapat dikirim ke worker yang sedang bekerja.
4. **Periksa hasil.** Worker melaporkan basis proyek, temuan, file yang berubah, pemeriksaan dan keterbatasan. Claudia meninjau bukti. Untuk beberapa tugas tulis dalam satu permintaan, pengguna perlu menguji hasilnya bersama dan mencatat bukti sebelum review akhir.

## Perkembangan fitur

| Tahap | Perubahan yang bisa digunakan | Bukti |
|---|---|---|
| Fondasi dan pilot | Penyimpanan lokal SQLite, antrean, delegasi lewat MCP, keputusan yang kembali ke worker asal, pemulihan sesi, panel Herdr dan worktree Git terpisah. | [Hasil pilot Ork](live-checks.txt) · [Dua worktree](pair-test.txt) |
| 1.1.0 | Inbox mulai mengumpulkan referensi dari GitLab, ClickUp dan GitHub. Hasil terakhir tetap tersedia jika pembaruan gagal. | [Uji sumber pekerjaan](phase8-checks.json) |
| 1.2.0–1.2.1 | `ork start` bisa dipanggil dari direktori mana pun. Claudia memakai workspace sendiri. Ketiga sumber memakai MCP Codex secara default. Registrasi memberi petunjuk jika root Git keliru. | [Uji startup dan empat worker](global-checks.json) · [Tes registrasi](../tests/test_registry.py) |
| 1.3.0 | Claudia dan worker mendapat nama serta kode pekerjaan. Folder tanpa Git didukung dengan sidik jari isi dan salinan terpisah untuk perubahan. | [Uji Git dan folder biasa](team-checks.json) |
| 1.4.0 | Ork meluncurkan sesi Codex baru dengan Full Access. Status sesi mencatat pengaturan saat peluncuran. | [Uji akses proses](access-checks.json) |
| 1.5.0 | Pendaftaran cukup dengan alias dan lokasi. Izin tulis otomatis mengikuti daftar file setiap tugas. Panel menyediakan pencatatan tes gabungan. | [Uji dua izin otomatis](auto-write-checks.json) · [Tes integrasi](../tests/test_integration.py) |
| 1.5.1–1.5.2 | Panel kanan bisa ditutup. Claudia dapat melanjutkan percakapan setelah pembaruan dan melengkapi cakupan tugas lama yang masih antre. | [Tombol panel](sidebar.png) · [Uji pembaruan](upgrade-checks.json) |
| 1.6.0 | Claudia dapat meneruskan arahan saat worker bekerja. Worker mengakui revisi instruksi pada tugas dan sesi yang sama. | [Jejak pengiriman dan konfirmasi](steering-checks.json) |
| 1.7.0 | Explorer kiri menampilkan Claudia dan worker per proyek. Pengguna dapat melipat grup dan berpindah terminal saat panel kanan tertutup. | [Uji langsung di Herdr](verification.md) · [Tes Explorer](../tests/test_explorer.py) |

## Hasil yang sudah dibuktikan

- **Pilot Ork.** Empat permintaan contoh menghasilkan [tujuh laporan yang ditinjau, tiga keputusan dan 19 konfirmasi penerimaan](live-checks.txt). [Percobaan awal PStack](pilot.md) dilakukan terpisah.
- **Perubahan lokal.** Dalam [dua permintaan uji terpisah](auto-write-checks.json), satu worker mengubah `states.json` di worktree Git dan satu lagi mengubah `test.txt` di salinan folder. Kedua tugas selesai dengan sumber tetap utuh.
- **Interaksi di Herdr.** [Catatan verifikasi](verification.md) mencakup perpindahan antara Claudia dan satu worker melalui Explorer. [Uji arahan](steering-checks.json) membuktikan worker menerima revisi kedua. Hasil implementasinya masih memerlukan pemeriksaan tersendiri.
- **Tes gabungan.** [Contoh dua worktree](pair-test.txt) menguji kecocokan status API dan UI dengan data JSON. Alur pencatatan hasil diuji melalui CLI dan simulasi panel. Klik **Catat tes lulus** di jendela Herdr asli belum tercatat sebagai uji langsung.

## Batas penggunaan

Full Access memungkinkan proses mengakses file dan jaringan sesuai hak akun sistem. Mode baca, daftar file dan pemeriksaan perubahan merupakan aturan kerja serta pemeriksaan hasil. Pada tugas baca Git, pemeriksaan perubahan melewatkan file yang diabaikan Git.

Status `done` berarti proses review tugas selesai. Penerapan ke sumber, commit, push, pembuatan PR/MR, merge dan deploy tetap terpisah. Sinkronisasi Inbox hanya membaca metadata. [Metrik lokal](pilot-metrics.json) mencakup waktu pengerjaan dan waktu tunggu keputusan. Pelacakan token percakapan Ork tersedia sejak penambahan Monitor. Biaya belum diukur.

## Memeriksa implementasi

| Bagian | Lokasi utama |
|---|---|
| Instalasi, perintah dan peluncuran sesi | [install.py](../install.py) · [cli.py](../ork/cli.py) · [startup.py](../ork/startup.py) · [hc.py](../ork/hc.py) |
| Aturan Claudia dan worker | [Koordinator](../prompts/coordinator.md) · [Worker](../prompts/worker.md) · [Alat MCP](../ork/mcp.py) |
| Skill PStack | [Aturan bersama](../prompts/pstack.md) · [Katalog](../ork/pstack.py) · [Pemilihan panduan](../ork/guidance.py) |
| Proyek dan penyimpanan | [store.py](../ork/store.py) · [database.py](../ork/database.py) · [migrations.py](../ork/migrations.py) |
| Tugas, antrean dan reservasi | [tasks.py](../ork/tasks.py) · [scheduler.py](../ork/scheduler.py) · [queue_dispatch.py](../ork/queue_dispatch.py) · [reservations.py](../ork/reservations.py) |
| Keputusan, bukti dan review | [inbox.py](../ork/inbox.py) · [jobs.py](../ork/jobs.py) · [reviews.py](../ork/reviews.py) · [evidence.py](../ork/evidence.py) · [steering.py](../ork/steering.py) |
| Izin dan salinan kerja | [grants.py](../ork/grants.py) · [checkouts.py](../ork/checkouts.py) · [worktrees.py](../ork/worktrees.py) · [folders.py](../ork/folders.py) |
| Pemeriksaan dan penerapan diff | [changes.py](../ork/changes.py) · [diff_publish.py](../ork/diff_publish.py) · [diff_recovery.py](../ork/diff_recovery.py) |
| Batas dan peringatan | [Pengaturan](../ork/limits.py) · [Pengukur host](../ork/system_monitor.py) · [Peringatan](../ork/monitor.py) · [Panel Monitor](../herdr/mods/ork-codex/monitor.js) |
| Penggunaan Codex | [Pembaca lokal](../ork/usage.py) · [Pencocokan sesi dan pencatatan](../ork/tracker.py) |
| Panel dan Explorer | [Data](../ork/dashboard.py) · [Layout](../herdr/layouts/ork-codex.json) · [Panel](../herdr/mods/ork-codex/main.js) · [Explorer](../herdr/mods/ork-codex/explorer.js) |
| Sinkronisasi referensi | [feeds.py](../ork/feeds.py) · [codex_apps.py](../ork/codex_apps.py) · [connectors.py](../ork/connectors.py) |

Untuk mengulang pemeriksaan lokal, jalankan dari folder sumber yang memuat `pyproject.toml`. Gunakan Python 3.12+, Git, Node.js dan Herdr App.

```sh
python3 -B -m unittest discover -s tests -v
node --test tests/panel.mjs
herdr-app check herdr/mods/ork-codex
```

Arsip versi 1.7.0 mencatat [168 tes Python](python-tests.txt) dan [32 tes panel](panel-tests.txt) lulus. Perintah tersebut menguji kode dan memvalidasi mod. Uji percakapan Codex, klik panel dan koneksi layanan dicatat terpisah di [laporan verifikasi](verification.md).
