# Cara menggunakan Ork di Herdr

[Indeks dokumentasi](README.md) · [Yang sudah dikerjakan](riwayat-pengembangan.md)

Panduan ini memakai satu file contoh. Di akhir latihan, kamu bisa melihat laporan worker dan membandingkan isi file sumber dengan hasil edit di salinan kerja.

| Tempat | Gunakan untuk |
|---|---|
| Terminal biasa di luar tab agen | Menjalankan perintah `ork`, mendaftarkan proyek, memeriksa status dan menutup sesi yang sudah selesai. |
| Tab **Claudia** di Herdr | Menulis permintaan dalam bahasa sehari-hari, memberi arahan lanjutan dan membaca rangkuman. |
| **Explorer** di kiri dan panel **Ork** di kanan | Berpindah ke terminal agen, menjawab pertanyaan dan memeriksa hasil. |

> **Sebelum mulai**, pilih proyek tepercaya. Ork meluncurkan Claudia dan worker baru dengan **Full Access**. Proses Codex bisa mengakses file dan jaringan sesuai hak akun sistem, termasuk pada tugas baca. Jangan masukkan kredensial ke pesan, bukti tes atau laporan.

## 1. Periksa instalasi

Jika `ork` sudah tersedia, jalankan `ork doctor`. Setelah memperbarui kode panel, jalankan ulang `python3 install.py` dari folder sumber untuk menyamakan mod Herdr dengan CLI. Jika memakai [QA browser](qa-browser.md), gunakan Python dari lingkungan Playwright yang sama setiap kali menjalankan `install.py`. Jika **Board** menandai Claudia versi lama, [perbarui Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan). Untuk instalasi pertama, siapkan Python 3.12+, Git, Herdr Core (`hc`), Herdr App dan Codex CLI yang sudah login. Buka Herdr App sekali agar konfigurasi awal terbentuk.

Jalankan perintah berikut dari folder sumber Ork yang berisi `install.py`.

```sh
python3 install.py
export PATH="$HOME/.local/bin:$PATH"
ork doctor
```

Pastikan `database` bernilai `ok`, `app` menunjuk ke `herdr-app`, serta versi `core` dan `codex` muncul. Kolom `version` menunjukkan versi Python. Jika diperlukan, tambahkan baris `export` tadi ke konfigurasi shell agar berlaku di terminal baru.

Periksa juga bagian `pstack` di hasil `ork doctor`. Jika `available=true`, Ork dapat memuat [skill dan playbook PStack](pstack.md) dari instalasi lokal. Jumlah panduan muncul di `skills` dan `playbooks`. Jika `available=false`, lihat `reason`. Latihan tetap bisa dijalankan tanpa PStack.

Launcher `~/.local/bin/ork` merujuk ke folder sumber. Jika folder dipindahkan, jalankan ulang installer dari lokasi baru. Jika muncul pesan **File berbeda, dipertahankan**, periksa file yang disebut sebelum memperbarui instalasi.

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

- **Keputusan pekerjaan** muncul di **Ork → Inbox**. Pilih opsi lalu klik **Kirim jawaban**. Claudia meneruskannya ke worker asal.
- **Dialog kepercayaan folder atau izin alat** muncul di tab Codex terkait. Periksa lokasi dan permintaannya sebelum menyetujui. Gunakan pilihan untuk sesi ini saja bila sesuai.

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

## 5. Selesaikan sesi latihan

Jalankan `ork status`. Cocokkan `workers[].task_id` dengan tugas latihan dan ambil `session_id` milik worker tersebut. Jika tugas sudah selesai, terminal siaga dan kamu tidak lagi membutuhkannya, ganti `ID_SESI` lalu jalankan perintah berikut untuk setiap worker latihan.

```sh
ork release ID_SESI
```

Perintah ini menutup terminal worker dan membebaskan satu slot. Riwayat tugas dan salinan kerja tetap tersimpan. Jangan gunakan ID Claudia, ID tugas atau nama tab untuk melepas worker. Jika ingin menonaktifkan alias latihan setelah semua tugas dan sesi terkait selesai, jalankan `ork project remove latihan`. Folder asal tetap ada.

## Menyiapkan pekerjaan berikutnya

