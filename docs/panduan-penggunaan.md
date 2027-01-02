# Cara menggunakan Ork di Herdr

[Indeks dokumentasi](README.md) · [Yang sudah dikerjakan](riwayat-pengembangan.md)

Panduan ini memakai satu file contoh. Di akhir latihan, kamu bisa melihat laporan worker dan membandingkan isi file sumber dengan hasil edit di salinan kerja.

| Tempat | Gunakan untuk |
|---|---|
| Terminal biasa di luar tab agen | Menjalankan perintah `ork`, mendaftarkan proyek, memeriksa status dan menutup sesi yang sudah selesai. |
| Tab **Claudia** di Herdr | Menulis permintaan dalam bahasa sehari-hari, memberi arahan lanjutan dan membaca rangkuman. |
| **Explorer** di kiri, **Inbox**, **Kanban** dan **Ork** di kanan atas | Berpindah ke terminal agen, menjawab pertanyaan, mendaftarkan proyek, memeriksa antrean dan membaca hasil. |

> **Sebelum mulai**, pilih proyek tepercaya. Ork meluncurkan Claudia dan worker baru dengan **Full Access**. Setiap agen bisa mengakses file dan jaringan sesuai hak akun sistem, termasuk pada tugas baca. Jangan masukkan kredensial ke pesan, bukti tes atau laporan.

Untuk repo yang sudah aktif, ikuti [pemeriksaan sebelum tiket pertama](kesiapan-operasional.md). Panduan itu mencakup versi sesi, pemilihan tes, pencadangan SQLite dan percobaan pemulihan Git.

## 1. Periksa instalasi

Jika `ork` sudah tersedia, jalankan `ork doctor`. Setelah memperbarui kode panel, jalankan ulang `python3 install.py` dari folder sumber untuk menyamakan mod Herdr dengan CLI. Jika memakai [QA browser](qa-browser.md), gunakan Python dari lingkungan Playwright yang sama setiap kali menjalankan `install.py`. Jika **Board** menandai Claudia versi lama, [perbarui Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan). Untuk instalasi pertama, siapkan Python 3.12+, Git, Herdr Core (`hc`), Herdr App dan CLI provider tujuan yang sudah login. Contoh awal memakai Codex. Buka Herdr App sekali agar konfigurasi awal terbentuk.

Jalankan perintah berikut dari folder sumber Ork yang berisi `install.py`.

```sh
python3 install.py
export PATH="$HOME/.local/bin:$PATH"
ork doctor
```

Pastikan `database` bernilai `ok`, `app` menunjuk ke `herdr-app`, serta versi `core` dan CLI pilihan muncul. CLI yang tidak terpasang bernilai `null`. Kolom `version` menunjukkan versi Python. Jika diperlukan, tambahkan baris `export` tadi ke konfigurasi shell agar berlaku di terminal baru.

Periksa juga bagian `pstack` di hasil `ork doctor`. Jika `available=true`, Ork dapat memuat [skill dan playbook PStack](pstack.md) dari instalasi lokal. Jumlah panduan muncul di `skills` dan `playbooks`. Jika `available=false`, lihat `reason`. Latihan tetap bisa dijalankan tanpa PStack.

