# Backlog pengembangan Ork

[Indeks dokumentasi](README.md) · [Riwayat pengembangan](riwayat-pengembangan.md) · [Hasil verifikasi](verification.md)

Per 29 Desember 2026, **20 dari 20 butir ORK-028 sampai ORK-047 selesai** dalam cakupan lokal. Bersama [26 fitur sebelumnya](#empat-fitur-lanjutan-yang-sudah-tersedia), totalnya 46 butir. ORK-007 tetap [dikeluarkan dari daftar](riwayat-pengembangan.md#perubahan-sebelumnya). ID lama dipertahankan.

## PStack dan Build the Lever

Audit pada revisi `dea384d` menemukan dua kondisi yang perlu ditangani lebih dulu. Dalam simulasi review, tugas tulis tunggal bisa mencapai `done` meski QA browser gagal jika worker hanya mencantumkan cek yang lulus. Isi file juga bisa berubah antara pengujian dan review tanpa mengubah daftar file. Fase pertama mengikat keputusan review dengan bukti pengujian pada isi yang tepat.

| Fase | Prioritas pengembangan | ID | Jumlah | Hasil |
|---|---|---|---:|---|
| [1. Verifikasi setiap tugas](#fase-1-verifikasi-setiap-tugas) | P0 · Dahulukan | ORK-028–033 | 6 | Reviewer dapat memastikan syarat wajib lulus pada versi yang akan diterapkan. |
| [2. Alat dan peta fitur proyek](#fase-2-alat-dan-peta-fitur-proyek) | P1 · Tinggi | ORK-034–038 | 5 | Worker baru dapat menemukan, menjalankan dan mengulang skenario proyek. |
| [3. Reproduksi dan perbaikan](#fase-3-reproduksi-dan-perbaikan) | P1 · Tinggi | ORK-039–042 | 4 | Agen dapat mengulang masalah, menguji perbaikan dan menjaga tes tetap relevan. |
| [4. Mutu dan kapasitas](#fase-4-mutu-dan-kapasitas) | P2 · Lanjutan | ORK-043–047 | 5 | Tim dapat menilai kualitas, kinerja dan kebutuhan kapasitas berdasarkan pengukuran. |

Prioritas di atas mengatur pengembangan produk. [Smart Queue](smart-queue.md#urutan-dan-izin) tetap memakai prioritas tugas 0–100. Dependensi menunjukkan urutan pembuktian tiap butir.

Lihat [hasil per fase, perintah dan batas simulasi](verification.md#ork-028-sampai-ork-047). Centang menunjukkan kriteria yang diperiksa pada jalur lokal. Dua syarat perluasan ORK-047 tidak berlaku karena pengukuran tidak menunjukkan kebutuhan tambahan. Keputusan pengguna untuk tes gabungan, penerapan dan publikasi tetap terpisah.

## Fase 1 Verifikasi setiap tugas

**Selesai.** [Verifikasi tugas](verifikasi-tugas.md) dan [QA browser](qa-browser.md).

### ORK-028 Rencana tes per kriteria

**P0** · Tanpa dependensi baru. Perluas [draf Claudia](workflow.md#merencanakan-pekerjaan-dengan-claudia) agar pengguna tahu perilaku apa yang harus terbukti sebelum worker mulai.

- [x] Ork memilih tes awal berdasarkan jenis tugas, daftar file dan aturan proyek yang sudah ditinjau. Dengan masukan dan versi aturan yang sama, daftar tes dan alasan pemilihannya tetap sama.
- [x] Pratinjau tugas tunggal dan workflow menampilkan setiap kriteria, ID skenario, versi rencana, hasil yang diharapkan, sifat wajib atau opsional dan cara pemeriksaan otomatis atau manual. `test_plan` tetap bisa dibaca sebagai uraian.
- [x] Ork menolak ID yang tidak dikenal, duplikat atau usang sebelum eksekusi. Teks tiket, memori, log dan perintah yang baru ditambahkan worker tidak otomatis menjadi perintah tepercaya.
- [x] Perubahan pilihan terlihat di pratinjau. Tugas berjalan tetap mengacu ke rencana yang dipilih. Tugas baca, dokumentasi dan tugas lama tanpa rencana tetap bisa ditinjau dengan batas bukti yang jelas.

### ORK-029 Eksekusi tes untuk satu tugas

**P0** · Bergantung pada ORK-028. Gunakan kembali kemampuan [tes gabungan](tes-gabungan.md) untuk menguji pekerjaan sebelum laporan pertama, termasuk saat hanya ada satu tugas tulis.

- [x] Worker yang sudah mengakui arahan terbaru dapat menjalankan skenario terpilih lewat MCP. Operator dapat mengulangnya lewat CLI pada salinan uji terpisah untuk Git maupun folder biasa. Sumber dan salinan kerja tidak menerima berkas hasil tes.
- [x] Setiap eksekusi menghasilkan ID, durasi, perintah yang aman ditampilkan, kode keluar dan hasil per kasus. Bedakan kegagalan perilaku, perintah tidak tersedia, waktu habis dan pembatalan.
- [x] Tes bernama hanya lulus jika kasus target benar-benar berjalan dan lulus. Pada [simulasi Inbox](../tests/panel.mjs), kasus asli lulus. Nama tes yang hilang menghasilkan kegagalan meskipun Node mengembalikan kode 0. Asersi yang sengaja dibuat salah juga gagal.
- [x] Tes satu tugas tidak menggantikan tes gabungan untuk beberapa tugas tulis. [Uji dua proyek dan dua tugas dalam satu proyek](../tests/test_runs.py) tetap lulus.

### ORK-030 Ikatan bukti dengan isi yang diuji

**P0** · Bergantung pada ORK-029. Simpan sidik jari input sebelum pengujian, terpisah dari sidik jari laporan dan keputusan review.

- [x] Hasil memuat `run_id`, `task_id`, `attempt_id`, revisi arahan, basis Git atau sidik jari folder, hash isi, versi dan hash rencana serta ID skenario. Untuk aplikasi berjalan, identitas build yang merespons harus dapat dicocokkan.
- [x] Ork memeriksa ulang bukti saat tes berakhir, saat `submit_report`, review dependensi, review akhir, pratinjau diff dan penerapan. Perubahan isi di path yang sama membuat bukti `STALE` dan menahan penerapan sampai pengujian ulang.
- [x] Perubahan status normal mempertahankan bukti. Arahan baru, penggantian worker, perubahan rencana atau build yang berbeda tidak mewarisi kelulusan lama. [Uji perubahan sesudah review](../tests/test_changes.py) tetap melindungi sumber.

### ORK-031 Pengumpulan dan penelusuran bukti

**P0** · Bergantung pada ORK-030. Satukan hasil CLI, API, tes gabungan dan QA agar reviewer dapat menelusuri setiap keputusan dari [linimasa](kolaborasi.md#linimasa-permintaan).

- [x] Dari detail tugas, reviewer dapat membuka riwayat per `run_id`, melihat kriteria, harapan, hasil aktual, jumlah kasus lulus, gagal dan dilewati serta membandingkan dua percobaan. CLI dan MCP merujuk ke bukti yang sama.
- [x] JSON, cuplikan log dan gambar disimpan di lokasi privat di luar checkout. Rekaman atau trace bila tersedia mencantumkan asalnya. Data rahasia disamarkan sebelum ditampilkan. Pembersihan lingkungan uji mempertahankan bukti.
- [x] Artefak wajib yang hilang atau berubah ditandai dan tidak dapat mendukung kelulusan. Laporan membedakan simulasi, eksekusi langsung dan observasi manual, termasuk setelah sesi dilepas.

### ORK-032 Hasil QA browser sebagai syarat review

**P0** · Bergantung pada ORK-031. Hubungkan [QA browser](qa-browser.md) ke kriteria tugas yang diuji, termasuk ketika QA dijalankan oleh worker terpisah.

- [x] Skenario memeriksa dampak tindakan. Klik **Simpan** saja belum cukup. Pada formulir uji, “Tersimpan” lulus dan “Belum tersimpan” gagal. Bukti menunjukkan langkah, nilai aktual dan PNG.
- [x] Hasil QA menyebut tugas pemilik perubahan, percobaan QA, identitas build dan rencana. Bukti proyek lain, build salah atau arahan yang belum diakui tidak dapat memenuhi kriteria tersebut.
- [x] Uji alur penulis → QA terpisah → review. QA yang ditunjuk dapat menguji salinan baca terbatas sebelum review dependensi. Tugas turunan biasa tetap menunggu persetujuan. Pratinjau menolak alur yang membuat QA dan review saling menunggu.
- [x] Bila QA wajib gagal, Ork menolak kelulusan meski worker hanya mencantumkan `PASS` di `checks` dan menyebut kegagalan di `gaps`. Hasil uji ulang yang sah dapat memenuhi syarat QA. Batas loopback, satu origin, data fiktif dan pemblokiran WebSocket tetap diuji.

### ORK-033 Keputusan review dan konfirmasi manual

**P0** · Bergantung pada ORK-031 dan ORK-032. Terapkan aturan yang sama di [review dependensi](smart-queue.md), [review kode](review.md), review akhir dan [penerapan diff](diff.md).

- [x] Untuk kriteria otomatis wajib, hanya hasil terbaru yang lengkap dan cocok yang dapat meluluskan tugas. `FAIL`, `SKIP`, `ERROR`, `STALE`, hasil kosong atau masih berjalan menahan kelulusan. Laporan masalah dan hambatan tetap dapat dikirim.
- [x] Detail tugas, CLI dan MCP membedakan kelulusan terukur, konfirmasi manual, kegagalan, bukti usang dan pemeriksaan yang belum dijalankan. Setiap penghambat menunjukkan kriteria dan cara mengujinya kembali.
- [x] Untuk kriteria yang mengizinkan bukti manual, pengguna mencatat hasil tes terpisah. Jika bertentangan dengan hasil otomatis terakhir, tampilkan keduanya dan wajibkan alasan. Konfirmasi manual tidak mengubah status tes otomatis atau menggantikan cek otomatis wajib.
- [x] Pada tes gabungan dengan kode keluar 0 untuk API dan 3 untuk UI, Ork menolak konfirmasi ID tes gagal. Sesudah tes ulang lulus, konfirmasi pengguna tetap diperlukan. Status `done` tidak menerapkan perubahan, melakukan push atau menerbitkan PR/MR.

## Fase 2 Alat dan peta fitur proyek

**Selesai.** [Katalog proyek](katalog-proyek.md), [peta proyek](peta-proyek.md) dan [lab](laboratorium.md).

### ORK-034 Inventaris teknologi dan perintah proyek

**P1** · Tanpa dependensi baru. Bantu Claudia menemukan cara membangun, menjalankan dan menguji proyek dari dokumentasi, manifest dan skrip yang sudah ada.

- [x] Pemindaian baca mencantumkan teknologi, jenis aplikasi, perintah kandidat, dependensi, kebutuhan data uji dan sumber file beserta baris. Uji repo dengan beberapa aplikasi dan folder biasa tanpa Git.
- [x] Dua petunjuk yang bertentangan ditampilkan untuk ditinjau. Jika belum ditemukan perintah, laporan menjelaskan bagian yang perlu dilengkapi tanpa menebak perintah.
- [x] Pendaftaran alias dan path tetap sederhana. Pemindaian tidak memasang paket, memulai layanan, mengeksekusi skrip, membaca nilai rahasia atau mengubah proyek.

### ORK-035 Skill verifikasi dan alat khusus proyek

**P1** · Bergantung pada ORK-029 dan ORK-034. Gunakan [panduan PStack](pstack.md) dan inventaris proyek untuk menyiapkan skill yang dapat digunakan oleh worker dan reviewer berikutnya.

- [x] Generator menawarkan draf skill, daftar alat berversi dan daftar file yang akan berubah. Gunakan skrip yang sudah ada jika memadai. Penulisan hanya melalui tugas dengan `paths` yang sesuai. Pembuatan ulang tidak menimpa penyesuaian proyek tanpa tinjauan.
- [x] `assignment` menyediakan alat proyek sesuai alias dan revisi. Profil worker dapat menunjuk alat tersebut. ID proyek lain atau revisi yang sudah diganti ditolak. Pemilihan skill tidak menambah izin.
- [x] Setiap alat menyediakan bantuan CLI, hasil JSON, kode keluar dan petunjuk saat gagal. Tindakan yang dapat mengubah data menyediakan pratinjau tanpa efek samping. Worker baru dan reviewer dapat mengulang satu kasus dengan hasil setara.
- [x] Buktikan satu alur lengkap pada proyek contoh sebelum menandai skill siap. Catat cara menjalankan, memeriksa kesiapan, mengendalikan aplikasi, mengumpulkan bukti dan membersihkan lingkungan.

### ORK-036 Pembuatan peta fitur dari sudut pengguna

**P1** · Bergantung pada ORK-035. Buat *Feature Map* yang menghubungkan dokumentasi dan tes dengan tindakan pengguna. [Memori proyek](kolaborasi.md) tetap menyimpan keputusan yang disetujui pengguna.

- [x] Generator menyusun draf indeks dan rincian fitur dari menu, rute, perintah, panduan dan tes yang ditemukan. Setiap usulan menunjuk sumbernya. Pembuatan ulang mempertahankan ID dan catatan yang sudah ditinjau.
- [x] Setiap fitur memiliki ID stabil, tujuan, jalur menu atau API, peran, prasyarat, data uji, langkah, hasil yang dapat diamati, batasan dan ID skenario. Beberapa jalur masuk ke fitur yang sama dapat dicatat.
- [x] Worker dapat menemukan satu fitur dari tugasnya dan membaca rincian yang relevan pada versi kerja tersebut. Entri yang belum diuji dan prasyarat yang belum terpenuhi terlihat jelas.
- [x] Peta awal Ork memuat empat contoh di bawah. Reviewer dapat mengikuti setiap rujukan dan membedakan tes simulasi dari pengujian langsung.

| ID skenario | Perilaku yang dibuktikan | Rujukan awal |
|---|---|---|
| `inbox.manual-sync` | Membuka Inbox tidak memicu sinkronisasi. Dua klik saat sibuk hanya memanggil satu `sync --mine` lalu satu pembacaan dashboard lokal. | [Simulasi panel](../tests/panel.mjs), tanpa akun nyata |
| `review.content-change` | Perubahan isi sesudah tes mengharuskan tes ulang. Perubahan sesudah review menahan penerapan. | [Pengujian diff](../tests/test_changes.py) dan kasus baru ORK-030 |
| `integration.repair` | Satu perbaikan mengubah hasil gagal menjadi lulus. Konfirmasi pengguna tetap diperlukan. | [Tes gabungan](../tests/test_runs.py) |
| `handoff.same-scope` | Worker pengganti memakai salinan dan izin semula. Perubahan setelah pratinjau ditolak. | [Tes serah terima](../tests/test_handoff.py) |

### ORK-037 Pengelolaan aplikasi dan data uji

**P1** · Bergantung pada ORK-030 dan ORK-035. Sediakan cara yang konsisten untuk menyiapkan, menjalankan, memeriksa dan menghentikan aplikasi uji per percobaan.

- [x] Dari direktori data kosong, alat proyek menjalankan migrasi, menyiapkan data fiktif, memulai aplikasi dan masuk dengan akun uji sesuai kebutuhan. Pemeriksaan kesiapan mencocokkan identitas build, proses dan port. Server lain yang sekadar menjawab HTTP 200 ditolak.
- [x] Dua eksekusi bersamaan menggunakan port, profil, direktori dan basis data terpisah. Jika aplikasi hanya mendukung satu instance, antrekan eksekusi berikutnya tanpa mengganggu sesi pengguna.
- [x] Saat lulus, gagal, batal atau waktu habis, bersihkan hanya proses dan data milik eksekusi tersebut. Pengulangan pembersihan aman. Bukti tetap tersedia dan sumber proyek tidak berubah.

### ORK-038 Pemilihan tes berdasarkan dampak perubahan

**P1** · Bergantung pada ORK-028 dan ORK-036. Hubungkan [peta proyek](peta-proyek.md) dengan peta fitur untuk mengusulkan tes dari perubahan aktual di salinan tugas.

- [x] Pemindaian mendukung sumber Python Ork dan membedakan root proyek, checkout tugas dan hasil gabungan. Uji perubahan yang hanya ada di checkout.
- [x] Perubahan endpoint BE mengusulkan tes penyedia dan pemanggil FE beserta lokasi kode, fitur dan alasan pemilihan. Skenario yang sama tidak dijalankan dua kali dalam rencana yang sama.
- [x] Bila analisis terpotong atau pemanggil dinamis belum diketahui, tampilkan batas cakupan dan tawarkan rangkaian yang lebih luas. Daftar kosong tidak menghapus pemeriksaan wajib.

## Fase 3 Reproduksi dan perbaikan

**Selesai.** [Reproduksi dan regresi](laboratorium.md), [perbaikan](verifikasi-tugas.md#mengizinkan-perbaikan-satu-tugas) dan [audit](katalog-proyek.md#merawat-katalog).

### ORK-039 Reproduksi laporan bug

**P1** · Bergantung pada ORK-036 dan ORK-037. Setelah pengguna memilih laporan untuk ditelusuri, Claudia menyiapkan langkah reproduksi berdasarkan peta fitur dan data uji lokal.

- [x] Draf mencantumkan prasyarat, versi, masukan fiktif, urutan tindakan dan hasil harapan. Membuka Inbox tidak memicu sinkronisasi atau membuat tugas. Isi tiket diperlakukan sebagai data.
- [x] Eksekusi membedakan masalah yang berhasil diulang, masalah yang tidak muncul pada kondisi uji, dan pemeriksaan yang terhambat. Setiap hasil menyebut kondisi, hasil aktual dan lokasi bukti yang tersedia.
- [x] Reviewer dapat mengulang kasus pada versi yang sama tanpa akun produksi. Kekurangan data atau layanan yang tidak siap menghasilkan alasan spesifik. Reproduksi saja tidak memberikan izin memperbaiki kode.

### ORK-040 Perbaikan terbatas untuk tugas tunggal

**P1** · Bergantung pada ORK-033. Perluas [perbaikan workflow](tes-gabungan.md#mengizinkan-perbaikan-terbatas) agar satu tugas tulis juga bisa diperbaiki dan diuji ulang tanpa membuat tugas kedua yang tidak diperlukan.

- [x] Batas awal nol. Pengguna dapat mengizinkan satu sampai lima putaran untuk tugas tersebut. Claudia mengirim diagnosis, bukti dan hasil harapan hanya untuk kegagalan perilaku yang penyebabnya jelas.
- [x] Satu kegagalan hanya dapat memicu satu perbaikan, termasuk setelah sesi tersambung kembali. Worker mempertahankan cakupan file, rencana tes, batas waktu dan kewajiban reviewer. Setiap putaran mencatat hubungan dengan hasil sebelumnya.
- [x] Uji satu perbaikan berhasil dan satu kegagalan berulang. Berhenti bila batas habis, diagnosis belum jelas, lingkungan bermasalah atau bukti usang. Tampilkan alasan dan sisa percobaan. Kelulusan tetap melalui review.

### ORK-041 Tes regresi dari kegagalan yang terlewat

**P1** · Bergantung pada ORK-039. Ubah kasus yang berhasil diulang menjadi pemeriksaan yang dapat digunakan lagi, terutama ketika verifikasi sebelumnya lulus meski fitur bermasalah.

- [x] Catat kriteria yang terlewat dan bedakan cacat aplikasi, data uji yang salah serta pemeriksaan yang terlalu lemah. Tautkan laporan asal dengan tes baru atau perbaikan tes yang sudah ada.
- [x] Untuk bug aplikasi, tunjukkan tes gagal karena perilaku yang dilaporkan pada versi awal dan lulus pada versi perbaikan dengan masukan yang sama. Menonaktifkan asersi, melewati kasus atau mengganti harapan agar sesuai bug tidak memenuhi syarat.
- [x] Setelah ditinjau, skenario muncul di peta fitur dan dapat dipilih lagi pada perubahan terkait. Bila file tes di luar izin, ajukan pekerjaan terpisah tanpa memperluas tugas lama.

### ORK-042 Pemeliharaan skill dan peta fitur

**P1** · Bergantung pada ORK-036 dan ORK-037. Manfaatkan [jadwal berkala](jadwal-berkala.md) untuk mendeteksi perubahan aplikasi yang membuat petunjuk atau alat pengujian tertinggal.

- [x] Audit baca dapat dijalankan sesuai permintaan atau jadwal pilihan pengguna. Laporan menemukan entri ganda, tautan putus, fitur baru yang belum dipetakan, selector usang dan ID tes yang hilang.
- [x] Per fitur, bedakan pemeriksaan sumber, pengujian langsung dan prasyarat yang belum terpenuhi. Uji contoh perubahan menu, alat yang tidak lagi bisa mengendalikan tampilan dan regresi produk. Masing-masing menghasilkan tindak lanjut berbeda.
- [x] Jadwal hanya melaporkan temuan. Perbaikan skill atau peta memakai tugas tulis terpisah dengan daftar file yang jelas. Uji kembali alur terdampak sebelum menutup temuan. Regresi produk tetap dilaporkan meski dokumentasi diperbarui.

## Fase 4 Mutu dan kapasitas

**Selesai.** [Mutu dan kapasitas](mutu.md) serta [latensi API](laboratorium.md#mengukur-latensi-api).

### ORK-043 Pemeriksaan arsitektur dan duplikasi

**P2** · Bergantung pada ORK-033 dan ORK-035. Jadikan aturan arsitektur yang disepakati dan pola duplikasi berulang sebagai pemeriksaan yang dapat dijalankan oleh worker dan reviewer.

- [x] Proyek dapat memilih aturan, misalnya larangan impor lintas lapisan, fungsi pembantu ganda atau penonaktifan lint baru. Tampilkan asal aturan, tingkat keparahan, file, baris dan saran perbaikan.
- [x] Bandingkan versi dasar dengan perubahan untuk membedakan masalah lama dan baru. Uji contoh pelanggaran, kode serupa yang sah dan pengecualian yang memiliki alasan.
- [x] Hanya aturan yang dipilih sebagai syarat wajib memengaruhi review. Kandidat duplikasi perlu ditinjau. Pemindaian tidak menggabungkan fungsi atau mengubah sumber secara otomatis.

### ORK-044 Pengukuran performa sebelum dan sesudah

**P2** · Bergantung pada ORK-031 dan ORK-037. Ukur kinerja fitur aplikasi, misalnya waktu hingga halaman siap dipakai atau latensi API, secara terpisah dari [pemakaian sumber daya worker](monitor.md).

- [x] Skenario menetapkan metrik, satuan, arah perbaikan, ambang regresi, jumlah sampel dan cara pemanasan sebelum dijalankan. Gunakan data uji dan kondisi mesin yang sebanding untuk versi dasar dan kandidat.
- [x] Laporan menyertakan kedua versi, sampel, median, variasi, perubahan relatif dan tautan trace bila tersedia. Jika sampel kurang, terlalu bervariasi atau kondisi berbeda, hasil ditandai belum meyakinkan.
- [x] Uji contoh lebih cepat, lebih lambat dan tidak meyakinkan. Reviewer dapat mengulang perbandingan. Peningkatan kecepatan tidak menghapus kegagalan fungsi.

### ORK-045 Analisis pekerjaan berulang dan usulan alat

**P2** · Bergantung pada ORK-031 dan ORK-036. Gunakan riwayat lokal untuk menemukan langkah yang sering ditulis ulang atau jenis kegagalan yang berulang, lalu usulkan alat terkecil yang membantu.

- [x] Kelompokkan percobaan menurut proyek, fitur, jenis pemeriksaan dan penyebab kegagalan. Tampilkan periode, jumlah tugas berbeda, frekuensi, waktu yang terukur dan contoh bukti yang sudah disamarkan.
- [x] Bedakan pengulangan di beberapa tugas dari percobaan ulang dalam satu tugas. Pada data uji, satu kasus yang dicoba lima kali tetap dihitung sebagai satu tugas.
- [x] Usulan menyebut kebutuhan, alat yang bisa dipakai ulang, perubahan minimum dan cara mengukur manfaatnya. Pengguna dapat menolak atau meninjau usulan tanpa memicu pembuatan tugas, perubahan aturan atau eksekusi.

### ORK-046 Evaluasi efektivitas agen dan alat

**P2** · Bergantung pada ORK-031. Hubungkan [linimasa](kolaborasi.md#linimasa-permintaan), [anggaran token](monitor.md#anggaran-token) dan [model aktual](model.md) dengan kualitas hasil pekerjaan.

- [x] Per proyek, jenis tugas, peran dan versi alat, tampilkan jumlah tugas, proporsi lulus pada percobaan pertama, putaran perbaikan, waktu antre, waktu verifikasi dan token yang benar-benar terukur.
- [x] Setiap metrik menjelaskan pembilang, penyebut, periode dan data yang hilang. Penggantian worker tidak menggandakan tugas. Model yang diminta dibedakan dari model yang teramati.
- [x] Bandingkan tugas sejenis sebelum dan sesudah alat digunakan. Tunjukkan kasus yang lolos tes tetapi kemudian dibuka kembali jika ada bukti terkait. Jangan simpulkan penghematan dari sampel yang tidak sebanding atau menganggap data kosong bernilai nol.

### ORK-047 Kapasitas paralel dan eksekusi jarak jauh

**P2** · Bergantung pada ORK-037 dan ORK-046. Evaluasi penambahan kapasitas hanya jika waktu antre menunjukkan keterbatasan worker lokal. Eksekusi jarak jauh atau cloud merupakan opsi yang perlu dibuktikan.

- [x] Bandingkan beban yang sama pada beberapa batas worker lokal. Pisahkan waktu menunggu dependensi, reviewer, keputusan pengguna dan slot. Bila slot bukan penyebab utama, catat keputusan mempertahankan kapasitas lokal beserta angkanya.
- **Tidak berlaku pada beban contoh.** Jika kapasitas tambahan dibutuhkan, uji beberapa worker pada proyek contoh dengan batas biaya, waktu dan paralelisme. Bandingkan waktu selesai, kegagalan dan biaya yang tersedia dengan hasil lokal. Pengiriman pekerjaan ke luar mesin memerlukan pilihan eksplisit pengguna.
- **Tidak berlaku untuk perluasan jarak jauh.** [Simulasi gangguan dan uji dua worker lokal](mutu.md#mengulang-eksperimen) mencakup kondisi berikut. Pada uji perluasan, dua worker tidak berbagi data uji atau menimpa hasil. Pembatalan, koneksi putus dan pengiriman ulang tidak menggandakan tugas. Bukti dari versi yang salah ditolak. Sesi lokal, izin file, review dan persetujuan pengguna tetap terlindungi.
- [x] Tutup evaluasi dengan keputusan beralasan. Tandai eksekusi jarak jauh tersedia hanya bila jalur tersebut benar-benar dijalankan, hasilnya dapat ditinjau dan pengguna dapat kembali ke eksekusi lokal.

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