| Kebutuhan | Langkah |
|---|---|
| Mengganti worker yang berhenti | Setelah sesi lama dilepas, isi langkah tersisa di **Board → Detail tugas → Serah terima**. [Tinjau dan jalankan pengganti](serah-terima.md) pada folder yang sama. |
| Mendapat pemberitahuan | Pilih **Monitor → Notifikasi macOS → Aktifkan** dan izinkan di macOS. Klik [notifikasi](notifikasi.md) untuk membuka tugas yang sesuai. |
| Membuat laporan mingguan | Pilih **Monitor → Jadwal berkala → Tambah jadwal**. Isi nama `mingguan`, alias `latihan`, interval `10080` dan instruksi *Baca status.txt dan ringkas status minggu ini*. Pilih **Simpan jadwal**. Periksa [jadwal berikut dan riwayat](jadwal-berkala.md). |
| Memilih model | Buka **Monitor → Model Codex → Atur model**. Pilih model untuk QA lalu periksa **Board → Detail tugas → Model per peran** pada tugas QA baru. [Periksa bukti pemakaian](model.md). |
| Memilih spesialis | Buat profil dengan `ork profile add go 'Periksa kontrak API' --skill architect`. Di **Board → Alur kerja dan templat → Edit**, pilih revisi seperti **go@1** untuk [meninjau instruksi dan skill](pstack.md#profil-worker). |
| Memantau satu permintaan | Buka **Board → Detail tugas → Linimasa**. [Aktivitas](kolaborasi.md#linimasa-permintaan) mencakup semua proyek dalam permintaan yang sama. |
| Mengatur anggaran | Jalankan `ork budget set request R1 500000`. **Monitor → Penggunaan Codex** [memperingatkan mulai 400.000 token](monitor.md#anggaran-token). |
| Menelusuri dampak API | Minta Claudia mencari pemanggil `GET /orders/:id` di alias `api` dan `ui`. Bandingkan [lokasi kode](peta-proyek.md) dengan `ork graph --project api --project ui --endpoint 'GET /orders/:id'`. |
| Menguji formulir | Minta worker QA menguji URL aplikasi uji lokal dengan data fiktif. Baca hasil langkah dan periksa [tangkapan layar](qa-browser.md). |
| Menyiapkan PR atau MR | Sesudah review akhir, jalankan `ork delivery draft R1 api` untuk memeriksa branch, pesan commit dan hasil tes. [Commit, push dan publikasi](pengiriman-git.md) masing-masing memerlukan perintah terpisah. |
| Membagi pekerjaan | Buka **Board → Alur kerja dan templat**, pilih templat, edit setiap tahap, lalu pilih **Pratinjau → Buat tugas**. Saat siap, klik **Jadwalkan tahap baru**. [Contoh BE dan FE paralel](workflow.md). |
| Bertukar informasi | Minta FE menanyakan kontrak API kepada BE dalam permintaan yang sama. Claudia dapat membaca dan membalas [pesan teknis](kolaborasi.md). |
| Mengingat keputusan | Buka **Board → Memori proyek**, pilih alias dan jenis catatan. Klik **Simpan draf** lalu **Setujui** setelah isi benar. [Aturan persetujuan](kolaborasi.md#menyimpan-keputusan-proyek). |
| Merencanakan BE dan FE | Minta Claudia menyusun draf. Buka **Board → Alur kerja dan templat → Draf Claudia**. Edit tahap dan rencana tes, lalu periksa konflik dan kebutuhan slot di **Pratinjau**. [Contoh permintaan](workflow.md#merencanakan-pekerjaan-dengan-claudia). |
| Menguji beberapa hasil tulis | Setelah semua laporan siap, jalankan `ork integration run R1 tes.json --max-repairs 2` untuk workflow R1. Periksa **Tes gabungan → Lihat hasil otomatis**. Pilih **Konfirmasi hasil ini** hanya setelah memeriksa hasil lulus. [Contoh tes.json dan riwayat kegagalan](tes-gabungan.md). |
| Mengembalikan hasil yang sudah diterapkan | Buka **Lihat diff → Tinjau pemulihan**. Periksa perubahan balik lalu pilih **Pulihkan ke sumber**. Jika isi terbaru berubah, Ork menghentikan [pemulihan](diff.md#restaurasi-setelah-penerapan). |
| Mengatur slot | Periksa kapasitas reviewer di **Monitor**. Pilih **Lepas sesi → Ya, lepas** hanya untuk sesi siaga yang sudah tidak diperlukan. [Dampak pada antrean](smart-queue.md#kapasitas-reviewer). |
| Memeriksa implementasi | Sebelum laporan pertama, pilih **Board → Detail tugas → Aktifkan review kode**. Siapkan slot untuk reviewer. [Cara menangani temuan](review.md). |
| Meninjau hasil | Pilih **Board → Detail tugas → Lihat diff**. Gunakan **Tinjau bersama** bila beberapa tugas dalam permintaan yang sama mengubah proyek itu. [Keputusan dan pemulihan](diff.md). |
| Memeriksa kapasitas | Buka **Monitor → Token Ork** untuk [durasi, CPU dan RAM](monitor.md). Pilih **Salinan kerja → Periksa ruang** untuk [memeriksa salinan lama](cleanup.md) sebelum memilih apa yang dihapus. |

## Menggunakan proyek sendiri

### Repo Git

Ganti `aplikasi` dan lokasinya dengan nama dan root repo yang sebenarnya. Jika root sudah terdaftar, gunakan alias yang ada.

```sh
root=$(git -C "$HOME/dev/aplikasi" rev-parse --show-toplevel) &&
  ork project add aplikasi "$root" &&
  ork project base aplikasi
```

Perintah pertama mencari direktori utama repo. Perintah terakhir menampilkan SHA commit saat ini. Untuk perubahan, repo harus bersih, termasuk dari file baru yang belum dilacak. Setiap tugas tulis mendapat worktree, yaitu direktori kerja Git terpisah pada commit tersebut. Ork tidak melakukan commit, push, merge atau deploy otomatis.

### Folder tanpa Git

Gunakan `ork project add ALIAS PATH --no-git` seperti pada latihan. Pilih folder fisik di luar repo Git dan direktori data Ork. Setiap tugas tulis menyalin seluruh isi, termasuk file tersembunyi. Symlink, file khusus dan repo Git bersarang menghalangi penyalinan. Lihat [aturan perubahan lokal](local-write.md) untuk batas kedua jenis proyek.

### Mengatur kapasitas dan melihat penggunaan

Buka **Herdr → Ork → Monitor**. Pilih **Atur batas**, gunakan **−** atau **+**, lalu tekan **Simpan**. Misalnya, ubah **Maksimum worker** dari 4 ke 6. Jika satu worker aktif, angka menjadi **1 / 6** dengan lima slot tersedia. Claudia tidak memakai slot. **Batal** membuang perubahan. Batas berlaku untuk semua proyek di lokasi data Ork yang sama.

Perintah berikut menampilkan pengaturan, mengubah batas menjadi enam worker dengan ambang disk dan CPU masing-masing 90%, lalu memeriksa kondisi komputer dan penggunaan Codex.

```sh
ork limits
ork limits --max-workers 6 --disk-percent 90 --cpu-percent 90
ork monitor
ork usage
```

**Monitor** menampilkan sisa disk, beban CPU seluruh komputer, kuota Codex beserta waktu reset yang tersedia, dan token percakapan Ork yang terukur. Klik peringatan di panel untuk membuka detail. [Arti angka, frekuensi pemeriksaan dan batas pengukuran](monitor.md).

### Pekerjaan paralel dan arahan lanjutan

Jika kamu sudah mendaftarkan alias `api` dan `ui`, coba pesan ini.

> Claudia, jalankan dua worker baca secara paralel. Minta worker BE memeriksa status yang dikirim proyek `api` dan worker FE memeriksa status yang ditangani proyek `ui`. Bandingkan kedua laporan dan tampilkan perbedaan beserta file, baris dan SHA tiap repo.

Saat worker masih bekerja, kamu dapat menambahkan arahan melalui Claudia.

> Teruskan ke worker FE agar memeriksa juga tampilan saat permintaan gagal. Pertahankan tugas yang sama dan konfirmasikan saat arahan diterima.

Periksa **History** atau `workers[].steering` dari `ork status`. Nilai `sent` berarti pesan terkirim ke Herdr. Nilai `acked` berarti worker mengakui arahan. Tunggu laporan untuk memastikan hasilnya. Perluasan daftar file yang boleh diubah memerlukan tugas baru.

### Menjadwalkan pekerjaan berurutan

> Claudia, jalankan perubahan kontrak status di proyek `api` terlebih dahulu. Setelah hasilnya diperiksa, sesuaikan proyek `ui` dengan kontrak itu. Gunakan prioritas 80 untuk keduanya.

Lihat **Ork → Board → Detail tugas**. Untuk tugas FE, **Smart Queue · Prioritas 80** menandakan penjadwalan otomatis. **Dependensi** menunjukkan tugas yang harus diperiksa lebih dulu. Setelah **Review dependensi** BE tercatat dan tersedia slot, FE bisa membaca hasil BE. BE tetap **Ditinjau** sampai review akhir. [Panduan Smart Queue, contoh CLI dan cara menjeda](smart-queue.md).

### Jika ada beberapa tugas tulis

Untuk satu tugas tulis, Claudia bisa meninjau hasil setelah pemeriksaan lulus. Jika satu permintaan memuat lebih dari satu tugas tulis yang tidak dibatalkan, termasuk pada proyek yang sama, lakukan langkah berikut.

1. Tunggu semua laporan siap. Di **Board**, buka tugas berstatus **Ditinjau** lalu lihat **Tes gabungan** dan daftar salinan.
2. Jalankan pengujian yang memeriksa hasil seluruh salinan bersama. Bila pengujian gagal, sampaikan kegagalannya kepada Claudia.
3. Hanya setelah lulus, masukkan nama tes, hasil dan bukti dalam satu baris lalu pilih **Catat tes lulus**. Tombol ini mencatat hasil yang kamu uji sendiri. Claudia kemudian dapat menyelesaikan review.

## Saat perlu bantuan

| Gejala atau kebutuhan | Tindakan |
|---|---|
| Panel kanan tertutup | Klik [tombol Ork](sidebar.png) di kanan atas. Explorer di kiri tetap tersedia. |
| Worker terlihat siaga tetapi tugas belum selesai | Periksa **Board**, `ork inbox` dan dialog pada tab worker. Status proses dan status tugas bisa berbeda. |
| Slot worker penuh | Periksa `ork limits`. Worker yang menunggu keputusan atau belum dilepas tetap memakai slot. Saat slot tersedia, tugas terjadwal yang siap akan mulai. Untuk antrean manual, minta Claudia menjadwalkan ID yang sama. |
| Peringatan CPU atau disk | Periksa **Monitor**. Kurangi penugasan baru jika CPU sibuk atau tinjau ruang kosong di volume data Ork. Ork tidak menghentikan proses atau menghapus file. |
| Claudia memakai versi lama | Panel baru bisa dipakai tanpa mengganti sesi. Untuk memuat alat verifikasi baru di Claudia, simpan draf, tunggu Claudia siaga, lalu pilih **Board → Perbarui Claudia → Lanjutkan** atau jalankan `ork start --refresh`. |
| Sesi hilang atau identitasnya meragukan | Mulai dengan `ork recover --preview`. Ikuti [panduan pemulihan](recovery.md) sebelum mengambil tindakan. |
| Ingin melihat pekerjaan dari GitHub, GitLab atau ClickUp | Cek `ork tools`, lalu pilih **Inbox → Sinkronkan** atau jalankan `ork sync --mine`. **Segarkan** hanya membaca data lokal. [Rincian konektor](connectors.md). |
| Alias hilang saat berpindah terminal | Bandingkan kolom `home` dari `ork doctor`. Nilai `ORK_HOME` atau opsi `ork --home PATH ...` memilih data dan daftar alias tersendiri. |

Data standar berada di `~/.local/share/ork/`. Folder `workspace/` dipakai Claudia, `checkouts/` menampung hasil perubahan, dan `state.sqlite3` menyimpan data tugas serta riwayat. Keluaran `ork status` dapat memuat lokasi proyek, isi laporan dan referensi pribadi. Periksa isinya sebelum membagikan.

## Menentukan dan mengulang tes

1. Jalankan `ork catalog scan aplikasi` dan `ork catalog draft aplikasi`. Ganti `aplikasi` dengan alias proyekmu. Periksa asal kandidat perintah dan konflik. [Tinjau alat](katalog-proyek.md) atau [atur kriteria](verifikasi-tugas.md) sebelum menyiapkan tugas tulis.
2. Jalankan `ork verify preview aplikasi --job FE --path src/form.js` dengan peran dan file sebenarnya. Periksa ID, alasan dan hasil harapan. Bila `limitation` terisi, tinjau cakupan tes sebelum melanjutkan. Di **Board → Alur kerja dan templat → Pratinjau**, periksa juga pilihan per tahap.
3. Pada **Board → Detail tugas → Riwayat verifikasi**, pilih dua percobaan. Bandingkan harapan, hasil aktual dan jumlah kasus. Jalankan `ork verify status TASK` dengan ID tugas untuk melihat `blockers` dan `retry`. Ulangi tes jika isi berubah. Catatan manual tidak meluluskan cek otomatis wajib.
4. Untuk satu tugas tulis, perintah `ork verify allow TASK 1` mengizinkan satu putaran perbaikan. Batas awal nol. Setelah lulus, selesaikan review seperti biasa.

Untuk mengulang laporan dengan data fiktif atau mengukur latensi API, gunakan [laboratorium lokal](laboratorium.md). Untuk memeriksa penyebab waktu tunggu, versi alat, tugas yang dibuka kembali dan token terukur, jalankan `ork quality report`. Lihat [cara membaca laporan mutu](mutu.md).
