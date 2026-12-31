# Jadwal berkala untuk worker baca

[Indeks dokumentasi](README.md) · [Smart Queue](smart-queue.md) · [Pemulihan](recovery.md)

Gunakan jadwal berkala untuk pemeriksaan dependensi, audit kode atau laporan rutin. Setiap pelaksanaan jadwal `add` menghasilkan tugas baca baru di **Herdr → Ork → Board**. Worker tidak mendapat izin tulis dari Ork. Proses Codex tetap memakai [Full Access](../README.md#full-access), jadi pilih proyek tepercaya dan hindari rahasia dalam instruksi.

## Membuat jadwal

Daftarkan proyek dan [jalankan Claudia](panduan-penggunaan.md) terlebih dahulu. Buka **Herdr → Ork → Monitor → Pengaturan tugas → Jadwal berkala → Tambah jadwal**. Isi setiap kolom berlabel (**Nama jadwal**, **Alias proyek**, **Interval (menit)**, **Mulai pertama (opsional)** dan **Instruksi worker baca**). Pilih **Simpan jadwal** dan periksa waktu pelaksanaan berikutnya.

Untuk membuat jadwal dari terminal kontrol terpisah, cek alias dengan `ork project list`. Ganti `api` dengan alias yang kamu pilih. Jalankan hanya contoh yang kamu perlukan.

```sh
ork recurring add dependensi api 'Periksa versi dependensi di manifest dan lockfile lokal. Laporkan ketidaksesuaian tanpa mengubah file.' --every-minutes 1440
ork recurring add audit api 'Audit kualitas kode terbaru. Berikan bukti file dan baris serta usulan perbaikan tanpa mengedit.' --every-minutes 4320
ork recurring add mingguan api 'Rangkum perubahan Git tujuh hari terakhir dan tes yang masih perlu dijalankan.' --every-minutes 10080 --start 2027-01-04T08:00+07:00
ork recurring list
```

- Pilih nama unik untuk setiap jadwal. Pada contoh di atas, pemeriksaan dependensi berjalan setiap 24 jam, audit setiap 3 hari dan laporan setiap 7 hari.
- `--every-minutes` menerima 1 sampai 525600 menit. Tanpa `--start`, pelaksanaan pertama jatuh satu interval setelah pembuatan. Gunakan tanggal mendatang dengan zona waktu untuk memilih jam pertama. Ganti tanggal contoh bila sudah lewat.
- Periksa `next_at` dalam UTC. Contoh laporan dimulai pada Senin pukul 08.00 WIB, setara dengan `2027-01-04T01:00:00+00:00`. Interval tetap dihitung dalam menit meskipun zona waktu komputer berubah.
- MCP Claudia yang terverifikasi memeriksa jadwal saat siaga. Jika sesi lama masih memakai alat terdahulu, [perbarui saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan). Selama Claudia tidak berjalan, pemeriksaan otomatis berhenti. Saat aktif kembali, Ork hanya mengambil periode terakhir yang jatuh tempo dan mempertahankan jam jadwal berikutnya.

Untuk memeriksa jadwal segera dari terminal kontrol, jalankan `ork recurring tick`. Perintah ini bisa memulai worker. Ork memasukkan tugas yang sudah jatuh tempo ke [Smart Queue](smart-queue.md) dengan prioritas 50, kemudian mencoba menjalankan **semua** tugas terjadwal yang siap sesuai kapasitas. Lihat `runs` untuk periode yang baru diperiksa dan `started` untuk peluncuran oleh perintah tersebut. Gunakan `ork recurring list` jika hanya ingin melihat jadwal.

## Menjeda dan melanjutkan

Di **Herdr → Ork → Monitor → Jadwal berkala**, pilih **Jeda** atau **Lanjutkan** pada jadwal yang sesuai. Di terminal kontrol gunakan perintah berikut.

```sh
ork recurring pause mingguan
ork recurring list
ork recurring resume mingguan
```

`paused=true` menghentikan pembuatan tugas baru untuk jadwal tersebut. Waktu `next_at` tetap tersimpan selama jeda. Saat dilanjutkan, Ork melewati periode jeda dan menghitung waktu mendatang sesuai jadwal awal. Tugas yang sudah dibuat tetap berlaku. Untuk menjeda satu tugas yang masih antre, gunakan `ork schedule ID_TUGAS REVISI --pause` dengan data terbaru dari `ork status`.

Menonaktifkan alias proyek ikut menjeda jadwal. Setelah mendaftarkan ulang alias yang sama, periksa foldernya sebelum memilih `resume`. Jika direktori asli diganti, Ork menolak identitas baru. Periksa kembali lokasinya dan buat jadwal dengan nama baru jika memang berpindah proyek.

## Melihat hasil dan kendala

Di **Monitor → Jadwal berkala**, pilih **Riwayat** untuk melihat pelaksanaan terakhir. Klik **Lihat tugas** untuk membuka detail satu pelaksanaan di Board. Gunakan terminal kontrol untuk membaca laporan dan membuka halaman riwayat sebelumnya.

```sh
ork recurring history mingguan
ork recurring history mingguan --limit 10 --offset 10
```

Riwayat diurutkan dari yang terbaru. Secara bawaan Ork menampilkan 20 entri. Pilih 1–100 entri dengan `--limit` dan gunakan `--offset` untuk melewati entri yang sudah dibaca. Waktu `scheduled_at` menunjukkan periode yang diproses dan `recorded_at` menunjukkan saat Ork memeriksanya.

| Hasil | Tindakan |
|---|---|
| `task_id` terisi | Cari ID tugas di **Board → Detail tugas**. Lihat `state`, `summary` dan isi `report` setelah worker melapor. Tunggu review Claudia untuk status akhir. |
| `state=queued` | Periksa slot worker di **Monitor**. Jika `queue_error` terisi, ikuti [pemulihan antrean](smart-queue.md#jika-tugas-tetap-antre). |
| `skipped` menyebut tugas lama | Tuntaskan review atau [pulihkan sesi](recovery.md). Ork akan membuat tugas pada periode berikut setelah tugas lama berstatus `done`, `failed` atau `cancelled`. Sesi lama tetap memakai slot hingga dilepas melalui [Monitor](monitor.md#saat-slot-penuh). |
| `skipped` menyebut jadwal dijeda | Periksa lokasi dan identitas proyek. Setelah folder asli tersedia lagi, jalankan `ork recurring resume mingguan`. |

Untuk memeriksa implementasi gunakan `python3 -B -m unittest tests.test_recurring`. Tes memakai proyek sementara dan basis data lokal terpisah. Waktu jatuh tempo dan peluncuran worker disimulasikan.

## Audit katalog tanpa worker

Ringkasan juga menghitung regresi yang tidak lagi tertaut ke peta fitur. Periksa `unmapped_regressions` pada laporan sebelum menutup temuan.

```sh
ork recurring catalog periksa-peta api --every-minutes 1440
ork recurring history periksa-peta
ork recurring pause periksa-peta
```

Pilihan `catalog` menjalankan [audit sumber dan riwayat](katalog-proyek.md#merawat-katalog) secara lokal pada interval pilihanmu. Waktu mulai, pemeriksaan identitas alias, jeda dan pemeriksaan saat Claudia siaga mengikuti jadwal biasa. Audit ini tidak membuat tugas atau menjalankan tes proyek. Riwayat memiliki `task_id=null`, ringkasan dan `report`. `state=done` berarti audit selesai walau ada temuan. Periksa `unmapped_total` dan maksimal 50 contoh fitur baru. Gunakan `ork catalog audit api` untuk rincian terbaru, termasuk bila audit terhambat. Perubahan panduan atau kode memerlukan tugas tulis terpisah.
