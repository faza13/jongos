# Monitor Ork

[Indeks](README.md) · [Panduan penggunaan](panduan-penggunaan.md) · [Pemulihan](recovery.md)

Buka **Herdr → Ork → Monitor**. Dari **Board** kamu juga bisa mengeklik **Slot worker · semua proyek** atau peringatan di bawah daftar tab. Angka di Monitor berlaku untuk semua proyek dalam satu lokasi data Ork, meski kamu sedang memfilter Board.

![Monitor dengan satu worker dan contoh pengaturan batas di sebelah kanan](monitor.png)

Gambar simulasi ini menunjukkan Monitor sebelum pilihan **Lepas otomatis** tersedia. Di kiri, satu dari empat slot terpakai. Di kanan, perubahan batas menjadi enam masih berupa draf.

Klik judul **Worker aktif**, **Komputer**, **Pengaturan tugas** atau **Penggunaan Codex** untuk melipat atau membuka bagian itu. Di dalam **Penggunaan Codex**, kamu juga bisa melipat **Token Ork** dan, bila ada, **Anggaran token**. Saat panel pertama dimuat, **Worker aktif**, **Komputer** dan **Penggunaan Codex** terbuka, sedangkan **Pengaturan tugas** dimulai terlipat dengan ringkasan `Model · Notifikasi · Jadwal · Salinan` agar pemantauan tetap ringkas. Klik judul **Pengaturan tugas** untuk membuka isinya. Pilihan bertahan selama panel aktif, termasuk ketika data diperbarui atau kamu berpindah tab. Pemantauan tetap berjalan saat bagian dilipat.

Melipat **Worker aktif** membatalkan pilihan **Perbarui worker**, **Lanjutkan QA** atau **Lepas sesi** yang belum dikonfirmasi. Draf batas worker tetap tersedia sampai kamu memilih **Simpan** atau **Batal**. Melipat **Pengaturan tugas** menutup pilihan model dan membatalkan konfirmasi penghapusan salinan yang belum dijalankan.

## Pengaturan tugas

