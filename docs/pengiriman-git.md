# Mengirim hasil review ke Git

[Indeks](README.md) · [Review kode](review.md) · [Diff dan pemulihan](diff.md) · [Tes gabungan](tes-gabungan.md)

## Review PR atau MR dari Claudia

Untuk permintaan perubahan Git baru, Claudia menyiapkan branch, membuat commit, melakukan push dan membuka satu PR GitHub atau MR GitLab per proyek yang berubah. Kamu bisa langsung meninjau hasil melalui tautan dari Claudia. Tidak ada konfirmasi tambahan di Inbox untuk pengiriman ini. Claudia tidak melakukan merge atau deploy.

Contoh pesan di tab **Claudia** untuk proyek dengan branch sumber `main`

> Perbaiki validasi tanggal di proyek api dan uji kasus tanggal kosong. Gunakan branch fitur/validasi-tanggal dengan tujuan main.

Sesudah review akhir, Claudia mengembalikan tautan PR atau MR, branch sumber dan tujuan, serta SHA commit. Periksa diff dan hasil CI di penyedia Git. Untuk pekerjaan lokal, sertakan “cukup di salinan lokal, jangan kirim ke remote” pada permintaan. Analisis, draf rencana, folder biasa, pekerjaan berkala dan riwayat tugas tidak memicu pengiriman. Untuk hasil lama, minta pengiriman dengan ID permintaan dan alias yang tepat.

