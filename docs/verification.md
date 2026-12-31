# Verifikasi Ork di Herdr · 29–31 Desember 2026

## Keputusan teknis Claudia dan bantuan investigasi

**Pembaruan pada 31 Desember 2026.** Setelah Claudia selesai dan kolom
masukan kosong, `ork start --refresh --refresh-target` melanjutkan percakapan
Codex yang sama. Sesudah pembaruan, `ork status` menunjukkan `registered`,
`verified` dan `runtime_current` bernilai `true` untuk Claudia. Perbandingan
sebelum dan sesudah menunjukkan 28 tugas, 44 laporan, 12 izin dan 18 keputusan
tetap utuh. Sesi worker yang sudah ada dibiarkan berjalan.

**Uji langsung dengan data simulasi.** Dua sesi Claudia berjalan
dalam ruang kerja terpisah di Herdr Core 0.1.23 khusus pengujian. Proyek,
perubahan awal dan laporan QA pertama disiapkan untuk memicu tindak lanjut
tes gabungan. Claudia dan worker memakai sesi Codex dan alat Ork sungguhan.
Hasil berikut tidak membuktikan penyebab kegagalan I14 Pegawai di Academic.

| Skenario | Tindakan dan hasil |
|---|---|
| Pencarian kelas | Claudia meminta REVIEW dan BE memeriksa bukti secara baca saja. QA memperbarui `tests/test_search.py` agar memeriksa keadaan sebelum dan sesudah klik Cari. Tes gabungan berubah dari `FAIL` menjadi `PASS`. Saat tombol dinonaktifkan atau filter dijalankan terlalu dini, tes kembali gagal. |
| Keputusan bisnis | Pertanyaan tentang akses riwayat kelas setelah siswa mengundurkan diri masuk ke Inbox uji dengan status `waiting_user`. Claudia melanjutkan pengujian pencarian selama pertanyaan itu belum dijawab. |
| Portal | Claudia meminta bantuan REVIEW dan BE, melanjutkan worker yang terhambat pada sesi yang sama dan menugaskan QA menambahkan diagnostik di `tests/test_portal.py`. Putaran tambahan tetap `FAIL` sesuai rancangan dengan keluaran `tahap=sesi jenis=ConnectionError`. Tidak ada pertanyaan di Inbox. |

Pada kontrol terpisah, gangguan sesi dan menu masing-masing menghasilkan
`tahap=sesi` dan `tahap=menu` dengan kode keluar 1 tanpa data privat contoh.
Tanpa gangguan, kode keluar 0. Kedua skenario hanya mendapat izin tulis
tambahan untuk satu skrip tes. Perintah dan batas waktu tes tetap sama,
sumber awal tetap utuh dan konfirmasi akhir tetap menunggu pengguna.