- **Notifikasi macOS → Aktifkan** meminta izin menampilkan [notifikasi tugas](notifikasi.md). Klik pemberitahuan untuk memeriksa tugas terkait di Board.
- **Jadwal berkala → Tambah jadwal** membuat [tugas baca rutin](jadwal-berkala.md). Pilih **Riwayat** untuk memeriksa hasil atau **Jeda** untuk menghentikan pembuatan tugas baru.
- **Model agen → Atur model** menampilkan pilihan untuk Claudia, Pelaksana, Reviewer dan QA. Klik **Pilih** pada peran yang ingin diubah. **Bawaan provider** mengikuti provider Claudia dengan model dan penalaran bawaan provider tersebut. Untuk Codex, periksa [bawaan subagen di `config.toml`](model.md#bawaan-subagen-codex). **Ikuti Claudia** menyalin ketiga pilihan Claudia. **Provider khusus** menetapkan pilihan tersendiri untuk peran itu. Klik **Simpan**. Untuk satu tugas yang masih mengantre, gunakan **Board → Detail tugas → Model tugas → Atur model**. [Panduan model agen](model.md).

## Memeriksa satu worker

Di **Worker aktif**, cari worker Codex bertanda **Versi lama**. Simpan draf yang belum dikirim, tunggu worker siaga dan pilih **Perbarui worker → Lanjutkan**. Slot tetap terpakai oleh worker yang sama. Bila sesi berganti, konfirmasi **Lepas sesi** yang lama tidak berlaku lagi. [Cara melanjutkan pembaruan yang terputus](recovery.md#memperbarui-worker-tanpa-kehilangan-percakapan).

Jika worker sedang menunggu keputusan, buka [Inbox → Perlu dijawab](panduan-penggunaan.md#membandingkan-pilihan-jawaban). **Tanya lagi** membuka diskusi di percakapan yang sama. Setelah kamu memilih jawaban dan menekan **Konfirmasi & lanjutkan**, periksa **Inbox → Sudah dijawab**. Status **Dilanjutkan** berarti agen sudah mengakui keputusan. Worker tetap memakai slot selama diskusi.

Di bagian **Penggunaan Codex → Token Ork**, cari nama worker. Jalankan `ork usage` untuk melihat angka di `sessions`.

| Panel | Arti |
|---|---|
| Durasi | Waktu sejak proses Codex berjalan, termasuk waktu siaga. Nilai CLI dalam `duration_seconds`. |
| Jumlah tugas | Satu penugasan per sesi worker aktif. Di CLI, `task_count` untuk koordinator bernilai nol. |
| CPU | Persentase proses dari `ps` dalam `cpu_percent`. Nilai bisa melampaui 100% bila beberapa inti digunakan. |
| RAM | Memori fisik proses (RSS) dalam MiB. Nilai CLI dalam `rss_bytes`. |

Ork hanya mengukur proses Codex worker yang bisa dicocokkan ke satu sesi terverifikasi. Proses anak seperti perintah tes tidak dijumlahkan. Tanda **—** atau **belum terukur** berarti sampel tidak tersedia. Tanpa data tarif yang memadai, biaya tetap tidak tersedia.

Jika ruang menipis, buka **Pengaturan tugas → Salinan kerja → Periksa ruang**. Periksa lokasi dan alasan perlindungan sebelum [menghapus pilihan](cleanup.md).

## Mengatur batas

Pilih **Worker aktif → Atur batas**, gunakan **−** dan **+**, lalu pilih **Simpan**. Pilih **Batal** untuk membuang draf. Jika terminal lain mengubah pengaturan saat draf terbuka, batalkan dan buka kembali agar pengaturan terbaru tetap aman.

| Pengaturan | Bawaan | Rentang | Dampak |
|---|---|---|---|
| Maksimum worker | 4 | 1–32 | Tugas berikutnya tetap antre selama slot penuh. |
| Peringatan disk | 90% | 1–100% | Muncul saat ruang yang terpakai atau dicadangkan mencapai ambang pada volume data Ork. |
| Peringatan CPU | 90% | 1–100% | Muncul saat rata-rata beban CPU seluruh komputer mencapai ambang secara berkelanjutan selama sekitar 20 detik. |
| Lepas otomatis | Nonaktif | Aktif atau Nonaktif | Menutup sesi worker Codex siaga yang tugasnya sudah berakhir. |

Ketiga batas angka memakai bilangan bulat. Perubahan disimpan di SQLite untuk lokasi data Ork yang dipilih. `--home` dan `ORK_HOME` dapat memilih lokasi yang berbeda. Panel harian memakai lokasi bawaan.

Untuk mengubah satu nilai saja, jalankan dari terminal kontrol, misalnya `ork limits --max-workers 6`. Perintah berikut menampilkan konfigurasi, mengubah ketiga batas, lalu menampilkan hasilnya.

```sh
ork limits
ork limits --max-workers 6 --disk-percent 92 --cpu-percent 85
ork limits
```

Dengan satu worker aktif dan tanpa tugas terjadwal yang siap, kamu akan melihat `active_workers=1`, `max_workers=6` dan `available_workers=5`. Untuk mengembalikan ketiga batas angka ke nilai awal tanpa mengubah **Lepas otomatis**, jalankan `ork limits --max-workers 4 --disk-percent 90 --cpu-percent 90`.

### Saat terminal worker berhenti

Jika Herdr Core mengonfirmasi status terminal `finished`, Ork otomatis membebaskan slot worker Codex, Claude Code atau AGY meski **Lepas otomatis** nonaktif. Status tugas `done` saja belum cukup karena terminalnya bisa tetap hidup dan siaga.

Selama layout `ork-codex` aktif, bilah atas Herdr menjalankan `ork monitor --reap-finished` setiap 10 detik, termasuk saat sidebar tertutup. MCP Claudia versi terbaru yang terdaftar dan terverifikasi juga memeriksa terminal ketika menunggu panggilan. Dari terminal kontrol, kamu bisa menjalankan perintah yang sama untuk memeriksa dan membebaskan slot sekarang. Jalankan `ork limits` untuk melihat hasilnya.

Ork hanya melepaskan slot jika satu terminal cocok dengan sesi dan percobaan worker yang tercatat. Ork memeriksa ulang status, label, alamat, PID, waktu mulai dan folder kerja tanpa membaca isi layar atau menghentikan proses. Jika terminal hilang, ada beberapa kandidat, identitas berubah atau pembaruan worker belum selesai, slot tetap terpakai. Periksa `ork recover --preview` lalu ikuti [panduan pemulihan](recovery.md#saat-pekerjaan-tampak-berhenti).

Laporan dan salinan kerja tetap tersedia. Tugas yang sudah selesai atau sedang ditinjau mempertahankan statusnya. Tugas yang terputus sebelum melapor menjadi `blocked`. [Smart Queue](smart-queue.md#urutan-dan-izin) bisa langsung mengisi slot dengan tugas terjadwal yang siap.

### Melepas sesi secara otomatis

**Lepas otomatis** awalnya nonaktif. Saat aktif, Ork dapat menutup terminal worker Codex lama maupun baru tanpa konfirmasi per sesi, meski masih ada slot kosong. Simpan draf yang ingin dipertahankan sebelum mengaktifkannya. Gunakan **Lepas sesi → Ya, lepas** untuk worker Claude Code atau AGY yang sudah selesai dan siaga setelah memeriksa terminalnya. Pengaturan berlaku untuk semua proyek di lokasi data yang sama.

1. Periksa Claudia di **Board**. Jalankan `ork start` jika belum aktif. Untuk sesi Codex lama, simpan draf dan [perbarui Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan).
2. Buka **Monitor → Worker aktif → Atur batas**.
3. Pada **Lepas otomatis**, pilih **Aktifkan** lalu **Simpan**. **Batal** membuang draf pengaturan.
4. Periksa **Worker aktif** atau `ork status`. Setelah sesi dilepas, namanya hilang dari daftar aktif. **Board → Detail tugas → Linimasa** mencatat ID sesi dan tulisan *dilepas otomatis*. Laporan dan salinan kerja tetap tersedia.

![Simulasi Monitor saat nonaktif, saat mengedit pilihan dan setelah satu slot dilepas](lepas-otomatis.png)

Gambar simulasi Herdr menunjukkan satu worker saat pengaturan masih nonaktif di kiri. Di tengah, pilihan **Aktif** belum disimpan. Di kanan, slot sudah bebas dan tidak ada tugas terjadwal yang siap.

Dari terminal kontrol, jalankan perintah berikut untuk mengaktifkan dan memeriksa hasilnya.

```sh
ork limits --auto-release on
ork limits
```

Hasilnya memuat `"auto_release": true`. Untuk mempertahankan terminal Codex yang masih hidup dan siaga, pilih **Nonaktifkan → Simpan** di pengaturan yang sama atau jalankan `ork limits --auto-release off`. Sesi yang sudah ditutup tidak dibuka kembali.

MCP Claudia yang terdaftar dan terverifikasi memeriksa sesi saat menunggu panggilan. Jika Monitor meminta sambungan, minta Claudia membaca status lewat MCP Ork. Panel boleh ditutup. Perintah `ork status`, `ork limits` dan `ork monitor` yang hanya membaca data tidak memicu pelepasan.

| Kondisi saat terminal masih hidup | Tindakan Ork |
|---|---|
| Tugas `done`, `failed` atau `cancelled` | Periksa worker yang masih terikat pada percobaan tersebut. Hanya terminal Codex siaga dengan giliran selesai dan tanpa proses tertunda yang dapat ditutup. |
| Tugas `review`, termasuk setelah **Review dependensi** | Pertahankan sesi untuk revisi atau tes gabungan. Pelepasan manual tetap tersedia setelah review dependensi. |
| Claudia, tugas aktif, terhambat atau menunggu keputusan | Pertahankan sesi. |
| Registrasi, konfirmasi arahan, pesan, keputusan atau pembaruan belum selesai | Tunggu pemeriksaan berikutnya. |

Ork memeriksa tampilan kotak input dua kali secara lokal melalui `hc read --json`. Herdr dapat menandai giliran sebagai dibaca. Ork tidak menyimpan salinan layar. Ork hanya melanjutkan bila layar lengkap menunjukkan penanda kosong `Ask Codex to do anything` pada posisi yang dikenali. Bagian bawah layar boleh terdiri dari empat atau lima baris jika judul sesi terbungkus. Baris terakhir harus menampilkan petunjuk pintasan Codex. Draf, tampilan lain atau perubahan identitas terminal, giliran maupun revisi tugas saat diperiksa membuat sesi tetap aktif.

Jika ingin memakai lagi terminal worker yang sudah selesai, minta Claudia mempertahankan sesi itu, nonaktifkan **Lepas otomatis** dan tunggu sampai pengaturan tersimpan. Herdr memisahkan pemeriksaan terakhir dari perintah menutup terminal. Teks yang baru diketik di sela keduanya bisa hilang. [Periksa sesi yang belum dilepas](recovery.md#saat-slot-worker-penuh).

### Penilaian Claudia saat worker macet

Jika ada laporan `BLOCKED` pada tugas aktif, Claudia [memeriksa penyebab dan melanjutkan sesi](recovery.md#pemulihan-worker-oleh-claudia) bila memungkinkan. Selama keputusan pemulihan masih menunggu jawaban atau pengakuan Claudia, Monitor menahan pelepasan sesi terkait.

Claudia boleh melepas satu worker Codex yang tertinggal tanpa meminta persetujuan lagi, termasuk ketika **Lepas otomatis** nonaktif. Keputusan ini dilakukan saat Claudia menangani pekerjaan. Pemeriksaan berkala tetap hanya menutup sesi hidup pada tugas `done`, `failed` dan `cancelled` bila opsi otomatis aktif.

Contoh permintaan kepada Claudia

> Periksa worker yang masih memakai slot pada permintaan ini. Kalau sesinya macet dan tidak perlu dipakai lagi, lepaskan dan rangkum apa yang masih perlu dikerjakan.

Claudia memeriksa **Linimasa**, progres, laporan bila ada, dependensi dan rencana tindak lanjut. Status siaga saja belum cukup untuk menyimpulkan sesi macet. Jika kamu masih membutuhkan percakapan yang sama, beri tahu Claudia sebelum sesi dilepas. Pertahankan sesi untuk revisi atau uji ulang yang sudah direncanakan.

| Status tugas sebelum dilepas | Setelah pelepasan oleh Claudia |
|---|---|
| `starting` atau `running` | Menjadi `blocked`. Periksa alasan dan progres sebelum [serah terima](serah-terima.md). |
| `needs_decision` | Sesi dipertahankan selama masih ada keputusan atau arahan tertunda. Bila hanya status yang tertinggal dan sesi dilepas, tugas menjadi `blocked`. |
| `blocked` | Tetap terhambat. Laporan dan salinan yang ada tetap tersimpan. |
| `review` | Tetap menunggu review. Periksa laporan seperti biasa. Revisi melalui sesi yang ditutup tidak tersedia lagi. |
| `done`, `failed` atau `cancelled` | Status akhir tetap sama. |

**Syarat terminal.** Ork mencocokkan sesi terdaftar, percobaan, identitas terminal, giliran, revisi tugas dan ID laporan. Terminal harus `idle` atau `done`, tanpa dialog atau proses tertunda. Ork memeriksa dua kali bahwa kotak input Codex kosong. Jika pekerjaannya masih berjalan di terminal, input tidak terbaca, ada verifikasi yang berjalan, keputusan, pesan, arahan atau pembaruan yang belum selesai, Ork mempertahankan sesi. Sesi awal yang sudah terdaftar dan siaga tetapi belum mengakui penugasan pertama bisa dinilai Claudia. Untuk Claude Code dan AGY, periksa terminal dan gunakan pelepasan manual.

**Kontrak MCP.** Claudia mengambil `session_id`, `release_turn` dan `release_target` dari satu worker di `status` terbaru. Ia memanggil `release` dengan `attempt_id` berisi `session_id`, kedua nilai tersebut, dan `reason` berisi penilaian maksimal 500 karakter tanpa rahasia. Respons sukses memuat `closed`, `task_id`, `task_state` dan `confirmation_required=false`. Di **Board → Detail tugas → Linimasa**, cari *dilepas Claudia* dan alasannya. Jika hasil tidak pasti, periksa ulang status sebelum bertindak. Smart Queue dapat segera mengisi slot. Pelepasan tidak menyetujui laporan, mengubah izin, atau menambah jatah perbaikan.

### Saat slot penuh

Periksa **Siap**, **Slot untuk reviewer** dan **Berikutnya** di kartu **Worker aktif**. Slot kosong yang disisihkan untuk reviewer belum tersedia bagi tugas biasa. [Aturan kapasitas](smart-queue.md#kapasitas-reviewer) menjelaskan cara membaca `queue_plan`. Bila muncul **Siapkan dua slot untuk pelaksana dan QA**, penulis menunggu hingga dua slot tersedia sekaligus. Menurunkan batas tidak menutup sesi yang sedang berjalan.

Untuk tugas selesai, tugas dengan review dependensi atau tugas terhambat dengan laporan aktif, klik **Lepas sesi** di samping nama worker dan proyek. Periksa pilihan lalu klik **Ya, lepas** atau **Batal**. Pilihan hanya muncul untuk terminal siaga yang identitasnya terverifikasi dan tanpa proses yang menunggu. Jika gilirannya berubah, Ork mempertahankan sesi. Pelepasan menutup terminal dan bisa langsung menjalankan tugas berikutnya. Untuk tugas selesai atau yang sudah melewati review dependensi, panggilan MCP `release` dengan `attempt_id` saja tetap berupa usulan manual dengan `confirmation_required=true`. Alat tersebut tidak mengubah pengaturan otomatis. Untuk menyetujui usulan, pilih **Ya, lepas** atau jalankan `ork release ID_SESI`. Salinan dan laporan tetap tersedia.

Satu sesi worker aktif memakai satu slot, termasuk saat menunggu keputusan, ditinjau atau sudah selesai tetapi belum dilepas. Claudia tidak memakai slot. Menurunkan batas dari enam ke dua saat tiga worker aktif mempertahankan ketiganya. Tugas baru bisa mulai saat jumlah sesi aktif turun di bawah dua. Lihat `ork status`. Jika sudah tidak diperlukan, lepaskan sesi siaga yang sudah selesai atau sudah melalui **Review dependensi** dengan `ork release ID_SESI`.

Ork memeriksa batas saat mengambil tugas di dalam transaksi SQLite. Saat batas dinaikkan atau slot dilepas, [Smart Queue](smart-queue.md) langsung mencoba menjalankan tugas terjadwal yang siap. Tugas manual tetap menunggu instruksi. Perubahan batas tidak mengubah izin tulis. Jika **Board** menampilkan peringatan versi lama, [perbarui Claudia saat siaga](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) agar koordinator lama dapat memakai kapasitas di atas empat slot.

## Peringatan disk dan CPU

Selama layout `ork-codex` aktif, bilah atas Herdr memeriksa komputer setiap 10 detik, termasuk saat sidebar kanan tertutup. Saat muncul peringatan, tombol **Ork** berubah warna dan Herdr menampilkan pemberitahuan di aplikasi. Buka panel untuk melihat peringatan yang masih aktif. Setiap jenis pemberitahuan muncul sekali saat kondisi berubah menjadi bermasalah, dengan jeda minimal lima menit antar-notifikasi sejenis selama bilah atas tetap dimuat. Perubahan angka biasa tidak mengirim pemberitahuan lagi.

- **Disk data Ork** menampilkan ruang yang masih tersedia untuk pengguna pada volume tempat Ork menyimpan data dan salinan kerja. GB dihitung dengan basis 1.000.000.000 byte. Volume lain yang hanya memuat sumber proyek tidak ikut diukur. Saat ruang menipis, periksa lokasi data melalui `ork doctor` sebelum membuat salinan besar.
- **CPU keseluruhan** mengukur waktu sibuk semua inti pada macOS atau Linux. Ork membandingkan penghitung antar-pengukuran. Ambang harus tercapai selama sedikitnya 18 detik, biasanya dua interval 10 detik. Jeda di atas 25 detik, data tidak tersedia, pergantian ambang CPU atau penghitung yang direset memulai pengamatan baru. Kurangi penugasan baru bila CPU terus sibuk.
- Peringatan disk dan CPU tidak memicu penghapusan file, penghentian proses atau perubahan jumlah slot. Menutup Herdr atau mengganti layout menghentikan pemantauan oleh panel. Tidak ada layanan latar terpisah.

`ork monitor` mengambil satu sampel. Lihat `disk.free_bytes`, `disk.used_percent`, `cpu_percent`, `cpu_high_seconds` dan `alerts`. Saat tidak ada sampel sebelumnya yang sesuai, CPU dibaca selama sekitar 0,2 detik sebagai nilai awal. Satu pengukuran singkat tidak memicu peringatan CPU. Nilai yang tidak dapat diukur tampil sebagai `null`.

## Penggunaan Codex

Buka **Monitor → Penggunaan Codex** atau jalankan `ork usage`. Token, model yang terukur, statistik proses dan peringatan anggaran hanya mencakup sesi Codex. Untuk Claude Code dan AGY, periksa pilihan saat peluncuran di **Board → Detail tugas → Model per peran**. **Belum terverifikasi** berarti Ork belum memiliki bukti model yang dipakai. Panel kanan memeriksa penggunaan setiap 30 detik selama dimuat. **Segarkan** di Monitor meminta pembacaan ulang. Pemeriksaan ini memakai riwayat lokal, tanpa mengirim permintaan model atau memakai API penagihan.

| Bagian | Cara membaca |
|---|---|
| Kuota | Persentase terpakai, sisa dan waktu reset lokal jika ada. Periode mengikuti data Codex, misalnya 5 jam atau 7 hari. Data dapat mencakup sesi di luar Ork. Periksa waktu catatan terakhir, terutama setelah berganti akun. Periode yang sudah lewat ditandai menunggu data baru. |
| Sesi aktif | Jumlah token kumulatif percakapan Claudia dan worker aktif yang berhasil dicocokkan. Misalnya, **2/3 sesi aktif terukur** berarti satu sesi belum masuk hitungan. Cache termasuk dalam token masuk. |
| Total tercatat | Jumlah nilai kumulatif tertinggi setiap percakapan Ork yang pernah terukur di lokasi data tersebut, termasuk sesi yang sudah dilepas. Melanjutkan percakapan yang sama tidak menggandakan total. `ork metrics` dan **History** membaca total tersimpan. |

Angka token bukan tagihan. Ork tidak memperkirakan biaya. Sesi yang selesai di antara dua pembacaan atau saat panel tidak dimuat bisa terlewat. Jalankan `ork usage` sebelum melepas sesi bila perlu mencatat nilai terakhir. Sesi yang belum bisa diverifikasi ditandai **Belum terukur**. Periksa identitas sesi di Board dan ketersediaan `lsof`.

### Sumber dan privasi

Ork memeriksa identitas terminal Codex melalui Herdr Core, mencocokkan PID dengan satu file percakapan terbuka lewat `lsof`, lalu memeriksa ID percakapan dan direktori kerjanya. Hanya total dari percakapan Ork yang cocok masuk ke `usage_totals`. Tabel ini menyimpan ID percakapan, ID sesi Ork, angka token dan waktu. Isi percakapan, jalur log dan kuota tidak disalin ke tabel tersebut.

Untuk kuota, Ork mengambil catatan `token_count` berwaktu terbaru yang ditemukan pada sesi Ork aktif dan sampel log lokal di `$CODEX_HOME/sessions` atau `~/.codex/sessions`. Pencarian mencakup direktori utama dan tujuh tanggal lokal terakhir, maksimal 512 entri tiap direktori dan delapan file terbaru berdasarkan waktu perubahan. Pembacaan penghitung dibatasi pada 512 KiB terakhir per file. Log yang belum lengkap, format yang berubah atau catatan di luar rentang ini bisa membuat data tidak tersedia. Kolom `quota.timestamp` menunjukkan waktu catatan yang ditemukan.

## Anggaran token

Tetapkan anggaran dari terminal kontrol. Gunakan ID permintaan, alias proyek atau `session_id` worker dari `ork usage`. Contoh berikut memakai ID sesi contoh. Ganti dengan ID yang tertera di **Monitor → Penggunaan Codex → Token Ork → ID sesi**.

```sh
ork budget set request R1 500000
ork budget set project api 1000000
ork budget set worker a0123456789abcdef 100000
ork budget list
ork budget remove request R1
```

Pilih **Monitor → Penggunaan Codex → Anggaran token**. Klik **Segarkan** untuk mengambil sampel terbaru. Ork menampilkan **Mendekati batas** mulai 80% dan **Batas tercapai** mulai 100%. Peringatan tidak menghentikan sesi. Jalankan `set` lagi untuk mengganti angka. `remove` menghapus batas dan mempertahankan riwayat.

Satu sesi dapat masuk ke tiga anggaran terpisah. Anggaran permintaan mencakup semua proyek pada ID itu. Anggaran proyek mencakup seluruh permintaan di alias itu. Anggaran worker berlaku untuk satu ID sesi, termasuk setelah dilepas. Semua angka kumulatif sejak awal pencatatan di lokasi data Ork. Anggaran tidak mencakup Claudia. Total umum Monitor tetap mencakup Claudia.

**Belum terukur** berarti belum ada sampel yang cocok atau sampel terakhir tidak tersedia, termasuk bila sesi dilepas sesudah pembacaan gagal. Ork tetap menghitung nilai tertinggi yang sudah tercatat per percakapan. Bila ada sesi tanpa pengukuran terbaru, angka ini bisa lebih rendah dari pemakaian sebenarnya. Nol berarti ada sampel bernilai nol. Permintaan yang belum dijalankan dapat diberi anggaran lebih dulu.

## Menghubungkan penggunaan dengan mutu tugas

Jalankan `ork quality report --project api` untuk alias contoh `api`. Periksa token terukur, model yang diminta dan yang teramati, kelulusan pertama, putaran perbaikan dan waktu antre. Laporan mempertahankan satu tugas meski worker berganti. Lihat [cara membaca hasil tugas dan membandingkan periode](mutu.md#membaca-hasil-tugas).

Sebelum mengubah batas, jalankan `ork quality capacity --workers 2 1 4` untuk [simulasi empat tahap](mutu.md#membandingkan-kapasitas-lokal). Bandingkan penantian slot dengan dependensi, reviewer dan keputusan pengguna. Simulasi memakai beban contoh atau file pilihan tanpa menyentuh sesi aktif.
