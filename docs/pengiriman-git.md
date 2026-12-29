# Mengirim hasil review ke Git

[Indeks](README.md) · [Review kode](review.md) · [Diff dan pemulihan](diff.md) · [Tes gabungan](tes-gabungan.md)

Gunakan terminal kontrol terpisah. Ganti `R1` dan `api` dengan ID permintaan dan alias proyek Git dari `ork status`. Setiap pasangan memiliki satu draf lokal. Hanya `push` dan `publish` yang menghubungi remote. Jalankan masing-masing saat kamu siap.

## 1. Susun draf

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

## 2. Sunting draf

Gunakan angka `revision` yang sudah kamu periksa untuk setiap tindakan berikutnya. Angka dalam contoh mengikuti urutan perintah. Jika perubahan ditolak, baca ulang dengan `show`. Jangan mengambil revisi terbaru secara otomatis untuk menjalankan tindakan.

```sh
ork delivery edit R1 api 1 --branch fitur/status --target main --remote origin \
  --message 'Perbarui status peserta' --title 'fix(api): perbarui status peserta'
ork delivery show R1 api
```

Contoh ini mempertahankan isi `body` dan menghasilkan revisi `2`. Tambahkan `--body 'Isi lengkap PR atau MR'` untuk menggantinya. Enam opsi suntingan juga tersedia saat membuat draf. Penyuntingan teks tidak mengubah bukti review.

Jika bukti berubah sebelum commit, periksa lagi hasilnya. Untuk menyusun ulang draf dan mengganti seluruh suntingan lama, jalankan `ork delivery refresh R1 api REVISI`. Ganti `REVISI` dengan angka dari `show`. Periksa draf baru sebelum melanjutkan.

## 3. Buat branch beserta commit lokal

```sh
ork delivery commit R1 api 2
```

Pastikan `state` menjadi `committed` dan salin `commit_sha`. Di repo sumber, jalankan `git show fitur/status` untuk memeriksa satu commit tersebut. Ork membuat branch baru dari basis review dengan indeks sementara. Branch aktif, indeks sumber, dan file kerja tetap di tempatnya. Ork memakai identitas Git lokal dan `git commit-tree`. Jalankan pemeriksaan commit yang diwajibkan proyek terlebih dahulu karena langkah ini tidak menjalankan hook commit. Branch dan pesan commit terkunci setelah langkah ini.

- Pertahankan worktree tugas sampai pengiriman selesai. Ork memeriksa ulang isi salinan dengan hash yang disetujui. Semua perubahan proyek dalam permintaan masuk bersama. Hasil yang ditolak, dipulihkan, atau bertumpang tindih menghentikan pengiriman.
- Kamu bisa mengirim hasil langsung dari salinan yang sudah ditinjau. Jika sudah menerapkan diff, isi dan izin file sumber juga harus sesuai dengan titik pemulihan.
- Suntingan dan file staged di luar hasil tugas tetap di sumber. Jika file tugas berubah di sumber atau indeksnya, simpan pekerjaanmu dan periksa lagi. Jangan menimpa perubahan pengguna untuk melanjutkan pengiriman.
- Jika nama branch sudah dipakai, pilih nama baru lewat `edit`. Jika HEAD atau bukti review berubah, periksa kembali basis dan hasil tes.

## 4. Push setelah memeriksa tujuan

Sebelum push, kamu masih bisa menyunting `--remote` dan `--target` dengan `edit`. Gunakan nama remote yang sudah dikonfigurasi dan memiliki satu URL push. Ork menerima HTTPS tanpa kredensial atau SSH dengan pengguna `git` di GitHub.com dan GitLab.com. Untuk pengujian lokal, gunakan jalur absolut ke repo bare. Jika aturan Git `insteadOf` atau `pushInsteadOf` akan mengalihkan lagi URL pada `destination`, Ork menghentikan pengiriman.

```sh
ork delivery show R1 api
ork delivery push R1 api 3
```

Ork memeriksa SHA branch lokal, URL push, dan bukti review lagi. Branch tujuan di remote harus menunjuk `evidence.base_sha`. Ork mengirim `commit_sha` ke satu branch baru tanpa force, lalu mencocokkan SHA remote. Git tetap menjalankan hook `pre-push` proyek saat mengirim branch. Jika hook menolak, periksa kegagalannya sebelum mencoba lagi. Jika branch sudah menunjuk SHA yang sama, Ork cukup memeriksanya. SHA berbeda menghentikan tindakan. Setelah berhasil, `state` menjadi `pushed`. Belum ada PR atau MR.

## 5. Terbitkan satu PR atau MR

Setelah push, hanya `--title` dan `--body` yang masih bisa disunting. Periksa akun CLI dan isi yang akan dikirim. GitHub.com memerlukan `gh` dan GitLab.com memerlukan `glab` yang sudah terautentikasi. Koneksi [Inbox](connectors.md) terpisah dari pengiriman Git.

```sh
ork delivery show R1 api
ork delivery publish R1 api 5
```

Contoh memakai revisi `5` karena push mencatat awal dan akhir tindakan. Ork memeriksa kembali kedua branch remote sebelum menjalankan `gh api` atau `glab api` dengan satu permintaan POST. Perintah ini tidak melakukan push. Periksa `state=published` dan buka `url` untuk melihat hasilnya. Ork tidak melakukan merge atau deploy.

## Jika pengiriman terputus

Jalankan `ork delivery show R1 api` dan periksa kondisi repo sebelum mengambil tindakan lain. Hindari perubahan serentak selama pengiriman. Pemeriksaan Git dan permintaan ke penyedia berlangsung terpisah.

- Jika commit terputus, periksa branch lokal dengan `git show fitur/status`. Ork tidak mengganti branch yang sudah ada.
- Jika push gagal dan status kembali ke `committed`, cocokkan branch remote dengan `commit_sha`. Kamu bisa menjalankan `push` lagi dengan revisi yang sudah diperiksa.
- Jika `gh` atau `glab` tidak ditemukan, status kembali ke `pushed`. Siapkan CLI penyedia dan periksa akun sebelum mengulang `publish` dengan revisi baru.
- Jika status tertahan di `pushing`, `publishing`, atau `uncertain`, periksa branch dan daftar PR atau MR pada penyedia. Proses yang terputus bisa sudah berhasil di remote. Ork menahan tindakan lanjutan untuk mencegah pengiriman ganda. Selesaikan pemeriksaan dan pemulihan secara manual.

## Verifikasi lokal

Jalankan `python3.12 -B -m unittest -v tests.test_delivery.GitDelivery` dari root Ork. Tes memakai SQLite, worktree, dan remote bare sementara. Pembuatan commit dan push lokal memakai Git langsung. Tes menyimulasikan respons `gh` dan `glab` tanpa menerbitkan PR atau MR.