Untuk beberapa tugas tulis, [tes gabungan otomatis yang lulus 100%](tes-gabungan.md#dari-tes-gabungan-ke-pr) dilanjutkan ke review akhir tanpa klik Board. Setelah menerima `delivery_ready`, Claudia memeriksa `pr_status` untuk setiap alias di `git_projects`. Event itu menandakan kesiapan untuk mengirim. Bukti publikasi adalah `state=published` dan tautan dari penyedia.

Sebelum membuat draf, mengganti branch, membuat commit, melakukan push atau menerbitkan PR/MR, Ork memeriksa ulang hasil gabungan terbaru untuk pengiriman Claudia. Semua cek harus lulus, bukti harus sesuai dengan konfirmasi dan reviewer wajib harus lulus. Catatan manual saja tidak cukup untuk pengiriman Claudia dengan beberapa penulis. Jika tes dijalankan di luar Ork, gunakan [pengiriman manual](#pengiriman-manual-dari-terminal-kontrol) setelah memeriksa buktinya.

### Prasyarat

- Gunakan repo tepercaya dengan satu URL push `origin` di GitHub.com atau GitLab.com. Siapkan identitas Git, akses push dan akun CLI yang sesuai. Periksa login dengan `gh auth status --hostname github.com` atau `glab auth status --hostname gitlab.com`. Login saja belum memastikan izin tulis untuk tiap repo. Jika menggunakan agen SSH atau lokasi konfigurasi khusus, Ork meneruskan `SSH_AUTH_SOCK`, `GH_CONFIG_DIR` dan `GLAB_CONFIG_DIR` ke MCP Claudia. Branch tujuan harus menunjuk SHA basis yang ditinjau. Sinkronisasi Inbox tetap terpisah.
- Semua tugas tulis aktif pada permintaan harus selesai review akhir (`done`). Pemeriksaan wajib, reviewer yang diaktifkan dan [konfirmasi tes gabungan](tes-gabungan.md) untuk beberapa penulis tetap berlaku. Simpan seluruh salinan kerja sampai pengiriman selesai. Kamu bisa meninjau PR tanpa menerapkan diff ke folder asal.
- Pada Claudia yang sudah berjalan, simpan draf percakapan dan pilih **Ork → Board → Perbarui Claudia → Lanjutkan** saat siaga jika masih memakai versi lama. [Periksa status sesi](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan). Worker tidak mendapat alat pengiriman.

### Alat MCP Claudia

1. `prepare_pr(request_id, project, title, body)` membuat draf lokal dengan `prepared_by="Claudia"`. Claudia menyusun judul dan uraian untuk reviewer, termasuk hasil tes dan batas pengujian. Opsi `message` mengatur pesan commit, dengan judul sebagai nilai awal. Opsi `branch` dan `target` mengganti branch awal `ork/R1-api` dan branch tujuan awal yang mengikuti sumber atau `main` pada HEAD terlepas. Ork menolak benturan nama branch lokal dan baris perintah seperti `/merge` di deskripsi MR sebelum menyimpan draf. Claudia bisa memperbaiki draf tanpa mengganti branch yang ada.
2. Claudia memeriksa tujuan, isi, bukti dan revisi draf. `publish_pr(request_id, project, revision)` menjalankan langkah yang masih diperlukan dari `draft`, `committed` atau `pushed`. Sebelum membuat commit, Ork membaca branch di remote dan mencocokkan SHA tujuan dengan basis review. Jika nama branch berbenturan, draf tetap berstatus `draft`. Ork memeriksa lagi revisi, salinan dan tujuan saat push serta mencocokkan SHA remote sesudahnya. Branch aktif dan indeks sumber tetap di tempatnya. Pembuatan commit memakai `git commit-tree`. Jalankan pemeriksaan wajib proyek sebelum pengiriman karena hook commit tidak dijalankan. Hook `pre-push` tetap berlaku.
3. `pr_status(request_id, project)` membaca draf tersimpan tanpa menghubungi remote. `missing` berarti belum ada draf. Saat `published`, panggilan ulang mengembalikan hasil tersimpan tanpa membuat publikasi kedua. Pada `pushing`, `publishing` atau `uncertain`, [periksa status pengiriman](#jika-pengiriman-terputus) sebelum melanjutkan.
4. Jika nama branch berbenturan, Claudia membaca `pr_status` lalu memakai `change_pr_branch(request_id, project, revision, branch)` dengan nama baru sesuai ketentuan proyek dan permintaanmu. Contohnya, `change_pr_branch("R1", "api", 1, "fitur/status-baru")` mengubah revisi 1 menjadi 2. Ork memeriksa nama baru secara lokal dan di remote. Tindakan ini tidak melakukan push. Claudia memeriksa kembali draf sebelum memanggil `publish_pr` dengan revisi baru. Untuk status `committed`, lihat [pemulihan benturan branch](#jika-nama-branch-berbenturan).

Satu pasangan permintaan dan proyek hanya memiliki satu draf. Jika kamu membuat, menyunting, menyusun ulang atau melanjutkan pengiriman dari CLI, langkah selanjutnya tetap di terminal kontrol. `ork delivery show R1 api` hanya membaca dan tidak mengambil alih draf Claudia.

## Pengiriman manual dari terminal kontrol

Untuk mengurus pengiriman sendiri, minta Claudia berhenti setelah review lokal. Ganti `R1` dan `api` dengan ID permintaan dan alias proyek Git dari `ork status`. Perintah `rebranch`, `push` dan `publish` menghubungi remote. Pembuatan draf dan commit manual tetap lokal.

### 1. Susun draf

Tunggu review akhir sampai semua tugas tulis aktif dalam permintaan berstatus `done`. Untuk beberapa tugas tulis, selesaikan juga konfirmasi tes gabungan. Tinjau [diff](diff.md) setiap hasil sebelum mengirimnya.

```sh
ork delivery draft R1 api
ork delivery show R1 api
```

Periksa hasil JSON berikut.

- `state` bernilai `draft`. `revision` awal bernilai `1`. `show` membaca salinan tersimpan meskipun sumber sudah berubah.
- `evidence.base_sha` menunjukkan basis Git. `evidence.tasks` memuat ID tugas, revisi, ID laporan, ringkasan, daftar file, bukti, hasil cek, batas pengujian, dan hash hasil review. `evidence.integration` memuat hash dan keterangan tes gabungan bila diperlukan.
- `branch` awal bernama `ork/R1-api`. `target` mengikuti branch sumber, atau `main` jika HEAD terlepas. `remote` awal bernama `origin`. Periksa URL push, penyedia, dan repo di `destination`. Jika remote belum ada, nilainya `null`. Kamu masih bisa membuat commit lokal.
- `message` berisi pesan commit. `title` dan `body` berisi draf PR atau MR. Periksa ringkasan laporan, nama file, hasil tes, dan informasi privat sebelum menerbitkannya.

Ork menyimpan draf di tabel SQLite `git_drafts` dalam direktori data Ork. Mengulang `draft` untuk pasangan yang sama akan ditolak. Untuk proyek lain, buat draf terpisah.

### 2. Sunting draf

Gunakan angka `revision` yang sudah kamu periksa untuk setiap tindakan berikutnya. Angka dalam contoh mengikuti urutan perintah. Jika perubahan ditolak, baca ulang dengan `show`. Jangan mengambil revisi terbaru secara otomatis untuk menjalankan tindakan.

```sh
ork delivery edit R1 api 1 --branch fitur/status --target main --remote origin \
  --message 'Perbarui status peserta' --title 'fix(api): perbarui status peserta'
ork delivery show R1 api
```

Contoh ini mempertahankan isi `body` dan menghasilkan revisi `2`. Tambahkan `--body 'Isi lengkap PR atau MR'` untuk menggantinya. Enam opsi suntingan juga tersedia saat membuat draf. Penyuntingan teks tidak mengubah bukti review.

Jika bukti berubah sebelum commit, periksa lagi hasilnya. Untuk menyusun ulang draf dan mengganti seluruh suntingan lama, jalankan `ork delivery refresh R1 api REVISI`. Ganti `REVISI` dengan angka dari `show`. Periksa draf baru sebelum melanjutkan.

### 3. Buat branch beserta commit lokal

```sh
ork delivery commit R1 api 2
```

Pastikan `state` menjadi `committed` dan salin `commit_sha`. Di repo sumber, jalankan `git show fitur/status` untuk memeriksa satu commit tersebut. Ork membuat branch baru dari basis review dengan indeks sementara. Branch aktif, indeks sumber, dan file kerja tetap di tempatnya. Ork memakai identitas Git lokal dan `git commit-tree`. Jalankan pemeriksaan commit yang diwajibkan proyek terlebih dahulu karena langkah ini tidak menjalankan hook commit. Pesan commit terkunci setelah langkah ini. Jika nama branch berbenturan di remote, gunakan [pemulihan benturan branch](#jika-nama-branch-berbenturan).

- Pertahankan worktree tugas sampai pengiriman selesai. Ork memeriksa ulang isi salinan dengan hash yang disetujui. Semua perubahan proyek dalam permintaan masuk bersama. Hasil yang ditolak, dipulihkan, atau bertumpang tindih menghentikan pengiriman.
- Kamu bisa mengirim hasil langsung dari salinan yang sudah ditinjau. Jika sudah menerapkan diff, isi dan izin file sumber juga harus sesuai dengan titik pemulihan.
- Suntingan dan file staged di luar hasil tugas tetap di sumber. Jika file tugas berubah di sumber atau indeksnya, simpan pekerjaanmu dan periksa lagi. Jangan menimpa perubahan pengguna untuk melanjutkan pengiriman.
- Jika nama branch sudah dipakai, pilih nama baru lewat `edit`. Jika HEAD atau bukti review berubah, periksa kembali basis dan hasil tes.

### 4. Push setelah memeriksa tujuan

Sebelum push, kamu masih bisa menyunting `--remote` dan `--target` dengan `edit`. Gunakan nama remote yang sudah dikonfigurasi dan memiliki satu URL push. Ork menerima HTTPS tanpa kredensial atau SSH dengan pengguna `git` di GitHub.com dan GitLab.com. Untuk pengujian lokal, gunakan jalur absolut ke repo bare. Jika aturan Git `insteadOf` atau `pushInsteadOf` akan mengalihkan lagi URL pada `destination`, Ork menghentikan pengiriman.

```sh
ork delivery show R1 api
ork delivery push R1 api 3
```

Ork memeriksa SHA branch lokal, URL push, dan bukti review lagi. Branch tujuan di remote harus menunjuk `evidence.base_sha`. Ork mengirim `commit_sha` ke satu branch baru tanpa force, lalu mencocokkan SHA remote. Git tetap menjalankan hook `pre-push` proyek saat mengirim branch. Jika hook menolak, periksa kegagalannya sebelum mencoba lagi. Jika branch sudah menunjuk SHA yang sama, Ork cukup memeriksanya. SHA berbeda menghentikan tindakan. Setelah berhasil, `state` menjadi `pushed`. Belum ada PR atau MR.

### 5. Terbitkan satu PR atau MR

Setelah push, hanya `--title` dan `--body` yang masih bisa disunting. Periksa akun CLI dan isi yang akan dikirim. GitHub.com memerlukan `gh` dan GitLab.com memerlukan `glab` yang sudah terautentikasi. Koneksi [Inbox](connectors.md) terpisah dari pengiriman Git.

```sh
ork delivery show R1 api
ork delivery publish R1 api 5
```

Contoh memakai revisi `5` karena push mencatat awal dan akhir tindakan. Ork memeriksa kembali kedua branch remote sebelum menjalankan `gh api` atau `glab api` dengan satu permintaan POST. Perintah ini tidak melakukan push. Periksa `state=published` dan buka `url` untuk melihat hasilnya. Ork tidak melakukan merge atau deploy.

## Jika nama branch berbenturan

Ork memeriksa nama yang sama serta benturan awalan, misalnya `fitur` dengan `fitur/status`. Jika status masih `draft`, gunakan `change_pr_branch` melalui Claudia atau `ork delivery edit R1 api REVISI --branch fitur/status-baru` untuk mengambil alih secara lokal.

Branch lain bisa muncul sesudah pemeriksaan awal. Draf lama juga bisa sudah berstatus `committed` saat benturan ditemukan. Periksa branch lama, `commit_sha`, tujuan, bukti review dan riwayat percobaan push. Lanjutkan hanya jika hasil pengiriman sebelumnya sudah jelas. Claudia bisa memakai `change_pr_branch`. Untuk mengambil alih lewat terminal kontrol, jalankan perintah berikut dengan revisi dari `show`.

```sh
ork delivery show R1 api
ork delivery rebranch R1 api REVISI --branch fitur/status-baru
ork delivery show R1 api
```

Pada status `committed`, Ork hanya mengizinkan penggantian jika nama lama memang berbenturan di remote, branch lokal lama masih cocok dengan commit draf, dan nama baru tersedia. Ork membuat branch lokal tambahan pada SHA yang sama dan mempertahankan branch lama. Status tetap `committed`, revisi naik satu dan tidak ada push. Setelah memeriksa hasil, gunakan revisi baru untuk [push](#4-push-setelah-memeriksa-tujuan).

Jika remote sudah menunjuk `commit_sha` atau nama lama masih tersedia, lanjutkan melalui branch lama setelah memeriksa status. Jika branch lokal lama hilang atau berubah, basis atau bukti berubah, atau status sudah melewati `committed`, Ork menolak penggantian. Periksa keadaan repo dan penyedia tanpa menghapus branch atau menimpa pekerjaan lain. Pada versi sebelum fitur ini, perbarui Ork dan sesi Claudia lebih dahulu.

## Jika pengiriman terputus

Jalankan `ork delivery show R1 api` dan periksa kondisi repo sebelum mengambil tindakan lain. Hindari perubahan serentak selama pengiriman. Pemeriksaan Git dan permintaan ke penyedia berlangsung terpisah.

- Jika commit terputus, periksa branch lokal dengan `git show fitur/status`. Ork tidak mengganti branch yang sudah ada.
- Jika push gagal dan status kembali ke `committed`, cocokkan branch remote dengan `commit_sha`. Kamu bisa menjalankan `push` lagi dengan revisi yang sudah diperiksa.
- Jika `gh` atau `glab` tidak ditemukan, status kembali ke `pushed`. Siapkan CLI penyedia dan periksa akun sebelum mengulang `publish` dengan revisi baru.
- Jika status tertahan di `pushing`, `publishing`, atau `uncertain`, periksa branch dan daftar PR atau MR pada penyedia. Proses yang terputus bisa sudah berhasil di remote. Ork menahan tindakan lanjutan untuk mencegah pengiriman ganda. Selesaikan pemeriksaan dan pemulihan secara manual.

## Verifikasi lokal

Jalankan `python3.12 -B -m unittest -v tests.test_delivery.GitDelivery tests.test_startup` dari root Ork. Tes memakai SQLite, worktree dan remote bare sementara. Pembuatan commit dan push lokal memakai Git langsung. Sesi agen serta respons `gh` dan `glab` disimulasikan tanpa menerbitkan PR atau MR. Tes mencakup pengiriman setelah tes gabungan, penolakan hasil gagal atau tidak lengkap, benturan nama sebelum dan sesudah commit, pemulihan pada SHA yang sama serta penolakan sesi lama, draf manual, revisi usang dan publikasi ganda.