**Koreksi dan uji ulang worker.** Dua worker mencoba mengirim pesan tanpa
pesan awal dari Claudia. Setelah [petunjuk pelaporan](kolaborasi.md#menanyakan-kontrak-api)
diperbaiki, satu worker BE baru menerima contoh log yang belum cukup untuk
membedakan sesi dari menu. Worker mencatat progres dan mengembalikan
laporan `BLOCKED` dengan bukti yang masih diperlukan di `gaps` tanpa
kesalahan `reply_to`. Uji ulang ini khusus jalur pelaporan worker.

## Pelepasan worker macet dan pembaruan percakapan

**Regresi lokal pada 30 Desember 2026.** Seluruh 670 tes Python dalam 69 modul
lulus di lingkungan Playwright dengan folder pengguna sementara. Sidik kode
dan instruksi kedua peran tetap sama selama pengujian terakhir. Sebanyak 97
tes panel lulus melalui `node --test tests/panel.mjs`. Pemeriksaan mod
`herdr-app check herdr/mods/ork-codex` juga lulus.

**Simulasi.** [Tes pelepasan](../tests/test_auto_release.py) memeriksa
keputusan Claudia di beberapa status tugas. Percobaan dengan Core simulasi
melalui proses MCP terpisah mengubah tugas `running` menjadi `blocked`
setelah terminal siaga dilepas. Tes juga memeriksa draf, perubahan progres,
keputusan cek ulang QA milik Claudia, pesan baru dan terminal pengganti.
[Tes panel](../tests/panel.mjs) membedakan konfirmasi **Lanjutkan QA** dari
**Lepas sesi** dan menolak konfirmasi untuk laporan yang sudah berubah.

**Sesi harian.** Kotak input Codex kosong pada layar lima baris semula
tidak dikenali ketika judul sesi terbungkus. Pemeriksaan yang diperbaiki
mengenali layar itu dengan baris pintasan normal. Saat pembaruan Claudia
dan lima worker pertama, ID percakapan dan seluruh awalan log masing-masing
cocok sebelum dan sesudah proses diganti. ID percobaan worker, revisi dan
laporan masing-masing sama pada saat pembaruan. Tugas tetap bisa berkembang
setelah proses dilanjutkan.

Satu worker tambahan diluncurkan oleh koordinator lama saat pembaruan
berlangsung. Sesudah worker menyimpan progres dan siaga, pembaruan
mempertahankan ID percakapan, awalan log, revisi dan isi tujuh berkas
yang berubah. Worker kembali bekerja pada percobaan yang sama. Pada
pemeriksaan akhir, kedua sesi aktif memakai versi terbaru dan
`ork recover --preview` menampilkan `keep` untuk keduanya.

Sesi QA yang ditinjau sudah dilepas sebelum Claudia memuat versi baru.
Claudia memeriksa linimasa dan laporan lalu memastikan sesi tidak diperlukan
lagi. Tugas tetap `blocked`. Catatan penutupan tidak memuat pelaku. Pengujian
ini belum membuktikan eksekusi langsung MCP `release` oleh Claudia pada sesi
harian. Lihat [aturan pelepasan](monitor.md#penilaian-claudia-saat-worker-macet).

## Deteksi versi MCP

Jalankan dari root Ork dengan Python 3.12 atau lebih baru.

```sh
python3 -B -m unittest tests.test_startup tests.test_worker_refresh tests.test_skill_routing
```

Pada 30 Desember 2026, dua tes regresi mereproduksi kesalahan pada sesi
`mp4` tanpa bukti versi dan pada proses yang tetap hidup saat berkas berubah.
Setelah perbaikan, tes dengan terminal simulasi juga memeriksa perubahan isi
dengan ukuran dan waktu modifikasi yang sama, registrasi tertunda, pergantian
terminal dengan ID penugasan yang sama dan pembatalan pembaruan sebelum
penutupan jika sumber berubah. Seluruh 653 tes Python dan 96 tes panel lulus.
Pemeriksaan layout Herdr berhasil.

Pada salinan terpisah, tiga proses `bin/ork.py mcp` berjalan melalui stdio.
Dua worker membaca `assignment` secara paralel. Proses koordinator membaca
`status`. Herdr Core dan provider disimulasikan. Hasil CLI dan MCP sama
pada setiap langkah berikut dengan PID ketiga proses tetap.

| Perubahan di salinan uji | Claudia | Kedua worker |
|---|---|---|
| Sebelum registrasi, diperiksa dari CLI | `null` | `null` |
| Sesudah registrasi | `true` | `true` |
| Hanya `ork/jobs.py` | `false` | `false` |
| Hanya `prompts/worker.md` | `true` | `false` |
| Hanya `prompts/coordinator.md` | `false` | `true` |
| Hanya README atau sumber dipulihkan | `true` | `true` |

**Pemeriksaan langsung.** Pada sesi Claudia harian yang sama, CLI lama
menampilkan `runtime_current=true` dan CLI baru menampilkan `false` karena
proses lama belum mencatat sidik versi. Keduanya menunjukkan `verified=true`.
PID agen, PID MCP dan seluruh 1.460.832 byte percakapan tetap sama. Data
sesi, tugas, laporan, izin tulis dan keputusan juga cocok. Tidak ada worker
harian aktif. Pemeriksaan ini tidak memperbarui sesi.

Pada Herdr Core terpisah, terminal uji menyimpan label `ork.build` kedua
peran sepanjang 64 karakter tanpa pemotongan. Pada instalasi harian,
`ork dashboard --json` mengembalikan status Claudia yang sama dengan
`ork status`. Pengujian mod terpasang dengan komponen antarmuka simulasi
menampilkan peringatan versi lama dan tombol **Perbarui Claudia**. Jendela
Herdr tidak tersedia saat pemeriksaan akhir sehingga tampilan langsung
belum diperiksa.

### Uji langsung setelah pemasangan 468dcff

Pada 30 Desember 2026, seluruh 18 berkas panel dan layout terpasang cocok
dengan sumber `468dcff`. Herdr menampilkan Claudia **Siaga** dan tidak
melaporkan galat layout. Sebanyak 96 tes Node memakai modul terpasang
dengan antarmuka simulasi.

**Claudia harian.** Sebelum pembaruan, sesi terverifikasi memakai label
`mp4` tanpa sidik versi dan `runtime_current=false`. Saat Claudia siaga dan
kotak pesan kosong, operator menjalankan `ork start --refresh --refresh-target`
dengan target dari `ork status`. Terminal berganti dari `t59` ke `t5b`.
Nilai versi sempat `null`, lalu menjadi `true` setelah MCP baru terdaftar.
Claudia membaca `status` dan `next_events` melalui MCP Ork. ID percakapan
dan seluruh 1.460.832 byte awal riwayat cocok dengan cadangan. Enam tugas,
12 laporan, lima keputusan, tiga izin tulis, lima catatan sesi worker dan 61
catatan pengiriman tetap sama. Tidak ada worker harian aktif.

**Uji terisolasi.** Pada Herdr Core terpisah, Claudia Codex menjadwalkan
tiga worker baca untuk `mcp-live-468dcff`. Ketiganya terdaftar dan bekerja
bersamaan dalam 42 dari 334 pengamatan. Claudia meninjau tiga laporan dan
ketiga tugas selesai. Sembilan tes regresi yang dijalankan worker memakai
terminal simulasi. Pemeriksaan berikut menggunakan proses Codex dan MCP
yang benar-benar berjalan.

Selama keempat agen bekerja, perubahan pada modul bersama atau panduan
PStack membuat keempatnya terbaca lama. Perubahan panduan satu peran hanya
memengaruhi peran itu. Perubahan terpisah pada README, tes atau JavaScript
panel tidak mengubah status versi. PID keempat agen tetap sama dan tidak
ada target pembaruan untuk agen yang sedang bekerja.

Setelah tugas selesai, operator mengganti panduan worker di salinan uji
dan memperbarui hanya BE. Pada lima pemeriksaan berikut, hasil `status`
dari MCP Claudia cocok dengan `ork status` dan `ork dashboard --json`.
Semua terminal tetap terverifikasi. Kolom menunjukkan `runtime_current`.

| Keadaan salinan uji | Claudia | BE | DEVOPS | DATA |
|---|---|---|---|---|
| Hanya BE sudah memuat panduan baru | true | true | false | false |
| Panduan semula dikembalikan | true | false | true | true |
| BE dimuat ulang dengan panduan semula | true | true | true | true |
| Kode Python bersama berubah | false | false | false | false |
| Kode Python dipulihkan | true | true | true | true |

Kedua pembaruan BE mempertahankan percakapan, penugasan dan isi laporan.
Sesudah sumber pulih, `refresh-worker` menolak target lama tanpa menutup
terminal. Semua sesi latihan ditutup setelah siaga dan kotak pesan kosong.
Core harian tetap berjalan.

## Regresi arsitektur lokal

Untuk menghitung dependensi, jalankan `python3 -B tests/test_structure.py`.
Berikan jalur root salinan Ork sebagai argumen untuk membandingkan versi.
Pengukuran memakai AST, menghitung satu sisi per pasangan modul Python
di `ork/` termasuk impor di dalam fungsi, dan mengabaikan `__init__.py`
yang kosong. `transactions` menghitung lokasi pemanggilan `.tx()` di sumber.
Satu lokasi bisa dijalankan berulang kali atau tidak dijalankan sama sekali.

Dari root sumber Ork, gunakan Python 3.12 atau lebih baru dan Git lokal. Jalankan pemeriksaan struktur dan ketiga kelompok regresi dengan satu perintah.

```sh
python3 -B tests/check_architecture.py
```

Tambahkan `structure`, `p0`, `p1` atau `p2` untuk memilih satu tahap. Tanpa argumen, skrip menjalankan setiap tahap secara berurutan dan berhenti saat ada kegagalan. Setiap tahap yang berhasil berakhir dengan `OK`. [Skrip](../tests/check_architecture.py) membuat direktori pengguna, proyek dan SQLite sementara. Tes menghentikan proses anak milik pengujian dan menyimulasikan terminal. Tidak perlu menjalankan Claudia atau menutup sesi.

| Skenario | Sebelum perbaikan | Hasil yang diperiksa |
|---|---|---|
| Struktur · Tes Python pada checkout baca | Impor Ork dengan `-I` membuat cache dan menahan review | CLI terisolasi dan proses Python anak tidak menulis cache. Perubahan sengaja pada `.pyc` tetap ditolak di Git maupun folder biasa. |
| P0 · Proses berhenti sebelum `chmod` file kedua | File pertama tertahan di cadangan saat izin sementara berbeda dari tujuan | Sumber tetap utuh. Pemulihan menerima catatan lama yang cocok dan menolak perubahan lokal. |
| P0 · Proses mati setelah file dipindahkan | Sumber kehilangan satu jalur dan tidak ada titik pemulihan | Pratinjau tersedia. Konfirmasi memulihkan isi awal. Suntingan lokal menahan pemulihan. Setelah keputusan tersimpan, isi hasil keputusan tetap sama. |
| P0 · Tahap kedua gagal dua kali | Dua salinan tak terdaftar dan penulis SQLite lain tertahan | Satu salinan terlindungi di pratinjau untuk folder maupun Git. Koneksi kedua dapat menulis saat penyalinan. Sesudah perbaikan, seluruh tahap terbit bersama. |
| P1 · Audit hanya memiliki cek gagal | Laporan terlanjur masuk review tanpa bukti | Worker masih bisa melengkapi bukti dan mengirim ulang ID yang sama. |
| P1 · Batas turun dari dua ke satu | Rencana memilih penulis yang tak bisa mengambil slot | Penulis menunggu QA, lalu mulai sekali setelah kapasitas dipulihkan. |
| P1 · Reservasi dari koneksi kedua | Status mencampur dua revisi | Pembacaan pertama konsisten. Pembacaan berikutnya memperlihatkan reservasi. Status dari terminal yang berganti diabaikan. |
| P2 · Proses berhenti setelah `mkdir` atau setelah keputusan `restore` | Folder kosong tertinggal | Ork menghapus hanya folder kosong miliknya. Folder pengganti dan data lokal tetap ada. Board menampilkan folder lama tanpa identitas. |
| P2 · Tugas baca mengirim `BLOCKED` dengan daftar file | Ork menerima klaim perubahan | Laporan ditolak sebelum dicatat. ID yang sama dapat dikirim ulang dengan `changed_files=[]`, tanpa bukti atau cek lulus. |

### Pemisahan modul dan uji paralel

Pada 30 Desember 2026, pemeriksaan memakai versi awal `8cf6f4f`. Perubahan
dokumentasi PStack di `1de344a` tidak mengubah kode Python. [Hasil per tahap](struktur-checks.json)
mencatat ukuran setiap kelompok modul yang saling bergantung.

| Ukuran | Awal | Setelah pemisahan utilitas | Kode akhir `45b2a24` |
|---|---:|---:|---:|
| Modul Python | 64 | 66 | 89 |
| Hubungan impor | 318 | 330 | 405 |
| Modul yang mengimpor `store` | 49 | 2 | 1 |
| Modul dalam siklus | 41 | 29 | 0 |
| Lokasi pemanggilan `.tx()` | 92 | 92 | 92 |
| Modul yang memanggil `.tx()` | 38 | 38 | 38 |

Pemisahan menambah modul dan hubungan impor. Hanya `cli` yang mengimpor
`store`. [Tes struktur](../tests/test_structure.py) gagal jika muncul siklus,
jika modul lain mengimpor `store` atau jika CLI, MCP, panel dan pembaca bukti
membuka transaksi tulis. Analisis statis menghitung impor eksplisit dan
pemanggilan `.tx()`. Angka ini tidak mengukur frekuensi atau durasi kunci.

**Batas transaksi.** [Database.tx](../ork/database.py) memakai
`BEGIN IMMEDIATE` dan menerbitkan revisi setelah commit. [Publikasi checkout](../ork/checkouts.py)
menyimpan rencana, melepas kunci tulis selama penyalinan, lalu memeriksa
ulang rencana sebelum menerbitkan hasil. Reservasi dan serah terima
masing-masing memiliki transaksi sendiri. Menggabungkan tahap tersebut
akan menahan penulis SQLite lain selama operasi berkas.

**Regresi lokal.** [Tes penyimpanan](../tests/test_store.py) memicu kegagalan
saat mencatat izin dan reservasi. Tes memeriksa rollback, pengulangan
permintaan dan notifikasi. Dua database sementara menghasilkan skema
versi 4, tugas, izin, sesi, event, revisi dan isi salinan yang sama sebelum
dan sesudah perubahan untuk data uji yang sama. Pengujian membuka ulang
database dan memeriksa identitas instalasi.

Untuk menguji impor tertunda, satu proses memuat CLI dan MCP awal lalu
membaca modul berikutnya dari kode akhir. Sebanyak 37 tes lama untuk diff,
dependensi dan penyimpanan lulus. Tes ini mencakup pemanggilan
`diff_recovery.run(s, args)` dari CLI lama. Pengujian memakai data sementara.

**Uji langsung.** Dua Core Herdr terisolasi masing-masing menjalankan satu
Claudia dan tiga worker Codex dalam mode baca. Panel mencatat keempat
terminal `working`, tiga tugas `running` serta `verified=true` dan
`runtime_current=true` pada keempat sesi secara bersamaan. Setiap worker
menjalankan empat tes. Claudia memeriksa laporan dan menyelesaikan ketiga
tugas pada setiap putaran.

| Kode | Pemeriksaan | Hasil |
|---|---|---|
| `153c9c0` | Struktur, skema, izin, reservasi, checkout dan serah terima | 12 tes lulus, 3 laporan `PASS`, 3 tugas `done` |
| `45b2a24` | Struktur, rollback, penerapan diff, jurnal lama dan perlindungan perubahan lokal | 12 tes lulus, 3 laporan `PASS`, 3 tugas `done` |

Kedua putaran mengulang sebagian tes yang sama. Penugasan dan pelaporan
melalui MCP berlangsung langsung. Skenario gangguan berjalan pada fixture
sementara. Pemeriksaan checksum sumber dan `PRAGMA quick_check` lulus.
Setelah semua sesi uji tenang, operator melepas sesi dan menghentikan
kedua Core uji. Claudia harian tidak menerima perintah atau pembaruan sesi.

**Verifikasi akhir.** Uji lengkap menemukan rujukan ke nomor baris lama
di [peta fitur](../ork-features.json). Setelah koreksi di `a70e1f1`,
658 tes Python dan 96 tes panel lulus tanpa ada yang dilewati. Pemeriksaan
`herdr-app check herdr/mods/ork-codex` lulus. Empat kelompok arsitektur
mencakup 11 tes struktur, 18 P0, 8 P1 dan 11 P2. Semuanya termasuk dalam
suite Python. Kode runtime tidak berubah sejak putaran langsung kedua.

### Pembaruan panel dan Claudia pada 30a9d2c

Pada 30 Desember 2026, seluruh 18 berkas panel dan layout yang terpasang
cocok dengan sumber `30a9d2c`. Herdr menampilkan Claudia **Siaga** di
layout `ork-codex` tanpa galat panel. Pemeriksaan mod dan 96 tes Node
lulus. Tes Node memuat modul terpasang dengan antarmuka simulasi.

**Percakapan harian.** Tidak ada worker aktif. Setelah mencadangkan
database dan riwayat, operator [memperbarui Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan).
Terminal berganti dari `t5b` ke `t5c`, dengan Core dan ID percakapan
yang sama. Seluruh 1.600.787 byte riwayat awal cocok dengan cadangan.
Enam tugas, 12 laporan, lima keputusan, tiga izin, lima catatan sesi
worker dan 61 catatan pengiriman tetap sama. Setelah MCP baru mendaftar,
`runtime_current` berubah menjadi `true`. Claudia memanggil `status`
dan `next_events` melalui MCP Ork.

**Pengujian paralel.** Claudia pada Core terpisah menjadwalkan empat
worker baca untuk permintaan `uji-30a9d2c`. Kelima sesi terverifikasi.
Sidik kode proses sesuai dengan instalasi. Empat proses tes berjalan
bersamaan selama sekitar 49 detik. Setiap ID tes dari daftar awal muncul
tepat sekali, dengan 658 hasil lulus dan nol tes dilewati.

| Worker | Cakupan utama | Tes lulus | ID tugas |
|---|---|---:|---|
| BE | Katalog, workflow, kapasitas dan tes gabungan | 146 | `t22a71b80a40fac9e` |
| DATA | Struktur, SQLite, izin, reservasi dan checkout | 175 | `tf454099773050711` |
| DEVOPS | Penerapan diff, pemulihan, browser dan serah terima | 173 | `tf6dc9ebe7bd8677a` |
| QA | Antrean, peluncuran, review dan verifikasi bukti | 164 | `t05b68f6436919997` |

**Perlindungan checkout baca.** Ork menolak review pertama karena proses
tes membuat 83 berkas `.pyc` di `ork/__pycache__`. Seluruh 271 berkas
dari arsip Git tetap identik. Operator memindahkan hanya cache baru ke
luar salinan lab. Setelah sidik folder kembali cocok, Claudia memeriksa
ulang empat laporan asli, mengakui empat event dan menyelesaikan semua
tugas dengan status `done`. Pemeriksaan SQLite dan checksum lulus sebelum
Core uji ditutup.

Untuk mengulang suite yang menghasilkan cache, jalankan proses tes pada
salinan sementara terpisah dari folder yang dipakai Ork sebagai acuan
baca. Perintah Python dengan `-I` dapat mengabaikan pengaturan lingkungan
`PYTHONDONTWRITEBYTECODE`. Pertahankan pemeriksaan sidik folder saat review.

### Regresi cache Python pada tugas baca

**Simulasi lokal.** Empat tugas `read` berbagi satu folder tanpa Git.
Setiap kelompok menjalankan bagian berbeda dari suite Python. Ork
mencatat sidik awal saat reservasi. Setelah semua proses selesai,
pengujian membandingkan sidik akhir dan mengirim empat laporan untuk
diperiksa dengan `jobs.review`. Tidak ada cache yang dihapus atau dipindahkan
di antara tes dan review.

| Kode yang diuji | Tes lulus | Berkas `.pyc` baru | Sidik sebelum dan sesudah | Laporan `done` |
|---|---:|---:|---|---:|
| `ef02416` | 658 | 83 | Berubah | 0 dari 4 |
| Setelah perbaikan | 663 | 0 | Sama | 4 dari 4 |

Lima [tes tambahan](../tests/test_read_bytecode.py) mencakup CLI yang
memakai `-I`, impor oleh proses anak, peluncuran dan pelanjutan worker,
identitas terminal serta pemisahan lingkungan Claudia dan worker tulis.
Perubahan sengaja pada cache yang masuk dalam sidik checkout tetap
menahan review. Jalankan `python3 -B tests/check_architecture.py structure`
untuk mengulang regresi ini pada repo Git dan folder sementara.

**Uji peluncur di Herdr.** Empat terminal pada Core uji terpisah
menjalankan program lokal pengganti agen lewat peluncur worker `read`.
Percobaan awal memilih Python 3.9 dari sistem untuk beberapa perintah CLI.
Setelah direktori Python 3.12.13 didahulukan di `PATH` lab, setiap terminal
menerima `PYTHONDONTWRITEBYTECODE=1` dari peluncur. Keempat proses tes
berjalan bersamaan tanpa opsi `-B` pada perintah utama. Seluruh 663 tes
lulus, sidik folder tetap sama dan empat laporan selesai. Pengujian ini
tidak mengirim pesan kepada Claudia atau menjalankan model AI.

### Uji langsung cache Python dengan Claudia pada b968e62

**Pembaruan harian.** Setelah pencadangan, 18 berkas panel dan layout
cocok dengan sumber. Pemeriksaan mod dan 96 tes panel lulus. Saat siaga,
Claudia melanjutkan percakapan yang sama dari `t5c` ke `t5d`.
Seluruh 1.740.662 byte riwayat awal tetap identik. Core, data tugas,
laporan, keputusan, izin, catatan worker dan pengiriman tetap sama.
Tidak ada worker harian yang aktif saat pembaruan.

**Uji langsung di Core terpisah.** Claudia menjadwalkan empat worker Codex
dalam mode `read` untuk permintaan `uji-b968e62` pada satu folder tanpa Git.
Kelima sesi menunjukkan `registered`, `verified` dan `runtime_current`
bernilai `true`. Setiap worker mewarisi `PYTHONDONTWRITEBYTECODE=1`.
Skrip memeriksa nilai ini dan `sys.dont_write_bytecode` sebelum menjalankan
tes dengan Python 3.12.13, tanpa menambahkan `-B` pada perintah utama.

| Worker | Tugas | Tes lulus | Hasil review |
|---|---|---:|---|
| BE | `t71bc9746fd319ba5` | 147 | `done` |
| DATA | `t7fbf3ab0e3fa1938` | 177 | `done` |
| DEVOPS | `t8b8f55bac135ca3b` | 174 | `done` |
| QA | `t1179ee4cc4e9941e` | 165 | `done` |

Keempat proses tes berjalan bersamaan selama sekitar 268 detik.
Seluruh 663 tes lulus tepat sekali. Tidak ada berkas `.pyc` baru di
checkout baca. Sidik folder saat reservasi dan sesudah review sama.
Claudia menyelesaikan keempat laporan asli tanpa pembersihan cache.

### Uji ulang P0 dan P2 pada 30 Desember 2026

Pembanding memakai kode `4d0c081`. Pada macOS, proses anak menjalankan CLI dan
operasi file di folder biasa dan repo Git sementara. Pengujian memeriksa isi
file, izin, keputusan di SQLite, sisa cadangan dan konfirmasi berulang.

| Pemeriksaan | Hasil |
|---|---|
| Regresi bawaan | Seluruh 646 tes Python 3.12 lulus dalam empat kelompok tanpa ada yang dilewati. Pengulangan terarah meluluskan 18 tes P0, 8 tes P1 dan 11 tes P2. |
| Izin saat penerapan dan pemulihan | Sebelumnya 6 dari 10 kasus tertahan dengan pesan `File persiapan berubah.` Kesepuluh kasus kini lulus dengan `umask` 022 dan 077 serta mode tujuan 0644 dan 0755. Sepuluh operasi yang dimulai memakai kode lama juga berhasil dipulihkan. |
| Direktori dan penghapusan | Sebelumnya 8 dari 36 kasus menyisakan folder kosong. Semua 36 kasus dan dua penghentian sesudah folder dipasang lulus. Sepuluh kasus penghapusan dan penambahan juga lulus. |
| Delapan operasi direktori dari versi lama | Enam operasi menyelesaikan pembersihan setelah keputusan `restore`. Pada dua operasi, Ork mempertahankan direktori tanpa identitas dan mencantumkannya di `unverified_directories`. Seluruh konfirmasi usang ditolak. |
| 96 kombinasi laporan baca | Ork menolak 62 laporan dan menerima perbaikan dengan ID yang sama. Ini mencakup 16 laporan `BLOCKED` dengan klaim perubahan. Sebanyak 16 laporan terhambat yang sah diterima dan 18 laporan selesai setelah review. |
| MCP dan kapasitas QA | Sepuluh skenario laporan melalui MCP dan 30 kombinasi penanda runtime sesuai harapan. Untuk 26 kombinasi kapasitas, 17 pasangan menunggu dan 9 mendapat slot sesuai prediksi. |
| Salinan dan konkurensi | Dari 21 kasus, dua salinan dipakai ulang dan 19 dilindungi. Enam skenario pembuatan tugas memakai enam thread per skenario. Empat worker simulasi mengirim 300 pembaruan. Seluruh 214 pembacaan Board konsisten. |
| Panel | 96 tes panel dan 28 skenario tambahan lulus. `herdr-app check herdr/mods/ork-codex` lulus. Setelah pemasangan versi lama, pembaruan dan pemasangan ulang di direktori sementara, seluruh 18 file Herdr cocok. |

Uji proses memakai penghentian terencana, tanpa mensimulasikan mati daya fisik.
Pengujian ini memakai SQLite, Git dan browser lokal. Panel, identitas terminal
dan worker memakai simulasi. Sesi Claudia harian tidak menerima tugas uji.
Jalur pemasangan direktori di Linux belum diuji. Sebagian skenario mengulang
tes bawaan sehingga angka di setiap baris tidak dapat dijumlahkan.

### Uji langsung P0 dan P2 dengan lima worker

Pada 30 Desember 2026, seluruh 18 file panel dan layout Herdr cocok dengan
sumber `1641a67`. Proses MCP lama dan baru memakai penanda `mp4`. Karena
`runtime_current=true` juga muncul pada proses lama, operator memeriksa waktu
mulai proses, identitas percakapan dan isi riwayat sesudah pembaruan.

Claudia melanjutkan percakapan yang sama di terminal baru. Seluruh 1.321.044
byte awal riwayat cocok dengan cadangan. Enam tugas, 12 laporan, lima keputusan,
tiga izin tulis dan lima catatan sesi worker tetap sama. Saat itu tidak ada
worker harian aktif.

Di Core terpisah, Claudia menjadwalkan lima worker Codex untuk `ork-p0-p2`.
Empat worker teramati berjalan bersamaan. QA mulai setelah FE menyiapkan
salinan. Claudia mengakui sembilan notifikasi. Empat tugas selesai dan satu
tugas baca terhambat sesuai skenario.

| Pemeriksaan | Bukti |
|---|---|
| Laporan baca | MCP menolak `cek-blok` berstatus `BLOCKED` dengan `changed_files=["ledger.csv"]`. Setelah worker mengosongkan daftar, satu laporan tercatat dengan ID yang sama. Berkas wajib sengaja tidak tersedia. |
| Bukti audit | Laporan `audit-angka` berstatus `ISSUES` dengan satu cek gagal ditolak sampai worker menambahkan bukti di `total.json` baris 1. |
| Folder dan Git | QA meluluskan enam langkah browser pada `v-e8ad1c1900e2b0eb`. Setelah klik **Simpan**, hasilnya **Tersimpan**. Hash build cocok. Operator memeriksa dan mengonfirmasi dua hasil tes gabungan `run-a25ff8f12cbf4c21` khusus salinan latihan. |
| Pemulihan P0 dan P2 | Operator menghentikan proses anak CLI pada hasil kedua penulis. Keempat belas kasus baru dan enam kasus dari `4d0c081` lulus. Hash dan izin file kembali seperti semula. Tidak ada titik pemulihan tersisa. Dua folder lama tanpa identitas tetap disimpan dan muncul di `unverified_directories`. |
| Board | Seluruh 266 pembacaan konsisten. Dalam 40 pemeriksaan tambahan, pembacaan tetap memakai revisi awal ketika koneksi kedua mengamati perubahan. |

Pengujian worker dan browser berlangsung langsung di macOS. Sebanyak 96 tes
Node memakai modul panel terpasang dengan simulasi antarmuka. Peringatan
direktori diuji ulang dengan nama dari pratinjau CLI. Operator tidak
menjalankan pemulihan pada proyek harian.

### Hasil lokal sebelum uji ulang P0 dan P2

**Hasil lokal.** Seluruh 630 tes Python lulus dalam empat kelompok menggunakan Python dari lingkungan Playwright. Sebanyak 96 tes panel lulus dengan `node --test tests/panel.mjs`. Pemeriksaan `herdr-app check herdr/mods/ork-codex` juga lulus. Tes terarah dijalankan lagi sesudah memperluas pengujian pemulihan. Sebanyak 14 tes P0 dan 8 tes P1 lulus. Satu tes P0 mengulang 12 kombinasi dengan Git dan folder biasa, penerapan dan pemulihan balik, serta tiga titik penghentian proses. Titiknya setelah file lama dipindahkan, setelah file baru terpasang dan setelah keputusan tersimpan.

**Kompatibilitas.** Dalam uji terpisah dengan SQLite sementara, proses yang sudah memuat modul versi sebelumnya tetap bisa mengirim laporan dan membuat tugas tulis setelah proses baru memakai data yang sama. Identitas sesi simulasi tetap sama. Uji simulasi ini tidak mencakup mati daya fisik. Perintah `ork diff` menangani perubahan proyek. Jika [pemasangan Ork oleh Claudia](recovery.md#perawatan-ork-oleh-claudia) terputus, periksa paket sumber dan berkas terpasang secara terpisah.

### Pemasangan panel dan pembaruan Claudia setelah perbaikan

**Uji langsung pada 30 Desember 2026.** Proses MCP Claudia berjalan sejak sebelum perbaikan, tetapi `runtime_current` masih bernilai `true`. Setelah penanda MCP diperbarui, Ork mengenali sesi lama dan menawarkan target pembaruan yang terikat pada giliran itu. Seluruh 18 berkas panel dan layout terpasang cocok dengan sumber. Herdr menampilkan layout `ork-codex` tanpa galat.

Setelah pencadangan serta pemeriksaan kotak pesan dan identitas, [pembaruan Claudia](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) melanjutkan ID percakapan Codex yang sama di terminal baru. Seluruh isi lama riwayat tetap utuh. Claudia membaca status melalui MCP. Nilai `verified`, `registered` dan `runtime_current` semuanya `true`. Enam tugas, 12 laporan, tiga izin tulis, lima keputusan dan catatan sesi worker tetap sama. Tidak ada worker aktif ketika pembaruan berlangsung.

**Uji terisolasi.** Sebanyak 109 tes terkait sesi, MCP dan pemasangan, 96 tes panel serta 22 tes arsitektur lulus. Kelima skenario di atas juga diperiksa dengan launcher terpasang dan modul Ork pada data sementara. Penghentian proses hanya dilakukan pada proses anak uji. Pengujian antrean memakai simulasi peluncuran worker.

### Uji langsung Claudia dengan empat worker

Pada 30 Desember 2026, operator menyiapkan empat tugas di proyek sementara. Claudia menjadwalkan dan meninjau tiap tugas melalui MCP Ork di Herdr Core terpisah. Keempat tugas mencapai `done` dan Claudia mengakui keenam notifikasi. [Bukti kedua putaran](ork-paralel-checks.json) mencakup ID tugas, waktu pengamatan dalam UTC, hasil QA dan hash pemulihan.

Pada putaran pertama, alat uji menulis penanda SQLite dengan awalan `lab:` dan nilai yang tidak valid. Akibatnya, `verification_status` gagal sementara dan dua laporan mencatat kendala. Operator menghapus penanda dari database uji, lalu mengulang seluruh alur dengan database baru. Untuk menguji akses tulis, koneksi SQLite kedua membuat dan menghapus tabel uji dalam satu transaksi. Hasil berikut berasal dari **putaran kedua**.

**Kerja paralel.** Dalam 21 pengamatan antara 14.55.44 dan 14.55.58 WIB, FE, DATA dan REVIEW berstatus `running` di Ork dan `working` di Herdr. Ketiganya terverifikasi dan memakai runtime terbaru. QA menunggu salinan FE siap. Setelah itu, FE dan QA bekerja bersamaan dalam 27 pengamatan. Setiap worker diluncurkan sekali.

| Pemeriksaan | Hasil |
|---|---|
| FE dan QA | FE hanya mengganti teks `Gagal` menjadi `Tersimpan` di `index.html`. QA menjalankan `form.save` dengan browser di loopback. Hash build sama dengan hash salinan. Enam langkah lulus, termasuk mengeklik **Simpan** dan memeriksa [hasil di layar](ork-paralel-qa.png). ID uji `v-168aee703af2ab6d`. |
| DATA | Python dan awk menghasilkan 3 baris, 10 unit dan nilai 22.500. |
| P1 · Laporan REVIEW | Ork menolak `audit-angka` yang hanya memuat cek `FAIL` tanpa bukti. Worker menambahkan `total.json` baris 1 dan mengirim ulang ID yang sama. Hanya satu laporan tersimpan. Claudia menerima `ISSUES` karena 12 + 18 + 4 = 34, sedangkan data uji sengaja mencatat 33. |
| P1 · Kapasitas | Saat batas turun dari dua slot ke satu, Board dan reservasi sama-sama menahan FE yang membutuhkan QA. Tidak ada worker aktif. Setelah batas naik menjadi empat dan Claudia menjadwalkan tugas, QA mulai sesudah `verification_ready`. |
| P1 · Board | Seluruh 205 pengamatan panel konsisten. Dalam 31 pembacaan yang disela penulisan SQLite, status tetap mengikuti revisi awal. Saat reservasi menaikkan revisi dari 17 ke 19, pembacaan yang sedang berjalan tetap melaporkan 17 dengan nol worker. Panel kemudian menampilkan satu worker pada revisi 20. |
| P0 · Persiapan salinan | Operator menghentikan proses anak sesudah penyalinan folder. Koneksi kedua berhasil menulis tanpa menunggu. Belum ada tugas atau izin terbit. Cleanup melindungi satu salinan `preparing` yang kemudian dipakai FE. Dalam uji Git terpisah, dua kegagalan tahap kedua menyisakan satu worktree. Pengulangan berhasil memberi dua izin tanpa menggandakan worktree atau mengubah sumber. |
| P0 · Pemulihan diff | Setelah review, operator menghentikan proses anak tepat setelah file lama dipindahkan saat `--apply` dan `--restore`. Pratinjau mendeteksi kedua gangguan. Suntingan lokal menghalangi pemulihan dan tetap utuh. Setelah suntingan diamankan, konfirmasi berulang menghasilkan keputusan yang sama. Hash akhir cocok dengan sumber awal dan tidak ada checkpoint tersisa. |

**Batas pengujian.** Pelepasan worker FE saat Board membaca terminal benar-benar dilakukan di Core uji. Board menyisakan tiga worker tanpa membawa status FE lama. Pergantian identitas dari `t7` ke `t8` disimulasikan pada salinan SQLite dengan respons Herdr nyata. Board mengembalikan `unknown` dan `verified=false`. Gangguan proses tidak mencakup mati daya fisik.

Setelah dua putaran, operator melepas delapan worker dan dua sesi Claudia uji yang sudah siaga, lalu menghentikan Core uji. Core harian, sesi Claudia, enam tugas dan revisi 312 tetap sama. Panel harian tidak melaporkan galat.

## Provider dan model agen

### Perbaikan setelah QA browser menemukan masalah

Pada 30 Desember 2026, permintaan `uji-qa-issues` dijalankan di Herdr Core 0.1.23 terpisah dengan Codex CLI 0.180.0. Pengujian memakai proyek folder lokal. Claudia menjadwalkan satu penulis FE dan satu QA terpisah melalui `qa_for` serta mengaktifkan review otomatis. Operator memberi FE [satu kesempatan perbaikan](verifikasi-tugas.md#mengizinkan-perbaikan-satu-tugas). Hanya `index.html` di salinan FE yang boleh berubah.

**Temuan berasal dari QA.** Pada revisi 1, perubahan sengaja belum memeriksa judul kosong. Skenario wajib `form.save` membuka halaman dan mengeklik **Simpan** tanpa mengisi judul. Ork mencatat `FAIL` dengan `cause=behavior` ketika status menjadi `Tersimpan`. QA mencatat fase `ISSUES` lewat `progress` dan mengirim temuan ke FE. QA tetap aktif untuk menguji ulang. Belum ada laporan akhir atau tugas reviewer saat itu.

| Pemeriksaan | Revisi 1 | Revisi 2 |
|---|---|---|
| ID pengujian langsung | `v-e9afad8b343ade7c` | `v-9527cb0a1fc919af` |
| Klik saat judul kosong | [Tersimpan](provider-qa-failure.png) | [Judul wajib diisi](provider-qa-retest.png) |
| Isi judul `Uji Ork` lalu klik lagi | Terhenti pada pemeriksaan sebelumnya | `Tersimpan` |
| Hasil saat dijalankan | `FAIL` | `PASS` · 11/11 langkah |
| Status bukti saat review akhir | `STALE` | `PASS` |

Claudia memeriksa penyebabnya dan meneruskan diagnosis melalui `heal_task` dengan ID pengujian pertama. FE mengakui revisi 2 dalam sesi yang sama, memperbaiki validasi dan memanggil `ready_for_qa` lagi. QA yang sama mengulangi skenario tanpa perubahan rencana. Nilai `parent` pada pengujian kedua mengacu ke pengujian pertama. Kedua salinan memiliki sidik isi yang berbeda. Untuk setiap pengujian, `X-Ork-Build` cocok dengan `content_hash` salinan terkait.

Setelah QA ulang lulus, FE menyerahkan laporan dan Ork otomatis membuat tugas reviewer `tcf4c25fc5e235cb8`. Reviewer independen memberi `PASS` tanpa temuan pada putaran pertama. Sidik perubahan cocok dengan review akhir. Ketiga tugas mencapai `done`.

**Uji tambahan.** Operator menjalankan `node cek.mjs` pada kedua salinan. Pada revisi 1, hanya 2/4 kasus yang lulus. Judul kosong dan tiga spasi sama-sama diterima. Pada revisi 2, FE memeriksa `judul.trim()` pada setiap klik. Keempat kasus lulus, termasuk judul dengan spasi di kedua sisi. Reviewer juga menjalankan tes ini pada revisi 2.

| Terminal | Peran | Model terukur | Penalaran giliran | Catatan pemakaian |
|---|---|---|---|---:|
| t1 | Claudia | `gpt-6.2-astra` | `xhigh` | 38 |
| t2 | FE | `gpt-6.3-astra` | `medium` | 22 |
| t3 | QA | `gpt-6.3-astra` | `medium` | 20 |
| t4 | REVIEW | `gpt-6.3-astra` | `medium` | 9 |

**Model worker.** FE, QA dan REVIEW menggunakan `source=provider_default` sesuai [bawaan subagen Codex](model.md#bawaan-subagen-codex) di `[agents]`. Seluruh 51 catatan pemakaian worker cocok dengan argumen proses dan giliran yang sesuai. Pemeriksaan mencakup FE dan QA sebelum kegagalan serta setelah salinan kedua siap. Model diambil dari `token_usage_record.model` dan penalaran yang dipilih klien dari `turn_context.effort`.

[Bukti per sesi, diagnosis, hasil browser dan urutan kejadian](provider-qa-repair-checks.json) mencakup jalur perbaikan sebelum laporan akhir QA. Uji ini tidak mencakup pembukaan kembali laporan akhir `ISSUES`, pengujian gabungan beberapa penulis atau pengiriman Git. Folder sumber tetap sama.

**Regresi.** Di lingkungan Playwright Ork, 63 tes lulus melalui `python3 -B -m unittest tests.test_verification tests.test_qa tests.test_reviews tests.test_providers`.

### Perbaikan setelah reviewer menemukan masalah

Pada 30 Desember 2026, permintaan `uji-issues` berjalan di Herdr Core 0.1.23 terpisah dengan Codex CLI 0.180.0. Tujuan uji ini adalah memeriksa apakah [review otomatis](review.md) mengembalikan tugas ke penulis yang sama, [QA terpisah](verifikasi-tugas.md#menggunakan-worker-qa-terpisah) menguji perbaikan dan kedua reviewer tetap memakai [bawaan subagen Codex](model.md#bawaan-subagen-codex).

**Kasus uji terkontrol.** Perubahan pertama sengaja hanya menargetkan judul berisi teks. Skenario wajib `form.save` mengisi judul `Uji Ork`, mengeklik **Simpan** dan memeriksa hasil `Tersimpan`. Kontrak akhir juga mengharuskan pesan `Judul wajib diisi` untuk judul kosong atau hanya spasi. Pemeriksaan terpisah `node cek.mjs` menguji empat masukan dengan klik berulang. Reviewer menentukan hasil dari perubahan aktual.

| Bukti | Putaran 1 | Putaran 2 |
|---|---|---|
| Revisi FE di sesi `a2823335f098933b1` | 1 | 2 |
| Laporan FE | `martina-r1-0ed56cce` | `martina-r2-a28e13fc` |
| QA browser pada salinan baca FE | `v-0ed56cce7002286f` · 8/8 | `v-a28e13fcd6918c24` · 8/8 |
| Status bukti QA saat selesai | `STALE` | `PASS` |
| Pemeriksaan tambahan di Node dan Chrome | 2/4 · [Judul kosong masih diterima](provider-rework-before.png) | 4/4 · [Judul kosong ditolak](provider-rework-after.png) |
| Tugas reviewer otomatis | `td7e8a5e827e2ab12` | `t82a32ca6e4d15ef8` |
| Putusan reviewer | `ISSUES` di `index.html` baris 25 | `PASS` tanpa temuan |

Reviewer pertama menemukan bahwa tombol selalu menampilkan `Tersimpan`. Ork mengembalikan tugas FE ke `running`, menaikkan revisi dan menandai bukti QA lama sebagai penghambat. FE mengakui revisi 2, memeriksa `judul.trim()` pada setiap klik dan memanggil `ready_for_qa` kembali. Sesi QA yang sama menguji salinan baru. Pada tiap putaran, `X-Ork-Build` cocok dengan sidik isi salinan untuk revisi itu. Kedua sidik berbeda. Uji tambahan oleh operator mengulangi empat masukan di Node dan Chrome pada masing-masing salinan. Tangkapan layar di tabel berasal dari uji tambahan tersebut.

**Model dan tingkat penalaran.** Hanya Claudia uji yang memiliki pilihan khusus. Sesi FE, QA dan dua reviewer mencatat `source=provider_default`. Untuk setiap sesi, pemeriksaan mengaitkan argumen proses, terminal, PID dan ID percakapan dengan `token_usage_record.model` dan `turn_context.effort` pada giliran yang sama. Penalaran ini adalah pilihan klien. FE dan QA memiliki catatan pemakaian sebelum temuan dan setelah salinan kedua siap.

| Terminal | Peran | Model | Penalaran | Catatan pemakaian |
|---|---|---|---|---:|
| t1 | Claudia | `gpt-6.2-astra` | `xhigh` | 40 |
| t2 | FE | `gpt-6.3-astra` | `medium` | 20 |
| t3 | QA | `gpt-6.3-astra` | `medium` | 31 |
| t4 | REVIEW 1 | `gpt-6.3-astra` | `medium` | 8 |
| t5 | REVIEW 2 | `gpt-6.3-astra` | `medium` | 10 |

[Ringkasan per sesi, riwayat revisi, hasil QA dan dua putaran review](provider-rework-checks.json) mencatat 69 catatan pemakaian worker. Sidik perubahan yang disetujui Claudia cocok dengan putaran kedua. Sebanyak 55 tes regresi juga lulus melalui `python3 -B -m unittest tests.test_reviews tests.test_verification tests.test_providers` di lingkungan Playwright Ork. Semua tugas selesai dengan status `done`. Pengujian memakai satu penulis dan folder lokal tanpa Git. Tidak ada perubahan yang diterapkan ke sumber.

### Tugas tulis dengan QA browser dan reviewer otomatis

Pada 30 Desember 2026, Claudia menjalankan permintaan `uji-write` di Herdr Core 0.1.23 terpisah dengan Codex CLI 0.180.0. Pengaturan khusus hanya berlaku untuk Claudia uji. Di `config.toml`, nilai utama adalah `gpt-6.3-astra` dan `xhigh`. Nilai `default_subagent_model` dan `default_subagent_reasoning_effort` di [bagian `[agents]`](model.md#bawaan-subagen-codex) adalah `gpt-6.3-astra` dan `medium`.

| Terminal uji | Peran | Model terukur | Penalaran giliran | Catatan pemakaian | Hasil |
|---|---|---|---|---:|---|
| t1 | Claudia | `gpt-6.2-astra` | `xhigh` | 27 | Review akhir selesai |
| t2 | FE · tulis | `gpt-6.3-astra` | `medium` | 9 | `PASS` |
| t3 | QA · baca | `gpt-6.3-astra` | `medium` | 9 | `PASS` |
| t4 | REVIEW · baca otomatis | `gpt-6.3-astra` | `medium` | 8 | `PASS` |

**Ketiga worker memakai `source=provider_default`.** Untuk setiap terminal, pemeriksaan mencocokkan PID, folder, ID sesi, percakapan Codex dan argumen peluncuran. Seluruh 26 catatan `token_usage_record.model` worker dengan pemakaian positif cocok dengan `turn_context.effort` pada ID giliran yang sama. Penalaran yang terukur adalah pilihan klien. [Bukti per sesi, hasil QA dan urutan kejadian](provider-write-checks.json).

1. **Penulis.** Sebelum perubahan, klik **Simpan** menampilkan `Gagal`. Claudia mengaktifkan [review kode otomatis](review.md) sebelum menjadwalkan FE. Izin tulis hanya mencakup `index.html`. Di salinan kerja, FE mengganti satu literal pada baris 24 menjadi `Tersimpan`. Perbandingan byte memastikan isi lain tetap sama.
2. **QA terpisah.** Tugas `qa_for` dimulai setelah FE memanggil [`ready_for_qa`](verifikasi-tugas.md#menggunakan-worker-qa-terpisah). Server lokal menyajikan salinan baca tersebut. Pada eksekusi langsung `v-2a0ab3be8f088cd1`, skenario wajib `form.save` lulus 8/8 langkah di Chrome melalui Playwright. Status awal `Belum disimpan` berubah menjadi `Tersimpan` setelah pengisian judul dan klik **Simpan**. Nilai `X-Ork-Build` cocok dengan sidik isi salinan FE dan QA. [Tangkapan layar sesudah klik](provider-write-qa.png).
3. **Review otomatis.** Setelah hasil QA lulus dan laporan FE masuk, Ork mencatat `code_review_queued` dan meluncurkan tugas `t164a4c7b8a17163a` untuk memeriksa salinan FE tanpa izin tulis. Putaran pertama lulus tanpa temuan. Sidik perubahan pada putaran itu cocok dengan hasil review akhir. FE, QA dan REVIEW mencapai `done`.

Uji ini memakai satu penulis Codex dan proyek folder sementara tanpa Git. Lingkungan uji ditutup tanpa menerapkan diff ke sumber. Putaran perbaikan setelah `ISSUES`, tes gabungan beberapa penulis dan pengiriman Git berada di luar cakupan uji ini.

### Uji langsung bawaan provider dengan empat worker

Pada 30 Desember 2026, konfigurasi utama Codex memakai `gpt-6.3-astra` dengan `xhigh`. [Bagian `[agents]`](model.md#bawaan-subagen-codex) menetapkan `gpt-6.3-astra` dengan `medium`. Untuk membedakan model dan tingkat penalaran, hanya Claudia uji yang diberi pilihan khusus melalui `ork models set planner gpt-6.2-astra --provider codex --effort xhigh` di lokasi data sementara. Claudia membuat dan menjadwalkan empat tugas baca independen melalui MCP Ork di Herdr Core 0.1.23 terpisah dengan Codex CLI 0.180.0.

| Terminal uji | Peran | Sumber | Model terukur | Penalaran giliran | Catatan pemakaian |
|---|---|---|---|---|---:|
| t1 | Claudia | `planner` | `gpt-6.2-astra` | `xhigh` | 12 |
| t2 | BE | `provider_default` | `gpt-6.3-astra` | `medium` | 6 |
| t3 | FE | `provider_default` | `gpt-6.3-astra` | `medium` | 7 |
| t4 | REVIEW | `provider_default` | `gpt-6.3-astra` | `medium` | 7 |
| t5 | QA | `provider_default` | `gpt-6.3-astra` | `medium` | 7 |

**Hasil 4/4 lulus.** Seluruh 27 catatan pemakaian worker cocok dengan giliran yang memakai model dan penalaran dari `[agents]`. Setiap worker mengakui revisi 1, membaca baris berbeda dari `peran.txt` dan mengirim laporan `PASS`. Claudia memeriksa keempat laporan sampai status tugas `done`. Folder contoh tidak berubah. Seluruh sesi uji ditutup. Uji ini tidak mengubah konfigurasi harian.

**Cara memeriksa bukti.** [Ringkasan hasil per terminal](provider-default-checks.json) mencatat ID sesi, tugas dan laporan. Pemeriksaan mencocokkan terminal, PID, folder, percakapan yang dibuka proses Codex, waktu dan ID giliran. Model berasal dari `token_usage_record.model` dengan pemakaian positif. Tingkat penalaran berasal dari `turn_context.effort` pada giliran yang sama dan sesuai dengan argumen peluncuran. Bukti ini menunjukkan tingkat penalaran yang dipilih klien. Layanan tidak memberikan konfirmasi penalaran terpisah dalam catatan pemakaian.

Uji empat worker ini hanya memakai tugas baca biasa di Codex. [Uji tugas tulis terpisah](#tugas-tulis-dengan-qa-browser-dan-reviewer-otomatis) mencakup reviewer otomatis dan QA browser. Kedua uji ini tidak mencakup klik di pengaturan panel, Claude Code atau AGY.

**Sebelum perbaikan, 0/4 sesuai konfigurasi subagen.** Pada [uji pertama](provider-default-before-fix.json), Claudia uji memakai `gpt-6.2-astra` dengan `medium`. BE, FE, REVIEW dan QA menjalankan tugas baca dengan benar, tetapi seluruhnya memakai `xhigh` dari pengaturan utama. Kolom `provider_default` dalam bukti lama mencerminkan kesalahan pembacaan itu. Laporan tugas `PASS` hanya membuktikan hasil baca. Uji ulang di atas membandingkan hasil peluncuran dengan kedua nilai `[agents]` yang dibaca langsung dari berkas konfigurasi.

### Pemeriksaan saat pemasangan

**Sesudah koreksi `[agents]`.** Sebanyak 608 tes Python dan 94 tes panel lulus. Tiga tes baru sebelumnya gagal ketika Ork mengabaikan konfigurasi subagen. Pemeriksaan Herdr lulus pada sumber dan instalasi. Seluruh 18 berkas panel cocok. Sesudah pembaruan saat siaga, Claudia harian melanjutkan ID percakapan yang sama di `t57` dengan `registered=true`, `verified=true` dan `runtime_current=true`. Hasil `ork models` menunjukkan `gpt-6.3-astra` dengan `xhigh` untuk Claudia dan `medium` untuk ketiga peran worker. Tidak ada worker harian aktif saat pembaruan.

Dalam bukti uji langsung, `models_sha256_at_start` mencatat berkas `ork/models.py` saat Claudia uji mulai. Pemformatan baris sesudahnya mengubah checksum berkas. Struktur kode hasil penguraian Python tetap identik (`models_ast_unchanged`). Kolom `source_sha256` mencatat berkas saat pemeriksaan akhir sesi.

### Pemeriksaan sebelum koreksi konfigurasi subagen

**Bawaan provider di Herdr.** Pada pengujian dengan konfigurasi sementara, [tes provider](../tests/test_providers.py) memeriksa perbedaan antara pengaturan Claudia dan bawaan Codex, Claude Code serta AGY. CLI Ork diuji dengan katalog dan program provider simulasi. [Tes panel](../tests/panel.mjs) memeriksa pemilihan **Ikuti Claudia** dan pengembalian ke **Bawaan provider**. Hasil ini menguji pemilihan saat reservasi dan argumen peluncuran. Model aktual tetap memerlukan bukti pemakaian.

**Uji CLI terpasang dengan data simulasi.** Saat Claudia memakai `model-b` dengan `high`, pelaksana, reviewer dan QA memakai bawaan Codex `model-a` dengan `medium`. Perintah `ork models follow qa` mengubah QA saja ke `model-b` dengan `high`. Sesudah `ork models reset qa`, hasil ketiga peran kembali sama seperti sebelum `follow`.

**Pemasangan lokal.** Seluruh 605 tes Python dalam empat kelompok dan 94 tes panel lulus. Pemeriksaan Herdr pada sumber dan instalasi lulus. Sebanyak 18 berkas Herdr terpasang cocok dengan sumber. Claudia Codex yang siaga tanpa draf atau worker aktif diperbarui dan melanjutkan ID percakapan yang sama. Hasil `ork status` menunjukkan `registered=true`, `verified=true` dan `runtime_current=true`. Ketiga peran menunjukkan `source=provider_default` di `ork models`. Uji inferensi worker dilakukan terpisah setelah pemasangan.

### Bukti sebelum perubahan bawaan worker

**Uji langsung di lingkungan terpisah.** CLI terpasang mendeteksi Codex 0.180.0, Claude Code 2.1.352 dan AGY 1.6.5. Katalog `agy models` mengembalikan 23 ID pada saat pengujian. Di lokasi data sementara, `ork models connect agy` mendaftarkan server pada HOME uji. Entri akun harian tetap sama. Claudia yang diatur memakai `sonnet` dan `high` mewariskan pilihan ke tiga peran. QA dapat diganti ke `gemini-4-neon-high` dengan `high`, lalu kembali mengikuti Claudia.

Herdr Core 0.1.23 dijalankan dengan sesi dan direktori XDG sementara. Terminal Claude Code dan AGY memakai direktori uji serta tidak menerima prompt inferensi. Pengujian memeriksa kecocokan terminal, aplikasi `claude-code` dan `antigravity`, PID, folder kerja serta proses MCP Ork per sesi. Claude diuji dengan `--bare` dan alamat lokal tanpa layanan model. AGY diuji pada layar login. Konfigurasi MCP di direktori kerja saja tidak memuat server pada percobaan AGY ini. Karena itu integrasi menggunakan [pendaftaran eksplisit](model.md#menghubungkan-agy-sekali) dan `--no-server`.

**Pemasangan harian.** Sebanyak 18 berkas Herdr terpasang cocok dengan sumber dan Herdr App tidak melaporkan galat layout. Pembaruan Claudia Codex saat siaga melalui `ork start --refresh --refresh-target` berhasil melanjutkan ID percakapan yang sama. Status sesi baru menunjukkan `verified=true`, `registered=true` dan `runtime_current=true`. Konfigurasi peluncurannya `gpt-6.3-astra` dengan `ultra`. ID dan terminal worker lama serta revisi dan status tugas tetap sama. Akun harian tidak dipakai untuk mendaftarkan MCP AGY.

**Regresi dan simulasi.** Seluruh 582 tes Python lulus dalam empat kelompok modul dengan lingkungan QA Playwright. Sebanyak 89 tes Node lulus. Pemeriksaan Ruff, format, `git diff --check` dan `herdr-app check` pada sumber dan instalasi lokal lulus. Ulangi dari root proyek dengan lingkungan QA aktif.

```sh
python -B -m unittest discover -s tests -v
node --test tests/panel.mjs
herdr-app check herdr/mods/ork-codex
herdr-app check "$HOME/.config/herdr-app/mods/ork-codex"
```

- [Pilihan dan terminal](../tests/test_providers.py) memeriksa pewarisan, pengaturan tugas, peran, kompatibilitas lama, revisi dan penolakan terminal yang berubah. [Peluncuran](../tests/test_provider_launch.py) dan [MCP AGY](../tests/test_agy.py) mencakup pemeriksaan protokol stdio lokal tanpa akses akun.
- [Tes panel](../tests/panel.mjs) menyimulasikan pilihan provider, penyimpanan, pengembalian ke bawaan, koneksi AGY, perpindahan halaman dan penolakan aksi usang. Pengujian tambahan dengan penangan tombol simulasi dan CLI nyata di lokasi data sementara memeriksa penyimpanan pilihan dan reset.
- Pengujian ini belum mencakup klik langsung di editor Herdr, inferensi Claude atau AGY, percakapan lintas provider sampai laporan akhir, maupun konfirmasi tingkat penalaran dari layanan. Pengaturan peluncuran dan bukti model aktual ditampilkan terpisah.

## Pelepasan otomatis sesi worker

**Uji terminal langsung dengan data simulasi.** Dua proses Codex dalam mode baca-saja berjalan di Herdr Core 0.1.23 dengan lokasi data Ork sementara. Kebijakan persetujuan sesi uji menolak panggilan MCP dari Codex. Skrip uji menyiapkan registrasi, ACK, laporan dan review di basis data sementara. Setelah `ork limits --auto-release on`, proses MCP koordinator yang berjalan memeriksa worker, menutup terminalnya dan mencatat satu event `closed` dengan keterangan *dilepas otomatis*. Core melaporkan `finished`. Koordinator tetap aktif sampai ditutup secara manual setelah pengujian. Alur dari penugasan hingga laporan mandiri oleh agen belum diuji penuh pada percobaan ini.

**Uji draf di terminal nyata.** Pada pasangan sesi uji lain, skrip menyiapkan registrasi, ACK dan status tugas `done` di lokasi data terpisah. Skrip mengetik `draf` tanpa menekan Enter. Setelah **Lepas otomatis** aktif selama enam detik, worker masih berjalan dan teksnya tetap ada. Setelah empat kali Backspace, jumlah worker aktif turun dari satu ke nol. Hanya ada satu event penutupan otomatis. Koordinator uji tetap berjalan sampai ditutup secara manual. Pemeriksaan ini memakai Codex CLI 0.180.0 dengan penanda input kosong `Ask Codex to do anything`.

**Simulasi.** Jalankan `python3 -B -m unittest tests.test_auto_release tests.test_limits tests.test_worker_refresh tests.test_scheduler` dan `node --test tests/panel.mjs`. Tes memakai basis data dan repo sementara. Cakupannya meliputi slot penuh, penjadwalan tepat sekali, pergantian terminal, draf, pesan tertunda, respons penutupan yang hilang, perubahan pengaturan dan penolakan tombol usang. [Tampilan Monitor](lepas-otomatis.png) dirender oleh Herdr App dengan data simulasi di jendela terpisah. Klik dan pembatalan diuji lewat Node.

## Regresi QA, pemasangan, Git dan Inbox

Pada 30 Desember, dua uji tambahan mengulang masalah pencampuran bukti dengan Git sementara, HTTP lokal dan Playwright. Uji pertama memakai rencana langsung, uji kedua memakai skenario wajib `table.first`. Keduanya mengharapkan `FK-101` di sel pertama.

| Langkah | Hasil pada kedua rencana |
|---|---|
| Sajikan `FK-999` pada salinan gabungan DEV dan QA | Asersi menghasilkan `FAIL` dan satu penghambat. |
| Coba ulangi pada salinan QA saja | Ork menolak sebelum browser berjalan. Riwayat tetap satu percobaan dan perintah uji ulang memuat `--server`. |
| Sajikan `FK-101` dengan `--server` | `PASS`, identitas build cocok dan `qa_recheck_complete` bernilai `True`. |
| Ubah hasil DEV setelah pengujian | Bukti menjadi `STALE` dan verifikasi kembali menahan review. |

[Tes server](../tests/test_qa_local.py) juga menyimulasikan hasil lulus satu tugas yang dicatat versi lama. [Tes kesiapan](../tests/test_qa_preflight.py) mengubah berkas atau menyerahkan laporan tepat sesudah respons `HEAD`. Ork tidak menambahkan cek wajib untuk keadaan baru tersebut.

**Pemasangan.** Di direktori pengguna sementara dengan `umask 022`, `install.py --playwright-mcp --chrome-profile "Profile 1"` berhasil sejak pemasangan pertama. npm memakai cache lokal. Dua pemasangan ulang tanpa opsi profil memulihkan `cli.js` dan `playwright-core` yang sengaja dipindahkan secara bergantian. Pemasangan keempat memakai kembali paket sehat. CLI melaporkan versi `0.0.88`, direktori data berizin `0700` dan pengaturan berizin `0600`. `ork doctor` tetap mengenali profil contoh. Tidak ada koneksi ke profil Chrome pribadi.

**Git.** [Tes pengiriman](../tests/test_delivery.py) dengan repo bare sementara memeriksa benturan nama sebelum commit dan benturan yang baru muncul sebelum push. Pada kasus kedua, branch pengganti menunjuk SHA yang sama dan branch lama tetap ada. Tes juga menolak revisi usang dan menghentikan Claudia saat operator mengambil alih draf. Respons GitHub dan GitLab disimulasikan. Tidak ada publikasi ke akun nyata.

**Inbox.** [Gambar terbaru](inbox.png) berasal dari Herdr App dengan data fiktif. [Catatan visual](../design-qa.md) memisahkan tampilan enam folder dari perbandingan awal. [Tes panel](../tests/panel.mjs) menyimulasikan pencarian dua pertanyaan identik berdasarkan ID tugas QA serta jawaban atas pesan yang tersembunyi oleh pencarian atau filter proyek. Sinkronisasi akun tidak dijalankan.

### Hasil pengujian ulang

Pengujian memakai Python 3.12.13 dengan Playwright dan Node.js 24.15.0. Ganti `python` dengan jalur interpreter lingkungan QA saat mengulangi perintah.

| Pemeriksaan | Hasil |
|---|---|
| `python -B -m unittest discover -s tests -v` | 552 lulus dalam 345,711 detik. Tidak ada yang dilewati. |
| `node --test tests/panel.mjs` | 78 lulus tanpa tes yang dilewati. API panel disimulasikan. |
| `python -B -m tests.local_guides` | Empat skenario simulasi lulus di folder kerja dan di salinan paket. Audit paket tidak melewati berkas dan tidak menemukan masalah. |
| `python -B -m tests.local_capacity` | 12 tugas simulasi lulus, masing-masing empat tugas dengan 1, 2 dan 4 worker. |
| `herdr-app check herdr/mods/ork-codex` | Lulus pada sumber dan instalasi sementara. Seluruh 17 berkas Herdr terpasang cocok dengan sumber. |
| `ruff check .`, `ruff format --check .` dan `git diff --check` | Lulus. Ruff memeriksa format 156 berkas. |

Di folder kerja, pemindai katalog melewati `gpui-kit.d.ts` lokal karena melebihi batas 256 KiB. Berkas itu dikecualikan dari paket oleh `.gitignore`. Pengulangan memakai salinan 202 berkas dalam `SHA256SUMS` dan menghasilkan `Audit {} []`.

## Pengiriman PR dan MR oleh Claudia

Untuk [pengiriman Git](pengiriman-git.md), [tes lokal](../tests/test_delivery.py) memakai repo sementara, worktree, Git dan remote bare. Proses membuat branch serta commit, melakukan push dan mencocokkan SHA. Branch tujuan dan folder kerja sumber tetap utuh. Pada simulasi GitHub, pemanggilan ulang mengembalikan URL tersimpan tanpa push atau publikasi kedua. Pada simulasi GitLab, pengiriman bisa dilanjutkan setelah CLI sempat tidak tersedia.

Uji tambahan melalui `tools/call` memakai terminal dan respons penyedia simulasi. Ork menolak ID terminal yang salah, penggantian remote, revisi bertipe boolean dan opsi merge. Satu pengiriman berhasil dengan satu push, satu permintaan publikasi dan tanpa keputusan di Inbox. [Tes peluncuran](../tests/test_startup.py) memeriksa bahwa worker tetap berjalan saat versi alat Claudia berubah.

Kedua CLI melaporkan login aktif saat pemeriksaan langsung. Izin tulis proyek tertentu dan penerbitan di penyedia belum diuji. Untuk mengulang tes otomatis secara lokal, jalankan `python3 -B -m unittest tests.test_delivery.GitDelivery tests.test_startup tests.test_skill_routing tests.test_mcp`.

## QA browser pada salinan gabungan

Pada 30 Desember, percobaan langsung `v-7d5d06b67f53bc19` gagal saat membuka halaman lokal. Server belum mengirim identitas build. Pemeriksaan isi tabel belum dimulai. Laporan `BLOCKED` tetap tersedia setelah operator melanjutkan sesi QA yang sama dan worker mengakui revisi kedua.

Ork menyiapkan salinan sementara dari 173 perubahan DEV dan 13 keluaran QA. Server uji menjalankan aplikasi lokal dengan API berisi data fiktif. Sebelum dan sesudah membangun aplikasi, pelaksana uji mencocokkan 2.549 berkas dengan indeks yang diperiksa worker. Identitas gabungan pada respons server sama dengan `server.build_hash`.

Sebagai pembanding, pada tes gabungan, aplikasi Next.js dijalankan langsung tanpa pembungkus server QA. Permintaan `HEAD` ke `http://admin.localhost:3194/master-data/fakultas` menghasilkan `200 OK` tanpa `X-Ork-Build`. Pemeriksaan ini hanya dilakukan di mesin lokal. Sumber asli aplikasi tetap bersih dan server produksi tidak diakses.

Pada percobaan `v-5d65fb7a2c22591c`, browser membuka halaman Fakultas pada 768 × 800 piksel, mencocokkan teks persis `FK-101` pada sel data pertama, menggulir ke area tabel dan memeriksa seluruh kotak area tersebut. Lebar halaman dan lebar tersedia sama-sama 768 piksel. Delapan langkah lulus, termasuk dua tangkapan layar. `ork verify status` menghubungkan kedua percobaan melalui `refinements` dan menunjukkan daftar penghambat kosong.

Tes gabungan resmi `run-93f640ccd7041a17` lulus pada salinan baru. Seluruh 2.549 berkas input dan 13 keluaran QA cocok sebelum dan sesudah pengujian. Pemeriksaan peran, build, 5 tes komponen, 20 tes desain, 273 tampilan DS-08, 35 tes visual dan 707 tes browser lulus tanpa memperbarui acuan. Pemeriksaan DS-08 memakai 273 JSON dan 564 PNG rekaman QA. Pembandingan terhadap revisi desain awal terbatas pada data desain dan dimensi karena berkas PNG asli revisi itu tidak tersedia.

Setelah konfirmasi hasil otomatis melalui ID tes pada event 232, Claudia menyelesaikan review DEV dan QA. Pada 30 Desember pukul 01.00.21 WIB, event 234 mencatat tugas QA `te6f5649ed5890545` berstatus `done` dengan laporan `bea-ds08-r2-301226` dan 10 pemeriksaan lulus. Status ini menandai selesainya review. Hasil tetap berada di salinan tugas.

Tes regresi memakai proyek dan sesi simulasi. `tests.test_qa_local` juga menjalankan proses server HTTP dan browser sungguhan. Uji negatif mencakup server tanpa header, perubahan hasil prasyarat, perubahan teks yang diharapkan dan percobaan memperinci asersi yang sudah gagal. [Cara mengulangi pengujian](qa-browser.md#menjalankan-server-untuk-salinan-gabungan).

## Inbox, Kanban dan alat Codex di Herdr

### Uji langsung pada 29 Desember 2026

Ork meluncurkan sesi Claudia terpisah di Herdr Core 0.1.23 dengan Codex CLI 0.180.0, runtime `worker-tools-v9` dan lokasi data uji sementara. Sesi memanggil MCP `ork` dan alat `cua_repl`. Dua halaman lokal yang berbeda disiapkan untuk membuktikan apakah masing-masing peramban benar-benar mencapai halaman tujuan.

| Kemampuan | Percobaan dalam sesi Herdr | Hasil |
|---|---|---|
| Computer Use | Mengambil antarmuka Calculator dengan `cua.getApp` | Berhasil membaca kontrol **All Clear**. Tidak ada operasi hitung yang dimasukkan. |
| Browser Use | Meminta tab `iab` membuka halaman lokal `/browser` | Terblokir dengan `The browser access host is unavailable`. |
| Chrome Use | Meminta tab `chrome` membuka halaman lokal `/chrome` | Terblokir dengan pesan yang sama. |

Log server lokal memuat nol permintaan. Hasil ini hanya berlaku pada sesi uji tersebut. Alat terdaftar, tetapi kemampuan membuka halaman belum terbukti. Uji berakhir dengan menutup sesi dan server uji. Sesi kerja pengguna tidak dimulai ulang.

Di Herdr App, tombol **Inbox**, **Kanban** dan **Ork** tampil berdampingan. Inbox dan Kanban dibuka langsung. [Perbandingan Inbox dengan acuan pengguna](../design-qa.md) memakai salinan mod dengan data contoh. Pada pratinjau awal, memilih opsi dan menggulir riwayat mempertahankan area balasan tanpa mengirim keputusan. Gambar akhir memperlihatkan tiga kolom pada folder **Sudah dijawab**. Mod sumber dan terpasang lulus `herdr-app check`, berkas terpasang sama dengan sumber, dan `ork doctor` melaporkan `database=ok`.

### Pemeriksaan otomatis

Sebanyak 497 tes Python dan 76 tes panel lulus. [Tes peluncur](../tests/test_skill_routing.py) memeriksa argumen Claudia dan worker serta dukungan percakapan pada v8. [Simulasi panel](../tests/panel.mjs) memeriksa empat kolom Kanban, urutan antrean, perpindahan folder, draf, tautan, penolakan tombol kedaluwarsa dan sinkronisasi manual. Tes panel memakai pengganti API native. Koneksi akun penyedia, pengiriman jawaban nyata lewat dialog baru dan interaksi pada jendela sempit belum diuji langsung.

Untuk mengulang pemeriksaan lokal dari root proyek, jalankan `"$HOME/.local/share/ork/qa-venv/bin/python" -B -m unittest discover -s tests -v`, `node --test tests/panel.mjs` dan `herdr-app check herdr/mods/ork-codex`. Periksa [konfigurasi sesi](pstack.md#aplikasi-plugin-dan-server-mcp-codex) sebelum menguji alat di Codex.

### Perbandingan akses browser pada 30 Desember 2026

Uji ulang pada Mac yang sama memakai Herdr Core 0.1.23, Codex CLI 0.180.0 dan ChatGPT Desktop 26.1218.102019. Pemeriksaan hanya mencatat ada atau tidaknya pengaturan koneksi. Tidak ada nilai koneksi yang disalin ke terminal lain.

| Jalur | Bukti langsung |
|---|---|
| ChatGPT Desktop | `cua.listBrowsers()` menemukan `iab` dan ekstensi Chrome. Keduanya membuka halaman uji loopback dan mengeklik tombol. Kode acak pada tombol cocok dengan catatan server untuk masing-masing halaman. |
| Codex CLI melalui `hc exec` tanpa peluncur Ork | `codex --disable multi_agent exec --ephemeral --sandbox read-only` memuat `cua_repl`. Daftar peramban dan permintaan `chrome` serta `iab` masing-masing menghasilkan `The browser access host is unavailable` sebelum membuka halaman. Hasilnya sama seperti pada sesi Ork sebelumnya. |
| Ork QA melalui Herdr Core | Delapan tes `tests.test_qa` lulus. Pengulangan tes formulir dengan direktori browser Playwright kosong meluncurkan Google Chrome lokal dan lulus. Tes mengisi formulir, memeriksa hasil dan dua tangkapan layar pada data sementara. |

Fitur `apps`, `plugins`, `browser_use`, `browser_use_external` dan `in_app_browser` aktif di CLI Herdr. Konfigurasi plugin mengharapkan `BROWSER_USE_ACCESS_PIPE_PATH`, `BROWSER_USE_ACCESS_VERIFYING_IDENTITY` dan `BROWSER_USE_ACCESS_EXECUTOR_ID`. Ketiganya tersedia pada lingkungan sesi Desktop dan tidak tersedia pada proses uji baru lewat `hc run` dan `hc exec`. Manifest host ekstensi Chrome lolos pemeriksaan. Pemeriksaan berkas profil Chrome terhalang izin macOS, tetapi uji klik langsung lewat ekstensi berhasil.

Hasil ini menunjukkan kegagalan saat Codex CLI mencari host akses browser. Mengaktifkan plugin saja tidak menyediakan koneksi itu. Saat uji pembanding berlangsung, Playwright MCP belum dipasang. Uji Chrome melalui Ork QA memakai profil baru, tanpa akses ke tab pribadi.

## Playwright MCP di Herdr

Pada 30 Desember 2026, [pemasang Ork](qa-browser.md#playwright-mcp-di-herdr) memasang `@playwright/mcp` 0.0.88 dengan Node.js 24.15.0. Pengujian memakai Herdr Core 0.1.23, Codex CLI 0.180.0, Google Chrome lokal dan server HTTP di loopback. Seluruh nilai uji dibuat khusus untuk pengujian. Sesi kerja yang sedang aktif tidak diperbarui.

| Jalur | Bukti langsung |
|---|---|
| Dua worker Codex di Herdr dengan `ork_browser` | Gemma dan Marta membuka halaman pada origin yang sama. Kedua halaman menampilkan cookie dan penyimpanan lokal kosong. Sesudah mengeklik **Uji sesi**, Gemma melihat `0400d05117` dan Marta melihat `180e4e3a52`. Server menerima kedua klik. Setelah membuka `/check`, setiap worker tetap melihat nilai sendiri. Permintaan ikon `/favicon.ico` menerima 404. |
| Dua klien MCP bersamaan melalui `hc exec` | Klien memakai argumen yang dihasilkan peluncur. Klien kedua mulai kosong sesudah klien pertama menyimpan data. Keduanya mempertahankan nilai yang berbeda saat navigasi. Setelah proses pertama ditutup dan dibuat kembali dengan ID yang sama, halaman kembali menampilkan dua nilai kosong. |
| Uji awal `ork_chrome` melalui `hc exec` | Server menawarkan 25 alat. Percobaan pertama melaporkan `Playwright Extension not found` pada `Default`. macOS menolak pemeriksaan direktori profil dengan `EPERM`. Saat menggunakan jalur aplikasi Google Chrome, Playwright menunggu koneksi ekstensi selama 90 detik lalu berhenti. Server lokal tidak menerima kunjungan ke `/chrome` pada percobaan itu. |
| Percobaan awal worker dengan `ork_chrome` | Tamara menjalankan `ork_chrome.browser_navigate`. Koneksi ekstensi berakhir setelah 90 detik. Pada uji ulang setelah pemasangan ekstensi, permintaan pertama dari Gemma juga melewati batas waktu. |
| Uji ulang Chrome setelah pengguna mengizinkan koneksi | **Lulus.** Worker Marta Ortega di Herdr membuka halaman lokal melalui `ork_chrome` dengan `--extension` pada profil Chrome `Default`. Server menerima `GET /chrome` (200). Setelah satu klik pada **Uji sesi**, server menerima `POST /clicked` (204). Kode `32aeae9cf177` di server cocok dengan teks tombol pada snapshot Chrome dan laporan worker. Uji ini membuktikan kendali tab di profil yang sudah ada. Status login ke layanan tertentu tidak diperiksa. |

[Tes konfigurasi](../tests/test_browser_mcp.py) menyimulasikan npm dan memeriksa argumen, pemilihan profil, keluaran terpisah, kegagalan instalasi dan pemasangan ulang. [Tes peluncur](../tests/test_skill_routing.py) mencakup kompatibilitas Inbox dengan sesi lama. Sebanyak 503 tes Python dalam 54 modul dan 76 tes panel lulus. Hasil otomatis ini tidak membuktikan persetujuan ekstensi Chrome.

### Migrasi instalasi aktif ke pnpm dan uji Chrome

Pada 31 Desember 2026, `ork.browser_mcp.install()` memigrasikan instalasi npm aktif ke pnpm 11.25.0 dengan Node.js 24.15.0. Pemasang menyimpan cadangan instalasi npm. Versi CLI tetap `0.0.88`, isi `pnpm-lock.yaml` sesuai dengan sumber Ork dan `ork doctor` melaporkan `playwright_mcp.installed=true`. Pilihan profil tetap kosong, sehingga Chrome memakai `Default`.

**Uji langsung lulus.** Klien MCP menjalankan `ork_chrome` melalui stdio dengan konfigurasi peluncur Ork dan opsi `--close-tabs-on-disconnect` untuk menutup tab uji. Server menawarkan 25 alat. Playwright Extension membuka tab baru di server lokal (`GET /chrome`, 200). Klik **Uji koneksi** mengirim `POST /clicked` (200). Kode `5eea7b486890` pada tombol setelah klik cocok dengan respons server. Uji ini tidak memeriksa status login layanan lain atau memperbarui sesi worker yang sedang berjalan.

## ORK-028 sampai ORK-047

Diuji pada 29 Desember 2026 di macOS dengan Python 3.12.13, dari basis `c6aa2db88dd95ccfc3ed7596f425731564550862` beserta perubahan lokal. [Checksum paket](../SHA256SUMS) mengidentifikasi isi yang diuji. [Backlog](backlog.md#pstack-dan-build-the-lever) memuat kriteria per butir dan [log keputusan](decisions.tsv) memuat keputusan sejak baris `start` pada 13.20.34 UTC.

| ID | Bukti yang dapat diulang | Batas |
|---|---|---|
| 028–030 | [Tes verifikasi](../tests/test_verification.py) memeriksa seleksi stabil, penolakan hash usang dan eksekusi terpisah pada Git serta folder. Node meluluskan satu kasus Inbox. Nama hilang menghasilkan `FAIL` meski kode keluar 0. Kasus dilewati menghasilkan `SKIP`. Asersi yang sengaja diubah gagal. Isi berubah, arahan baru dan serah terima membatalkan kelulusan lama. | CLI, Git, Node dan file lokal dijalankan langsung. Panel, pelaksana dan konektor memakai simulasi. |
| 031–033 | [Playwright](../tests/test_qa.py) dan [skenario penulis bersama QA](../tests/test_verification.py) memakai browser lokal, HTTP loopback dan PNG. Status “Belum tersimpan”, build keliru dan bukti yang dihapus menahan kelulusan. Catatan manual tidak menimpa hasil otomatis. [Tes gabungan](../tests/test_runs.py) membandingkan kode 0 dan 3 lalu mewajibkan konfirmasi sesudah lulus. [Diff](../tests/test_changes.py) menahan perubahan isi. | Formulir dan pengguna fiktif. Dua pasangan QA pada dua slot memakai reservasi lokal dengan worker simulasi. Tidak ada pengiriman ke layanan luar. |
| 034–036, 038 | [Tes katalog](../tests/test_catalog.py) memeriksa konflik, alias, profil, versi alat, asal fitur, perubahan di checkout, hasil gabungan dan pemanggil lintas proyek. [Uji panduan](../tests/local_guides.py) membaca JSON dari panduan, mengaktifkan alat hanya di lokasi data sementara dan meluluskan empat kasus [peta Ork](../ork-features.json) melalui CLI. | Setiap kasus ditandai `simulation` karena melibatkan panel atau worker simulasi. Audit tidak menemukan masalah pada empat entri atau tautan skill. `omitted.file_bytes=1` karena `gpui-kit.d.ts` melebihi 256 KiB. Peta awal hanya mencakup empat fitur. |
| 037, 039, 041, 044 | [Tes lab](../tests/test_lab.py) menjalankan [aplikasi lokal](../tests/lab_adapter.py), migrasi SQLite, login, dua server terpisah, antrean satu instance, respons dengan identitas salah, timeout dan pembatalan. Reproduksi awal menghasilkan `REPRODUCED` lalu `NOT_REPRODUCED` setelah perbaikan. Percobaan dengan harapan berbeda ditolak. Pembanding mengukur latensi API dan menyimpan trace. | Proses, HTTP dan pengukuran lokal dijalankan langsung. Data fiktif. Penggolongan cepat, lambat dan tidak meyakinkan juga memakai sampel terkendali. Belum mengukur performa aplikasi pengguna. |
| 040, 042 | [Perbaikan](../tests/test_verification.py) menjaga cakupan dan menolak pemakaian ulang diagnosis. [Audit katalog](../tests/test_catalog.py) mempertahankan regresi sesudah pembatalan dan ketika bukti tes ulang hilang. | Waktu jadwal, pemulihan sesi dan pengiriman arahan disimulasikan. |
| 043, 045, 046 | [Tes mutu](../tests/test_quality.py) memeriksa impor terlarang, duplikasi, pengecualian, lima percobaan pada satu tugas, versi alat, token yang tidak terukur dan urutan pembukaan kembali sebelum atau sesudah hasil lulus. | Perubahan Python dan basis data lokal diuji dengan data contoh. Tidak ada bukti penghematan token pada pekerjaan harian. |
| 047 | [Eksperimen](../tests/local_capacity.py) menyelesaikan 60 dari 60 tugas contoh dalam lima putaran pada masing-masing batas. [Hasil dan keputusan](mutu.md#membandingkan-kapasitas-lokal) mempertahankan eksekusi lokal. [Tes dua worker](../tests/test_quality.py) memeriksa salinan terpisah, perubahan versi, pembatalan dan pengiriman ulang. | Model antrean memisahkan jenis tunggu. Eksperimen memakai jeda buatan dan koneksi putus disimulasikan. Tidak mengubah batas pengguna, mengukur biaya eksternal atau menguji cloud. |

Sebelum perbaikan terakhir, 455 tes Python lulus. Review lanjutan menemukan lima kondisi yang belum dicakup. [Regresi verifikasi](../tests/test_verification.py) memeriksa keluaran `unittest` yang dilewati atau kosong, reviewer yang mengulang cek sesudah gagal dan tetap dapat mengirim `ISSUES`, respons API HTTP 422 dari build berbeda, serta pemulihan setelah proses uji berhenti mendadak. [Tes audit](../tests/test_catalog.py) menghapus rujukan ID skenario yang gagal dan memastikan kegagalan masih terlihat sampai tes ulang lulus.

Sesudah perbaikan, **458 tes Python** lulus di lingkungan Playwright. Sebanyak 50 modul diuji dalam tiga kelompok terpisah dengan 177, 148 dan 133 tes. Jumlahnya cocok dengan `unittest` discovery dan tidak ada tes dilewati. Enam pemeriksaan khusus diulang lagi, termasuk validasi HTTP 422 dan respons sukses HTTP 200.

**54 tes panel** lulus dengan simulasi Node. Pengujian panel juga memastikan penyuntingan tahap mempertahankan `scenarios: []`, `qa_for` dan hash pilihan saat tugas dibuat. Ruff, `git diff --check` dan pemeriksaan checksum untuk 185 berkas paket lulus. Pemeriksaan 626 tautan relatif di README, panduan verifikasi proyek dan dokumen Markdown di `docs/` tidak menemukan tujuan atau bagian yang hilang.

Pemeriksaan pemasangan memakai `HOME` sementara. `herdr-app check` lulus pada mod sumber dan hasil pemasangan. JavaScript terpasang cocok dengan sumber dan launcher melaporkan `database=ok`. Pratinjau contoh memberi `form.colors` dan `form.save` untuk penulis, serta `form.save` untuk QA. Tugas yang dibuat dengan hash rencana menunjukkan `PENDING` sebelum pengujian. Sesi dan instalasi panel harian tidak diganti. Klik langsung di aplikasi Herdr dan alur penuh dengan akun konektor nyata belum diuji.

CLI melaporkan satu kasus lulus, nol gagal dan nol dilewati untuk masing-masing simulasi `handoff.same-scope`, `inbox.manual-sync`, `integration.repair` dan `review.content-change`. Setiap ID Python menggunakan `unittest -v` dengan nama lengkap. Kasus Inbox memakai TAP. Review log oleh Codex terbatas pada sumber dan log tes yang tersedia. Pemasangan, percobaan kapasitas dan keluaran empat kasus diperiksa terpisah oleh pelaksana.

Untuk mengulang dari root proyek, gunakan [lingkungan QA browser](qa-browser.md#menyiapkan-lingkungan-uji). Jalankan contoh panduan hanya dari sumber yang kamu percayai karena perintah tes benar-benar dijalankan.

```sh
PYTHON="$HOME/.local/share/ork/qa-venv/bin/python"
"$PYTHON" -B -m unittest discover -s tests -v
"$PYTHON" -B -m tests.local_guides
"$PYTHON" -B -m tests.local_capacity
node --test tests/panel.mjs
herdr-app check herdr/mods/ork-codex
uvx --offline ruff check .
uvx --offline ruff format --check .
git diff --check
shasum -a 256 -c SHA256SUMS
```

### Pemasangan pada Herdr yang sedang berjalan

Sesudah memasang perubahan dari `9fba780` dengan Python dari lingkungan QA, `ork doctor` melaporkan `database=ok`. Herdr App tetap memakai layout `ork-codex` tanpa galat. Satu sesi Claudia dan satu worker mempertahankan ID, terminal, PID, waktu mulai dan giliran yang sama. Fokus jendela tetap. Tidak ada penyegaran proses Claudia atau pengiriman arahan kepada agen.

Pemeriksaan langsung menunjukkan sesi Claudia lama masih dianggap mutakhir. Setelah penanda alat MCP diperbarui, `ork status` menampilkan `verified=true` dan `runtime_current=false` untuk kedua sesi lama. Claudia yang siaga memiliki `refresh_target`. Penggantian proses hanya diuji lewat simulasi. Untuk memeriksa ulang perilaku ini, jalankan perintah berikut dari lingkungan QA.

```sh
python -B -m unittest -v tests.test_startup tests.test_mcp tests.test_dashboard tests.test_recovery tests.test_verification
node --test tests/panel.mjs
```

Sesudah perubahan penanda, 62 tes Python terarah dan 54 tes panel lulus. Hasil 458 tes di atas berasal dari pengujian sebelum penambahan kasus startup ini.

## Pengujian terdahulu

**Pilot awal R1–R4** — Empat permintaan uji menghasilkan tujuh laporan yang ditinjau, tiga keputusan yang kembali ke sesi asal, dan 19 konfirmasi penerimaan. Seluruh tujuh tugas berstatus `done`. Setelah pengujian, semua sesi uji dilepas. Setelah uji integrasi, Inbox harian berisi 107 referensi unik dan nol tugas Ork. Layout `ork-codex` aktif.

[Laporan dua worker](live-checks.txt) · [Riwayat keputusan](pilot-events.json) · [Panel sebelum sinkronisasi](empty.png) · [Panduan penggunaan](../README.md)

Tiga tangkapan layar arsip yang dirujuk [log keputusan](decisions.tsv) disimpan lokal karena menampilkan jalur kerja. Paket publik menyertakan ringkasan uji dan catatan peristiwa.

Lingkungan uji memakai macOS, Python 3.12.13, Herdr Core 0.1.23, Herdr App 0.1.21 dan Codex CLI 0.180.0. Seluruh koordinator dan worker menggunakan Codex. Tidak ada pembanding model lain. Hasil waktu mencakup dialog izin, jeda pemeriksaan dan periode pengembangan.

## Empat fitur lanjutan

Pada 29 Desember 2026, pemeriksaan memakai Python 3.12.13, launcher lokal dan lokasi data sementara terpisah dari sesi harian. Hasil pada bagian terdahulu tetap menggambarkan kode saat diuji.

| Fitur | Pemeriksaan langsung | Simulasi dan batas |
|---|---|---|
| [Serah terima](serah-terima.md) | Pada folder uji, launcher meninjau perubahan `status.txt`. Reservasi fungsi lokal mempertahankan folder, progres dan izin. Isi sumber tetap `pending`. [Tes serah terima](../tests/test_handoff.py) juga mencakup Git, perubahan setelah pratinjau, dua reservasi serentak dan temuan reviewer. | Laporan dan proses worker disimulasikan. [Tes pemulihan](../tests/test_recovery.py) menyimulasikan penutupan ganda, karantina usang dan peluncuran saat pemindaian. |
| [Notifikasi macOS](notifikasi.md) | Aplikasi lokal berhasil dikompilasi dan diperiksa dengan `codesign --verify --strict` di direktori sementara yang mengandung spasi. [Tes notifikasi](../tests/test_notifications.py) memeriksa kursor, dua pengirim, target klik di luar 250 tugas dan konfirmasi usang. | Pengiriman dan klik memakai simulasi. Tidak meminta izin notifikasi pada akun pengguna. Dialog izin dan banner nyata belum diuji. |
| [Jadwal berkala](jadwal-berkala.md) | Pada waktu jatuh tempo nyata, dua perintah `ork recurring tick` hanya menghasilkan satu tugas. Slot terisi oleh reservasi uji sehingga tugas tetap antre. CLI menampilkan riwayat dan berhasil menjeda serta melanjutkan jadwal. | [Tes jadwal](../tests/test_recurring.py) memakai waktu terkendali untuk pergantian periode, peluncuran dan pemulihan setelah jeda. Belum menjalankan jadwal seminggu penuh. |
| [Model per peran](model.md) | Launcher membaca sembilan ID model dari katalog lokal saat pengujian. Keempat pilihan dapat disimpan lalu dikembalikan ke bawaan di lokasi data sementara. | [Tes model](../tests/test_models.py) memeriksa opsi peluncuran dan log penggunaan sintetis. Belum memanggil layanan model untuk membandingkan sesi nyata. |

Pengujian panel memakai [simulasi Node](../tests/panel.mjs). Pemeriksaan `herdr-app check` lulus pada mod sumber dan mod terpasang. Semua berkas JavaScript terpasang cocok dengan sumber. Dua sesi aktif mempertahankan identitas dan terminal yang sama setelah pemasangan. `ork doctor` mengembalikan `database=ok`. Klik di aplikasi Herdr yang sedang berjalan belum diuji langsung.

Seluruh **411 tes Python** lulus, termasuk tes browser lokal. **53 tes panel** lulus. Ruff dan pemeriksaan selisih Git juga lulus. Untuk mengulang pemeriksaan dari root proyek, gunakan perintah berikut.

```sh
"$HOME/.local/share/ork/qa-venv/bin/python" -B -m unittest discover -s tests -v
node --test tests/panel.mjs
uvx --offline ruff check .
uvx --offline ruff format --check .
herdr-app check herdr/mods/ork-codex
herdr-app check "$HOME/.config/herdr-app/mods/ork-codex"
git diff --check
shasum -a 256 -c SHA256SUMS
```

## Enam prioritas sedang

Pada 29 Desember 2026, pengujian memakai dua proyek sementara, direktori data terpisah, Python 3.12.13 dan Playwright 1.66.1. Jalankan tes Python dari [lingkungan QA](qa-browser.md#menyiapkan-lingkungan-uji) agar pengujian browser ikut berjalan.

| Fitur | Bukti langsung | Batas pemeriksaan |
|---|---|---|
| [Profil](pstack.md#profil-worker) | Launcher menyimpan `qa@1`. Penugasan mengembalikan isi yang sama. [Tes profil](../tests/test_profiles.py) menolak referensi usang dan mempertahankan profil lama pada tugas yang sudah dibuat. | Penugasan melalui fungsi MCP lokal. Worker Codex baru tidak diluncurkan. |
| [Linimasa](kolaborasi.md#linimasa-permintaan) | CLI, dashboard dan alat Claudia mengembalikan 18 event yang sama untuk satu permintaan. [Tes pesan](../tests/test_messages.py) dan [tes percobaan ulang](../tests/test_timeline.py) membedakan pengirim, penerima dan sesi. | Aktivitas berasal dari laporan dan event Ork. Klik serta pembaruan langsung di panel disimulasikan dengan Node. |
| [Anggaran](monitor.md#anggaran-token) | Ketiga cakupan tersimpan dan ditampilkan sebagai belum terukur sebelum pembacaan. [Tes tracker](../tests/test_tracker.py) memeriksa 80%, batas tercapai, pengulangan sampel, pelepasan dan nilai nol. | Angka tes berasal dari log sintetis. Tidak ada pengujian tagihan. |
| [Peta proyek](peta-proyek.md) | Pada dua repo Git uji, CLI dan alat Claudia menemukan rute Go di `router.go:1` dan pemanggil di `client.ts:1`. [Tes peta](../tests/test_graph.py) juga mencakup Laravel, Vue dan referensi basis data. | Kecocokan statis perlu dikonfirmasi, terutama untuk URL dinamis. |
| [QA browser](qa-browser.md) | Browser lokal membuka formulir 390 × 844, mengirim data fiktif dan menghasilkan dua PNG per percobaan. Gambar sebelum pengiriman diperiksa. Ekspektasi sengaja diubah menjadi “Gagal”. Laporan berisi hasil aktual “Tersimpan” dan CLI keluar dengan kode 2. | [Tes browser](../tests/test_qa.py) memakai server loopback dan memeriksa pemblokiran permintaan ke port lain. Tidak ada akses aplikasi produksi. |
| [Pengiriman Git](pengiriman-git.md) | Launcher membuat draf, mengubah judul dan branch, membuat commit dan mengirim ke repo bare lokal. SHA cocok dan sumber tetap bersih. [Tes pengiriman](../tests/test_delivery.py) memeriksa penolakan oleh hook, revisi usang, perubahan di indeks dan tujuan remote. | Permintaan penerbitan GitHub dan GitLab disimulasikan. Tidak ada PR atau MR nyata. |

Perintah berikut lulus dari root proyek. Seluruh 376 tes Python berjalan, termasuk tes browser. [Simulasi panel](../tests/panel.mjs) meluluskan 48 tes. Pemeriksaan mod Herdr memvalidasi berkas sumber serta salinan yang dipasang. Interaksi panel baru belum diperiksa secara visual di Herdr. [Log keputusan](decisions.tsv) mencatat temuan review dan pemeriksaan ulang.

```sh
"$HOME/.local/share/ork/qa-venv/bin/python" -B -m unittest discover -s tests -v
node --test tests/panel.mjs
uvx --offline ruff check .
uvx --offline ruff format --check .
herdr-app check herdr/mods/ork-codex
herdr-app check "$HOME/.config/herdr-app/mods/ork-codex"
git diff --check
shasum -a 256 -c SHA256SUMS
```

## Enam prioritas tinggi

Perubahan ORK-014, ORK-017, ORK-013, ORK-015, ORK-012 dan ORK-016 diperiksa pada 29 Desember 2026. Sebelum perubahan, 306 tes Python dan 42 tes panel lulus. Setelah perbaikan dari review, `python3 -B -m unittest discover -s tests -v` meluluskan 330 tes dan `node --test tests/panel.mjs` meluluskan 46 tes. Pemeriksaan `uvx --offline ruff check .`, `uvx --offline ruff format --check .` dan `git diff --check` lulus. [Catatan keputusan](decisions.tsv) memuat urutan pekerjaan dan temuan dari review kode.

| Pemeriksaan | Bukti yang diperiksa |
|---|---|
| [Workflow](../tests/test_workflow.py) dan [CLI](../tests/test_backlog.py) | Draf MCP bisa diedit tanpa membuat tugas. Perubahan dependensi menurunkan perkiraan slot. Versi draf usang, jalur bertumpang tindih dan perubahan HEAD setelah kegagalan ditolak. |
| [Pemulihan](../tests/test_changes.py) | Git dan folder biasa kembali ke isi sebelumnya. Perubahan biner dan izin, direktori baru, edit bersamaan melalui file yang masih terbuka, kegagalan pencatatan dan perlindungan kelompok diuji di disk sementara. |
| [Tes gabungan dan perbaikan](../tests/test_runs.py) | Proses lokal berjalan di salinan sementara. Tes mencakup hasil pada satu dan dua sumber, perintah hilang, waktu habis, bukti usang, konfirmasi lama setelah kegagalan baru, revisi ganda, tes ulang di latar belakang dan penghentian pada batas perbaikan. |
| [Reviewer](../tests/test_reviews.py), [pemulihan sesi](../tests/test_recovery.py) dan [panel](../tests/panel.mjs) | Slot khusus reviewer independen dilindungi dari audit biasa. Sesi yang gilirannya berubah tidak ditutup. Editor mempertahankan nama file yang berisi koma. |

**Uji alur dua proyek.** Launcher lokal `ork --home` memakai basis data dan folder sementara. Draf R1 dari alat MCP Claudia memuat BE dan FE. Mengarahkan keduanya ke file yang sama menghasilkan konflik. Setelah mengembalikan alias FE ke `ui`, perintah dalam [contoh tes.json](tes-gabungan.md#menjalankan-tes) dijalankan dengan Python dan Node. Nilai BE `cancelled` dan FE `pending` menghasilkan `FAIL`. Satu revisi FE menyamakan hasil dan tes ulang menghasilkan `PASS`. Bukti baru tercatat setelah konfirmasi CLI. Review, penerapan dan pemulihan kedua proyek mengembalikan masing-masing `states.json` ke `[]`.

**Batas pengujian.** Pemanggilan fungsi MCP, laporan, diagnosis, peluncuran worker dan status sesi dalam skenario tersebut memakai simulasi. Pengujian belum mencakup percakapan end-to-end dengan Claudia dan worker Codex yang berjalan langsung. Node menyimulasikan antarmuka panel. Pemeriksaan mod tidak membuktikan interaksi klik di Herdr App. Analisis PStack memakai worker Codex baca saja di Herdr Core tanpa pembanding model lain.

**Instalasi lokal.** `herdr-app check herdr/mods/ork-codex` dan pemeriksaan mod terpasang lulus. Setelah `python3 -B install.py`, semua 13 file panel dan layout yang dipasang cocok dengan sumber. `ork doctor` melaporkan `database=ok` dan PStack tersedia. Sesi harian yang sudah berjalan tetap dipertahankan.

## Delapan fitur lanjutan

Pemeriksaan untuk ORK-003 hingga ORK-006 serta ORK-008 hingga ORK-011 dilakukan setelah perubahan Smart Queue. Catatan versi terdahulu tetap menggambarkan kondisi saat pengujian masing-masing.

| Pemeriksaan | Hasil |
|---|---|
| `python3 -B -m unittest discover -s tests -v` | 306 tes lulus. Basis data, repo Git, worktree dan folder sementara dipakai untuk memeriksa perubahan file serta pemulihan. Peluncuran agen Ork, pembacaan proses dan laporan worker memakai simulasi dalam tes terkait. |
| `node --test tests/panel.mjs` | 42 tes lulus. Termasuk penyuntingan templat dan memori, aktivasi reviewer, konfirmasi pratinjau tunggal dan gabungan serta pilihan pembersihan. Aksi panel dijalankan dengan pengganti antarmuka Herdr. |
| `uvx --offline ruff check .` dan `uvx --offline ruff format --check .` | Pemeriksaan kode dan format lulus. |
| `herdr-app check herdr/mods/ork-codex` | Mod sumber dan mod terpasang lulus pemeriksaan. Setelah `python3 -B install.py`, seluruh 13 file panel dan layout yang dipasang cocok dengan sumber. `ork doctor` melaporkan `database=ok`. |

**Uji CLI terpasang.** Dengan `ork --home` dan proyek folder sementara, pengujian mendaftarkan alias, membuat dan menyetujui catatan, membaca lima templat, lalu membuat alur fitur. BE dan FE berada pada tingkat pertama, disusul QA, review dan dokumentasi. Review kode aktif sebelum penjadwalan. Diff menolak penerapan tugas yang masih antre dan pratinjau pembersihan melindungi salinannya. Tidak ada sesi yang dibuat dan sumber tetap utuh.

**Bukti tampilan.** [Monitor dan Atur batas](monitor.png) serta [pratinjau alur dan diff](workflow.png) dirender oleh Herdr App dalam profil uji terpisah dengan data simulasi. Gambar menunjukkan tampilan panel. Interaksi tombol diuji melalui Node. Alur lengkap dari permintaan ke Claudia hingga penerapan hasil beberapa worker Codex belum dijalankan langsung dengan fitur baru. Biaya aktual juga belum diukur.

**Kasus regresi.** [Pesan](../tests/test_messages.py) menguji balasan langsung ke Claudia dan isolasi permintaan. [Memori](../tests/test_memory.py) menguji persetujuan ulang. [Review](../tests/test_reviews.py) memeriksa temuan pada file terhapus. [Workflow](../tests/test_workflow.py) memeriksa penggantian tahap setelah revisi tanpa melewati reviewer. [Diff](../tests/test_changes.py) menguji dua hasil dalam satu sumber, jalur bertabrakan, perubahan setelah pratinjau dan pemulihan saat penulisan gagal. [Pembersihan](../tests/test_cleanup.py) menguji penghapusan terbatas pada salinan terpilih dan perlindungan sesi. [Pelacakan](../tests/test_tracker.py) menguji proses yang tidak bisa diatribusikan. [Uji lintas fitur](../tests/test_backlog.py) juga memeriksa agar jadwal usang tidak meluncurkan tugas.

## Refactor sesi dan Board

Delapan tes tambahan lulus pada kode awal dan setelah refactor. Jalankan `python3 -B -m unittest tests.test_recovery tests.test_dashboard tests.test_scheduler` untuk memeriksa perilaku yang dipertahankan. [Tes pemulihan](../tests/test_recovery.py) membedakan tindakan operator dan Claudia. [Tes Board](../tests/test_dashboard.py) juga memeriksa tugas yang lebih lama dari 250 baris yang ditampilkan. [Tes Smart Queue](../tests/test_scheduler.py) mencakup prioritas nol, jeda dan pengambilan tugas.

Pada basis data SQLite sementara yang sama, tiga perbandingan menghasilkan JSON yang setara setelah kunci objek diurutkan. Data uji memuat 28 tugas, termasuk dua hasil tulis dalam satu permintaan, satu keputusan terbuka, 24 tugas terjadwal dan satu tugas tulis tanpa cakupan. Pemeriksaan mencakup keluaran CLI `status`, `dashboard`, `inbox` dan `explorer`, tampilan Claudia serta skema alat MCP koordinator. Peluncuran worker disimulasikan.

| Pembacaan | Pernyataan SQL sebelum | Sesudah |
|---|---:|---:|
| Board | 56 | 23 |
| Claudia | 57 | 22 |
| `ork inbox` | 56 | 1 |
| Explorer | 2 | 2 |

Angka dihitung melalui `sqlite3.Connection.set_trace_callback` selama satu pembacaan setelah basis data dibuka. Hasil ini mengukur jumlah pernyataan SQL pada data uji tersebut. Waktu respons aplikasi tidak diukur.

**Hasil verifikasi lokal.** Dari salinan berkas yang disiapkan untuk GitHub, 239 tes Python dan 37 tes panel lulus. Ruff dan `herdr-app check herdr/mods/ork-codex` juga lulus. Pemeriksaan akses SQLite menunjukkan bahwa `ork inbox` hanya membaca tabel `decisions`. Tampilan Claudia melewatkan isi laporan, item eksternal dan ringkasan peristiwa. Pada simulasi BE–FE lewat CLI dan MCP, kedua tugas mencapai `done` dan kedua repo Git sumber tetap bersih. ID, PID dan terminal kedua sesi harian serta status dan revisi tugasnya sama sebelum dan sesudah pemeriksaan.

## Smart Queue dan review dependensi

**ORK-001 dan ORK-002 · 29 Desember 2026, setelah 1.7.0.** Sebelum perbaikan, dua repo Git sementara mereproduksi tiga penolakan dalam satu permintaan. FE menunggu dependensi, BE menunggu konfirmasi tes gabungan dan konfirmasi menunggu laporan FE. [Cara memakai Smart Queue](smart-queue.md).

| Pemeriksaan | Hasil |
|---|---|
| [Review dependensi](../tests/test_dependencies.py) | BE tetap `review` setelah pemeriksaan sementara. FE mendapat rujukan baca ke hasil BE. Laporan bermasalah, tes gagal atau dilewati, perubahan di luar cakupan, prasyarat dibatalkan dan perubahan isi setelah pemeriksaan ditolak. Permintaan lain tetap menunggu `done`. |
| [Penjadwalan](../tests/test_scheduler.py) | Dua pemicu dengan koneksi SQLite terpisah memperebutkan satu slot. Hanya tugas siap berprioritas tertinggi yang diluncurkan. Prioritas sama mengikuti urutan pembuatan. Cakupan yang belum lengkap, jeda, revisi usang dan penurunan kapasitas tidak memulai pekerja baru. Respons peluncuran hilang tidak memicu peluncuran kedua. |
| Satu dan dua slot dengan peluncuran worker disimulasikan | FE mulai setelah review dependensi bila ada slot. Pada batas satu slot, sesi BE tetap aktif sampai dilepas secara eksplisit. Dua tugas tulis independen juga bisa bergantian tanpa berbagi hasil. Review akhir tetap ditolak sebelum konfirmasi tes gabungan. |
| CLI dan MCP melalui masukan dan keluaran standar | Pada data sementara, `queue --depends-on`, `schedule`, `schedule --pause`, `review-dependency`, `run-queue`, `confirm-integration` dan `review` dipanggil lewat CLI. Worker membaca penugasan, mengakui revisi dan menyerahkan laporan lewat MCP. Dua peluncuran untuk dua tugas, isi JSON cocok, kedua tugas `done`, kedua sumber Git tetap bersih dan isinya sama dengan sebelum uji. |
| Pemasangan lokal dan pembaruan Claudia | Herdr App melaporkan layout `ork-codex` tanpa galat. Setelah Claudia siaga diperbarui, ID percakapan Codex tetap sama, MCP terdaftar dan `runtime_current=true`. ID sesi, PID dan terminal worker harian beserta status dan revisi tugas tetap sama. Tidak ada tugas harian yang dijadwalkan. |

**Cakupan bukti.** Git, SQLite, CLI dan protokol MCP dijalankan di lingkungan uji lokal. Peluncuran Herdr Core dan perilaku worker Codex dalam uji BE–FE disimulasikan, termasuk pencatatan bukti tes gabungan pada data uji. Pemeriksaan Board menggunakan [tes panel](../tests/panel.mjs). Pembaruan versi Claudia dan verifikasi sesi memakai instalasi harian secara langsung. Skenario BE–FE belum dijalankan dengan dua worker Codex langsung di Herdr.

**Pemeriksaan paket.** 231 tes Python dan 37 tes panel lulus. Ruff, pemeriksaan format dan `herdr-app check herdr/mods/ork-codex` lulus.

## Monitor dan kapasitas worker

**Uji langsung 29 Desember 2026, setelah 1.7.0.** Installer memeriksa mod dan memasang panel di Herdr App. Pemeriksaan `herdr-app status` sesudah pemasangan menunjukkan layout `ork-codex` tanpa error. Isi seluruh file JavaScript terpasang sama dengan sumber. Pengaturan harian tetap empat worker, peringatan disk 90% dan CPU 90%.

| Pemeriksaan langsung | Hasil |
|---|---|
| Klik tombol Ork, peringatan disk dan **Atur batas** | Tombol berubah warna saat panel tertutup. Board menunjukkan satu dari empat slot terpakai. Peringatan membuka Monitor dengan tiga kontrol batas. Draf dibatalkan tanpa mengubah batas harian. |
| Disk dan CPU di macOS | Panel menampilkan 94,2% terpakai dengan sisa sekitar 14,2 GB dari 245,1 GB. Beban CPU berubah pada sampel berikutnya. |
| `ork monitor` di lokasi data sementara | Batas uji diturunkan ke 1% agar CPU tidak perlu dibebani. Pada detik 0 dan 10 hanya ada peringatan disk. Detik 20 memuat disk dan CPU. Setelah kedua batas dinaikkan ke 100%, daftar peringatan kosong. |
| Kuota dan token | Monitor menampilkan periode tujuh hari, sisa kuota dan waktu reset dari catatan lokal. Kedua sesi aktif terukur. Total CLI dan panel sama pada sampel pembanding. |
| Pemuatan ulang Claudia saat siaga | ID percakapan Codex tetap sama dan `runtime_current=true`. ID sesi, PID dan terminal worker serta status dan revisi tugas tetap sama. Dua percakapan tetap dihitung satu kali masing-masing sesudah pembaruan. |

**Tes otomatis.** Sebanyak 214 tes Python dan 35 tes panel lulus, termasuk pengujian tiga pengambil tugas yang bersaing untuk satu slot, penurunan batas, perubahan pengaturan kedaluwarsa, 32 worker dan satu koordinator, penghitungan token saat percakapan dilanjutkan, pemeriksaan kuota dan peringatan tanpa pengulangan. Ruff, pemeriksaan format dan `herdr-app check herdr/mods/ork-codex` lulus.

**Batas bukti.** Kapasitas 32 worker, data Linux, tombol **Simpan** dan pengiriman notifikasi singkat Herdr diuji melalui simulasi. Uji aplikasi memeriksa indikator, banner, isi Monitor, tombol **Atur batas** dan **Batal**. Uji CPU memakai pembacaan nyata dengan ambang rendah dan tidak membebani Mac hingga 90%. [Cara menggunakan Monitor](monitor.md).

## PStack melalui MCP Ork

**Uji langsung 29 Desember 2026, setelah 1.7.0.** `ork doctor` menemukan 60 skill dan 22 playbook di instalasi lokal. Jumlah ini menggambarkan katalog saat uji. [Panduan PStack](pstack.md) menjelaskan cara memeriksa instalasi lain.

Uji menggunakan Codex CLI dan Herdr Core terpisah dengan direktori data Ork sementara. File `status.txt` berisi `pending` dan `approved`, masing-masing diakhiri LF. Tidak ada nama skill dalam permintaan uji. Pengujian dimulai dari fungsi peluncuran Claudia, tanpa membuka panel harian.

| Skenario langsung | Hasil yang diamati |
|---|---|
| Satu worker QA menelusuri urutan status | Claudia dan worker membaca `playbooks/investigation` dan `unslop`. Review selesai. |
| Dua worker baca untuk QA dan usulan dokumentasi | Claudia membaca panduan `swarm` yang disesuaikan dengan Ork. Kedua tugas mulai sebelum laporan pertama masuk. QA dan DOCS mengakui revisi 1. Kedua laporan berisi bukti baris 1 dan 2, hasil `PASS` dan daftar perubahan kosong. Kedua tugas berstatus `done`, tanpa pesan tertunda. Isi 17 byte tetap sama. |
| Pemisahan orkestrasi | Konfigurasi efektif Codex untuk Claudia, QA dan DOCS hanya mengaktifkan server MCP `ork`. Hasil pemanggilan alat mencakup `auto_loaded` dan pembacaan panduan lewat `pstack_read`. Sesi uji dilepas dan Core uji dihentikan. |
| Pembaruan Claudia harian | Setelah pemeriksaan sesi siaga dan kolom pesan kosong, `ork start --refresh` melanjutkan ID percakapan Codex yang sama. MCP terdaftar dan `runtime_current=true`. PID dan ID sesi worker lama serta ID, status dan revisi tugas tetap sama. |

**Pemeriksaan lokal dan simulasi.** Sebanyak 184 tes Python dan 32 tes panel lulus. Ruff dan `herdr-app check herdr/mods/ork-codex` juga lulus. Tes otomatis mencakup semua kode kerja bawaan dan satu kode kustom, izin alat, penolakan file tidak sah, kegagalan katalog, pengiriman ulang panduan pada revisi baru dan peluncuran mode tulis. Uji percakapan langsung di atas hanya mencakup tugas baca QA dan DOCS. Klik tombol pembaruan panel untuk perubahan ini diuji melalui simulasi.

## Explorer agen · versi 1.7.0

Uji langsung di Herdr App memakai dua sesi Codex yang sudah berjalan. Explorer menampilkan Claudia dengan status **SIAGA** dan Gemma Triay [DEV] dengan status **KERJA** pada tahap Verifikasi. Ringkasan progres ikut diperbarui selama pengujian.

| Interaksi di Herdr | Hasil |
|---|---|
| Tutup panel Ork di kanan | Explorer tetap terlihat di bawah Spaces. |
| Klik nama proyek dua kali | Daftar worker terlipat lalu terbuka kembali. Jumlah worker tetap satu. |
| Klik Claudia lalu kembali ke Gemma melalui Explorer | Tab aktif, sorotan dan **DIBUKA** berpindah sesuai pilihan. Tugas Gemma tetap berjalan pada sesi yang sama. |
| Periksa kondisi akhir | `ork explorer --json` melaporkan dua sesi terverifikasi. `herdr-app status` menunjukkan layout `ork-codex`, fokus pada Gemma dan daftar galat kosong. |

Tiga tes Python baru mencakup daftar kosong, penyaringan sesi, keputusan, pembatasan isi data dan penggantian terminal. Empat tes panel baru mencakup pengelompokan beberapa proyek, lipatan dan tampilan sempit, perubahan progres, klik ketika data sedang dimuat, respons usang dan penolakan fokus pada sesi yang berubah atau kembali menjadi shell. Skenario beberapa proyek dan penggantian terminal memakai simulasi agar sesi harian tetap berjalan.

## Steering saat Codex bekerja · versi 1.6.0

[Ringkasan uji langsung](steering-checks.json) mencatat satu pesan nyata dari Claudia ke Gemma Triay [DEV] pada 29 Desember 2026. Waktu pada tabel menggunakan WIB. File bukti memakai UTC dan tidak memuat isi percakapan atau lokasi proyek.

| Waktu | Bukti |
|---|---|
| 16.04.38 | Claudia memanggil MCP `steer` sekali. Event 44 menambahkan instruksi Product Design dan `$impeccable` sebagai revisi 2. Herdr melaporkan `working`. |
| 16.04.41 | Gemma memanggil `assignment` pada giliran yang masih berlangsung. |
| 16.04.44 | Gemma memanggil `ack` untuk revisi 2. Status pengiriman menjadi `acked` dalam enam detik. |
| 16.04.48 | Gemma menyebut kedua panduan melalui `progress` dan melaporkan bahwa uji browser berlanjut. |
| Sesudah konfirmasi | Terlihat pemanggilan konteks Impeccable dan pembacaan panduan audit Product Design. Worker melaporkan pemeriksaan enam gambar. Proses, nomor giliran, terminal, ID tugas, percobaan, worktree dan basis tetap sama. |
| 16.07.01 | Claudia memanggil `ack_event` untuk konfirmasi penerimaan, event 48. |

Worker sudah berjalan sejak versi 1.5.2. Saat uji berlangsung, fungsi rekonsiliasi dipanggil satu kali untuk meneruskan konfirmasi dari worker lama ke Claudia, lalu dipanggil kembali untuk memeriksa bahwa pesan tidak terduplikasi. Versi akhir menjalankan rekonsiliasi dari MCP koordinator. Worker yang diluncurkan dengan kode baru membuat event konfirmasi saat `ack`. Pengujian ini memverifikasi pengiriman arahan selama pekerjaan berlangsung. Hasil akhir perubahan aplikasi belum ditinjau pada saat itu.

**Make Operations Idempotent** mengikat ID pesan ke percobaan worker. **Prove It Works** membandingkan status SQLite dengan pemanggilan alat dan identitas proses Herdr. Tes regresi memeriksa pergantian shell, dialog, percobaan usang, ACK yang tiba sebelum respons Herdr, pengiriman tidak pasti, isi berbeda untuk ID yang sama, dan laporan terlalu dini.

## Pemulihan tugas tulis dan Claudia · versi 1.5.2

**Fix Root Causes** — Sesi lama mempertahankan proses MCP sejak Codex diluncurkan. Pemasangan versi baru di disk tidak mengganti alat yang sudah dimuat. Pada tugas tulis tanpa daftar file, pencarian izin kosong dahulu menghasilkan “Data tidak ditemukan”. Ork sekarang menandai sesi lama di Board dan membedakan tugas yang memerlukan daftar file dengan `needs_scope`.

**Make Operations Idempotent** — Dua permintaan serentak untuk tugas yang sama menghasilkan satu izin, satu salinan dan satu peluncuran. Tes menolak revisi usang, dependensi yang belum selesai, path tidak sah, perluasan izin, penggantian terminal dengan shell, giliran baru dan identitas percakapan ambigu. Uji kegagalan saat meluncurkan ulang memastikan `ork start` berikutnya melanjutkan percakapan semula.

**Prove It Works** — [Hasil uji langsung](upgrade-checks.json) berasal dari Herdr terpisah dengan Codex asli dan folder contoh tanpa Git. Claudia versi 1.5.1 dilanjutkan dengan versi baru. ID percakapan cocok sebelum dan sesudah pergantian proses. Claudia melengkapi daftar file saat dispatch melalui MCP. Delfi Brea [DOCS] menerima tugas yang sama, mengubah `example.txt` dari `Before` menjadi `After` di salinan, lalu mengirim laporan. Isi sumber tetap `Before`. Claudia menyetujui hasilnya, tugas berstatus `done` dan tidak ada pengiriman tertunda. Menjalankan pembaruan lagi menghasilkan `focused`.

Uji kedua meneruskan sesi lama menggunakan identitas sesi dan nomor giliran dari Board. Konfirmasi dan pembatalan tombol diuji melalui simulasi panel. Peringatan versi lama terlihat di jendela uji Herdr. Pada instalasi harian, percakapan Codex lama berhasil dilanjutkan dengan model yang sama dan izin `danger-full-access` serta `never`. Worker Git yang sedang berjalan mempertahankan PID dan ID penugasannya. Verifikasi ini mencakup proses Ork, sedangkan pekerjaan aplikasi di worktree masih berlangsung saat pengujian.

## Sidebar Ork · versi 1.5.1

[Lihat tombol di Herdr](sidebar.png). Selama uji langsung, klik panah menutup sidebar dan memperluas area terminal. Klik **Ork** di bilah atas membuka panel kembali dengan lebar sebelumnya, 451 piksel logis. Tab yang terpilih tetap sama. Claudia dan Gemma tetap terverifikasi, dan Herdr tidak melaporkan kesalahan.

Pada jendela uji terpisah, Herdr mempertahankan status tertutup setelah aplikasi uji dimulai ulang. Ikon **↻** sudah diklik di Herdr. Pengujian panel juga memeriksa bahwa aksi ini hanya memuat ulang data lokal, tombol penutup tetap tersedia ketika sibuk, dan tombol di bilah atas tidak menjalankan pemantau data kedua.

**Experience First** menempatkan tombol pembuka di luar panel. **Prove It Works** memeriksa perilaku di jendela Herdr dengan sesi Codex yang sedang berjalan.

## Persetujuan otomatis · versi 1.5.0

[Hasil langsung di Herdr](auto-write-checks.json) mencatat dua permintaan terpisah. Di workspace uji, Claudia menjalankan dua worker Codex melalui MCP Ork. Dua tugas memperoleh izin otomatis dan tidak ada izin manual. Kedua laporan diterima, tidak ada event tertunda, dan tiga sesi uji telah dilepas.

| Pengujian | Hasil |
|---|---|
| Martina [FE] | Worker menambahkan `reviewed` ke `states.json` di worktree Git dengan HEAD terlepas. Enam pemeriksaan lulus. Array asli tetap berisi satu nilai, `completed`. |
| Delfi Brea [DOCS] | Worker mengubah `pending` menjadi `approved` di salinan `test.txt` tanpa Git. Empat pemeriksaan lulus. Sumber tetap `pending`. |
| Migrasi | SQLite versi 4 menyimpan asal izin pada setiap tugas tulis yang disetujui. Dua alias lama tersedia tanpa pilihan mode. Satu tugas, empat catatan sesi, satu laporan, 27 event lama dan 107 referensi Inbox tetap utuh. |
| Tes gabungan | Simulasi panel memeriksa bahwa tombol memerlukan bukti dan menolak tampilan lama. Uji CLI dengan dua salinan contoh menjalankan perintah yang dipakai tombol, mencocokkan isi kedua salinan, memeriksa sumber, dan menyelesaikan kedua review. Tombol belum diklik secara langsung di jendela asli. |
| Batas izin | Uji negatif mencakup daftar kosong, direktori, glob, file di luar proyek, basis berubah, repo kotor, worktree yang dipindah ke branch, dan penambahan metadata Git dalam salinan folder. |

**Boundary Discipline** memisahkan pendaftaran dari cakupan tugas. **Make Operations Idempotent** menjaga agar pengulangan tidak memperluas izin atau menduplikasi salinan. **Prove It Works** membandingkan sumber dan kedua salinan sesudah worker selesai. Bagian versi terdahulu di bawah merekam perilaku sebelum perubahan ini.

## Full Access · versi 1.4.0

[Hasil pengujian akses](access-checks.json) memuat nilai yang dibaca dari konteks lima giliran Codex. Setiap berkas catatan dicocokkan dengan PID proses Herdr dan direktori sesi uji. Ketiga proses memakai `danger-full-access` dan `never`. Tidak ada dialog izin perintah yang perlu dijawab dalam pengujian ini.

| Uji | Hasil langsung |
|---|---|
| Claudia | Dijalankan dari `/tmp`. Pemanggilan kedua memfokuskan terminal yang sama. Ketiga giliran menggunakan Full Access. |
| Martina [FE] | Worker baca memeriksa baris kedua di repo Git. Satu pemeriksaan lulus, tanpa perubahan file. |
| Delfi Brea [DOCS] | Ork menolak peluncuran sebelum ada persetujuan. Sesudah persetujuan satu file, worker tulis mengubah `pending` menjadi `checked` di salinan folder. Ketiga pemeriksaan lulus. Isi file sumber tetap sama. |
| Penutupan | Kedua laporan berstatus `done`, semua event diterima, dan ketiga sesi uji dilepas. Sesi harian dipertahankan. |

**Boundary Discipline** menempatkan pengaturan akses pada peluncur Codex milik Ork. **Make Operations Idempotent** mempertahankan sesi aktif dan menampilkan petunjuk untuk sesi lama. **Prove It Works** memeriksa kebijakan yang dipakai setiap proses. Worktree, salinan folder, aturan peran dan review tetap berlaku. Full Access tidak menyediakan pembatasan sistem operasi untuk tugas baca.

## Claudia, worker dan folder biasa · versi 1.3.0

[Hasil per worker](team-checks.json)

| Skenario | Hasil langsung |
|---|---|
| Koordinator | Tab, Board dan status MCP menampilkan Claudia. Identitas terminal tetap diperiksa dengan label, ID, PID, waktu pembuatan, proses dan direktori kerja. |
| Martina [FE] | Membaca `states.json` baris 2 di repo Git contoh. Enam pemeriksaan lulus. Sandbox menolak penulisan cache xcrun dan pemeriksaan Git tetap selesai dengan kode 0. |
| Bea González [QA] | Membaca `spec.txt` baris 2 di folder biasa. Tiga pemeriksaan lulus. Tugas dan review menggunakan sidik jari folder. |
| Review gabungan | Claudia menerima dan meninjau kedua laporan, mengonfirmasi dua event dan menyimpulkan bahwa nilai `completed` sama. |
| Delfi Brea [DOCS] | Pada uji tulis terpisah, operator menyetujui satu file contoh lalu menjalankan worker. Baris 2 salinan berubah menjadi `State: reviewed`. Pemeriksaan byte menunjukkan file asal tetap `State: pending`. Tiga pemeriksaan worker dan review operator lulus. Tidak terbentuk `.git`. |
| Pembaruan Board | Panel awal masih mengawasi lokasi harian. Setelah perbaikan, panel mengikuti direktori notifikasi dari CLI dan berpindah ke revisi 19 tanpa klik Segarkan. Dua worker dan dua tugas selesai terlihat. |
| Instalasi | SQLite versi 3 memuat jenis proyek, kode pekerjaan dan nama sesi. Pengujian migrasi mempertahankan riwayat lama. Dua alias Git dan 107 referensi harian masih tersedia saat instalasi. Nama tab sesi aktif diperbarui tanpa mengirim prompt, memilih izin, atau menghentikan sesi harian. |

Semua sesi uji dilepas setelah pengecekan. Tes lokal juga mencakup dua peran yang sama secara bersamaan, pengulangan permintaan, perubahan sumber saat penyalinan, file di luar persetujuan, symlink, hardlink pada salinan, repo bersarang dan integrasi campuran folder dengan Git.

## Registrasi proyek · versi 1.2.1

Perintah `ork project add` pada folder induk beberapa repo sebelumnya hanya menghasilkan `CalledProcessError`. CLI sekarang meminta folder utama yang berisi `.git`. Jika pengguna memilih subfolder di dalam repo, CLI menunjukkan root yang terdeteksi. Jika Git gagal pada root, CLI menyarankan perintah diagnosis tanpa menyalin keluaran galat mentah.

Tiga tes regresi memeriksa ketiga kondisi itu. Uji CLI di direktori data terisolasi memastikan folder induk ditolak tanpa menambahkan alias. Menambahkan repo aktif yang sama dua kali tetap menghasilkan satu alias baca-saja. Registrasi harian setelah perbaikan memuat `proyek` dan `repository`. Tidak ada tugas yang diluncurkan saat mendaftarkan alias.

## Workspace global dan MCP · versi 1.2.0

[Ringkasan uji langsung](global-checks.json) mencatat sesi dan event di lingkungan uji. Pengujian menggunakan `ORK_HOME` dan `HERDR_APP_HOME` terpisah. Tidak ada perubahan tingkat kepercayaan folder atau pilihan model Codex.

| Skenario | Hasil yang diperiksa |
|---|---|
| Jalankan dari `~` saat App uji tertutup | Herdr terbuka dengan layout `ork-codex`. Codex berjalan di `$ORK_HOME/workspace`. |
| Ulangi dari `/tmp` dan repo Git | Identitas koordinator sama, hasil `focused` dua kali. Pengujian terpisah dengan dua pemanggil serentak memakai satu reservasi. |
| Koordinator berhenti, App uji ditutup | `ork start` membuka App lagi, menonaktifkan ikatan yang sudah selesai dan membuat satu koordinator baru. Dua alias dan empat tugas dari percobaan pertama tetap tersimpan. |
| Pekerjaan lintas proyek | Dua worker untuk `api` dan dua untuk `ui`. Event 49–52 menunjukkan empat worker berjalan sebelum laporan pertama pada event 53. Semua laporan disetujui di event 57–60. Koordinator menerima empat konfirmasi dan merangkum bahwa hanya API memiliki status `failed`. Kedua checkout bersih di SHA asal. |
| Override dan MCP | `ork start --cwd` membuka koordinator uji di root API. Alat `integrations`, `sync_mine` dan `references` berjalan melalui MCP Ork. GitHub memberikan nol PR review pribadi. Uji terpisah `github.search_prs` menghasilkan 197 PR pada dua halaman dengan nol perubahan saat diulang. |
| Kontrol lokal | Melepas dan mengaktifkan kembali alias uji mempertahankan repo. `ork tools disable github` memblokir permintaan baru dan `enable` mengaktifkannya lagi. Tidak ada sesi uji tersisa. |
| Terminal berubah menjadi shell | Simulasi identitas berubah, duplikat, terminal hilang dan nomor proses berbeda menolak fokus, pengiriman pesan dan penghentian otomatis. Tidak ada manipulasi shell pengguna. |

Pada percobaan pertama, dua laporan Git merujuk `.` dan `.git/HEAD` sebagai bukti baris kode. Review menolaknya. Kedua tugas uji itu dibatalkan, riwayatnya dipertahankan. Validasi sekarang menolak path yang salah sebelum laporan terkunci. Pemeriksaan perintah tanpa bukti file menggunakan `checks`. Tabel di atas menggunakan permintaan baru dengan empat laporan yang diterima.

Dalam instalasi harian, peluncuran dari `/tmp` memfokuskan koordinator yang sudah ada, tanpa mengetik atau menghentikannya. Sesi yang berjalan sebelum pembaruan memuat daftar alat baru pada peluncuran berikutnya. Satu alias dan 107 referensi tetap tersimpan. Layout harian melaporkan nol galat. Uji tutup dan buka kembali memakai jendela uji terpisah. Core bersama tetap berjalan.

## Delapan fase

| Fase | Hasil | Bukti |
|---|---|---|
| 1. Pilot dasar | Koordinator PStack t2 membaca dua laporan dari t3 dan t6. API mengembalikan satu status tambahan, `failed`. | [SHA dan baris](pilot.md) |
| 2. Penyimpanan | SQLite privat, WAL, versi 2, empat slot, dependensi, pembatasan proyek dan reservasi serentak diuji. Integritas serta foreign key diperiksa setelah pengujian. | [Tes Python](python-tests.txt) |
| 3. Delegasi | R1 dan R4 masing-masing mengoordinasikan dua Codex lewat MCP. Verifikasi ulang R4 memakai perintah terpasang, t17 sebagai koordinator, t18 untuk API dan t19 untuk UI. Kedua worker dikirim sebelum laporan pertama. | [Pemeriksaan laporan R4](live-checks.txt) |
| 4. Inbox | Pertanyaan R1 dijawab lewat panel Herdr. R2 dan R3 memakai CLI yang sama dengan panel. Jawaban ganda pada revisi lama ditolak. R3 menguji pengiriman otomatis sampai review. | [Event 53 dan 56–60](pilot-events.json) |
| 5. Pemulihan | Koordinator t9 diganti t12 dengan worker lama tetap hidup. Penggantian t12 ke t15 saat event 40 tertunda melanjutkan worker t13 yang sama. Proses shell pengganti dan hilangnya terminal diuji lewat simulasi. | [Panduan pemulihan](recovery.md) |
| 6. Herdr | Board, Inbox, Kanban dan History terpasang. Klik pilihan dan Kirim jawaban diuji di App. Peralihan ke `main` lalu kembali ke `ork-codex` menghasilkan daftar error kosong. | [Tes panel](panel-tests.txt) dan [panel awal](empty.png) |
| 7. Penulisan lokal | Dua worktree Git terpisah mengubah hanya `states.json`. Pemeriksa menguji keduanya bersama sebelum menerima laporan. Pemeriksaan lain memastikan perubahan setelah konfirmasi menggagalkan review. | [Diff dan tes gabungan](pair-test.txt) |
| 8. Sumber pekerjaan | Ketiga sumber berhasil dibaca melalui MCP Codex. GitHub beralih dari `gh` ke MCP pada versi 1.2.0. Pembaruan parsial mempertahankan 93 referensi ClickUp selama batas harian berlaku. | [Bukti fase 8](phase8-checks.json) dan [panduan](connectors.md) |

## Hasil yang dapat diperiksa

- **R1** membuktikan API mendeklarasikan `completed` dan `failed`, sedangkan UI hanya mendeklarasikan `completed`. Dua penanda awal memerlukan bantuan manual. Herdr membedakan `done` dari `idle`. Pada versi ini membaca nol baris riwayat tidak menandai hasil sudah dilihat. Ork sekarang membaca satu baris pada terminal terverifikasi, membuang keluaran, memeriksa identitas lagi, lalu hanya mengirim bila idle.
- **R2** menjalankan worker tulis di t13 dan t14. Jawaban diproses saat koordinator berganti. Kedua versi uji mendeklarasikan `completed`, `failed` dan `cancelled`. Simulasi polling berhenti pada ketiganya dan tetap berjalan untuk `queued` dan `processing`. Tes gabungan memakai JSON contoh. Belum ada pengujian aplikasi atau browser proyek nyata.
- **R3** menguji pengiriman otomatis setelah perbaikan. Koordinator t15 menerima jawaban event 56 dan meneruskannya sebagai event 57. Worker t16 mengonfirmasi revisi 2, melapor pada event 59, dan koordinator menerima pada event 60. Dialog izin MCP tetap mengikuti pilihan pengguna untuk sesi uji.
- **R4** mengulangi audit di checkout asli setelah perubahan terisolasi. SHA API `9caa1f1ec61600f4307fd06fe691f97fdec54d94` dan UI `7297fe5465fbc8fd462df5883c0a034011e2fa26` tetap sama. Kedua checkout bersih dan selisih asli masih terlihat.

ID terminal di atas adalah catatan historis. Jangan memakainya sebagai tujuan perintah. [81 event yang diringkas](pilot-events.json) mencatat ACK akhir, tanpa menyalin isi layar atau tiket tim. [Metrik pilot](pilot-metrics.json) menunjukkan rata-rata durasi 146,9 detik dan waktu tunggu jawaban 48,3 detik. Angka ini hanya menggambarkan pilot.

## Sumber eksternal dan batas verifikasi

**Uji awal fase 8 pada versi 1.1.0** memakai dua basis data uji terpisah dan Inbox harian. [Ringkasan hasil tanpa judul dan URL pribadi](phase8-checks.json) mencatat waktu UTC untuk setiap sumber. Tabel ini menunjukkan dua cakupan yang berbeda.

| Sumber | Pribadi | Cakupan eksplisit | Perubahan ketika masing-masing diulang |
|---|---|---|---|
| GitLab via MCP Codex | 14 MR sebagai reviewer | 12 MR pada satu proyek privat | 0 |
| ClickUp via MCP Codex | 93 tugas untuk pengguna | 112 tugas aktif dalam dua halaman pada satu list | 0 |
| GitHub via `gh` | 0 PR yang meminta review | 197 PR dari `herdrdev/herdr-core` | 0 |

- Dua kali `ork sync --mine` menghasilkan 107 referensi. Pengulangan tidak menambah, mengubah atau menghapus data. Pengujian per cakupan memakai 321 URL unik. Pemeriksaan integritas SQLite dan foreign key lulus di ketiga basis data.
- Klik **Inbox → Sinkronkan** di Herdr App menghasilkan 107 referensi pada penggunaan pertama. Pemeriksaan `ork status` menemukan 107 URL unik di Inbox harian, nol tugas dan nol worker aktif. Tidak ada penulisan ke layanan eksternal. Tujuh berkas instalasi sesuai dengan manifest dan App melaporkan nol galat.
- Pengujian memakai sebagian kuota MCP ClickUp. Pada 28 Desember 2026 pukul 23.12 WIB, ClickUp melaporkan 100 dari 100 panggilan harian telah digunakan. Pembacaan terakhir yang berhasil di Inbox harian terjadi pukul 23.09.45 WIB. Waktu tunggu penyedia dicatat di penyimpanan lokal, ditambah satu menit sebagai jeda. Coba lagi secara manual pada 29 Desember 2026 pukul 13.50 WIB atau sesudahnya.
- Awalnya pembatasan ClickUp menghentikan sinkronisasi gabungan. Setelah perbaikan, koordinator Codex di Herdr memanggil `ork.sync_mine` dan mendapat 14 MR GitLab serta 0 PR GitHub dari pembacaan baru, bersama 93 tugas ClickUp tersimpan. Pengujian CLI pukul 23.14.56 WIB mengonfirmasi kondisi ini, termasuk `complete=false` dan kode keluar 2. Data tersimpan bisa berubah di layanan asal selama jeda.
- Uji dengan simulasi waktu membuktikan pencegahan panggilan selama jeda dan percobaan berikutnya setelah jeda. Pembacaan langsung setelah kuota pulih belum diuji. Tampilan peringatan parsial diuji pada model panel. Uji klik di App dilakukan saat kuota masih tersedia.

Jalur opsional GitLab publik sebelumnya menghasilkan 103 MR melalui HTTPS anonim. Jalur opsional `--direct` untuk GitLab privat dan ClickUp diuji dengan simulasi. Integrasi MCP berhasil tanpa autentikasi `glab` aktif dan tanpa `CLICKUP_TOKEN`. Tidak ada pengukuran biaya atau token, perubahan produksi, push, pembuatan PR/MR atau deploy.

## Mutu dan batas penggunaan

[168 tes Python](python-tests.txt) dan [32 tes JavaScript](panel-tests.txt) lulus. Ruff, validasi mod asli, pemeriksaan basis data, verifikasi instalasi dan `pstack --doctor` lulus. Ringkasan uji komponen dan pilot di atas membedakan simulasi dari alur langsung. Untuk repo Git, pemeriksaan perubahan saat mode baca memakai status Git serta metadata file yang terlihat oleh Git. File diabaikan Git tidak tercakup. Untuk mode tulis, gunakan proyek tepercaya dan tinjau seluruh diff.

[Log keputusan](decisions.tsv) mencatat perubahan dan kegagalan awal. Prinsip **Model the Domain** memisahkan status tugas dari status proses. **Boundary Discipline** membatasi akses penyedia ke lima alat MCP bertanda baca-saja. **Make Operations Idempotent** diterapkan pada penguncian startup, kunci permintaan, penolakan jawaban ganda dan pengulangan sinkronisasi tanpa duplikasi. **Separate Before Serializing Shared State** menghasilkan satu worktree terpisah per penulis. **Prove It Works** mendasari uji ulang melalui sesi Codex dan panel Herdr asli.

Worktree uji tetap berada di `work/ork-pilot/checkouts/te8e421c59277b691` untuk API dan `work/ork-pilot/checkouts/t8d31d10c9e8b8ef3` untuk UI. Lokasinya relatif terhadap folder percakapan. Paket sumber hanya memuat kode, pengujian, dokumentasi dan bukti terpilih. Dua checkout tadi tidak diperlukan untuk menjalankan Ork.
