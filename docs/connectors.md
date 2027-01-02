# Sinkronisasi Inbox

Buka **Herdr → Inbox → Referensi** pada **Semua proyek**. Klik **Sinkronkan** di bawah daftar untuk mengambil daftar pribadi. Filter sumber hanya berlaku untuk referensi. Pilih **Semua**, **GitLab**, **ClickUp** atau **GitHub** dan gunakan kotak pencarian. **Buka** membuka tautan yang lolos pemeriksaan di peramban. **Segarkan** membaca ulang keadaan lokal tanpa meminta data ke penyedia.

Sinkronisasi Inbox hanya membaca metadata. Setiap judul dan tautan diperlakukan sebagai data. Sinkronisasi tidak membuat tugas, menulis komentar, mengganti status, mengirim review, atau menugaskan worker. Tidak ada pengambilan terjadwal.

Untuk menyelidiki satu laporan yang kamu pilih, siapkan ID laporan, ID tugas lokal dan fitur dari peta proyek. Contoh `ork lab draft TASK save BUG-1 --scenario save.status` menghasilkan [draf reproduksi lokal](laboratorium.md#dari-laporan-ke-reproduksi). ID hanya menjadi rujukan. Draf tidak mengambil tiket, menjalankan isi tiket atau membuat tugas.

Untuk [pengiriman Git](pengiriman-git.md) setelah review, Claudia memakai `origin` dan CLI penyedia Git melalui MCP Ork. Jalur manual memakai `ork delivery`. Keduanya terpisah dari sinkronisasi Inbox. Membuka atau menyinkronkan Inbox tidak memicu push atau penerbitan PR/MR.

Referensi dari beberapa sumber diurutkan menurut waktu pembaruan terbaru. Ork membandingkan milidetik ClickUp dengan waktu GitHub dan GitLab yang dikonversi ke detik sejak epoch. Pengurutan ini juga berlaku di SQLite 3.37.2.

## Pilih daftar yang dibutuhkan

| Layanan | Daftar pribadi (`@me`) | Cakupan eksplisit |
|---|---|---|
| GitLab.com | MR terbuka yang mencantumkan akunmu sebagai reviewer | Semua MR terbuka dalam proyek, termasuk proyek privat yang dapat dibaca |
| ClickUp | Tugas yang ditugaskan kepadamu, dengan `include_closed=false` | Tugas aktif pada satu list, untuk semua penanggung jawab |
| GitHub.com | PR terbuka dengan permintaan review untukmu | Semua PR terbuka dalam repo |

Tombol Sinkronkan setara dengan perintah pertama di bawah. Tiga perintah setelahnya hanya memperbarui satu layanan. Jalankan sesuai kebutuhan.

```sh
ork sync --mine
ork sync gitlab
ork sync clickup
ork sync github
```

Contoh pengambilan cakupan eksplisit dari terminal kontrol berikut menggunakan nama repo atau proyek dan ID list numerik. Ganti dengan cakupan yang boleh dibaca. URL dan parameter kueri tidak diterima sebagai nama cakupan.

```sh
ork sync gitlab grup/subgrup/proyek
ork sync clickup 123456
ork sync github herdrdev/herdr-core
```

Daftar pribadi dan cakupan eksplisit disimpan terpisah. Inbox menggabungkan referensi yang sama berdasarkan sumber dan URL. Perbarui tiap cakupan eksplisit dengan perintahnya sendiri. Item yang keluar dari daftar pribadi bisa tetap terlihat bila masih termasuk dalam cakupan lain.

## Koneksi dan izin

**GitHub, GitLab, dan ClickUp** memakai koneksi aplikasi yang sudah ada di Codex. Pilihan [provider Claudia dan worker](model.md) terpisah dari sinkronisasi Inbox. Saat Claudia memakai Claude Code atau AGY, **Inbox → Referensi → Sinkronkan** tetap memakai Codex CLI. Pastikan Codex CLI masuk dengan akun yang benar dan aplikasi yang diperlukan sudah terhubung. Tidak perlu menyalin token ke Ork. Jika koneksi MCP gagal, Ork mempertahankan data sebelumnya dan tidak otomatis memakai kredensial lain.

### Kelola dari terminal kontrol

```sh
ork tools
ork tools disable clickup
ork tools enable clickup
```

`ork tools` membaca kebijakan lokal, nama alat, dan hasil sinkronisasi pribadi terakhir tanpa panggilan ke layanan. Ganti `clickup` dengan `gitlab` atau `github` sesuai kebutuhan. Kebijakan disimpan per `ORK_HOME`. Pengaturan ini mengontrol pembacaan baru oleh Ork. Data yang sudah tersimpan tetap bisa dibaca. Perubahan berlaku untuk permintaan berikutnya dan tidak memutus koneksi aplikasi Codex. Sinkronisasi gabungan melewati sumber nonaktif, sementara perintah untuk satu sumber nonaktif ditolak.

Alat MCP `ork.integrations` menampilkan daftar yang sama untuk koordinator. Hanya terminal kontrol yang mengubah pengaturan. `ork.sync_mine` memperbarui daftar pribadi, `ork.sync_scope` mengambil satu proyek, repo atau list yang diminta, dan `ork.references` membaca hasil tersimpan. Untuk memakai keempatnya dari Herdr, cukup tulis permintaan dalam bahasa biasa.

### Batas akses


Ork menjalankan `codex app-server --stdio` dalam sesi sementara untuk memanggil server MCP `codex_apps` tanpa meminta model membaca daftar. Implementasi ini diuji dengan Codex CLI 0.180.0. Setelah memperbarui CLI, cek kembali koneksi bila protokol berubah. Ork hanya menerima alat berikut dengan penanda baca-saja dan tanpa penanda destruktif.

- `github.search_prs` mencari PR yang meminta review atau semua PR terbuka dalam satu repo. Untuk hasil 100 PR, Ork melanjutkan dari waktu pembuatan PR tertua dan menyertakan ulang batas waktu itu untuk memeriksa kelengkapan. Jika urutan berubah, data bertentangan atau pencarian tidak bisa maju, Ork mempertahankan data lama.
- `gitlab.get_current_user` mendapatkan identitas reviewer.
- `gitlab.list_merge_requests` memuat daftar pribadi dan Ork memeriksa identitas reviewer pada setiap MR.
- `gitlab.list_project_merge_requests` memuat satu proyek.
- `clickup.clickup_filter_tasks` memuat tugas untuk akun atau list yang dipilih.

Koordinator dapat memakai `sync_mine` saat kamu meminta sinkronisasi. Contoh pesan yang bisa dikirim di tab koordinator

> Sinkronkan GitLab saja. Ringkas MR yang meminta review saya. Sebutkan kalau datanya masih dari cache. Jangan membuat tugas.

Alat `references` membaca data lokal berdasarkan `source` dan `scope` (standar `@me`). Pembacaan awal berisi 20 baris. Gunakan `limit` hingga 50 dan naikkan `offset` untuk melanjutkan. Alat integrasi hanya diberikan kepada koordinator. Worker menerima alat tugasnya sendiri. Izin alat mengikuti konfigurasi CLI setiap sesi.

## Bila satu sumber bermasalah

Periksa pesan di Inbox atau hasil `ork sync --mine`. Perintah `ork status` menampilkan status sumber pribadi dalam `syncs` beserta referensi lokal dalam `items`. Keluaran lengkap berisi data pribadi.

| Status | Arti | Tindakan |
|---|---|---|
| `live` | Semua halaman lolos validasi pada pembacaan terakhir. Nol item juga hasil yang sah. | Lihat `last_success` untuk waktu pengambilan. |
| `cached` | Pembaruan gagal. Data terakhir yang berhasil dibaca tetap tersedia. | Periksa penyebab lalu perbarui sumber tersebut. |
| `unavailable` | Belum ada hasil yang berhasil untuk cakupan ini. | Periksa akun, izin, jaringan dan ketersediaan konektor. |

Saat MCP ClickUp melaporkan batas harian, Ork menyimpan `retry_at` dan melewati panggilan ClickUp hingga waktu itu. Waktu JSON menggunakan UTC. Panel menampilkan waktu lokal. Setelah jeda berakhir, klik **Sinkronkan** atau jalankan `ork sync clickup` untuk mengambil data baru. Setiap pembacaan halaman dapat menggunakan kuota. Untuk menghematnya, gunakan `ork sync gitlab` atau `ork sync github` saat hanya memerlukan review kode.

Jika ada sumber yang gagal diperbarui, hasil memuat `complete=false` dan CLI mengembalikan kode 2. Sumber lain tetap diperbarui. Kode 0 menandakan pembacaan lengkap. Pada kegagalan perintah, periksa juga pesan galat. Jika sinkronisasi masih berjalan, tunggu sampai selesai sebelum mencoba lagi.

## Data lokal dan impor

Ork memeriksa halaman dan penanda halaman berikutnya sebelum mengganti isi satu cakupan. Data tidak lengkap atau salah format mempertahankan hasil sebelumnya. Kunci SQLite adalah `(source, scope, external_id)`. Nomor PR dan MR pada daftar pribadi menyertakan nama proyek. Kolom tambahan hanya menyimpan judul, URL dan waktu pembaruan. Metadata sinkronisasi memuat waktu, jumlah dan status. Basis data harian berada di `~/.local/share/ork/state.sqlite3`.

Hasil kosong yang sah menghapus referensi lama dalam cakupan itu. `changed` menghitung item baru dan berubah. `removed` menghitung yang keluar dari cakupan. Pengulangan hasil yang identik memberi nol pada kedua hitungan.

Jalur alternatif berikut bersifat opsional dan memerlukan cakupan eksplisit.

- `ork sync github pemilik/repo --direct` menggunakan CLI `gh` bila dipilih secara eksplisit.

- `ork sync gitlab gitlab-org/cli --public` memakai HTTPS anonim untuk proyek publik GitLab.com.
- `ork sync gitlab grup/proyek --direct` memakai autentikasi `glab`. Untuk ClickUp, `ork sync clickup 123456 --direct` memakai `CLICKUP_TOKEN` dari lingkungan. Kredensial jalur ini tidak diperlukan untuk jalur MCP.
- `ork import github pemilik/repo < snapshot.json` mengganti isi cakupan itu dengan larik JSON objek REST asli dari seluruh halaman. Untuk GitLab gunakan larik MR dan untuk ClickUp gabungkan larik `tasks` seluruh halaman. Objek perlu memuat ID, status, judul, URL dan waktu pembaruan asli. Gunakan direktori `--home` terpisah untuk sampel.

Jangan menempelkan kredensial, header autentikasi, atau keluaran pribadi ke laporan. [Hasil uji dan batas verifikasi](verification.md) memisahkan hasil langsung dan simulasi.

## Proses lokal

Koordinator dan worker berkomunikasi lewat MCP `ork` dengan alat yang berbeda per peran. Untuk sinkronisasi, Ork menjalankan Codex CLI secara terpisah dari CLI yang menjalankan agen. Panel memakai launcher lokal untuk membaca SQLite dan menjalankan perintah atas klik pengguna. Gunakan terminal kontrol untuk memulai Ork, mendaftarkan proyek dan mengaktifkan atau menonaktifkan sumber. Koneksi aplikasi di Codex mengelola kredensial untuk sinkronisasi lewat MCP.

Jika kamu meminta perubahan setelah membaca referensi, Claudia membuat tugas terpisah. Ork memberikan [izin tulis otomatis](local-write.md) sesuai daftar file tugas tersebut.
