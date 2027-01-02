# Ork · Codex, Claude Code dan AGY di Herdr

**Claudia** membagi pekerjaan ke worker di Herdr. Secara bawaan, pelaksana, reviewer dan QA memakai provider Claudia dengan model dan tingkat penalaran bawaan provider itu. Untuk Codex, Ork mengutamakan pengaturan subagen di `[agents]` dalam `config.toml`. Proyek bisa berupa repo Git atau folder biasa. Kamu menulis permintaan di tab koordinator, menjawab pertanyaan di **Inbox**, lalu memeriksa laporan beserta bukti dan hasil tes.

[Indeks dokumentasi](docs/README.md) · [Yang sudah dikerjakan](docs/riwayat-pengembangan.md) · [Backlog pengembangan](docs/backlog.md) · [Panduan penggunaan](docs/panduan-penggunaan.md)

[Kesiapan operasional sebelum development](docs/kesiapan-operasional.md) · [Hasil dan batas pengujian](docs/verification.md) · [Claudia dan dua worker di Herdr](docs/team-checks.json) · [Panduan pemulihan](docs/recovery.md) · [Sumber pekerjaan](docs/connectors.md)

**Usulan T3 Code.** [Rangkuman dan mockup Claudia per proyek](docs/t3-code.md) memperlihatkan percakapan langsung dengan agen dan konflik instruksi pada dua tugas paralel. [ORK-048 sampai ORK-059](docs/backlog.md#claudia-per-proyek-di-t3-code) masih dalam tahap perencanaan.

Untuk merencanakan pekerjaan, minta Claudia membuat draf. Buka **Board → Alur kerja dan templat → Draf Claudia** untuk [mengedit tahap, memeriksa konflik dan memperkirakan slot](docs/workflow.md#merencanakan-pekerjaan-dengan-claudia). [Smart Queue](docs/smart-queue.md#kapasitas-reviewer) menyisakan kapasitas reviewer. Setelah tugas selesai, kamu bisa melepas worker melalui **Monitor**. Worker Codex juga mendukung [Lepas otomatis](docs/monitor.md#melepas-sesi-secara-otomatis).

Sebelum penugasan, tinjau [profil worker](docs/pstack.md#profil-worker) dan [pemanggil endpoint](docs/peta-proyek.md). Ikuti **Board → Detail tugas → Linimasa** untuk melihat [aktivitas satu permintaan](docs/kolaborasi.md#linimasa-permintaan). Pantau [anggaran token](docs/monitor.md#anggaran-token) di **Monitor**. Untuk menguji tampilan, gunakan [QA browser lokal](docs/qa-browser.md). Untuk perubahan di GitHub.com dan GitLab.com, setelah review akhir Claudia mengirim [tautan PR atau MR](docs/pengiriman-git.md) untuk kamu tinjau.

Claudia dapat [memulihkan satu worker yang berhenti](docs/serah-terima.md#pemulihan-oleh-claudia) pada salinan yang sama. Untuk serah terima manual, buka **Board → Detail tugas → [Serah terima](docs/serah-terima.md)**. Di **Monitor** kamu bisa mengaktifkan [notifikasi macOS](docs/notifikasi.md), membuat [jadwal berkala](docs/jadwal-berkala.md) dan memilih [provider, model dan tingkat penalaran per peran](docs/model.md) lewat **Pengaturan tugas → Model agen → Atur model**. Pengaturan Monitor berlaku untuk semua proyek di lokasi data Ork yang sama. Untuk satu tugas yang masih mengantre, buka **Board → Detail tugas → Model tugas → Atur model** lalu **Simpan** sebelum worker mulai.

Sebelum memakai AGY untuk pertama kali, pilih [Hubungkan MCP AGY](docs/model.md#menghubungkan-agy-sekali) lalu **Muat model AGY**. Tombol koneksi mendaftarkan server `ork` di konfigurasi global AGY. Server hanya menawarkan alat pada sesi AGY Ork yang sesuai.

## Mulai dari terminal mana pun

```sh
ork start
```

Ork membuka Herdr App bila perlu, mengaktifkan layout `ork-codex` dan memfokuskan koordinator. Ketik permintaan di tab **Claudia**. Periksa dialog kepercayaan folder atau izin alat di tab tersebut.

Claudia dan semua worker baru mendapat [panduan PStack otomatis](docs/pstack.md) saat katalog lokal tersedia. Cukup jelaskan tujuan pekerjaan. Ork memuat panduan awal sesuai peran, lalu agen memilih skill tambahan melalui MCP `ork`. Periksa `pstack.available` lewat `ork doctor`. Jika PStack tidak tersedia, Ork tetap berjalan tanpa panduan itu.

Jika [PStack mandiri](docs/pstack.md#memilih-mode-pstack) sudah terpasang, gunakan `pstack` untuk subagen bawaan Codex atau `pstack-herdr` untuk worker di terminal Herdr. Untuk bekerja dengan Claudia, tetap gunakan `ork start`.

Koordinator baru memakai `~/.local/share/ork/workspace/`, terpisah dari repo. Direktori ini dibuat otomatis. `ORK_HOME` atau `--home` memindahkan data dan workspace untuk pengujian. Perintah `ork start --cwd /path/khusus` memilih lokasi lain saat membuat sesi baru. Worker tetap menggunakan root alias atau salinan kerja yang disetujui.

- Bila koordinator masih terverifikasi, hasilnya `focused`. Perintah berulang tidak mengirim ulang brief atau memindahkan sesi yang sedang berjalan. Jika memasukkan brief ketika sesi lama aktif, ketik permintaan di tab itu.
- Bila Herdr mengonfirmasi koordinator sebelumnya berhenti, Ork mencatat penutupan dan membuka sesi baru dengan hasil `started`. Riwayat, alias dan event yang belum dikonfirmasi tetap ada.
- Bila identitas terminal meragukan, periksa `ork recover --preview`. [Panduan pemulihan](docs/recovery.md) menjelaskan cara menangani sesi hilang.
- Jika **Board** menandai sesi Codex Claudia versi lama, simpan draf dan tunggu sampai Claudia siaga. Klik **Perbarui Claudia → Lanjutkan** atau jalankan `ork start --refresh`. Ork menutup tab lama, meneruskan percakapan yang tersimpan dengan MCP terbaru, dan membiarkan worker tetap berjalan. Jika tab sudah memakai versi terbaru, perintah itu hanya memfokuskannya.

Untuk mengizinkan Claudia [menangani gangguan Ork lokal](docs/recovery.md#perawatan-ork-oleh-claudia), jalankan `ork maintenance enable` dari terminal kontrol. Claudia dapat mendiagnosis masalah, menyiapkan perbaikan sendiri di salinan terpisah dan memasang hasil yang lulus tes. Periksa dengan `ork maintenance status` dan cabut lewat `ork maintenance disable`. Izin ini awalnya nonaktif.

## Full Access

Ork menjalankan Claudia dan semua worker baru dengan **Full Access**. Ini berlaku untuk tugas baca dan tulis. Agen mendapat akses file dan jaringan sesuai hak akun sistem tanpa meminta izin per perintah. Gunakan hanya proyek tepercaya. Lihat [penjelasan akses Codex](https://developers.openai.com/codex/agent-approvals-security).

- Ork meluncurkan Codex dengan `--sandbox danger-full-access --ask-for-approval never`. Claude Code dan AGY memakai `--dangerously-skip-permissions`. Pilihan provider, model dan tingkat penalaran berlaku saat peluncuran sesi baru. Periksa dialog awal masing-masing CLI.
- `ork start` dan `ork status` menampilkan `launch_access`. Nilai `full` mencatat pengaturan saat peluncuran. Perubahan manual sesudah itu bisa dilihat lewat `/status` di Codex. Nilai `unknown` berarti informasi belum tersedia atau sesi berasal dari versi lama.
- Di `ork status`, periksa `coordinator.runtime_current` dan `workers[].runtime_current`. Nilai `true` memerlukan kecocokan peluncuran dan registrasi MCP dengan instalasi saat ini. Nilai `null` berarti verifikasi atau registrasi masih ditunggu. Jika `false`, [periksa versi sesi](docs/recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan). Simpan draf dan tunggu sesi siaga. Untuk satu worker Codex, pilih **Ork → Board → Agen → Perbarui worker → Lanjutkan** atau jalankan `ork refresh-worker ID_SESI`. Ork melanjutkan percakapan, penugasan dan folder kerja yang sama. [Cara memperbarui worker dan memulihkan pembaruan yang terputus](docs/recovery.md#memperbarui-worker-tanpa-kehilangan-percakapan).
- Mode tugas `read` meminta worker hanya membaca. Ork memeriksa perubahan saat review. Untuk tugas perubahan, Claudia menentukan file yang perlu diubah lalu Ork memberikan izin otomatis pada file tersebut. Worktree dan salinan folder memisahkan hasil pekerjaan. Dengan Full Access proses secara teknis dapat menulis ke luar direktori itu. Pemeriksaan Ork tidak mencegah akses tersebut.
- Claudia mengatur worker melalui MCP `ork` pada setiap provider. Pada sesi Codex, Ork menonaktifkan `multi_agent`. [Aplikasi dan plugin Codex](docs/pstack.md#aplikasi-plugin-dan-server-mcp-codex) mengikuti konfigurasi Codex CLI. Sinkronisasi metadata Inbox tetap memakai proses Codex terpisah dalam mode baca.
- [Playwright MCP di Herdr](docs/qa-browser.md#playwright-mcp-di-herdr) untuk Codex dan Claude Code menyediakan `ork_browser` dengan sesi sementara per worker dan `ork_chrome` dengan profil Chrome yang sudah login melalui Playwright Extension. Siapkan Node.js 20+ dan pnpm, lalu jalankan `python3.12 install.py --playwright-mcp` dengan Python instalasi Ork. Pemasang memeriksa versi paket dan dapat memulihkan berkas yang hilang sambil mempertahankan pilihan profil. Mulai sesi baru atau perbarui sesi Codex saat siaga.

## Nama worker dan tugas

Setiap tab worker menampilkan nama dan kode pekerjaan. Contoh pesan untuk Claudia

> Minta satu worker FE memeriksa tampilan dan satu worker QA memeriksa spesifikasi. Cocokkan hasilnya dan rangkum perbedaan.

| Tugas | Nama pilihan pertama |
|---|---|
| Frontend | Martina [FE] |
| Pengujian | Bea González [QA] |
| Backend | Paula Josemaría [BE] |
| Review | Ari Sánchez [REVIEW] |
| Dokumentasi | Delfi Brea [DOCS] |
| Infrastruktur | Tamara Icardo [DEVOPS] |
| Data | Marta Ortega [DATA] |
| Pengembangan umum | Gemma Triay [DEV] |

Nama panggilan terinspirasi [pemain padel putri di daftar FIP](https://www.padelfip.com/fip-race-rankings/). Jika nama sudah dipakai, Ork memilih nama lain dan mempertahankan kode pekerjaannya. Nama dapat dicari di Board. Perintah teknis tetap memakai ID sesi atau tugas. Claudia menggunakan parameter `job` saat membuat tugas. Operator yang menggunakan `ork queue` bisa menambahkan `--job QA` atau kode singkat lain. Tanpa kode, Ork membaca jenis tugas dari `slice_id` dan memakai `DEV` bila tidak mengenalinya.

## Daftarkan proyek satu kali

Semua proyek lama dan baru mendukung analisis maupun perubahan. Cukup tentukan alias dan folder proyek. Kamu tidak perlu memilih izin baca atau tulis, atau mendaftarkan ulang alias yang sudah ada. Di Herdr, buka **Ork → Board → Semua proyek → Tambah proyek**. Klik **Pilih folder**, periksa jenis dan alias, lalu klik **Simpan proyek**. [Lihat contoh pendaftaran dari panel](docs/panduan-penggunaan.md#menambahkan-proyek-di-herdr).

Cek alias yang sudah terdaftar dengan `ork project list`. Untuk proyek Git, setiap alias menunjuk langsung ke folder utama satu repo Git. Bila folder induk memuat beberapa repo, pilih subfolder repo yang aktif. Ork tidak mendaftarkan subfolder secara otomatis.

```sh
ork project list
ork project add repository ~/dev/repository/aplikasi
ork project info repository
```

Jika ragu, jalankan `git -C ~/dev/repository/aplikasi rev-parse --show-toplevel`. Gunakan path hasilnya. Jika root sudah terdaftar, gunakan alias yang ada.

Untuk mengganti nama proyek di Ork, buka **Board → Semua proyek**, pilih [**Edit alias**](docs/panduan-penggunaan.md#mengubah-alias-proyek) lalu **Simpan alias**. Perintah terminal yang setara adalah `ork project rename repository backend`. Folder dan riwayat tugas tetap ada.

Untuk menonaktifkan alias, buka **Ork → Board → Semua proyek**, klik **Hapus** di samping alias lalu pilih [**Hapus proyek**](docs/panduan-penggunaan.md#menghapus-proyek-dari-daftar). Di terminal, jalankan `ork project remove repository`. Ork menolak jika masih ada tugas yang belum selesai atau sesi terkait yang aktif. File, direktori, riwayat dan konfigurasi lama tetap ada. Daftarkan kembali dengan alias, root dan jenis proyek yang sama untuk mengaktifkannya. Selama proyek nonaktif, alias dan foldernya tetap terikat.

## Proyek tanpa Git

Panel mengenali **Folder biasa** secara otomatis. Di terminal, gunakan `--no-git` pada direktori proyek yang sudah ada. Misalnya, untuk mendaftarkan folder dokumentasi terpisah dari repo aplikasi, jalankan

```sh
ork project add panduan ~/dev/repository/docs --no-git
ork project info panduan
ork project base panduan
```

Ork menyimpan jenis proyek sebagai `folder`. Perintah `project base` menampilkan sidik jari `folder:…` untuk folder biasa atau SHA commit untuk repo Git. Pendaftaran proyek tidak menjalankan `git init` atau membuat commit.

Jika kamu meminta perubahan, Ork menyalin isi folder ke `$ORK_HOME/checkouts/ID_TUGAS`. Worker mengedit salinan tersebut. [Aturan pemeriksaan dan batasan](docs/local-write.md).

Gunakan folder proyek khusus. Pemeriksaan membaca isi file, dan mode tulis memerlukan ruang untuk satu salinan penuh per tugas. Folder besar atau berisi data sensitif sebaiknya dipersempit ke subfolder yang memang diperlukan. Ork menolak mode folder di dalam repo Git, serta menolak penyalinan jika ada symlink, file khusus, atau repo Git bersarang.

## Tampilan Herdr

### Melihat agen di sidebar kiri

Buka **Herdr → sidebar kiri → Explorer**, tepat di bawah **Spaces**. Claudia tampil paling atas. Setiap worker yang dipanggil lewat Ork muncul di bawah alias proyeknya. Bila nama folder berbeda, Explorer juga menampilkannya, misalnya **proyek · academic**.

- [Klik judul bertanda panah](docs/panduan-penggunaan.md#melipat-bagian-sidebar) untuk melipat atau membuka **Explorer**, **Koordinator**, **Proyek** dan setiap alias. Bagian di panel Ork kanan juga bisa dilipat. Pilihanmu bertahan selama panel dimuat, termasuk saat berpindah tab dan menyegarkan data.
- Klik nama agen untuk berpindah ke terminalnya. Sorotan aksen tema menandai terminal yang sedang kamu lihat. Jika ruang cukup, label **Dibuka** muncul di samping nama. Ork memeriksa ulang identitas sesi sebelum berpindah. Klik tidak mengirim perintah atau pesan.
- Baca judul tugas, tahap dan progres terakhir di bawah nama worker. Arahkan kursor ke baris untuk melihat keterangan lengkap. Jika ruang cukup, durasi muncul di ujung kanan baris status dengan `m` untuk menit, `j` untuk jam dan `h` untuk hari.
- **Kerja** dan **Siaga** menunjukkan aktivitas agen. **Tinjau** dan **Selesai** mengikuti status tugas Ork. Di bagian atas Explorer, **Input** menghitung terminal yang menunggu masukan dan **Putusan** menghitung pertanyaan Claudia dan worker yang menunggu jawabanmu di Inbox.

Explorer diperbarui saat data Ork berubah. Klik **↻** untuk memeriksa ulang. Saat sidebar sangat sempit, agen tampil sebagai ikon. Geser pembatas di bawah Spaces untuk mengatur ruang daftar. Sesi yang telah dilepas hilang dari Explorer dan riwayat tugasnya tetap ada di **History**. Gunakan `ork explorer --json` untuk memeriksa data daftar di terminal.

### Panel Ork di kanan

Di kanan atas, pilih **Inbox** atau **Kanban** untuk membuka [jendela tersendiri](docs/panduan-penggunaan.md#inbox-dan-kanban-di-bilah-atas). Tekan **Esc** untuk kembali. Klik **Ork** untuk membuka atau menutup sidebar kanan berisi **Board**, **History** dan **Monitor**. Panah **›** di samping ikon refresh juga menutupnya. Terminal akan memakai ruang yang tersedia. Herdr mengingat lebar dan posisi buka atau tutup saat jendela dibuka kembali.

Ikon **↻** dengan keterangan **Segarkan** membaca ulang data lokal. Untuk mengambil data baru dari GitHub, GitLab dan ClickUp, gunakan **Inbox → Referensi → Sinkronkan**.

![Tombol Inbox, Kanban dan Ork di kanan atas Herdr](docs/navigation.png)

- **Board** menyediakan pemilih **Semua**, **Koordinator**, **Agen** dan **Tugas**, mengelompokkan agen per proyek lengkap dengan jenis proyek, mode, tahap dan folder kerja, serta menampilkan pesan yang belum dikonfirmasi. [Saring tugas berdasarkan proyek atau status](docs/panduan-penggunaan.md#menyaring-tugas-dan-membaca-riwayat). Klik kartu agen atau tugas untuk melihat detail proyek, izin tulis otomatis, daftar file, lokasi salinan, hasil tes dan bukti. Status proses bisa siaga sementara tugas masih menunggu keputusan.
- Dari **Board**, buka [Alur kerja dan templat](docs/workflow.md) untuk menyusun tahap paralel dan dependensi. Gunakan [Memori proyek](docs/kolaborasi.md) untuk menyetujui catatan. Worker dalam satu permintaan dapat bertukar pesan teknis yang juga terlihat oleh Claudia.
- Gunakan [`ork catalog e2e api web`](docs/e2e.md) untuk menyusun draf. Setelah izin diberikan, Ork memeriksa POST, respons, aturan yang disetujui dan teks hingga empat halaman. Kasus yang diperbaiki dan dikonfirmasi menjadi regresi otomatis. Perbedaan menahan konfirmasi meskipun suite setiap proyek lulus.
- Claudia bisa [menambahkan prasyarat tugas yang masih antre](docs/smart-queue.md#menyesuaikan-rencana-saat-tugas-masih-antre) dan [mengembalikan laporan yang perlu dikoreksi](docs/kolaborasi.md#menyelesaikan-konflik-antar-worker). Claudia juga [membandingkan makna laporan antar-worker](docs/kolaborasi.md#membandingkan-perilaku-tanpa-kunci) tanpa konfigurasi kunci. Untuk perhitungan Python, JavaScript, TypeScript dan PHP, Ork [membuat skenario dari contoh tes bersama atau kontrak OpenAPI](docs/tes-gabungan.md#skenario-otomatis-lintas-bahasa) lalu membandingkan keluarannya saat integrasi. Periksa [hasil sementara dan tes wajib](docs/verifikasi-tugas.md#bukti-sementara-dan-hasil-akhir), perbedaan kontrak dan penerimaan jawaban Inbox melalui `ork timeline R1`.
- [Review kode independen](docs/review.md) aktif otomatis untuk tugas tulis baru DEV, BE dan FE yang dibuat Claudia saat slot mencukupi. Sesudah dua perbaikan otomatis, Claudia dapat memberi satu kesempatan tambahan jika sisa temuan berkurang dan diagnosis baru tersedia. Ork menjeda perbaikan jika isi salinan tetap sama. Periksa [interupsi Inbox dan putaran review](docs/kolaborasi.md#mengukur-interupsi-inbox) di **History → Ringkasan lokal** atau `ork metrics --request R1`.
- Di **Detail tugas**, kamu juga bisa mengaktifkan review sebelum laporan pertama. Untuk meninjau penerapan lokal, pilih [Lihat diff](docs/diff.md) setelah review akhir.
- Worker bisa [berkonsultasi langsung dengan Claudia](docs/kolaborasi.md#penyaringan-dan-penggunaan-ulang-keputusan) tanpa membuka Inbox. Claudia dan worker [memilih cara teknis yang aman dalam cakupan tugas](docs/panduan-penggunaan.md#keputusan-teknis-claudia) dan menjelaskan alasannya. Keputusan produk, perubahan kriteria, perluasan cakupan dan pilihan berisiko tinggi tetap memerlukan keputusanmu.
- **Inbox → Perlu dijawab** menampilkan konfirmasi pekerjaan dari Claudia dan worker secara otomatis. [Baca konteks, contoh dan dampak](docs/panduan-penggunaan.md#membandingkan-pilihan-jawaban). Gunakan **Tanya lagi → Kirim pertanyaan** untuk berdiskusi dalam percakapan yang sama. Untuk pertanyaan cek ulang QA, cocokkan ID pada **Cek ulang QA** dengan tugas yang dimaksud atau cari ID itu. Untuk memutuskan, pilih opsi atau isi **Jawaban sendiri**, lalu klik **Konfirmasi & lanjutkan**. Agen asal menerima keputusan dan melanjutkan pekerjaan. Periksa **Menunggu agen** untuk diskusi aktif dan **Sudah dijawab** untuk riwayat. Buka **Ide** untuk usulan dan **Referensi** untuk daftar konektor. Dialog kepercayaan folder dan izin alat tetap muncul di tab agen terkait.
- **Kanban** menampilkan **Antrean → Perlu dijawab → Dikerjakan → Selesai**. Di **Ork → History**, **Ringkasan lokal** mencakup semua proyek meski kamu memfilter **Aktivitas terbaru**.
- **Monitor** menampilkan slot worker, ruang disk data Ork, beban CPU komputer, kuota dan token Codex serta durasi, CPU dan RAM tiap worker Codex yang terukur. Pilih [Salinan kerja → Periksa ruang](docs/cleanup.md) untuk melihat salinan yang bisa dihapus. Klik **Atur batas** untuk mengubah kapasitas dan ambang peringatan. Bawaan disk 90% terpakai dan CPU 90% selama sekitar 20 detik. [Panduan Monitor](docs/monitor.md).
- Gunakan **Segarkan** untuk memperbarui kondisi proses yang berubah di luar Ork. Tombol **Intip** dan **Fokus** memeriksa ulang identitas terminal. Jika ragu, periksa `ork recover --preview`.

## Memeriksa bukti satu tugas

Gunakan `ork catalog scan ALIAS` untuk menemukan petunjuk pengujian. Katalog mengusulkan `pnpm run <skrip>` untuk skrip yang dikenali di `package.json`. Setelah [menyetujui alat proyek](docs/katalog-proyek.md), jalankan `ork verify preview ALIAS --job FE --path src/form.js`. Sesuaikan alias, peran dan file. Periksa kriteria wajib sebelum membuat tugas.

Saat worker menerima tugas tulis, [pemeriksaan awal](docs/lingkungan-development.md) menjalankan perintah langsung wajib yang sesuai di salinan sementara. Gunakan `"preflight": false` pada alat yang tidak boleh diulang. Ork dapat menyiapkan dependensi, SQLite dan server uji sesuai izin katalog. Bandingkan `preflight` dengan `runs[].baseline_comparison` pada hasil akhir.

Di **Board → Detail tugas → Riwayat verifikasi**, pilih dua percobaan untuk membandingkan hasil. `ork verify status TASK` menunjukkan [bukti, penghambat dan cara menguji ulang](docs/verifikasi-tugas.md). Perubahan isi, arahan atau worker dapat membuat hasil lama usang.

Jika semua hasil pengujian dan QA cocok 100% dengan kriteria tahap ini dan buktinya lengkap, worker langsung melapor dan Claudia melanjutkan review tanpa [meminta persetujuan cek ulang di Inbox](docs/panduan-penggunaan.md#menentukan-dan-mengulang-tes). Untuk beberapa tugas tulis, pengguna dapat [mendelegasikan konfirmasi tes gabungan kepada Claudia dan reviewer](docs/tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer).

Untuk menguji perubahan QA bersama hasil DEV yang sudah ditinjau, jalankan [`ork qa TASK PLAN.json --server SERVER.json`](docs/qa-browser.md#menjalankan-server-untuk-salinan-gabungan) dari terminal kontrol. Server sementara memakai salinan gabungan lokal. Saat mengulang skenario itu, pertahankan `--server` dan ikuti `criteria[].retry` pada `ork verify status TASK`. Jika worker melaporkan `BLOCKED`, [Claudia memeriksa penyebabnya](docs/recovery.md#pemulihan-worker-oleh-claudia) dan mengirim langkah berikutnya ke sesi yang sama. Bila perlu keputusanmu, cukup jawab di Inbox.

Gunakan [lab API lokal](docs/laboratorium.md) untuk mengulang laporan dengan data fiktif. [Laporan mutu dan kapasitas](docs/mutu.md) membantu menilai aturan arsitektur, pekerjaan berulang dan waktu tunggu. Semua eksekusi berlangsung di komputer lokal.

## Dua repo dalam satu permintaan

Misalnya, jika daftar alias berisi `proyek` dan `repository`, tulis di tab koordinator

> Analisis alias `proyek` dan `repository` secara paralel. Untuk setiap proyek jalankan dua worker baca. Worker pertama periksa alur utama. Worker kedua periksa tes dan risiko regresi. Sertakan SHA, bukti dan hasil tes. Tinjau empat laporan itu dan rangkum per proyek.

Batas awal empat worker aktif per basis data. Ubah ke 1–32 lewat **Ork → Monitor → Atur batas → Maksimum worker → Simpan** atau jalankan `ork limits --max-workers 6` untuk enam slot. Claudia tidak memakai slot. Sesi hidup yang menunggu tetap memakai slot. Jika Herdr Core mengonfirmasi terminal worker sudah `finished`, [slotnya kembali otomatis](docs/monitor.md#saat-terminal-worker-berhenti) untuk semua provider, termasuk ketika **Lepas otomatis** nonaktif. Gunakan `ork status` untuk melihat `session_id`. Untuk satu sesi yang sudah selesai, jalankan `ork release ID_SESI` dari terminal kontrol. Pilihan **Monitor → Worker aktif → Atur batas → Lepas otomatis** awalnya nonaktif. Aktifkan dengan **Aktifkan → Simpan** atau `ork limits --auto-release on`. Selama MCP Claudia terbaru berjalan, pilihan ini berlaku untuk worker Codex yang memenuhi syarat, termasuk sesi lama. Lepaskan worker Claude Code dan AGY secara manual setelah memeriksa terminalnya. Riwayat dan salinan kerja tetap tersedia.

Jika worker Codex macet, [Claudia dapat melepas sesi siaga](docs/monitor.md#penilaian-claudia-saat-worker-macet) setelah menilai progres, meskipun **Lepas otomatis** nonaktif. Baca alasannya di **Board → Detail tugas → Linimasa**. Untuk laporan QA yang belum terikat keputusan, **Monitor → Worker aktif → Lanjutkan QA** tetap tersedia sebagai [cadangan manual](docs/recovery.md#melanjutkan-laporan-blocked-pada-sesi-qa-yang-sama).

Claudia dapat [menutup tugas baca terhambat](docs/recovery.md#membatalkan-tugas-baca-terhambat) tanpa konfirmasi tambahan bila sesi worker sudah berakhir dan bukti pekerjaan pengganti menunjukkan pemeriksaan lama tidak lagi diperlukan. Kanban menampilkan **Dibatalkan** dan laporan lama tetap tersedia.

**[Smart Queue](docs/smart-queue.md)** menjalankan tugas yang dijadwalkan Claudia ketika dependensi siap dan ada slot. Lihat **Ork → Board → Detail tugas** untuk prioritas dan dependensi. Tugas manual tetap menunggu instruksi. Untuk alur BE lalu FE, Claudia memeriksa hasil BE lewat `review_dependency` agar FE dapat membacanya di salinan kerja. Untuk perubahan Git, setelah seluruh tes katalog dan reviewer yang aktif lulus, Claudia langsung menyelesaikan review akhir dan [membuat PR atau MR](docs/tes-gabungan.md#dari-tes-gabungan-ke-pr).

Untuk melihat pengaturan, jalankan `ork limits`. Gunakan `ork monitor` untuk membaca CPU dan disk, serta `ork usage` untuk mengukur token sesi Codex di Ork dan melihat informasi kuota terakhir dari riwayat lokal Codex. Biaya tidak dihitung. Saat layout `ork-codex` aktif, Herdr tetap memeriksa CPU dan disk meski sidebar kanan ditutup.

## Menyisipkan arahan saat worker bekerja

Kirim arahan ke Claudia lewat tab koordinator. Misalnya

> Claudia, minta Gemma memakai Product Design dan $impeccable saat memeriksa tabel desktop dan ponsel. Lanjutkan pekerjaan yang sedang berjalan dan konfirmasi kalau pesannya sudah diterima.

Claudia mencari worker aktif lewat `status`, lalu memakai MCP `ork.steer`. Worker membaca revisi instruksi yang baru dan mengonfirmasi penerimaan tanpa memulai tugas baru. Tugas, direktori, izin dan daftar file tetap sama. Konfirmasi penerimaan tampil di **Herdr → Ork → History**. Laporan akhir tetap perlu ditinjau.

- Jika tugas masih ditinjau, minta Claudia meneruskan revisi dalam cakupan semula. Claudia menyertakan `report_id` aktif pada [`steer`](docs/recovery.md#meminta-revisi-saat-tugas-ditinjau). Worker melanjutkan tugas yang sama dan mengirim laporan baru. Laporan lama tetap bisa dibaca.
- `sent` berarti Herdr menerima pengiriman. Tunggu `acked` untuk memastikan worker mengakui revisinya. Claudia menerima event `steer_ack`.
- Jika worker sedang menunggu keputusan atau dialog, selesaikan pertanyaan itu lewat jalur biasa. Jangan kirim arahan sebagai jawaban dialog.
- Jika sesi Claudia masih memakai alat versi lama, simpan draf lalu pilih **Board → Perbarui Claudia → Lanjutkan** saat Claudia siaga. Worker aktif tetap berjalan.

[Lihat cara kerja dan pemulihan pesan](docs/recovery.md) · [Bukti uji langsung](docs/steering-checks.json)

## Perubahan lokal dengan izin otomatis

Contoh pesan untuk Claudia

> Tolong perbaiki validasi formulir di proyek repository. Identifikasi file yang perlu diubah, implementasikan di worktree, jalankan tes lalu tinjau hasilnya.

1. Claudia mengenali permintaan analisis atau perubahan. Untuk analisis, worker membaca proyek tanpa membuat salinan. Jika cakupan perubahan belum jelas, Claudia dapat meminta worker baca menemukan file yang relevan.
2. Claudia membuat tugas perubahan melalui MCP `create_task` dengan `mode=write` dan daftar file relatif di `paths`. Ork memeriksa lokasi, mencatat basis dan izin, lalu membuat worktree Git terpisah atau salinan folder biasa. Tugas bisa langsung dijalankan tanpa `ork approve-write`.
3. Lihat **Herdr → Board → Detail tugas**. Label **Izin tulis otomatis** menampilkan jumlah file. Daftar file dan folder kerja ada di bawahnya. Claudia mengulas laporan, bukti dan tes. Ork memeriksa perubahan terhadap cakupan yang dicatat.
4. Untuk beberapa tugas tulis, [setujui perintah tes per proyek](docs/katalog-proyek.md#izin-tes-gabungan) sekali. Claudia menugaskan satu [agen tes gabungan](docs/tes-gabungan.md#agen-pelaksana-tes-gabungan) per putaran dan menangani kegagalan. Sediakan satu slot untuk `INTEGRATION`. Jika bukti kurang, Claudia [meminta bantuan worker lain](docs/smart-queue.md#bantuan-investigasi) dan memutuskan [diagnostik serta perbaikan tes usang](docs/local-write.md#perubahan-skrip-tes-oleh-claudia). Pilihan di luar kewenangannya masuk ke Inbox. Jika jatah habis dan tindakan sudah jelas, Claudia dapat [menambah satu putaran lagi](docs/tes-gabungan.md#jika-jatah-otomatis-habis) dalam izin yang sudah ada. Untuk perubahan Git, setelah semua tes katalog dan [reviewer yang diaktifkan](docs/tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer) lulus, Claudia langsung melanjutkan ke review akhir tanpa klik Board. Untuk folder biasa tanpa delegasi atau rencana manual, klik **Board → Tes gabungan siap dikonfirmasi**, periksa bukti dan pilih **Konfirmasi hasil ini**. Jika katalog berubah, Claudia dapat [menguji ulang dengan izin terbaru](docs/tes-gabungan.md#saat-katalog-berubah). Rencana manual lewat `ork integration run R1 tes.json` tetap tersedia. Satu tugas tulis dapat ditinjau setelah pemeriksaan yang aktif lulus.
5. Untuk permintaan perubahan Git baru dengan `origin` dan akses penyedia yang sesuai, setelah review akhir Claudia membuat branch serta commit, melakukan push, memeriksa SHA dan membuka [PR atau MR](docs/pengiriman-git.md). Tinjau lewat tautan dari Claudia. Jika nama branch sudah dipakai di remote, ikuti [pemulihan benturan branch](docs/pengiriman-git.md#jika-nama-branch-berbenturan) untuk memilih nama baru tanpa menimpa branch lama. Jika hanya ingin hasil lokal, tulis “cukup lokal, jangan push” saat memberikan tugas.
6. Untuk penerapan ke folder asal, pilih **Lihat diff**. Jika ada beberapa hasil untuk proyek yang sama, klik **Tinjau bersama**. Periksa file sebelum memilih **Terima → Terapkan ke sumber** atau **Tolak → Konfirmasi tolak**. Setelah menerapkan, gunakan [Tinjau pemulihan](docs/diff.md#restaurasi-setelah-penerapan) untuk memeriksa perubahan balik.

**Jika tugas lama tertahan di antrean**, minta Claudia melanjutkan ID tugas yang sama. Untuk tugas tulis dengan `approval=needs_scope`, Claudia menentukan file yang relevan dan menyertakannya saat `dispatch`. Ork menyiapkan izin otomatis dan salinan kerja tanpa tugas pengganti atau persetujuan terminal. Jika worker sudah berjalan, Claudia cukup mengikuti perkembangannya.

Repo Git harus bersih. Jika ada perubahan lokal, Ork berhenti sebelum membuat worktree. Ork mempertahankan file asli, worktree, dan hasil review. Pengiriman PR atau MR tidak memerlukan persetujuan tambahan di Inbox. Penerapan ke folder asal, merge dan deploy tetap terpisah. [Rincian untuk operator](docs/local-write.md).

## GitHub, GitLab, ClickUp

Klik **Herdr → Inbox → Referensi → Sinkronkan**. Ketiga layanan memakai MCP yang sudah terhubung ke Codex. Lihat status serta daftar alat dengan `ork tools`. Nonaktifkan satu sumber dengan `ork tools disable github` dan aktifkan lagi dengan `ork tools enable github`. Daftar pribadi mencakup MR yang mencantumkanmu sebagai reviewer, tugas ClickUp yang ditugaskan kepadamu dan PR yang meminta review darimu. Pilih sumber atau ketik pencarian, lalu klik **Buka** untuk melihat detail di layanan asal.

Dari terminal kontrol, pilih satu perintah sesuai kebutuhan.

```sh
ork sync --mine
ork sync gitlab
ork sync clickup
ork sync github
```

Koordinator juga bisa menerima pesan seperti “Sinkronkan GitLab dan ringkas permintaan review saya.” Referensi bersifat baca-saja. Ork tidak otomatis membuat tugas. Saat layanan gagal atau kuota habis, Inbox menandai data tersimpan dan sumber lain tetap bisa diperbarui. Ulangi sinkronisasi sesudah waktu tunggu yang ditampilkan. [Panduan koneksi, cakupan proyek dan list, status, serta impor](docs/connectors.md).

## Instalasi ulang dan data

Untuk instalasi baru, siapkan Git, Python 3.12+, Herdr Core, Herdr App dan CLI pilihan. Codex dipakai secara bawaan dan diperlukan untuk sinkronisasi Inbox. Jika ingin memilih Claude Code atau AGY, pasang `claude` atau `agy` lalu masuk ke akun masing-masing. Jalankan `ork models` untuk memeriksa CLI yang terdeteksi. Buka Herdr App setidaknya sekali untuk menyiapkan konfigurasi. Jalankan dari folder ini

```sh
python3 install.py
ork doctor
ork start
```

Untuk [QA browser](docs/qa-browser.md#menyiapkan-lingkungan-uji), gunakan Python dari virtualenv Playwright setiap kali memasang ulang. Opsi `-I` pada launcher mengabaikan paket di direktori pengguna.

Launcher di `~/.local/bin/ork` merujuk folder sumber ini. Jika dipindahkan, jalankan ulang instalasi dari lokasi baru. Installer melindungi salinan yang diubah secara manual. CLI menyimpan data di `~/.local/share/ork` dengan SQLite dan WAL. Gunakan lokasi standar untuk panel harian. Direktori uji CLI dan panel harian memiliki registrasi terpisah. Gunakan `ork --home /path/khusus ...` atau `ORK_HOME` untuk uji CLI terpisah. Pilih direktori privat dengan izin 0700.

Data lokal mencakup brief, laporan, keputusan, path, judul dan tautan. Jangan menyertakan kredensial. Gunakan repo tepercaya. Setiap CLI memerlukan akses ke layanan model yang dipilih. Pastikan konten proyek boleh diproses oleh provider tersebut. Pemisahan peran MCP berlaku untuk alat yang disediakan Ork dan tidak menggantikan kontrol akses sistem.

## Verifikasi

Jalankan `python3 -B tests/check_architecture.py` untuk [menguji batas impor, transaksi, pemulihan diff, persiapan salinan, laporan, kapasitas QA dan Board](docs/verification.md#regresi-arsitektur-lokal) dengan data sementara. Tambahkan `structure`, `p0`, `p1` atau `p2` untuk menjalankan satu tahap. Untuk seluruh pengujian, gunakan perintah berikut.

```sh
python3 -B -m unittest discover -s tests -v
node --test tests/panel.mjs
herdr-app check herdr/mods/ork-codex
```

Pengujian Python menggunakan repo sementara dan simulasi konektor. Jalankan tes dari lingkungan Playwright agar tes browser lokal ikut berjalan. Node menguji tampilan, interaksi dan perintah panel dengan antarmuka Herdr yang disimulasikan. Lihat [catatan verifikasi](docs/verification.md) untuk hasil terpisah pada terminal nyata.