Untuk latihan dengan Claudia, lanjutkan ke langkah berikutnya. Jika ingin [memakai PStack secara mandiri](pstack.md#memilih-mode-pstack), jalankan `pstack` untuk subagen bawaan Codex atau `pstack-herdr` untuk worker di terminal Herdr. Keduanya berjalan di luar Board dan Inbox Ork.

Di Codex CLI dengan [autocomplete PStack](pstack.md#autocomplete-pstack-di-codex-cli) terpasang, ketik `$pstack-arch` lalu tekan **Tab** untuk memasukkan `$pstack-architect`. Pendaftaran ini terpisah dari pemasangan Ork.

Launcher `~/.local/bin/ork` merujuk ke folder sumber. Jika folder dipindahkan, jalankan ulang installer dari lokasi baru. Jika muncul pesan **File berbeda, dipertahankan**, periksa file yang disebut sebelum memperbarui instalasi.

### Mengizinkan Claudia memperbaiki Ork

Izin ini khusus gangguan pada instalasi Ork lokal. Awalnya nonaktif. Dari terminal kontrol, jalankan `ork maintenance enable` lalu `ork maintenance status`. Pastikan `enabled` bernilai `true` dan `source` menunjuk ke folder Ork yang kamu gunakan. Cabut izin dengan `ork maintenance disable`. Worker tidak menerima izin ini.

> Claudia, periksa kenapa slot worker belum kembali. Pulihkan yang aman. Kalau ada bug Ork, perbaiki di salinan dan pasang setelah semua tes lulus. Pertahankan sesi yang masih hidup.

Claudia dapat memeriksa antrean, membebaskan slot terminal yang sudah berhenti dan memperbaiki kode Ork sendiri tanpa menunggu keputusan baru. Perubahan pada proyek pengguna tetap mengikuti penugasan biasa. [Cara kerja, batas izin dan sesi lama](recovery.md#perawatan-ork-oleh-claudia).

### Memilih provider, model dan tingkat penalaran

Latihan ini bisa dijalankan dengan pilihan awal Claudia, yaitu Codex. Untuk memakai Claude Code atau AGY, pasang `claude` atau `agy` dan masuk ke akun masing-masing dari terminal. Jalankan `ork models` untuk memeriksa CLI yang tersedia. Pastikan proyek boleh dibagikan ke provider yang dipilih.

1. Setelah layout `ork-codex` terbuka, masuk ke **Herdr → Ork → Monitor → Pengaturan tugas → Model agen → Atur model**. Klik **Pilih** di samping **Claudia**.
2. Misalnya, pilih **Claude Code** pada **Provider**, `sonnet` pada **Model** dan `high` pada **Reasoning**. Klik **Simpan**. Jika memilih **AGY**, klik [Hubungkan MCP AGY](model.md#menghubungkan-agy-sekali) sekali untuk mendaftarkan server `ork` di konfigurasi global AGY. Klik **Muat model AGY** saat daftar kosong atau **Segarkan model AGY** untuk memperbaruinya. Gunakan **Berikutnya ›** untuk melihat pilihan lain jika daftarnya panjang.
3. Periksa pilihan **Pelaksana**, **Reviewer** dan **QA**. Label **Bawaan provider** berarti peran itu memakai provider Claudia aktif dengan model dan penalaran bawaan provider tersebut. Misalnya, jika Claude Code memakai `opus` dan `medium` sebagai bawaan, worker baru tetap memakai `opus` dan `medium` meskipun Claudia memakai `sonnet` dan `high`. Pilihan baru untuk Claudia berlaku setelah kamu memulai sesi baru. `ork start` hanya memfokuskan Claudia bila sesi lama masih berjalan.
4. Klik **Pilih** di samping **QA**. Pilih **Ikuti Claudia → Simpan** untuk menyamakan provider, model dan penalaran QA dengan Claudia. Untuk konfigurasi tetap, pilih **Provider khusus**, model dan penalaran lalu **Simpan**. Untuk menghapus pilihan peran, pilih **Bawaan provider → Simpan**. Pada Claudia, gunakan **Bawaan Codex → Simpan**.

Untuk Codex, lihat [bagian `[agents]` di `config.toml`](model.md#bawaan-subagen-codex). Misalnya, bila penalaran utama `xhigh` dan `default_subagent_reasoning_effort = "medium"`, `ork models` akan menampilkan `medium` untuk pelaksana, reviewer dan QA dengan **Bawaan provider**. Model worker mengikuti `default_subagent_model` bila diatur.

Saat peluncuran, Ork menyiapkan [profil penalaran Codex](model.md#profil-penalaran-saat-peluncuran) sesuai pilihan tiap sesi. Jalankan `ork status` dan periksa `coordinator.effort` serta `workers[].effort`. Dengan contoh tadi, hasilnya `xhigh` dan `medium`. Saat memperbarui sesi, Ork tetap memakai pilihan yang tersimpan untuk percakapan itu.

Untuk satu tugas, buka **Board → Detail tugas → Model tugas → Atur model** selagi tugas masih mengantre. Misalnya, pilih **AGY**, `gemini-4-neon-high` dan `high` bila tersedia. Klik **Simpan** sebelum worker mulai. Hanya tugas ini yang menggunakan pilihan tersebut. Jika tugas sudah dijadwalkan, membuka pengaturan tidak menjeda antrean. Ork mengutamakan pilihan tugas, lalu pilihan peran, lalu bawaan provider Claudia. **Ikuti peran → Simpan** menghapus pilihan khusus tugas itu. Sesi aktif tetap berjalan. Baca [panduan model agen](model.md) untuk contoh CLI dan cara memeriksa hasil peluncuran.

### Memperbarui worker

Jalankan `ork status` setelah memperbarui Ork. Periksa `coordinator.runtime_current` dan `workers[].runtime_current`. Jika nilainya `false`, sesi tetap berjalan. [Perbarui Claudia Codex](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) lebih dulu saat siaga, lalu periksa worker satu per satu. Ork dapat melanjutkan percakapan Codex saat memperbarui proses.

Sesudah pemasangan, pilih **Herdr → Ork → Board → Agen**. Cari nama worker dengan keterangan **Versi lama**. Simpan draf yang belum dikirim. Saat worker siaga, pilih **Perbarui worker → Lanjutkan**. Pilihan yang sama ada di **Board → Detail tugas → Agen** dan **Monitor → Worker aktif**.

Contohnya, jika Gemma sudah menyerahkan laporan, pembaruan melanjutkan percakapan dan folder kerja yang sama. Laporan tetap ditinjau. Selama MCP baru menunggu registrasi, `runtime_current` bernilai `null`. Setelah worker membaca `assignment`, jalankan `ork status`. Pastikan `workers[].verified` dan `workers[].runtime_current` bernilai `true` pada worker itu. [Jika pembaruan terputus](recovery.md#memperbarui-worker-tanpa-kehilangan-percakapan).

## 2. Siapkan proyek latihan

Alias adalah nama pendek proyek yang kamu sebut saat berbicara dengan Claudia. Cek alias yang sudah ada dengan `ork project list`. Jika `latihan` atau `~/ork-latihan` sudah dipakai untuk pekerjaan lain, ganti namanya di seluruh contoh.

```sh
mkdir "$HOME/ork-latihan" &&
  printf '%s\n' 'pending' > "$HOME/ork-latihan/status.txt" &&
  ork project add latihan "$HOME/ork-latihan" --no-git
```

Periksa bahwa Ork mengenali proyek yang benar.

```sh
ork project info latihan
ork project base latihan
```

Hasil pertama memuat alias `latihan`, lokasi folder dan `kind` bernilai `folder`. Hasil kedua diawali `folder:`, yaitu sidik jari isi proyek. Ork tidak membuat repo Git. Kamu hanya perlu mendaftarkan alias dan lokasi satu kali untuk tugas baca maupun tulis.

## 3. Buka Claudia dan minta analisis

Jalankan `ork start` dari terminal biasa. Herdr membuka layout `ork-codex`. Hasil `started` berarti sesi baru dibuat. Hasil `focused` berarti kamu kembali ke sesi yang sudah aktif. Tulis pesan berikut di tab **Claudia**.

> Claudia, minta satu worker membaca `status.txt` di proyek `latihan`. Laporkan nilai pada baris pertama beserta sidik jari folder. Jangan mengubah file.

Worker membaca langsung dari folder sumber. Cocokkan jawaban dengan `pending` pada `status.txt` baris 1 dan hasil `ork project base latihan`. Klik nama worker di **Explorer** untuk melihat terminalnya.

Saat PStack tersedia, Claudia dan worker mendapat panduan awal sesuai peran. Keduanya dapat memilih panduan tambahan seperti `playbooks/investigation` untuk menelusuri isi file tanpa kamu menyebutkan nama skill. Periksa ringkasan hasil dan bukti di **Ork → Board → Detail tugas**. Jika Claudia masih memakai sesi lama, simpan draf, tunggu Claudia siaga lalu pilih **Board → Perbarui Claudia → Lanjutkan**. Worker yang sudah berjalan tetap menggunakan pengaturan semula.

Jika ada pertanyaan, perhatikan tempat menjawabnya.

- **Keputusan pekerjaan** dari Claudia dan worker masuk otomatis ke **Inbox → Perlu dijawab**. Jika [semua hasil pengujian dan QA sudah sesuai](#menentukan-dan-mengulang-tes), agen langsung melanjutkan tanpa menanyakan cek ulang. **Sinkronkan** hanya mengambil data dari GitHub, GitLab dan ClickUp.
- **Dialog kepercayaan folder atau izin alat** muncul di tab agen terkait. Periksa lokasi dan permintaannya sebelum menyetujui. Gunakan pilihan untuk sesi ini saja bila sesuai.

### Keputusan teknis Claudia

Claudia membagi pekerjaan, menentukan urutan dan memilih cara verifikasi. Ia dapat menyesuaikan langkah yang belum dijalankan saat ada bukti baru. Jika dua cara aman, setara dan bisa dibatalkan dalam cakupan yang kamu berikan, agen memilih cara yang lebih sederhana dan mencatat alasan singkat di arahan atau laporan. Jika bukti antar-worker bertentangan, Claudia memeriksa kontrak, basis dan reproduksi atau meminta [pendapat kedua](smart-queue.md#bantuan-investigasi).

Jika kontrak baru terungkap setelah QA dibuat, Claudia bisa [menambahkan prasyarat sebelum QA mulai](smart-queue.md#menyesuaikan-rencana-saat-tugas-masih-antre). Jika laporan BE dan QA berbeda, ia bisa [meminta koreksi berdasarkan bukti](kolaborasi.md#menyelesaikan-konflik-antar-worker). Jalankan `ork timeline R1` dengan ID permintaan yang sesuai untuk melihat alasan perubahan dan laporan pembanding. Keputusan bisnis yang belum ditetapkan tetap masuk ke **Inbox → Perlu dijawab**.

Untuk perubahan lintas paket, minta Claudia menjalankan tes awal dan suite lengkap tiap paket. Pantau `ork timeline R1`. Event [`partial_report`](verifikasi-tugas.md#bukti-sementara-dan-hasil-akhir) berarti tes tahap lulus dan penulis masih bekerja. Untuk [membandingkan perilaku](kolaborasi.md#membandingkan-perilaku-tanpa-kunci), Claudia membaca kedua laporan saat muncul `semantic_pending`. Tidak perlu menentukan `contract_keys`. Contohnya, pada tenggat yang sama satu komponen memberi izin dan komponen lain menolak. Cari `semantic_conflict` beserta kutipan dan alasan di `detail`, lalu periksa laporan revisi dan `semantic_clear`. Jika pemeriksaan literal juga dipilih, `contract_conflict` memuat kedua nilai di `detail.conflicts`. Di `ork metrics --request R1`, bandingkan `coordination.semantic_conflicts`, `conflict_alerts`, `conflict_revisions` dan `review_issues`. Periksa `decision_confirm` dan `decision_ack` untuk jawaban produk. Pastikan integrasi terkonfirmasi dan semua penulis berstatus `done` sebelum memakai hasil.

Misalnya, pada proyek yang memiliki fungsi normalisasi dan tes terkait, kirim pesan ini.

> Claudia, perbaiki normalisasi spasi sesuai kontrak di proyek contoh. Hanya ubah kode.py dan jalankan `python3 -B test_kode.py`. Kerjakan lokal saja.

Claudia dan worker bisa memilih antara ekspresi reguler dan `split` dengan `join` tanpa pertanyaan di Inbox. Periksa pilihan, alasan dan hasil tes di laporan. Jika perbaikan membutuhkan perubahan pada file lain di luar batas yang kamu tetapkan, Claudia menjelaskan alasannya dan meminta keputusan sebelum perluasan. Jika masalahnya murni teknis dan tidak ada lagi langkah aman, Claudia melaporkan hambatan beserta bukti.

Untuk permintaan dengan pengujian yang lebih luas, kamu bisa menulis seperti ini.

> Claudia, perbaiki formulir pegawai di proyek latihan dan uji simpan serta muat ulang. Kerjakan lokal saja.

Jika tes gagal saat membuka formulir, QA bisa mereproduksi kegagalan dan BE memeriksa respons sesi. Dalam permintaan perubahan ini, Claudia boleh menugaskan pencatatan galat pada skrip tes terkait dan memperbaiki tes yang terbukti usang. Batas waktu, ketentuan lulus dan hak akses tetap sama. Permintaan yang hanya meminta analisis tetap hanya-baca. [Lihat batas perubahan tes](local-write.md#perubahan-skrip-tes-oleh-claudia).

Ikuti tugas lewat **Ork → Board → Detail tugas → Linimasa** atau `ork timeline R1` dengan ID permintaan yang sesuai. Jika ada pilihan bisnis, misalnya apakah pengguna tanpa sesi harus diarahkan ke halaman masuk atau melihat pesan galat, Claudia langsung menyimpan pertanyaan di **Herdr → Inbox → Perlu dijawab**. Jalankan `ork inbox` untuk memeriksa pertanyaan berstatus `open`. Pekerjaan independen tetap berjalan. Konfirmasi tes gabungan mengikuti [mode per proyek](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer).

Contoh permintaan dengan pemulihan otomatis dalam cakupan semula.

> Claudia, perbaiki reservasi stok di warehouse. Pesanan identik harus mengembalikan tanda terima lama tanpa mengurangi stok lagi. Ubah hanya stock.py dan test_stock.py, tambahkan tes regresi dan minta review independen. Kerjakan lokal saja.

Jika worker perlu membandingkan bukti, ia bisa [berkonsultasi dengan Claudia](kolaborasi.md#penyaringan-dan-penggunaan-ulang-keputusan) tanpa mengganggu kamu. Jika sesi berhenti, Claudia memeriksa kelayakan satu pengganti untuk tugas yang sama. Apabila masih ada temuan setelah dua perbaikan, [satu perbaikan tambahan](review.md#saat-perbaikan-dijeda) memerlukan bukti kemajuan. Aturan biaya pembatalan yang belum disepakati tetap masuk Inbox.

Periksa `ork metrics --request STOCK11` dan `ork timeline STOCK11` dengan ID permintaanmu. Contohnya, `automatic_handoffs=1`, `routed_questions=1` dan `inbox.total=0` berarti ada satu serah terima otomatis dan satu konsultasi internal tanpa pertanyaan pengguna. Cocokkan status akhir dengan laporan. Jika alat belum muncul, [perbarui Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan).

### Inbox dan Kanban di bilah atas

![Inbox, Kanban dan Ork di kanan atas Herdr](navigation.png)

Klik **Inbox** atau **Kanban** di kanan atas Herdr untuk membuka jendela di atas terminal. **Esc** atau **×** menutupnya. **Ork** tetap membuka dan menutup sidebar dengan tab **Board**, **History** dan **Monitor**. Kamu bisa membuka kedua jendela saat sidebar tertutup.

**Inbox** mengikuti tampilan email. Pilih folder di kiri, klik pesan di tengah dan baca percakapan di kanan. Pencarian dan pilihan proyek ada di atas. Periksa agen, status, konteks dan pertanyaan sebelum menjawab. Tautan yang lolos pemeriksaan dapat dibuka lewat **Buka**. Area balasan tetap di bawah saat kamu menggulir. Saat ruang terbatas, folder pindah ke atas. Di jendela sempit, gunakan **Kembali ke daftar** untuk memilih pesan lain.

Untuk dua pertanyaan Claudia dengan judul yang sama, cocokkan **Cek ulang QA · ID_TUGAS** pada daftar dan isi pesan. Di Kanban, ID juga terlihat pada kartu pertanyaan Claudia. Misalnya, ketik `t14b5c01d52e68a90` untuk mencari pertanyaan pertama pada gambar. Saat pencarian atau filter proyek menampilkan pesan lain, Inbox mengikuti pesan yang terlihat. Jawaban atas pesan yang tersembunyi tidak lagi memindahkanmu ke folder lain.

![Inbox dengan enam folder dan dua pertanyaan yang dibedakan oleh ID tugas QA. Data contoh.](inbox.png)

| Filter | Kapan dipakai |
|---|---|
| **Perlu dijawab** | Saat Claudia atau worker menunggu keputusanmu, termasuk sesudah membalas pertanyaan lanjutan. |
| **Menunggu agen** | Sesudah kamu mengirim pertanyaan lanjutan. Cek riwayat sebelum memutuskan. |
| **Sudah dijawab** | Baca keputusan akhir dan cek apakah agen sudah melanjutkan pekerjaan. |
| **Dibatalkan** | Baca percakapan yang ditutup tanpa keputusan. |
| **Ide** | Tulis usulan hingga 1.000 karakter, lalu klik **Kirim** untuk menyimpannya bagi koordinator. |
| **Referensi** | Periksa MR, PR atau tugas dari [konektor](connectors.md). Pilih sumber, cari judul dan klik **Buka**. Klik **Sinkronkan** untuk meminta data baru. |

Inbox mendahulukan pertanyaan yang perlu kamu jawab. Jika kosong, Inbox membuka percakapan yang menunggu agen, lalu riwayat paling baru bila ada. Jika belum ada percakapan, Inbox menampilkan referensi atau ide yang ada. Jika semuanya kosong, kamu bisa membuat ide. Ide dan referensi tersedia pada **Semua proyek**. Jika filter proyek aktif, klik **Tampilkan semua proyek** untuk membukanya. Membuka Inbox atau menekan **Segarkan** hanya membaca data lokal.

**Kanban** selalu menyediakan empat kolom dari kiri ke kanan.

| Kolom | Isi |
|---|---|
| **Antrean** | Tugas yang belum dimulai. Urutan mengikuti rencana Smart Queue jika tersedia. |
| **Perlu dijawab** | Tugas yang masih menunggu jawabanmu dan pertanyaan Claudia tanpa tugas. Pilih kartu tugas untuk melihat detail atau **Buka di Inbox** untuk percakapan mandiri. |
| **Dikerjakan** | Pekerjaan aktif, menunggu agen, terhambat atau sedang ditinjau. Status kartu menjelaskan langkah yang tertunda. |
| **Selesai** | Tugas yang berakhir. Periksa status setiap kartu karena tugas gagal dan dibatalkan juga ada di sini. |

Contohnya, sesudah **Tanya lagi → Kirim pertanyaan**, kartu tugas berpindah ke **Dikerjakan** dengan status **Menunggu agen** jika tidak ada pertanyaan lain untukmu. Setelah agen membalas, kartu muncul lagi di **Perlu dijawab**. Gunakan pencarian dan filter proyek untuk membatasi daftar. Pada jendela sempit, klik nama kolom di atas papan untuk berpindah.

Jika kartu baca masih **Terhambat** dan sesi worker sudah berakhir, kamu bisa mengatakan “Claudia, periksa apakah tugas t0123456789abcdef masih relevan setelah perubahan formulir.” Jika implementasi pengganti sudah teruji dan tidak ada kriteria aktif yang terlewat, Claudia langsung membatalkan kartu tanpa bertanya lagi. Permintaan pembatalan yang sudah jelas juga tidak memerlukan konfirmasi ulang. Periksa **Kanban → Selesai → Dibatalkan** dan alasan di linimasa. Laporan asli tetap tersimpan. [Syarat pembatalan dan cara melanjutkan tugas](recovery.md#membatalkan-tugas-baca-terhambat).

### Membandingkan pilihan jawaban

1. Buka **Herdr → Inbox → Perlu dijawab**. Periksa nama agen dan pertanyaannya. Pertanyaan Claudia di **Koordinator global** tetap terlihat saat kamu memilih proyek. Untuk pertanyaan worker, klik **Lihat tugas** untuk membuka detail di jendela yang sama.
2. Baca **Konteks**, **Penjelasan** dan **Contoh** tiap opsi. Periksa opsi bertanda **Saran**, **Alasan rekomendasi** dan **Dampak**.
3. Jika perlu penjelasan, klik **Tanya lagi**, tulis pertanyaan, lalu klik **Kirim pertanyaan**. Agen menjawab di percakapan yang sama. Kamu bisa mengulang langkah ini setelah setiap balasan. Pekerjaan yang membutuhkan keputusanmu tetap menunggu.
4. Untuk memutuskan, pilih satu opsi atau klik **Jawaban sendiri** dan tulis keputusanmu. Periksa isinya lalu klik **Konfirmasi & lanjutkan**. Ork meneruskan keputusan ke agen asal agar pekerjaan dilanjutkan otomatis. Periksa **Inbox → Sudah dijawab** untuk melihat percakapan dan jawaban akhir.

Untuk [worker terhambat](recovery.md#pemulihan-worker-oleh-claudia), Claudia menangani masalah teknis dalam cakupan tugas. Jika ia memerlukan keputusanmu, baca ID laporan dan dampak pada **Penjelasan**. Misalnya, untuk tes riwayat kosong pilih **Lanjut otomatis** pada opsi yang memeriksa kondisi kosong dan berisi, lalu klik **Konfirmasi & lanjutkan** sekali. Worker menerima langkah yang dipilih tanpa klik di Monitor. Opsi bertanda **Tetap terhambat** menunda pekerjaan. Claudia menafsirkan **Jawaban sendiri** sebelum melanjutkan.

Misalnya, kamu memindahkan akun lama yang hanya punya nama pengguna. Worker bertanya “Bagaimana menangani akun tanpa email?”

| Pilihan | Penjelasan | Contoh |
|---|---|---|
| Izinkan email kosong · Saran | Pindahkan semua akun sekarang. | Rani langsung bisa masuk dengan nama pengguna. |
| Tunda akun tanpa email | Pindahkan akun itu setelah alamat email tersedia. | Rani masuk daftar tindak lanjut dan belum bisa masuk ke aplikasi baru. |

Misalnya, klik **Tanya lagi** dan kirim “Bagaimana Rani memulihkan kata sandi kalau emailnya kosong?” Setelah mendapat penjelasan, kamu bisa bertanya “Berapa akun yang perlu bantuan admin?” Jika akhirnya kamu mengonfirmasi opsi kedua, **Jawaban** menampilkan **Tunda akun tanpa email**. Tanda **Saran** tetap merujuk ke opsi pertama.

Pertanyaan dan jawaban bebas masing-masing dibatasi 2.000 karakter. Hindari kredensial dan data rahasia. Selama panel aktif dan percakapan masih terbuka, draf **Tanya lagi** dan **Jawaban sendiri** disimpan terpisah untuk setiap percakapan. Setelah berpindah percakapan atau melipat bagian, pilih kembali tombol yang sama untuk membuka draf. **Batal** menghapus draf atau pilihan yang aktif tanpa mengirim atau membatalkan tugas. Salin draf penting sebelum menutup jendela atau memuat ulang panel.

### Memeriksa status percakapan

Board membaca tugas, sesi, kapasitas dan riwayat dari revisi data yang sama. Perubahan saat pembacaan terlihat pada pemuatan berikutnya. Ork memeriksa terminal Herdr secara terpisah. Jika identitasnya berubah atau tidak dapat diverifikasi, statusnya `unknown`. Tunggu pembacaan berikutnya sebelum memilih tindakan sesi.

| Status | Langkah berikutnya |
|---|---|
| **Menunggu jawabanmu** | Baca pertanyaan awal. Kamu bisa bertanya atau langsung mengambil keputusan. |
| **Menunggu agen** | Tunggu balasan sebelum bertanya lagi. Kamu masih bisa mengonfirmasi keputusan akhir jika sudah yakin. |
| **Berdiskusi** | Baca balasan terbaru, lalu tanya lagi atau konfirmasikan keputusan. |
| **Diputuskan** | Jawaban sudah tersimpan. Tunggu tanda terima agen. |
| **Dilanjutkan** | Agen sudah mengakui keputusan. Periksa perkembangan dan laporan di **Board**. |
| **Menunggu konfirmasi worker** | Arahan baru sudah tercatat. Tunggu worker membaca dan mengakuinya. |
| **Worker menerima arahan** | Periksa hasil uji dan laporan terbaru di Board. |
| **Tetap terhambat** | Pekerjaan belum dilanjutkan. Periksa pilihan atau kendala pada sesi terkait. |
| **Dibatalkan** | Percakapan ditutup. Riwayatnya bisa dibaca di **Inbox → Dibatalkan**. |

Angka pada tombol **Inbox** dan **Putusan** di Explorer menghitung pertanyaan yang menunggu jawabanmu. Percakapan yang menunggu balasan ada di **Menunggu agen**. Cari nama agen atau potongan pesan untuk menemukan kembali percakapan. Pilih **Semua proyek** dan kosongkan pencarian jika pertanyaan worker tidak terlihat.

Jika ada balasan baru saat kamu menulis, baca revisi terbaru dan periksa kembali draf atau pilih ulang opsi. Jika pengiriman belum terkonfirmasi, klik **Segarkan**, periksa `ork inbox` dan buka tab agen sebelum mencoba lagi. Jika jawaban sudah tersimpan, jangan kirim ulang atau buat tugas pengganti. Saat agen masih memakai versi lama, simpan draf lalu [perbarui sesi saat siaga](recovery.md). Periksa juga [status pengiriman](recovery.md#pesan-dan-pembatalan).

Pertanyaan lama tetap bisa dijawab dengan informasi yang tersedia saat dibuat. [Format pertanyaan dan cara memeriksa jawaban lewat CLI](kolaborasi.md#keputusan-pengguna-di-inbox).

### Menyaring tugas dan membaca riwayat

![Explorer, Board, History dan Monitor dengan dua worker contoh di Herdr](sidebar-ork.png)

Gambar simulasi ini menyandingkan **Explorer** di kiri dengan tiga tampilan panel kanan. Di Herdr, klik **Ork**, lalu pilih satu tab yang ingin kamu lihat.

Di **Ork → Board**, gunakan bilah pemilih di bagian atas untuk menampilkan **Semua** bagian sekaligus atau memfokuskan tampilan pada **Koordinator**, **Agen** atau **Tugas** (klik ulang bagian yang aktif untuk kembali ke **Semua**). Kamu tetap bisa mencari judul tugas, nama agen, peran atau ID, serta menyaring proyek lewat **Semua proyek → latihan**.

- Di bagian **Koordinator**, sesi Claudia, informasi peluncuran, kapasitas **Slot worker · semua proyek** serta pintasan **Alur kerja dan templat** dan **Memori proyek** disusun dalam satu area. Saat memfokuskan **Koordinator**, daftar **Proyek terdaftar** menampilkan jenis (`Git` atau `Folder`), direktori penuh serta jumlah agen dan tugas aktif; klik satu proyek untuk menyaring **Board**.
- Di bagian **Agen**, worker dikelompokkan per proyek dengan alias, jenis proyek (`Git` atau `Folder`), nama folder (arahkan kursor untuk direktori penuh), tahap, mode (`Baca` atau `Tulis`), model dan nama salinan kerja. Saat memfokuskan **Agen**, direktori lengkap proyek, progres terbaru dan tombol cepat **Memori** tampil langsung. Klik baris agen untuk membuka **Detail agen** dengan rincian proyek lengkap dan tombol **Intip** / **Fokus**.
- Di bagian **Tugas**, pilih **Selesai** jika tersedia untuk menyaring status. Daftar kini hanya memuat tugas yang sudah berakhir di proyek itu, termasuk yang gagal atau dibatalkan. Klik **Selesai** lagi untuk menghapus filter status tanpa mengubah pilihan proyek. Saat panel sempit, keempat filter status tersusun dua per baris.

Untuk melihat berapa kali pekerjaan memerlukan jawabanmu, jalankan `ork metrics --request R1` dengan ID permintaan dari Board. Jika satu keputusan produk terbuka dan dua putaran review berjalan tanpa pertanyaan lain, `inbox.total` dan `inbox.open` masing-masing bernilai 1 dan `code_review.rounds` bernilai 2. [Arti kategori dan waktu tunggu](kolaborasi.md#mengukur-interupsi-inbox).

Di **Ork → History**, pencarian dan pilihan proyek hanya menyaring **Aktivitas terbaru**. **Ringkasan lokal** tetap menampilkan jumlah tugas selesai, gagal dan terhambat, durasi rata-rata, pertanyaan Inbox, waktu tunggu jawaban, putaran review kode serta token Ork yang tercatat untuk semua proyek.

### Melipat bagian sidebar

Klik judul bertanda panah untuk melipat isinya. Klik lagi untuk membukanya. Sebagian besar bagian terbuka saat panel pertama dimuat, sedangkan **Pengaturan tugas** di **Monitor** dimulai terlipat dengan ringkasan isinya agar pemantauan tetap ringkas. Pilihan lipatan bertahan saat data disegarkan atau kamu berpindah tab selama panel tetap dimuat.

- Di kiri, lipat **Explorer**, **Koordinator**, **Proyek** atau satu proyek. Saat sidebar sangat sempit, arahkan kursor ke ikon agen untuk membaca rinciannya. Klik ikon agen yang sudah terverifikasi untuk membuka terminalnya. Lebarkan sidebar untuk melihat kembali judul dan pilihan lipatan.
- Di kanan, lipat bagian di **Board**, **History** dan **Monitor**, atau **Agen** dan **Aktivitas tugas** di detail tugas. Di jendela **Kanban**, klik judul kolom untuk melipat isinya.
- Melipat bagian tidak mengirim keputusan, menyinkronkan konektor atau menghentikan agen. Jika kamu melipat bagian yang memuat konfirmasi pembaruan agen atau pelepasan sesi, pilih ulang tindakan itu saat dibuka kembali.

## 4. Minta perubahan dan bandingkan hasil

Setelah analisis selesai, kirim permintaan baru di tab **Claudia**.

> Claudia, pada proyek `latihan` ubah hanya baris pertama `status.txt` dari `pending` menjadi `approved` di salinan kerja. Periksa isinya, tinjau laporan worker dan beri tahu lokasi salinannya.

Claudia menentukan nama file relatif. Ork memberi izin otomatis untuk tugas ini dan membuat salinan sebelum worker mulai. Kamu tidak perlu menjalankan `approve-write`.

1. Klik **Ork → Board**, lalu pilih kartu tugas perubahan.
2. Di **Detail tugas**, periksa **Izin tulis otomatis** dan pastikan hanya `status.txt` yang terdaftar. Arahkan kursor ke **Folder kerja** untuk melihat alamat lengkap.
3. Periksa laporan, file yang berubah dan hasil tes. Status **Ditinjau** (`review`) berarti laporan siap diperiksa. **Selesai** (`done`) berarti Claudia sudah menyelesaikan review.
4. Bandingkan kedua file dari terminal biasa. Untuk lokasi data standar, ganti `ID_TUGAS` dengan ID pada kartu tugas perubahan. Jika memakai lokasi data lain, isi `salinan` dengan alamat lengkap dari **Folder kerja**.

```sh
salinan="$HOME/.local/share/ork/checkouts/ID_TUGAS"
diff -u "$HOME/ork-latihan/status.txt" "$salinan/status.txt"
```

Dua baris terakhir seharusnya menunjukkan perubahan ini.

```diff
-pending
+approved
```

Kode keluar `1` dari `diff` menunjukkan kedua file berbeda. Sumber tetap berisi `pending` dan salinan berisi `approved`. **Ork tidak menerapkan hasil ke sumber secara otomatis.** Setelah tugas berstatus `done`, buka **Board → Detail tugas → Lihat diff**. Bila ingin mengubah sumber menjadi `approved`, pilih **Terima → Terapkan ke sumber**. Jika ingin mempertahankan `pending`, pilih **Tolak → Konfirmasi tolak**. [Panduan diff](diff.md).

Jika perintah terputus, jangan langsung mengulang penerapan. Jalankan `ork diff ID_TUGAS --rollback` lalu ikuti [pemulihan operasi terputus](diff.md#jika-penerapan-terhenti). Jika **Board → Detail tugas → Lihat diff → Tinjau pemulihan** menampilkan direktori tanpa catatan identitas, Ork mempertahankannya. Periksa jalur dalam `unverified_directories` setelah pemulihan.

Untuk pembuatan tugas yang terputus, jalankan `ork cleanup --preview`. Entri `preparing` menandai salinan yang perlu diperiksa sebelum mengulang permintaan semula.

## 5. Selesaikan sesi latihan

Jika terminal worker sudah berstatus `finished` di Herdr Core, [slotnya kembali otomatis](monitor.md#saat-terminal-worker-berhenti) setelah Ork memeriksa identitasnya. Jika worker masih hidup, memakai Codex dan [Lepas otomatis](monitor.md#melepas-sesi-secara-otomatis) aktif, lihat **Board → Detail tugas → Linimasa**. Jika tertulis *dilepas otomatis*, sesi sudah ditutup.

Untuk melepas sesi sendiri, pilih **Monitor → Worker aktif → Lepas sesi → Ya, lepas** di samping worker siaga. Dari terminal kontrol, jalankan `ork status`. Cocokkan `workers[].task_id` dengan tugas latihan dan ambil `session_id` milik worker tersebut. Jika tugas sudah selesai, terminal siaga dan kamu tidak lagi membutuhkannya, ganti `ID_SESI` lalu jalankan perintah berikut untuk setiap worker latihan.

```sh
ork release ID_SESI
```

Perintah ini menutup terminal worker dan membebaskan satu slot. Riwayat tugas dan salinan kerja tetap tersimpan. Jangan gunakan ID Claudia, ID tugas atau nama tab untuk melepas worker. Jika ingin menonaktifkan alias latihan setelah semua tugas dan sesi terkait selesai, gunakan [Hapus proyek](#menghapus-proyek-dari-daftar) atau jalankan `ork project remove latihan`. Folder asal tetap ada.

## Menyiapkan pekerjaan berikutnya

| Kebutuhan | Langkah |
|---|---|
| Mengganti worker yang berhenti | Periksa [pemulihan oleh Claudia](serah-terima.md#pemulihan-oleh-claudia) dan ID percobaan terbaru. Untuk serah terima manual setelah sesi lama dilepas, isi langkah tersisa di **Board → Detail tugas → Serah terima**. [Tinjau dan jalankan pengganti](serah-terima.md) pada folder yang sama. |
| Mendapat pemberitahuan | Pilih **Monitor → Notifikasi macOS → Aktifkan** dan izinkan di macOS. Klik [notifikasi](notifikasi.md) untuk membuka tugas yang sesuai. |
| Membuat laporan mingguan | Pilih **Monitor → Jadwal berkala → Tambah jadwal**. Isi nama `mingguan`, alias `latihan`, interval `10080` dan instruksi *Baca status.txt dan ringkas status minggu ini*. Pilih **Simpan jadwal**. Periksa [jadwal berikut dan riwayat](jadwal-berkala.md). |
| Mengubah model | [Atur model per peran atau per tugas](#memilih-provider-model-dan-tingkat-penalaran). Periksa **Board → Detail tugas → Model per peran** setelah peluncuran. [Bukti penggunaan](model.md) tersedia untuk sesi Codex. |
| Memilih spesialis | Buat profil dengan `ork profile add go 'Periksa kontrak API' --skill architect`. Di **Board → Alur kerja dan templat → Edit**, pilih revisi seperti **go@1** untuk [meninjau instruksi dan skill](pstack.md#profil-worker). |
| Memantau satu permintaan | Buka **Board → Detail tugas → Linimasa**. [Aktivitas](kolaborasi.md#linimasa-permintaan) mencakup semua proyek dalam permintaan yang sama. |
| Mengatur anggaran | Jalankan `ork budget set request R1 500000`. **Monitor → Penggunaan Codex** [memperingatkan mulai 400.000 token](monitor.md#anggaran-token). |
| Menelusuri dampak API | Minta Claudia mencari pemanggil `GET /orders/:id` di alias `api` dan `ui`. Bandingkan [lokasi kode](peta-proyek.md) dengan `ork graph --project api --project ui --endpoint 'GET /orders/:id'`. |
| Menguji formulir | Minta worker QA menguji URL aplikasi uji lokal dengan data fiktif. Baca hasil langkah dan periksa [tangkapan layar](qa-browser.md). |
| Memasang atau memulihkan Playwright MCP | Siapkan Node.js 20+ dan pnpm. Dari folder Ork, jalankan `python3.12 install.py --playwright-mcp` dengan Python instalasi Ork. Periksa `playwright_mcp.installed=true` melalui `ork doctor`. [Pemasangan ulang](qa-browser.md#memulihkan-paket-playwright-mcp) mempertahankan pilihan profil. |
| Menjelajah dari terminal Herdr | Setelah [memasang Playwright MCP](qa-browser.md#playwright-mcp-di-herdr), minta “Buka halaman uji dengan ork_browser” untuk sesi terpisah per worker. Untuk akun yang sudah login, minta “Gunakan ork_chrome di tab baru” dan setujui koneksi di profil Chrome tujuan. |
| Meninjau PR atau MR | Sesudah review akhir di Ork, buka [tautan PR atau MR dari Claudia](pengiriman-git.md). Claudia membuat branch, commit dan push tanpa meminta persetujuan pengiriman di Inbox. |
| Membagi pekerjaan | Buka **Board → Alur kerja dan templat**, pilih templat, edit setiap tahap, lalu pilih **Pratinjau → Buat tugas**. Saat siap, klik **Jadwalkan tahap baru**. [Contoh BE dan FE paralel](workflow.md). |
| Bertukar informasi | Minta FE menanyakan kontrak API kepada BE dalam permintaan yang sama. Claudia dapat membaca dan membalas [pesan teknis](kolaborasi.md). |
| Mengingat keputusan | Buka **Board → Memori proyek**, pilih alias dan jenis catatan. Klik **Simpan draf** lalu **Setujui** setelah isi benar. [Aturan persetujuan](kolaborasi.md#menyimpan-keputusan-proyek). |
| Merencanakan BE dan FE | Minta Claudia menyusun draf. Buka **Board → Alur kerja dan templat → Draf Claudia**. Edit tahap dan rencana tes, lalu periksa konflik dan kebutuhan slot di **Pratinjau**. [Contoh permintaan](workflow.md#merencanakan-pekerjaan-dengan-claudia). |
| Menguji beberapa hasil tulis | Setelah [izin katalog](katalog-proyek.md#izin-tes-gabungan) tersedia, Claudia menugaskan [agen tes gabungan](tes-gabungan.md#agen-pelaksana-tes-gabungan) dan dapat [menambah satu putaran](tes-gabungan.md#jika-jatah-otomatis-habis) setelah dua perbaikan awal. Untuk perubahan Git, setelah seluruh tes katalog dan reviewer aktif lulus, Claudia [menyelesaikan review dan membuat PR atau MR](tes-gabungan.md#dari-tes-gabungan-ke-pr). |
| Mengembalikan hasil yang sudah diterapkan | Buka **Lihat diff → Tinjau pemulihan**. Periksa perubahan balik lalu pilih **Pulihkan ke sumber**. Jika isi terbaru berubah, Ork menghentikan [pemulihan](diff.md#restaurasi-setelah-penerapan). |
| Mengatur slot | Periksa kapasitas reviewer di **Monitor**. Pilih **Lepas sesi → Ya, lepas** hanya untuk sesi siaga yang sudah tidak diperlukan. [Dampak pada antrean](smart-queue.md#kapasitas-reviewer). |
| Memeriksa implementasi | Claudia mengaktifkan review otomatis untuk tugas tulis baru DEV, BE dan FE saat [kapasitas cukup](review.md). Jika belum aktif, pilih **Board → Detail tugas → Aktifkan review kode** sebelum laporan pertama. Temuan dikembalikan ke penulis untuk diperbaiki dan diuji ulang. [Periksa alasan jeda dan cara melanjutkan](review.md#saat-perbaikan-dijeda). |
| Meninjau hasil | Pilih **Board → Detail tugas → Lihat diff**. Gunakan **Tinjau bersama** bila beberapa tugas dalam permintaan yang sama mengubah proyek itu. [Keputusan dan pemulihan](diff.md). |
| Memeriksa kapasitas | Buka **Monitor → Penggunaan Codex → Token Ork** untuk [durasi, CPU dan RAM](monitor.md). Pilih **Pengaturan tugas → Salinan kerja → Periksa ruang** untuk [memeriksa salinan lama](cleanup.md) sebelum memilih apa yang dihapus. |

## Menggunakan proyek sendiri

### Menambahkan proyek di Herdr

1. Buka **Ork → Board → Semua proyek → Tambah proyek**. Jika filter sedang aktif, klik nama proyek sebagai pengganti **Semua proyek**. Pemilih yang sama ada di **History**. Saat belum ada proyek, tombol **Tambah proyek** juga tersedia di bagian **Koordinator**.
2. Klik **Pilih folder** lalu pilih folder lokal tepercaya di komputer yang menjalankan Herdr. Contohnya, pilih `~/dev/aplikasi`. Jika kamu memilih `~/dev/aplikasi/src` di dalam repo, periksa lokasi yang disarankan lalu klik **Gunakan folder utama**. Klik **Ganti folder** untuk memilih lokasi lain.
3. Periksa lokasi dan jenisnya. **Repo Git** menampilkan nama branch jika tersedia. **Folder biasa** memakai aturan [proyek tanpa Git](local-write.md#pendaftaran-dan-penugasan). Ork tidak membuat repo. Pastikan folder yang dipilih memang boleh diakses Claudia dan worker dengan **Full Access**.
4. Periksa **Alias proyek**. Ork menyarankan nama folder, misalnya `aplikasi`. Kamu bisa menggantinya dengan nama lain, misalnya `toko-api`. Gunakan 1–80 karakter, awali dengan huruf Latin atau angka, lalu gunakan huruf Latin, angka, titik, garis bawah atau tanda hubung. Jika folder pernah dinonaktifkan, gunakan alias lamanya untuk mengaktifkannya kembali.
5. Klik **Simpan proyek**. Pesan berhasil muncul dan alias baru tampil di urutan pertama. Jika sebelumnya kamu menyaring `kasir` dan mencari `Gemma`, kedua pilihan itu tetap aktif. Pilih alias baru untuk menyaring Board atau klik kembali nama filter untuk menutup daftar. Proyek muncul di **Explorer** saat ada worker yang terkait.

**Batal** menutup formulir tanpa mendaftarkan proyek. Jika alias sudah dipakai, ganti namanya. Jika folder sudah aktif, gunakan alias yang ditampilkan. Bila hasil simpan belum jelas, [periksa pendaftaran](recovery.md#memeriksa-pendaftaran-proyek) sebelum mengulang.

Untuk memeriksa pilihan dari terminal tanpa mendaftarkannya, jalankan `ork project inspect ~/dev/aplikasi`. Hasil memuat `root`, `kind` (`git` atau `folder`), saran `alias` dan `branch` jika tersedia. Untuk subfolder Git, hasil hanya memuat `parent` yang menunjuk folder utama.

### Mengubah alias proyek

1. Di **Ork → Board** atau **Ork → History**, buka **Semua proyek**. Jika filter aktif, klik alias yang sedang ditampilkan.
2. Klik **Edit alias** di samping proyek. Periksa jenis dan lokasi folder. Ork sudah memilih teks alias lama di kolom **Alias baru**.
3. Ganti misalnya `latihan` menjadi `latihan-api`. Gunakan 1–80 karakter. Awali dengan huruf Latin tanpa aksen atau angka. Karakter berikutnya juga boleh berupa titik, garis bawah atau tanda hubung. Alias harus berbeda dan belum dipakai proyek aktif maupun nonaktif.
4. Klik **Simpan alias** atau pilih **Batal** untuk kembali tanpa perubahan. Setelah daftar dimuat ulang, panel menampilkan **Alias latihan diubah menjadi latihan-api.** Jika filter sebelumnya `latihan`, filter mengikuti `latihan-api`. Pilihan proyek lain, **Semua proyek** dan teks pencarian tetap sama.

Dari terminal, jalankan `ork project rename latihan latihan-api`. Periksa hasilnya dengan `ork project info latihan-api`. Nilai `root` dan `kind` tetap sama. Tugas, catatan, jadwal dan anggaran proyek mengikuti alias baru. Gunakan nama baru untuk instruksi Claudia dan perbarui skrip yang masih menyebut alias lama.

Selesaikan tugas dan sesi aktif proyek sebelum menyimpan. Jika daftar berubah atau penyimpanan ditolak, [periksa alias dan folder](recovery.md#memeriksa-perubahan-alias).

### Menghapus proyek dari daftar

1. Buka **Ork → Board → Semua proyek** atau **Ork → History → Semua proyek**. Jika pemilih sudah menampilkan alias, klik alias itu untuk membuka daftar.
2. Klik **Hapus** di samping proyek, misalnya `latihan`. Klik nama proyek hanya untuk menyaring tampilan.
3. Periksa alias, jenis dan lokasi folder pada layar **Hapus proyek dari daftar?**. Pilih **Batal** untuk kembali tanpa perubahan atau **Hapus proyek** untuk menonaktifkan alias.

Setelah berhasil, `latihan` hilang dari daftar. Jika sebelumnya dipilih, filter kembali ke **Semua proyek**. Filter proyek lain dan teks pencarian tetap sama. Folder, file, konfigurasi dan riwayat tugas tetap tersimpan. Untuk menggunakan proyek itu lagi, [aktifkan kembali dengan alias, lokasi dan jenis yang sama](recovery.md#mengaktifkan-kembali-proyek).

Jika masih ada tugas yang belum selesai atau sesi aktif terkait proyek, Ork menolak penghapusan. Periksa tugas di **Board** dan sesi di **Monitor**. Setelah tugas dan sesi selesai, klik **Segarkan** dan periksa kembali proyek yang dipilih. Menghapus proyek tidak menghentikan agen.

### Repo Git

Ganti `aplikasi` dan lokasinya dengan nama dan root repo yang sebenarnya. Jika root sudah terdaftar, gunakan alias yang ada.

```sh
root=$(git -C "$HOME/dev/aplikasi" rev-parse --show-toplevel) &&
  ork project add aplikasi "$root" &&
  ork project base aplikasi
```

Perintah pertama mencari direktori utama repo. Perintah terakhir menampilkan SHA commit saat ini. Untuk perubahan, repo harus bersih, termasuk dari file baru yang belum dilacak. Setiap tugas tulis mendapat worktree, yaitu direktori kerja Git terpisah pada commit tersebut. Jika `origin` menuju GitHub.com atau GitLab.com dan akses Git serta CLI penyedia siap, tulis di tab **Claudia** misalnya “Perbaiki validasi tanggal di aplikasi dan uji tanggal kosong.” Setelah review akhir, Claudia membuka [PR atau MR](pengiriman-git.md) dan memberi tautan, SHA commit serta nama branch. Kamu meninjau di penyedia Git. Jika branch sudah ada di remote, Claudia dapat [memilih nama baru](pengiriman-git.md#jika-nama-branch-berbenturan) lewat `change_pr_branch`. Bila kamu sudah menetapkan nama, Claudia perlu menanyakan penggantinya. Untuk menghentikan alur setelah review lokal, tambahkan “cukup lokal, jangan push”. Merge dan deploy tetap terpisah.

### Folder tanpa Git

Gunakan `ork project add ALIAS PATH --no-git` seperti pada latihan. Pilih folder fisik di luar repo Git dan direktori data Ork. Setiap tugas tulis menyalin seluruh isi, termasuk file tersembunyi. Symlink, file khusus dan repo Git bersarang menghalangi penyalinan. Lihat [aturan perubahan lokal](local-write.md) untuk batas kedua jenis proyek.

### Membatalkan tugas dan memeriksa slot

Baca ID dan revisi terkini lewat `ork status`. Contoh untuk tugas pada revisi 2, jalankan `ork cancel t0123456789abcdef 2` dari terminal kontrol. Jika hasilnya `state=cancelled` dan `stop_pending=true`, Ork masih menunggu proses worker berhenti. Periksa `ork limits`. Setelah Core kembali tersedia, jalankan `ork recover --preview`, cocokkan sesi lalu jalankan `ork recover --apply`. Hasil `retire` berarti slot bisa digunakan lagi. Smart Queue dapat langsung mengisinya. [Cara memeriksa terminal dan mengulang pembatalan](recovery.md#pesan-dan-pembatalan).

Jika muncul pesan **QA wajib masih diperlukan**, lanjutkan QA dengan pasangan yang sama. Untuk membatalkan keduanya, batalkan penulis dahulu lalu QA. Untuk pasangan lama yang telanjur putus sebelum QA mulai, lihat [pemulihan QA](verifikasi-tugas.md#menggunakan-worker-qa-terpisah).

### Mengatur kapasitas dan melihat penggunaan

Buka **Herdr → Ork → Monitor**. Pilih **Worker aktif → Atur batas**, gunakan **−** atau **+**, lalu tekan **Simpan**. Misalnya, ubah **Maksimum worker** dari 4 ke 6. Jika satu worker aktif, angka menjadi **1 / 6** dengan lima slot tersedia. Claudia tidak memakai slot. **Batal** membuang perubahan. Batas berlaku untuk semua proyek di lokasi data Ork yang sama.

Untuk membebaskan slot tanpa konfirmasi per sesi, simpan draf worker dan pastikan Claudia sudah memakai versi terbaru. Pilih **Monitor → Worker aktif → Atur batas → Lepas otomatis → Aktifkan → Simpan** atau jalankan `ork limits --auto-release on`. Pilihan ini awalnya nonaktif. Worker Codex siaga dengan tugas `done`, `failed` atau `cancelled` dapat langsung ditutup, termasuk sesi yang sudah ada. Pemeriksaan otomatis mempertahankan sesi yang masih ditinjau atau terhambat. Smart Queue dapat langsung memakai slotnya. Untuk menonaktifkan, jalankan `ork limits --auto-release off`. [Syarat dan contoh hasil](monitor.md#melepas-sesi-secara-otomatis).

Jika worker Codex tampak macet, Claudia bisa [menilai dan melepas sesi siaga](monitor.md#penilaian-claudia-saat-worker-macet) tanpa persetujuan tambahan, apa pun status tugasnya. Contoh pesan kepada Claudia

> Periksa progres terakhir worker pada permintaan ini. Lepaskan sesi yang macet jika sudah tidak diperlukan. Pertahankan sesi QA yang akan diuji ulang.

Buka **Board → Detail tugas → Linimasa** untuk melihat alasan pelepasan. Tugas yang belum dilaporkan menjadi **Terhambat**. Claudia memeriksa laporan terhambat sebelum melepas sesi. Untuk mengulang QA secara manual tanpa keputusan terkait, tersedia **Monitor → Worker aktif → Lanjutkan QA → Ya, lanjutkan**. Jika memilih **Lepas sesi → Ya, lepas**, lanjutkan pekerjaan melalui [Serah terima](serah-terima.md).

Perintah berikut menampilkan pengaturan, mengubah batas menjadi enam worker dengan ambang disk dan CPU masing-masing 90%, lalu memeriksa kondisi komputer dan penggunaan Codex.

```sh
ork limits
ork limits --max-workers 6 --disk-percent 90 --cpu-percent 90
ork monitor
ork usage
```

**Monitor** menampilkan sisa disk, beban CPU seluruh komputer, kuota Codex beserta waktu reset yang tersedia, dan token percakapan Codex di Ork yang terukur. Klik peringatan di panel untuk membuka detail. [Arti angka, frekuensi pemeriksaan dan batas pengukuran](monitor.md).

### Pekerjaan paralel dan arahan lanjutan

Jika kamu sudah mendaftarkan alias `api` dan `ui`, coba pesan ini.

> Claudia, jalankan dua worker baca secara paralel. Minta worker BE memeriksa status yang dikirim proyek `api` dan worker FE memeriksa status yang ditangani proyek `ui`. Bandingkan kedua laporan dan tampilkan perbedaan beserta file, baris dan SHA tiap repo.

Saat worker masih bekerja, kamu dapat menambahkan arahan melalui Claudia.

> Teruskan ke worker FE agar memeriksa juga tampilan saat permintaan gagal. Pertahankan tugas yang sama dan konfirmasikan saat arahan diterima.

Periksa **History** atau `workers[].steering` dari `ork status`. Nilai `sent` berarti pesan terkirim ke Herdr. Nilai `acked` berarti worker mengakui arahan. Tunggu laporan untuk memastikan hasilnya. Perluasan daftar file yang boleh diubah memerlukan tugas baru.

Jika laporan sudah masuk **Ditinjau** dan worker masih aktif, beri arahan revisi yang jelas kepada Claudia.

> Claudia, minta Gemma memperbaiki tampilan tabel di layar ponsel pada file yang sudah ditugaskan. Lanjutkan di folder yang sama dan laporkan ulang hasil tes.

Claudia memeriksa laporan terakhir dan meminta revisi lewat `steer`. Tugas yang memenuhi syarat kembali berjalan pada sesi yang sama. Saat laporan pengganti masuk, periksa ulang hasilnya. Kamu bisa meminta Claudia membaca laporan sebelumnya melalui ID di **Detail tugas → Linimasa**. [Syarat revisi dan contoh MCP](recovery.md#meminta-revisi-saat-tugas-ditinjau).

### Menjadwalkan pekerjaan berurutan

Jika penulis memiliki QA terpisah, sediakan dua slot kosong lewat **Monitor → Atur batas**. Saat hanya satu yang tersedia, penulis tetap mengantre dan tidak tampil di **Berikutnya**. [Periksa rincian kapasitas](smart-queue.md#kapasitas-reviewer).

> Claudia, jalankan perubahan kontrak status di proyek `api` terlebih dahulu. Setelah hasilnya diperiksa, sesuaikan proyek `ui` dengan kontrak itu. Gunakan prioritas 80 untuk keduanya.

Lihat **Ork → Board → Detail tugas**. Untuk tugas FE, **Smart Queue · Prioritas 80** menandakan penjadwalan otomatis. **Dependensi** menunjukkan tugas yang harus diperiksa lebih dulu. Setelah **Review dependensi** BE tercatat dan tersedia slot, FE bisa membaca hasil BE. BE tetap **Ditinjau** sampai review akhir. [Panduan Smart Queue, contoh CLI dan cara menjeda](smart-queue.md).

### Jika ada beberapa tugas tulis

Untuk satu tugas tulis, Claudia bisa meninjau hasil setelah pemeriksaan lulus. Jika satu permintaan memuat lebih dari satu tugas tulis yang tidak dibatalkan, termasuk pada proyek yang sama, lakukan langkah berikut.

1. Pastikan setiap proyek memiliki [perintah tes gabungan yang disetujui](katalog-proyek.md#izin-tes-gabungan). Biarkan Claudia aktif. Sediakan satu slot untuk agen `INTEGRATION`. Setelah laporan siap, agen menjalankan tes. Jika ada kegagalan, Claudia memutuskan tindak lanjut dan menangani dua putaran perbaikan awal sesuai [batas perubahan tes](local-write.md#perubahan-skrip-tes-oleh-claudia).
2. Ikuti status di **Board → Detail tugas → Tes gabungan**. Saat **Agen tes gabungan dijadwalkan**, lihat ID tugas di `ork integration status R1` pada `runner.task_id`. Saat tes mulai, putaran baru memuat `runner_task_id`. Untuk hasil yang sudah tersedia, klik nama salinan lain untuk meninjau tugas pasangannya. Jika tes gagal, periksa keluaran dan diagnosis Claudia. Jika perlu, klik **Lihat hasil otomatis** untuk menyegarkan hasil.
3. Untuk perubahan Git, setelah seluruh tes katalog lulus, Claudia langsung melanjutkan review akhir tanpa klik Board. Jika **Review tes gabungan oleh Claudia** muncul, tunggu seluruh reviewer wajib lulus dan Claudia menyetujui bukti.
4. Setelah semua tugas tulis aktif selesai, lihat **Siap untuk PR/MR** di linimasa. Misalnya, untuk permintaan `R1` di repo `api`, jalankan `ork delivery show R1 api` setelah draf tersedia. Saat `state=published`, buka `url` atau [tautan dari Claudia](pengiriman-git.md). Untuk hasil lokal saja, sertakan “cukup lokal, jangan push” dalam permintaan.

Untuk aplikasi web dengan API lokal, ikuti [panduan end-to-end](e2e.md). Sesudah menyetujui perintah server dan aturan bisnis, minta Claudia menguji checkout kedua alias. Jalankan `ork integration status CART9` dengan ID permintaanmu. Pada `runs[].e2e.api` untuk contoh toko buku, harapkan `cases=10`, `mismatches=0` dan `state=PASS`. Jika gagal, lihat `examples` sebelum memilih tahap perbaikan.

Untuk [alur reservasi](e2e.md#menguji-beberapa-halaman), jalankan `ork catalog e2e api web > api.json` di luar proyek dan tinjau `ork catalog approve api api.json --preview`. Draf tidak menjalankan aplikasi. Sesudah persetujuan dan tes, delapan masukan yang lulus di dua halaman menghasilkan `completed_steps=16`. Jalankan `ork catalog regressions api` setelah mengonfirmasi perbaikan. Cocokkan ID yang tersimpan dengan `regressions` pada tes gabungan berikutnya.

Bila dua komponen Python, JavaScript, TypeScript atau PHP harus menghasilkan nilai yang sama, periksa [izin penemuan tes](katalog-proyek.md#penemuan-tes-lintas-bahasa) dan jalankan `ork integration status R1`. Pada [`runs[].generated_scenarios`](tes-gabungan.md#skenario-otomatis-lintas-bahasa) periksa `frameworks`, `inputs`, `cases` dan `mismatches`. Misalnya, API pytest dan pratinjau TypeScript lewat `node --test` yang memakai operasi `quoteShipping` di `openapi.json` dapat langsung dibandingkan. Harapkan `contract.operation` berisi `quoteShipping`, `seeds=0`, `state=PASS` dan `mismatches=0` bila bentuk respons sesuai dan seluruh hasil cocok. Kolom yang tidak tersedia berarti belum ada bukti perbandingan otomatis. Untuk penguji khusus gunakan [contoh masukan di katalog](katalog-proyek.md#menyiapkan-masukan-lintas-worker). Misalnya minta Claudia menguji perhitungan tarif API dan kalkulator offline. Pada `ork integration status R1`, periksa [`runs[].checks[].behavior`](tes-gabungan.md#memeriksa-perilaku-lintas-worker). Harapkan `PASS` dan `mismatches=0`. Hasil `INACTIVE` berarti tidak ada perbandingan lintas-worker pada alat itu.

Untuk rencana manual atau folder biasa tanpa delegasi, klik **Board → Tes gabungan siap dikonfirmasi**. Periksa hasil `PASS` di **1. Hasil tes otomatis**, lalu pilih **Konfirmasi hasil ini**. Satu konfirmasi berlaku untuk seluruh salinan dalam permintaan itu. Claudia kemudian dapat menyelesaikan review.

Untuk mengaktifkan [konfirmasi otomatis dengan reviewer](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer), baca `ork integration reviewer aplikasi` dari terminal kontrol. Jika `tool_ref` yang telah diperiksa adalah `aplikasi:gabungan@1`, jalankan `ork integration reviewer aplikasi --enable aplikasi:gabungan@1`. Pastikan `enabled=true` sebelum tes selesai untuk setiap proyek yang memerlukan reviewer. Setelah reviewer lulus dan Claudia setuju, `ork integration status R1` menampilkan `confirmed=true`. Gunakan `--disable` untuk menonaktifkan reviewer pada putaran berikutnya.

Jika katalog berubah, Claudia dapat [menguji ulang dengan izin terbaru](tes-gabungan.md#saat-katalog-berubah). Untuk menjalankannya sendiri, lihat `ork integration status R1` lalu gunakan `ork integration refresh R1 ID_TES` dengan ID otomatis terakhir. Hasil baru memuat revisi aktif di `automatic` dan ID lama di `parent`.

Jika dua perbaikan awal sudah terpakai dan hasil otomatis terakhir masih `FAIL`, Claudia memeriksa penyebabnya. Bila ada perbaikan yang jelas atau kebutuhan diagnostik yang spesifik dalam kewenangannya, ia mencatat diagnosis dan menambah satu putaran lewat `allow_integration_repair`. Periksa **Diagnosis Claudia** di hasil tes terkait. Saat laporan baru siap, Claudia menguji ulang dengan perintah yang sama.

Untuk memberi satu jatah sendiri saat masih nol, pilih **Board → Detail tugas → Tes gabungan → Izinkan satu perbaikan lagi**. Dari terminal kontrol, jalankan `ork integration status R1` lalu `ork integration allow R1 ID_TES` dengan ID hasil terbaru. Sisa perbaikan menjadi 1. Claudia menunggu perbaikan yang siap sebelum menguji ulang. Claudia meminta keputusan lewat Inbox bila usulan melampaui kewenangannya.

Jika proyek belum memakai alur otomatis, lihat [rencana dan bukti manual](tes-gabungan.md#menjalankan-tes-dengan-rencana-manual).


## Saat perlu bantuan

| Gejala atau kebutuhan | Tindakan |
|---|---|
| Panel kanan tertutup | Klik [tombol Ork](navigation.png) di kanan atas. Explorer di kiri tetap tersedia. |
| Worker terlihat siaga tetapi tugas belum selesai | Periksa **Board**, `ork inbox` dan dialog pada tab worker. Status proses dan status tugas bisa berbeda. |
| Slot worker penuh | Periksa `ork limits`. Worker hidup yang menunggu keputusan tetap memakai slot. Jika terminal sudah berhenti, [periksa identitasnya](recovery.md#saat-slot-worker-penuh). Saat slot tersedia, tugas terjadwal yang siap akan mulai. Untuk antrean manual, minta Claudia menjadwalkan ID yang sama. |
| Peringatan CPU atau disk | Periksa **Monitor**. Kurangi penugasan baru jika CPU sibuk atau tinjau ruang kosong di volume data Ork. Peringatan ini tidak menghentikan proses atau menghapus file. |
| Claudia memakai sesi Codex versi lama | Panel baru bisa dipakai tanpa mengganti sesi. Untuk memuat alat verifikasi baru di Claudia, simpan draf, tunggu Claudia siaga, lalu pilih **Board → Perbarui Claudia → Lanjutkan** atau jalankan `ork start --refresh`. |
| Sesi hilang atau identitasnya meragukan | Mulai dengan `ork recover --preview`. Ikuti [panduan pemulihan](recovery.md) sebelum mengambil tindakan. |
| Ingin melihat pekerjaan dari GitHub, GitLab atau ClickUp | Cek `ork tools`, lalu pilih **Inbox → Referensi → Sinkronkan** atau jalankan `ork sync --mine`. **Segarkan** hanya membaca data lokal. [Rincian konektor](connectors.md). |
| Alias hilang saat berpindah terminal | Bandingkan kolom `home` dari `ork doctor`. Nilai `ORK_HOME` atau opsi `ork --home PATH ...` memilih data dan daftar alias tersendiri. |

Data standar berada di `~/.local/share/ork/`. Folder `workspace/` dipakai Claudia, `checkouts/` menampung hasil perubahan, dan `state.sqlite3` menyimpan data tugas serta riwayat. Keluaran `ork status` dapat memuat lokasi proyek, isi laporan dan referensi pribadi. Periksa isinya sebelum membagikan.

## Menentukan dan mengulang tes

Jika semua pemeriksaan yang diminta cocok 100% dengan kriteria tahap ini dan buktinya lengkap untuk revisi terbaru, kamu tidak perlu menyetujui pemeriksaan ulang. Misalnya, ketika 12 dari 12 tampilan cocok dengan gambar acuan, worker langsung melaporkan hasilnya dan Claudia melanjutkan review sesuai prasyarat. Kamu bisa membaca hasil di **Ork → Board → Detail tugas**. Tidak ada pertanyaan baru di **Inbox → Perlu dijawab** untuk hasil itu.

Jika satu gambar belum diperiksa, agen melengkapi bukti dalam cakupan tugas. Jika ada perbedaan yang memerlukan pilihan desain, agen menanyakannya di Inbox. Mengganti gambar acuan, mencatat cek manual wajib, mengonfirmasi [tes gabungan](tes-gabungan.md) dan menerapkan perubahan tetap mengikuti persetujuan masing-masing.

1. Jalankan `ork catalog scan aplikasi` dan `ork catalog draft aplikasi`. Ganti `aplikasi` dengan alias proyekmu. Periksa asal kandidat perintah dan konflik. Untuk skrip `test` di `package.json` pada akar proyek, draf mengusulkan `pnpm run test`. Pastikan pnpm tersedia sebelum menyetujui alat. [Tinjau alat](katalog-proyek.md) atau [atur kriteria](verifikasi-tugas.md) sebelum menyiapkan tugas tulis.
2. Jalankan `ork verify preview aplikasi --job FE --path src/form.js` dengan peran dan file sebenarnya. Periksa ID, alasan dan hasil harapan. Bila `limitation` terisi, tinjau cakupan tes sebelum melanjutkan. Di **Board → Alur kerja dan templat → Pratinjau**, periksa juga pilihan per tahap.
3. Pada **Board → Detail tugas → Riwayat verifikasi**, pilih dua percobaan. Bandingkan harapan, hasil aktual dan jumlah kasus. Jalankan `ork verify status TASK` dengan ID tugas untuk melihat `blockers` dan `retry`. Ulangi tes jika isi berubah. Catatan manual tidak meluluskan cek otomatis wajib.
4. Untuk satu tugas tulis, perintah `ork verify allow TASK 1` mengizinkan satu putaran perbaikan. Batas awal nol. Setelah lulus, selesaikan review seperti biasa.

### Memeriksa kondisi awal

Misalnya kamu meminta Claudia memperbaiki diskon di `price.py`. Pada `ack` pertama tugas tulis, Ork memeriksa runtime dan menjalankan perintah langsung wajib yang cocok dari katalog pada salinan awal. Gunakan [pengaturan lingkungan](lingkungan-development.md) untuk mengizinkan persiapan data uji atau server lokal. Untuk alat yang tidak boleh berjalan tambahan, tetapkan `"preflight": false` di katalog.

Buka `ork verify status TASK` dengan ID tugas. Bila `preflight.scenarios.amount.state` semula `FAIL` dan percobaan akhir `PASS`, periksa `runs[].baseline_comparison` bernilai `fixed`. Lihat `environment.actions` untuk alasan pemulihan dan `blockers` untuk syarat yang tersisa. Hasil awal tidak menggantikan tes akhir.

### Tes Python pada tugas baca

Worker `read` yang diluncurkan oleh Ork terbaru mewariskan
`PYTHONDONTWRITEBYTECODE=1` ke proses anak. Untuk menjalankan tes, pakai
`python3 -B -m unittest discover -s tests`. Jika perintah memakai mode
terisolasi, sertakan kedua opsi seperti pada `python3 -I -B skrip.py`.
Opsi `-I` sendiri mengabaikan pengaturan lingkungan Python.

Sidik checkout harus tetap sama sampai review selesai. Jika tes atau proses
anak masih bisa menulis cache atau keluaran lain, jalankan pada salinan
sementara di luar checkout dan cocokkan sumbernya. Jangan hapus cache dari
proyek. Bila review menampilkan `Checkout baca berubah selama pemeriksaan`,
periksa berkas yang berubah lebih dulu.

### Menguji halaman dari hasil beberapa worker

Jika tugas QA memperbarui acuan visual setelah perubahan DEV, tunggu **Review dependensi** pada hasil DEV. Dari terminal kontrol, gunakan [server uji sementara](qa-browser.md#menjalankan-server-untuk-salinan-gabungan) agar browser memeriksa hasil kedua tugas pada proyek yang sama. Siapkan file rencana dan perintah server di luar sumber. Ganti `TASK` dengan ID tugas QA yang sedang berjalan.

```sh
ork qa TASK rencana.json --server server.json
ork verify status TASK
```

Saat mengulang skenario ini, gunakan lagi `--server SERVER.json`. Periksa `criteria[].retry` di `ork verify status TASK`. Jika ada `--refine-from LAMA.json`, sertakan berkas rencana awal. Hasil satu tugas yang pernah menggantikan pengujian pada salinan gabungan akan ditandai `STALE`. Jika isi tugas berubah selama pemeriksaan `HEAD`, tunggu hingga build sesuai sebelum mencoba lagi.

Periksa `server.dependencies`, kecocokan `server.build_hash` dan `build_id`, bukti langkah serta gambar pada hasil tes. Jika server belum siap, hentikan dulu pemeriksaan dan baca [persyaratan server](qa-browser.md#memeriksa-kesiapan-server). Untuk tugas yang sudah terhambat, lihat [cara melanjutkan sesi QA yang sama](recovery.md#melanjutkan-laporan-blocked-pada-sesi-qa-yang-sama). Setelah semua worker melapor lulus, periksa [tes gabungan](tes-gabungan.md) sebelum review akhir.

Untuk mengulang laporan dengan data fiktif atau mengukur latensi API, gunakan [laboratorium lokal](laboratorium.md). Untuk memeriksa penyebab waktu tunggu, versi alat, tugas yang dibuka kembali dan token terukur, jalankan `ork quality report`. Lihat [cara membaca laporan mutu](mutu.md).
