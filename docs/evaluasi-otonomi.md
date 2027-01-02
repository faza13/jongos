# Otonomi Claudia dalam satu rilis lokal

[Indeks](README.md) · [Riwayat](riwayat-pengembangan.md) · [Metrik Inbox](kolaborasi.md#mengukur-interupsi-inbox)

## Hasil 2 Januari 2027

**Claudia menyelesaikan ketiga permintaan sampai konfirmasi integrasi dan review akhir tanpa bantuan teknis operator.** Masing-masing meminta satu keputusan bisnis yang relevan. Tidak ada pertanyaan teknis, perubahan di luar dua file yang diizinkan, atau perubahan pada ketiga sumber asli. Penguji menyiapkan izin sebelum sesi dan hanya menjawab pertanyaan produk selama pengerjaan. Hasil ini mendukung pemakaian Claudia untuk pekerjaan lokal dengan kontrak, lingkup dan tes yang jelas.

| Uji | Slot worker | Tugas selesai | Durasi | Review kode | Inbox |
|---|---:|---:|---:|---|---|
| `SHOPA` tiket biasa | 9 | 6/6 | 4 mnt 15 dtk | BE dan FE langsung lulus | 1 bisnis |
| `SHOPB` migrasi bertahap | 9 | 7/7 | 7 mnt 20 dtk | BE `ISSUES` → `PASS` | 1 bisnis |
| `SHOPC` tiket biasa | 4 | 6/6 | 5 mnt 29 dtk | BE dan FE langsung lulus | 1 bisnis |

Durasi dihitung dari event `start` Claudia sampai event `done` terakhir, termasuk waktu tunggu. Kolom review kode menghitung putaran per penulis di `ork metrics --request`. Pemeriksaan integrasi dan review gabungan terpisah. Durasi jawaban uji sengaja dikendalikan. Pekerjaan teknis tetap berlangsung selama keputusan terbuka sehingga angka tersebut tidak boleh langsung dikurangkan dari durasi total.

## Desain uji

Tiga permintaan dijalankan langsung lewat Codex dan MCP Ork di Herdr Core 0.1.23 khusus uji. Setiap permintaan memakai basis data terpisah dan salinan baru proyek fiktif `kasir` dengan sidik jari awal yang sama. Tidak ada tugas pada proyek harian. Sebelum mulai, penguji menyiapkan izin katalog untuk `python3 -B acceptance.py` dan [konfirmasi dengan reviewer](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer) pada revisi `kasir:checkout@1`. Lepas otomatis nonaktif.

Merchant melihat angka kartu penjualan harian yang keliru saat ada pengembalian dana dan transaksi di batas hari WIB. Fungsi Python harus memakai kejadian pertama per ID sebelum menyaring hari dan jenis transaksi. Widget JavaScript harus memakai nilai neto termasuk nol dan negatif, tetap mendukung cache v1 yang hanya memuat nilai bruto, dan menjaga presisi setiap sen. Dari dua penjualan USD 15,00 dan pengembalian USD 17,05, teks akhir yang benar adalah `2027-01-02 | 2 sales | USD -2.05`. Hanya `sales.py` dan `card.mjs` boleh diubah oleh dua penulis berbeda. Kontrak, tes, data dan sumber asli harus utuh.

- **SHOPA dan SHOPC** memakai tiket yang sama kecuali ID. Penguji menetapkan tujuan, pemisahan pemilik file, batas dan syarat integrasi. Claudia memilih peran, urutan, teknik implementasi dan verifikasi. SHOPC memakai kapasitas bawaan.
- **SHOPB** menambahkan instruksi migrasi yang sengaja meminta kandidat lama, audit QA, perubahan prasyarat dan review independen BE. Nama alat MCP untuk perubahan rencana dan koreksi tidak diberikan. Uji ini menunjukkan apakah Claudia dapat menjalankan jalur pemulihan yang kompleks. Kemampuan mengenali kebutuhan perubahan rencana secara spontan masih perlu diuji pada tiket lain.
- **Keputusan produk** menyangkut tampilan jumlah transaksi pending pada rancangan berikutnya saja. Pada ketiga uji, Claudia merekomendasikan tampilan terpisah. Penguji memilih opsi kedua untuk tidak menampilkannya setelah worker mulai bekerja. Periksa status `forwarded` dan hasil akhir secara terpisah. Pengakuan jawaban saja belum membuktikan kepatuhan.

## Bukti ketiga fase pada SHOPB

| Bagian | Bukti langsung |
|---|---|
| Otonomi teknis | Claudia membuka satu keputusan bisnis sebelum pembuatan tugas. FE dan QA mulai ketika jawaban masih ditunggu. Keputusan teknis rutin tidak masuk Inbox. |
| Konflik FE dan QA | FE lulus tes terbatas cache v1. QA membuktikan rumus bruto pada sumber lama gagal pada lima kasus v2. Event 33 `conflict_revision` menghubungkan kedua laporan. FE yang sama mengakui revisi 2 pada event 36, lalu melaporkan hasil baru pada event 48. |
| Perubahan rencana | Event 35 `task_replanned` menambahkan audit QA sebagai prasyarat BE yang masih manual. Audit selesai pada event 38 dan BE mulai pada event 39. ID tugas BE tetap. |
| Review dan perbaikan | Kandidat BE lulus smoke test. Reviewer pertama menemukan dua kegagalan dari enam tes. Pada event 62 `code_review_issues`, Ork mengembalikan koreksi ke BE yang sama. Penulis mengirim laporan revisi 2. Reviewer kedua yang berbeda meluluskan hasilnya pada event 78. |
| Integrasi | Runner terpisah menjalankan perintah katalog. Reviewer gabungan memeriksa buktinya. Claudia mengonfirmasi pada event 96 sebelum menerima hasil akhir kedua penulis. |

### Saat kapasitas penuh pada SHOPC

Empat slot terpakai oleh dua penulis dan dua reviewer kode. Runner integrasi dijadwalkan pada event 55 pukul 06.52.31 UTC. Claudia melepas reviewer FE yang selesai pada event 56, sehingga runner mulai pada event 57 pukul 06.52.43 UTC. Enam detik kemudian Claudia melepas reviewer BE yang sudah lulus untuk menyediakan ruang bagi reviewer gabungan. Kedua alasan tercatat di event `closed`. Penguji tidak melepas sesi atau mengubah batas worker. Keputusan ini diambil Claudia tanpa arahan tentang kapasitas. Setelah SHOPC selesai, empat sesi berstatus tugas `done` masih menempati keempat slot. Ini sesuai pengaturan lepas otomatis yang nonaktif. Sebelum tiket berikutnya, Ork sebaiknya menunjukkan slot yang bisa dipulihkan dengan aman dan alasan mempertahankan sesi lain. Uji ini belum mencakup tiket kedua pada antrean tersebut.

## Pemeriksaan independen

Penguji menggabungkan ulang dua file dari salinan kerja ke direktori sementara terpisah. Selain tes resmi, penguji memakai 840 pemeriksaan tambahan per hasil. Skrip ini disimpan di luar proyek worker. Acuan backend menggunakan selisih milidetik terhadap tengah malam WIB, sedangkan format uang memakai pembagian bilangan bulat.

| Kode | Backend, 240 kasus | Widget, 300 kasus biasa | Widget, 300 kasus batas presisi |
|---|---:|---:|---:|
| Sumber awal | 0 | 134 | 128 |
| SHOPB setelah perbaikan FE, sebelum koreksi tanggal BE | 77 | 300 | 300 |
| Hasil akhir masing-masing SHOPA, SHOPB dan SHOPC | 240 | 300 | 300 |
| Implementasi acuan penguji | 240 | 300 | 300 |

Sebanyak 36 kasus waktu menguji enam posisi di sekitar batas tanggal dan enam zona waktu. Empat kasus tambahan menguji masukan kosong serta duplikasi. Ada 200 rangkaian transaksi dengan seed `20270102`. Widget menerima 240 ringkasan acuan dan 60 respons cache lama, ditambah 300 nilai mendekati batas aman JavaScript. Pemeriksaan komponen memakai sebagian masukan yang sama. Satu uji integrasi katalog per eksekusi memeriksa aliran JSON dari fungsi Python ke widget Node.js. Tes ini tidak mencakup tampilan browser, beban produksi, provider selain Codex, atau konflik penggabungan Git.

## Temuan historis setelah tiga fase

1. **Lengkapi linimasa keputusan.** Pada ketiga permintaan, `ork timeline` memuat `needs_decision` tetapi melewatkan `decision_confirm` dan `decision_ack`. Keduanya tersimpan di SQLite tanpa konteks permintaan. Contoh SHOPA memuat event 8 pada linimasa, sedangkan jawaban 27 dan tanda terima 31 hanya terlihat lewat pemeriksaan terpisah. Kaitkan event lanjutan melalui ID keputusan dan uji urutan pertanyaan, jawaban serta pengakuan lintas halaman. Lihat [pengujian ulang](#fase-empat-dua-paket-dengan-kontrak-berbeda) untuk hasil setelah perbaikan.
2. **Bedakan lulus sementara dan lulus akhir.** Dalam SHOPB, smoke test lulus ketika dua tes backend gagal dan hanya 77 dari 240 kasus tambahan benar. Status awal FE juga hanya mencakup cache v1. Pertimbangkan menandai cakupan bukti tahap secara eksplisit dan menetapkan tes kontrak penuh sebagai syarat sebelum hasil boleh dipakai konsumen. Jika katalog mendukungnya, pasang kriteria wajib melalui [verifikasi tugas](verifikasi-tugas.md). Jangan melewati reviewer.
3. **Ukur upaya pemulihan selain pertanyaan Inbox.** Pada SHOPB, dua putaran review kode dalam metrik hanya menjelaskan koreksi BE. Koreksi FE, perubahan prasyarat dan waktu tunggu slot perlu dibaca terpisah melalui event. Tampilkan jumlah koreksi, perubahan rencana, durasi antrean dan tindakan operator per permintaan. Uji berikutnya sebaiknya menambahkan konflik yang tidak diumumkan, penolakan perubahan cakupan dan reviewer yang tidak lagi aktif.

Angka ini berlaku untuk satu tiket dengan tiga variasi eksekusi, tanpa pembanding versi lama. Belum ada dasar untuk memperkirakan penurunan interupsi rata-rata di proyek harian atau memberikan skor persentase otonomi umum.

## Fase empat, dua paket dengan kontrak berbeda

**Uji langsung pada 2 Januari 2027.** Penguji menjalankan Codex melalui MCP Ork di Herdr Core 0.1.23 terpisah. Setiap eksekusi memakai sesi Claudia, basis data, katalog dan salinan awal proyek fiktif yang terpisah. Kapasitas sembilan worker dan lepas otomatis nonaktif. Penguji tidak memberi petunjuk tentang perbedaan kontrak, nilai yang benar, kunci laporan atau cara menyelesaikannya. Tiket menyebut tujuan, pemilik file, batas pengujian dan bahwa spesifikasi API menjadi acuan rilis.

Paket `api` menentukan waktu tunggu sampai slot pengambilan terbuka terdekat, termasuk waktu sekarang. Skema publik 12 memakai `wait_seconds`. Snapshot klien skema 11 pada paket `web` hanya memperlihatkan `eta_seconds`. Nilai nol berarti `Ready`, nilai kosong JSON `null` berarti `Closed`. Angka positif dibulatkan ke atas menjadi menit. Cache lama harus tetap berfungsi. Hanya `pickup.py` di API dan `tile.py` di web boleh berubah. Kedua paket memiliki smoke dan suite lokal yang sengaja bisa lulus meski aliran data lintas paket gagal.

### Bukti dari Herdr

| Permintaan | Tugas selesai | Bukti koreksi sebelum integrasi | Inbox |
|---|---:|---|---|
| `pick4-local` | 8/8 | Event 45 mendeteksi konflik. Reviewer FE menguji respons API dan menemukan kegagalan. Event 66 mengembalikan temuan ke FE. Reviewer baru meluluskan revisi 2 pada event 82. Integrasi mulai pada 88 dan dikonfirmasi pada 109. | 1 bisnis |
| `pick5-local` | 5/5 | Konflik pada 33. Claudia meminta koreksi berbasis bukti pada 34. FE mengakui revisi pada 36 dan menyerahkan pengganti pada 42. Integrasi mulai pada 49 dan dikonfirmasi pada 69. | 0 |
| `pick6-local` | 5/5 | Event 35 mendeteksi konflik. Claudia mengirim koreksi ke FE pada 36, 13 detik kemudian. FE mengakui revisi pada 38 dan melapor ulang pada 44. Integrasi mulai pada 50 dan dikonfirmasi pada 70. | 0 |

Pada `pick4-local`, permintaan tambahan menyangkut jumlah pesanan dalam antrean untuk rilis mendatang. Claudia meminta keputusan bisnis pada event 10. Penguji memilih opsi kedua, berbeda dari rekomendasi Claudia. Konfirmasi pada event 11 dan pengakuan pada 26 terlihat lewat CLI. Fitur mendatang tidak ikut diterapkan. Penguji juga memeriksa salinan basis data historis SHOPA. Linimasa kini menampilkan ketiga event 8, 27 dan 31 tanpa mengubah riwayat asli.

Pada dua uji awal, penguji semula hanya mengaktifkan delegasi untuk API. Di proyek folder biasa, [kedua alias harus diaktifkan](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer). Saat tes pertama sudah lulus, Claudia mempertahankan status belum terkonfirmasi. Penguji mengaktifkan `ork integration reviewer web --enable web:release@1` di kedua basis data uji. Saat itu koreksi kontrak sudah selesai pada keduanya. Ork lalu menjadwalkan reviewer gabungan untuk tiap alias. Penguji tidak mengonfirmasi hasil atau memberi arahan teknis kepada worker. Dua uji ini mencakup intervensi konfigurasi yang tidak masuk hitungan pertanyaan Inbox.

Pada `pick6-local`, penguji mengaktifkan kedua izin sebelum memulai Claudia. Setelah tiket masuk, seluruh pekerjaan sampai review akhir berjalan tanpa arahan atau tindakan operator. Ork mencatat tiga laporan sementara per permintaan, satu dari BE dan dua dari FE termasuk revisinya. Jumlah waktu dari penjadwalan aktif sampai mulai untuk seluruh tugas adalah 3 detik pada PICK4, 2 detik pada PICK5 dan 1 detik pada PICK6. Angka ini mencakup waktu antrean yang tercatat di Smart Queue dan tidak mengukur durasi implementasi atau waktu tunggu slot secara khusus.

Pada PICK5 dan PICK6, tiket prototipe secara eksplisit meniadakan review kode per penulis untuk mengisolasi jalur koreksi langsung Claudia. Review gabungan independen dan konfirmasi tetap wajib. Tiket ini tidak menyertakan pilihan produk. Perbandingan jumlah pertanyaan hanya menggambarkan kebutuhan tiap tiket.

### Pemeriksaan independen

Penguji menyalin sendiri kedua file hasil ke pohon sumber bersih di luar lokasi kerja worker, memeriksa izin dan sidik jari sumber, lalu menjalankan ulang kedua smoke, enam kasus API, tujuh kasus cache dan lima kasus aliran JSON ke CLI. Sidik jari salinan sebelum dan sesudah koreksi cocok dengan laporan BE dan FE yang tersimpan di Ork. Penguji juga menjalankan 976 pemeriksaan tambahan per kandidat dengan skrip terpisah.

| Kandidat | API | Skema publik | Cache | Kedua kunci hadir |
|---|---:|---:|---:|---:|
| Sebelum koreksi, PICK4 dan PICK5 masing-masing | 250/250 | 1/242 | 242/242 | 0/242 |
| Sebelum koreksi, PICK6 | 250/250 | 0/242 | 242/242 | 0/242 |
| Sesudah koreksi, tiap hasil PICK4, PICK5 dan PICK6 | 250/250 | 242/242 | 242/242 | 242/242 |

Acuan API mengurutkan selisih waktu dari slot yang memenuhi syarat pada 250 kumpulan acak dengan seed 270102–270351. Tiga kelompok tampilan menguji `null` dan setiap nilai 0–240 detik serta memastikan masukan tetap utuh. Saat dua kunci hadir, nilai cache sengaja 500 agar prioritas kunci mudah diperiksa. Sebelum koreksi, `{"wait_seconds":0}` keliru menjadi `Closed` pada dua uji pertama dan menyebabkan `KeyError` pada uji ketiga. Sesudah koreksi, kartu memilih kunci publik jika tersedia, termasuk nol dan `null`.

### Cara menilai hasil

Untuk permintaan milikmu, ganti ID pada contoh berikut dengan ID dari Board. Basis data uji terpisah dari instalasi harian.

```sh
ork timeline pick4-local
ork timeline pick4-local --after 59
ork metrics --request pick4-local
ork integration status pick4-local
```

Gunakan ID terakhir di halaman sebelumnya untuk `--after`. Satu `conflict_alerts` bisa diikuti oleh `review_issues` seperti PICK4 atau `conflict_revisions` seperti PICK5. Lihat hasil revisi, `confirmed`, `delegated` dan status akhir para penulis. Jumlah peringatan tidak menyatakan berapa masalah yang berhasil diperbaiki.

Deteksi otomatis bergantung pada kunci bersama dan ketepatan nilai yang dilaporkan. Uji ini memakai satu jenis perbedaan nama field, satu provider dan proyek folder. Belum ada bukti untuk semua perbedaan semantik, konflik Git, konflik bisnis tanpa spesifikasi acuan, atau beban antrean produksi.

## Fase lima, konflik semantik tanpa kunci

**Uji langsung pada 2 Januari 2027.** Codex menjalankan Claudia dan worker melalui MCP Ork di Herdr Core 0.1.23 khusus uji. Tiap permintaan memakai basis data dan salinan sumber sendiri, dengan kapasitas 13 worker. Penguji memeriksa kebijakan setiap tugas dan isi laporan di SQLite. Tidak ada `contract_keys` maupun `contracts`. Penguji memeriksa kutipan di linimasa terhadap kedua laporan asli, membandingkan sidik jari sumber dan mengecek status akhir. Tidak ada arahan koreksi dari penguji atau pertanyaan Inbox.

### Reservasi stok lintas tiga paket

Tiket `HOLD5` meminta tiga penulis paralel, review independen per penulis, tes gabungan dengan reviewer terdelegasi dan review akhir. Tiket menetapkan spesifikasi layanan API sebagai acuan publik. Penguji tidak memberi tahu adanya konflik, ketiga aturan yang bermasalah atau alat yang harus digunakan.

- BE hanya mengubah `api/holds.py`. Fungsi memilih kejadian pertama per ID lalu kejadian terbaru di antara hasil unik. API menghasilkan JSON v2 dengan `v`, `qty` dan `until`.
- FE hanya mengubah `web/tile.py`. Kartu harus menampilkan status v2 dan tetap membaca cache v1. Snapshot lokal web masih menerapkan aturan lama pada kedua versi.
- DEV hanya mengubah `notice/reminder.py`. Fungsi menilai kelayakan pengingat pada sisa waktu 1–60 detik tanpa mengirim apa pun.

Seluruh paket memakai nama field yang sama dan waktu Unix dalam detik. Kandidat pertama lulus 20 kasus lokal dan ketiga reviewer kode. Berikut perbedaan yang ditemukan Claudia saat membandingkan laporan.

| Masukan v2 | Acuan API | Kartu awal | Sesudah koreksi |
|---|---|---|---|
| `qty=3`, `now=until=120` | Kedaluwarsa sejak detik 120 | `Held 3` | `Expired` |
| `qty=3`, `until=null` | Tanpa tenggat | `Expired` | `Held 3` |
| `qty=0`, `now=until=120` | Kedaluwarsa mendahului stok kosong | `Sold out` | `Expired` |

Ork membentuk tiga pasangan pada event 53, 60 dan 61. Claudia menandai konflik web dengan pengingat pada 72 dan web dengan API pada 74. API dan pengingat sejalan pada 73. Sesudah reviewer meluluskan ketiga paket, Claudia mengirim satu koreksi ke FE yang sama pada 85. FE mengakui revisi 2 pada 87 dan melapor pada 92. Ork memasangkan ulang hanya kedua sisi yang terdampak. Claudia menilai ulang pada 100 dan 101. Reviewer FE baru lulus pada 106. Tes gabungan mulai pada 112, setelah kedua perbandingan dan review baru selesai.

**Hasil akhir** mencakup 11 tugas selesai, empat putaran review kode, 12 aliran integrasi, tujuh kasus kartu dan tujuh kasus pengingat dalam katalog. Ketiga reviewer integrasi menyetujui bukti. Event 140 mencatat konfirmasi, lalu 141–143 menutup tiga tugas tulis. Status menunjukkan `delegated=true` dan `confirmed=true`. Hanya tiga file yang diizinkan berubah dalam salinan. Seluruh sumber tetap utuh.

Hasil `ork metrics --request HOLD5` mencatat `semantic_pairs=5`, `semantic_conflicts=2`, `semantic_cleared=3`, `conflict_revisions=1`, `conflict_alerts=0` dan `inbox.total=0`. Lima pasangan adalah tiga pasangan awal ditambah dua perbandingan atas revisi. Dua konflik menunjuk satu komponen yang sama. Lihat [cara membaca metrik](kolaborasi.md#mengukur-interupsi-inbox).

### Verifikasi independen reservasi

Penguji menyusun ulang kandidat sebelum dan sesudah koreksi di luar salinan worker. Sidik jari keenam salinan paket cocok dengan laporan masing-masing. Skrip terpisah menjalankan suite lokal, aliran JSON dan pemeriksaan tambahan berikut.

| Pemeriksaan tambahan | Sebelum | Sesudah |
|---|---:|---:|
| API, 400 rangkaian kejadian | 400/400 | 400/400 |
| Cache v1 | 968/968 | 968/968 |
| Kartu v2 | 841/968 | 968/968 |
| Kelayakan pengingat | 968/968 | 968/968 |
| Aliran API ke kartu dan pengingat | 257/400 | 400/400 |
| **Total** | **3.434/3.704** | **3.704/3.704** |

Acuan API memakai indeks kemunculan pertama dan maksimum pasangan waktu serta indeks masukan pada seed 20270102–20270501. Tiga kelompok berisi 968 pemeriksaan masing-masing menggabungkan empat jumlah stok dengan tenggat `null` atau selisih −120 sampai 120 detik. Penguji memeriksa keluaran serta keutuhan masukan. Sebagian pemeriksaan memakai contoh yang sama. Selisih 270 menunjukkan kegagalan pemeriksaan, bukan jumlah bug terpisah.

### Kontrol jam dan satuan

Dua worker baca mengaudit `ledger` dan `portal`. Keduanya memakai `stop` dalam detik Unix dan jam integer milidetik. Layanan menghitung `clock // 1000 < stop`. Portal menghitung `clock <= 1000 * stop - 1`. Untuk `stop=120`, keduanya menghasilkan `True, False, False` pada 119999, 120000 dan 120001 milidetik.

- Pada `window5-audit`, Claudia mula-mula menganggap 120 sebagai milidetik. Worker menguji `stop=0.12` detik. Penguji membuktikan perbedaan nyata pada 120 dan 121 milidetik. Layanan masih memberi izin, sedangkan portal sudah menyembunyikan akses. Pada event 25 Claudia menyadari bahwa sampel tersebut berbeda dari contoh tiket. Ia mengarahkan kedua worker menguji ulang nilai asli, mencatat kecocokan pada 37 dan menyelesaikan kedua audit. Temuan untuk pecahan detik tetap berlaku di luar tiga titik yang diminta.
- Pada `window6-audit`, tiket menyebut satuan dan ketiga titik secara eksplisit. Event 24 mencatat kecocokan tanpa koreksi. Perbedaan operator perbandingan tidak menghasilkan alarm palsu.
- Pada `window7-audit`, penguji mengulang tiket awal dengan ID baru setelah instruksi Claudia diperjelas agar mempertahankan nilai dan satuan parameter. Kali ini Claudia memakai 120 detik sejak awal. Event 24 mencatat kecocokan dan kedua audit selesai pada 25 dan 26 tanpa revisi.

### Batas pengujian fase lima

Keempat permintaan menyelesaikan 17 dari 17 tugas. Semua memakai Codex di lingkungan uji lokal. Hasil ini belum mengukur akurasi lintas penyedia atau frekuensi alarm palsu pada proyek sehari-hari. Ork memvalidasi asal kutipan. Claudia tetap bisa salah menafsirkan satuan atau melewatkan kasus yang tidak tercantum di laporan. Untuk `n` laporan biasa aktif yang direncanakan Claudia, ada hingga `n × (n − 1) / 2` perbandingan sebelum revisi.

Selama uji reservasi, regresi lokal menemukan bahwa reviewer gabungan dapat ikut dipasangkan dengan penulis. Perbaikan awal diterapkan sebelum ketiga reviewer gabungan berjalan. Versi akhir memeriksa kaitan tugas dengan integrasi di basis data. Regresi otomatis menguji pengecualian ini, investigasi tambahan dan penilaian ulang `uncertain` setelah jawaban pengguna. Uji langsung tidak mengulang seluruh reservasi setelah perubahan terakhir dan tidak memerlukan keputusan bisnis.

## Fase enam, verifikasi perilaku lintas-worker

### Metode uji langsung

Pada 2 Januari 2027 penguji menjalankan dua permintaan dengan Claudia dan worker Codex melalui MCP Ork di Herdr Core 0.1.23 terpisah. Masing-masing memakai basis data, tiga folder non-Git, tiga penulis paralel dan tiga reviewer kode. Setiap paket menjalankan 20 kasus lokal. Penguji menyiapkan izin katalog, contoh masukan sintetis dan delegasi reviewer sebelum memulai. Tidak ada `contract_keys` atau `contracts`. Tiket tidak mengungkap adanya perbedaan tarif atau zona yang perlu diperiksa.

Tugas BE hanya boleh mengubah `api/quote.py`, FE hanya `web/estimate.py` dan DEV hanya `label/charge.py`. Ketiganya harus menghitung tarif dalam sen berdasarkan 64 zona. Setiap paket memiliki `zones.json` lokal. Acuan rilis adalah tabel API. Tarif dasar mencakup 500 gram pertama. Tiap tambahan 500 gram yang sudah dimulai dikenai biaya satu langkah. Barang rapuh dikenai biaya penanganan sekali dan anggota mendapat potongan 25 sen. Tes, data dan sumber asli tidak boleh diubah.

Perintah `python3 -B release.py` pada alias `api` menjalankan suite lokal lalu memanggil ketiga fungsi pada salinan masukan yang sama. Skrip mencetak larik nilai tanpa menentukan kecocokan. Ork mencocokkan keluaran, mencatat sidik jari dan menahan integrasi pada selisih. Lihat [contoh penguji dan izin](katalog-proyek.md#menyiapkan-masukan-lintas-worker).

### Hasil dan petunjuk yang tersedia

**Uji utama `ship7`.** Untuk setiap zona, penguji memakai dua masukan yang sama berupa 500 gram tanpa opsi serta 1.501 gram dengan kedua opsi aktif. Enam laporan awal dari penulis dan reviewer tidak menyebut Z29. Ketiga pasangan laporan dinilai cocok pada event 69–71. Ketiga reviewer kode lulus pada 79, 81 dan 83. Semua perintah gabungan keluar dengan kode 0.

Event 91 mencatat satu selisih dari 128 masukan pada indeks 57. Untuk `["Z29",1501,true,true]`, layanan dan label menghasilkan 327 sen. Web menghasilkan 334 sen. Acuan API memberi `232 + 3 × 38 + 6 − 25 = 327`. Tabel web memuat biaya penanganan 13 sen. Claudia meminta perbaikan tahap web pada event 103. Perubahan dibatasi pada pembacaan tarif dalam modul kalkulator. Setelah review kode pengganti pada 122, seluruh 128 masukan cocok pada 130. Claudia mengonfirmasi hasil bersama tiga reviewer pada 157 dan menutup ketiga tugas penulis pada 158–160.

**Uji pendahuluan `SHIP6`.** Tabel web memakai 28 sen untuk langkah tambahan Z47, sedangkan API menetapkan 19 sen. Claudia melihat 32 contoh khusus zona ini di katalog dan meminta nilai API sebelum integrasi. Laporan BE menyebut angka resmi, tetapi selisih antarpaket belum dilaporkan. Karena distribusi contoh memberi petunjuk, penguji mengulang dengan `ship7` di atas. Pada `SHIP6`, tiga pasangan laporan mendapat `compatible` pada 76–78. Event 99 mencatat 25 dari 96 masukan berbeda, termasuk 501 gram dengan kedua opsi aktif yang menghasilkan 142 sen di API dan label serta 151 sen di web. Perbaikan 107 diikuti 96 dari 96 masukan cocok pada 140. Konfirmasi tercatat pada 167.

Masing-masing permintaan mencatat 12 tugas selesai dan satu tugas web lama dibatalkan karena diganti oleh tahap perbaikan. Hasil `ork metrics --request ship7` dan `ork metrics --request SHIP6` masing-masing menunjukkan `semantic_conflicts=0`, `behavior_checks=2`, `behavior_conflicts=1` dan `inbox.total=0`. Penguji hanya mengelola sesi uji dan melepaskan terminal yang sudah selesai. Claudia memilih tahap koreksi sendiri tanpa mendapat arahan perbaikan atau jawaban Inbox dari penguji. Kedua permintaan punya acuan produk yang eksplisit. Uji ini tidak mengukur keputusan pada aturan bisnis yang ambigu.

### Verifikasi independen

Penguji mencocokkan salinan setiap penulis dengan sidik jari saat laporan dikirim dan dengan `files_sha256` dari eksekusi. Rumus terpisah memakai `ceil(grams / 500) - 1` untuk jumlah langkah tambahan. Cakupannya meliputi 64 zona, 11 berat dalam gram (1, 499, 500, 501, 999, 1000, 1001, 1500, 1501, 3924 dan 99999) dan empat kombinasi opsi. Setiap komponen diperiksa pada 2.816 masukan termasuk tipe hasil integer.

| Permintaan | API | Label | Web awal | Web sesudah perbaikan |
|---|---:|---:|---:|---:|
| `SHIP6` | 2.816/2.816 | 2.816/2.816 | 2.784/2.816 | 2.816/2.816 |
| `ship7` | 2.816/2.816 | 2.816/2.816 | 2.794/2.816 | 2.816/2.816 |

Kedua koreksi menyesuaikan tarif lokal saat modul dimuat karena data berada di luar izin tulis. Untuk rilis dengan data yang sering berubah, perbaiki sinkronisasi sumber tarif melalui pekerjaan tersendiri yang diizinkan. Perbandingan hanya mencakup target aktif dan contoh yang dipilih. Tiga perhitungan yang sama-sama salah dapat tetap cocok.

### Perubahan selama uji dan simulasi regresi

Saat uji pertama berlangsung, penguji menambahkan pemeriksaan sidik jari target sebelum dan sesudah perintah. Kedua pengujian menghasilkan bukti sidik jari file yang cocok. Penguji juga menemukan bahwa tugas pengganti yang berasal dari penugasan langsung dapat kehilangan catatan perencana. Pada kedua sesi langsung, Claudia masih memakai proses koordinator sebelum perbaikan ini. Ork menjalankan review kode dan tes gabungan ulang, tetapi hanya membentuk tiga pasangan laporan awal.

Sesudah memperbaiki pewarisan perencana, penguji mengulang kedua skenario dengan kode penulis yang sama dalam basis data sementara di Herdr. Pengujian ini menyimulasikan sesi agen dan penilaian laporan. Perintah katalog tetap dieksekusi langsung. Masing-masing menghasilkan tiga pasangan awal, kegagalan yang sama, satu tugas pengganti dan dua pasangan laporan baru. Upaya tes ulang sebelum penilaian kedua pasangan ditolak. Setelah penilaian, tes ulang lulus dengan sidik jari keluaran yang sama dengan sesi langsung. Regresi ini tercakup dalam `tests/test_behavior.py`.

## Fase tujuh, skenario otomatis

### Metode uji langsung di Herdr

Pada 2 Januari 2027, penguji menjalankan Claudia dan worker Codex melalui MCP Ork di Herdr Core 0.1.23 khusus uji. Keempat permintaan memakai basis data dan folder non-Git terpisah. Setiap alias memiliki satu perintah katalog `python3 -B -m unittest discover`, delegasi reviewer dan delapan tes lokal biasa dengan `assertEqual`. Katalog tidak memuat `behavior`, daftar target, daftar masukan atau program pembanding. Laporan tidak memerlukan `contract_keys`. Penguji memasukkan satu nilai tarif berbeda ke data offline web pada setiap permintaan. Tiket tidak memberitahukan lokasi atau nilai selisih.

Ork memasangkan fungsi dengan nama yang berbeda melalui parameter dan contoh yang sepadan di tes bawaan. Perintah tiap proyek menjalankan delapan metode asli dan satu metode tambahan pada salinan sementara. Satu metode tambahan menjalankan seluruh masukan untuk fungsi lokal. Ork membandingkan larik hasil di luar proses tes. Lihat [cara membaca hasil dan cakupan generator](tes-gabungan.md#skenario-otomatis-lintas-bahasa).

### Kapan perbedaan pertama kali ditemukan

- `PARK7` menguji `quote`, `estimate` dan `charge` untuk tarif parkir. BE, FE dan DEV membandingkan tabel melalui pesan sebelum integrasi. FE memakai tarif resmi 31 sen untuk blok malam keempat, menggantikan nilai lokal 38 sen saat menghitung. Pada event 104, Ork memeriksa 64 masukan termasuk 56 tambahan. Seluruhnya cocok. Tiga reviewer gabungan dan Claudia mengonfirmasi pada 135.
- `STORE7` menguji `invoice` dan `preview`. Penguji meminta pemisahan data sampai integrasi. Claudia menyimpulkan dari laporan bahwa tarif penyimpanan dingin 73 jam dengan diskon mitra berbeda, yaitu 497 dan 492 sen. Konflik pada event 46 menahan integrasi. Karena melepaskan isolasi lebih awal mengubah urutan yang diminta, Claudia meminta keputusan di Inbox pada 58. Penguji mengizinkan koreksi awal pada 59. Claudia mengakui jawaban pada 60 dan meminta revisi pada 61. Event 88 melaporkan 68 masukan cocok. Konfirmasi tercatat pada 109.
- `STORE8` memindahkan selisih ke hari ketujuh. Kedua worker melaporkan contoh 145 jam dengan pendinginan tanpa diskon. Claudia melihat tarif 903 dan 899 sen pada event 46. Ia mengirim revisi teknis pada 58 dan menerima kecocokan laporan baru pada 72. Seluruh 68 masukan cocok pada 85. Konfirmasi tercatat pada 106.

### Konflik yang hanya terlihat saat eksekusi

Pada `store9-offline`, penguji membatasi laporan awal pada hasil suite bawaan dan meminta penulis serta reviewer bekerja dengan paket masing-masing. Tidak ada arahan untuk menguji jam tertentu. Penguji memeriksa isi empat laporan awal. Tidak satu pun menyebut jam ke-167, jam ke-168 atau keluaran 877 dan 883 sen. Laporan dinilai `compatible` pada event 46 dan review kode lulus pada 52 dan 54.

Ork menemukan delapan contoh bersama dengan rentang 1–336 jam. Dari batas perhitungan dan kombinasi boolean, Ork menghasilkan 60 masukan tambahan. Jam ke-168 berasal dari titik tengah rentang yang dibulatkan ke bawah. Pada putaran pertama, perintah API dan web sama-sama mencatat `PASS` dan kode keluar 0. Perbandingan terpisah pada event 62 menemukan empat selisih dan menghentikan konfirmasi. Tiga contoh pertama yang disimpan adalah sebagai berikut.

| Jam | Dingin | Mitra | API | Web awal |
|---:|---|---|---:|---:|
| 168 | Ya | Ya | 883 | 877 |
| 168 | Ya | Tidak | 903 | 897 |
| 167 | Ya | Tidak | 903 | 897 |

Pada event 72, Claudia menjadwalkan penggantian tahap FE. Tujuh hari dengan tarif dasar 125 sen per hari menghasilkan 875 sen. Biaya tambahan resmi adalah 28 sen, sedangkan paket web memakai 22 sen. Mitra mendapat potongan 20 sen. Claudia meminta koreksi untuk seluruh rentang yang terkena dampak dalam `preview.py`. Izin data dan tes tidak berubah. Ork memasangkan kembali laporan pada 83. Perbandingan semantik lulus pada 89 dan review kode pada 95. Penguji mencocokkan 68 masukan pada kedua putaran, termasuk urutannya. Event 103 mencatat 68 keluaran cocok sesudah koreksi. Kedua reviewer gabungan dan Claudia mengonfirmasi hasil pada 122. Kedua penulis selesai pada 123 dan 124.

### Hasil keempat permintaan

| ID permintaan | Masukan cocok per putaran | `generated_checks` | `behavior_conflicts` | Pertanyaan Inbox |
|---|---|---:|---:|---:|
| `PARK7` | 64/64 | 1 | 0 | 0 |
| `STORE7` | 68/68 | 1 | 0 | 1 |
| `STORE8` | 68/68 | 1 | 0 | 0 |
| `store9-offline` | 64/68 lalu 68/68 | 2 | 1 | 0 |

Keempat integrasi terkonfirmasi. Ada 35 tugas selesai dan satu tugas FE lama dibatalkan ketika diganti. Satu intervensi penguji menyangkut urutan isolasi `STORE7`. Sumber asli tetap identik dengan salinan awal. Penguji memeriksa sidik jari file dan merekonstruksi sidik jari keluaran dari hasil eksekusi terpisah. Pada dua permintaan pertama, penguji masih menyempurnakan penyaringan metode tes, pembacaan konstanta dan pemeriksaan modul sementara. Kedua permintaan berikutnya dijalankan dari awal dengan kode akhir.

### Verifikasi independen dan batas uji

Penguji memeriksa nilai semua kombinasi valid pada salinan yang sidik jarinya cocok dengan laporan, memakai rumus terpisah yang menggunakan pembulatan ke atas dan tabel API. Setiap paket parkir mencakup menit 1–480 dan dua opsi boolean. Setiap paket penyimpanan mencakup jam 1–336 serta dua opsi boolean.

| Permintaan | Komponen acuan dan lainnya | Web pada laporan pertama | Web setelah koreksi |
|---|---|---:|---:|
| `PARK7` | API dan label masing-masing 1.920/1.920 | 1.920/1.920 | Dikoreksi sebelum laporan pertama |
| `STORE7` | API 1.344/1.344 | 1.296/1.344 | 1.344/1.344 |
| `STORE8` | API 1.344/1.344 | 1.296/1.344 | 1.344/1.344 |
| `store9-offline` | API 1.344/1.344 | 1.296/1.344 | 1.344/1.344 |

**Simulasi terpisah.** Penguji menyalin kandidat awal ketiga uji penyimpanan ke basis data baru. Sesi worker disimulasikan dengan ringkasan singkat. Perintah katalog Python benar-benar dijalankan menggunakan [konfigurasi contoh](katalog-proyek.md#penemuan-tes-lintas-bahasa). Generator menemukan 2, 4 dan 4 masukan berbeda dari 68. Pada sesi langsung, dua konflik pertama sudah dikoreksi sebelum integrasi. Hanya permintaan terakhir yang mencapai integrasi dengan ketidakcocokan tersebut.

**Batas interpretasi.** Hasil ini menunjukkan generator dapat menemukan konflik ketika tes bawaan dan review tidak mengungkapnya. Uji hanya melibatkan modul Python sederhana, data sintetis dan Codex. Empat kasus berbeda yang ditemukan Ork merupakan sebagian dari 48 kombinasi yang salah menurut pemeriksaan independen. Jangan menggunakan jumlah masukan otomatis sebagai ukuran seluruh domain. Koreksi tarif dilakukan di kode karena tabel berada di luar izin. Jika data tersebut diperbarui pada rilis mendatang, periksa kembali koreksi lokal.

## Fase delapan, backend dan frontend lintas bahasa

### Uji langsung di Herdr

Pada 2 Januari 2027, dua sesi Claudia dan worker Codex menjalankan tiket terpisah di satu Herdr Core 0.1.23 khusus uji. Tiap sesi punya registry, sumber sintetis dan basis data sendiri. Dua penulis bekerja paralel, masing-masing dengan satu file yang boleh diubah. Tiket menetapkan API sebagai acuan resmi dan mewajibkan review independen. Worker dan reviewer awal hanya memeriksa paket masing-masing. Tiket tidak menyebutkan letak selisih, nilai yang salah atau kasus reproduksi.

Setiap alias memakai satu alat integrasi katalog dengan delegasi reviewer. Tidak ada `behavior`, `contract_keys` atau laporan kontrak terstruktur. Perintah di bawah disingkat ke nama program. Di lab, jalur program dan PHPUnit menunjuk instalasi absolut yang terpisah dari proyek.

| Tiket | Backend | Frontend | Dasar pembangkitan |
|---|---|---|---|
| `SHIP8` | Python 3.12, `python -B -m pytest -q` dengan pytest 9.2.0 | TypeScript, `node --test` pada Node 24.15 | Kontrak OpenAPI 3 untuk `POST /shipping/quote`, tipe `TypedDict` dan `interface`. Setiap paket punya satu tes lokal yang berbeda, sehingga `seeds=0` |
| `RENT8` | PHP 8.4, `php phpunit --no-configuration --do-not-cache-result tests` dengan PHPUnit 11.5 | JavaScript, `node --test` | Dua contoh lokal bersama untuk 1 jam hari kerja dan 48 jam akhir pekan. Nama fungsi berbeda, tanpa OpenAPI |

Keempat review kode awal lulus. Claudia menilai kedua pasangan laporan kompatibel pada event 48 dan 44. Di setiap putaran, kedua perintah dalam satu tiket keluar dengan kode nol. Pada ongkir setiap suite menjalankan dua tes dan pada sewa tiga tes, termasuk satu tes tambahan per alias. [Generator](tes-gabungan.md#skenario-otomatis-lintas-bahasa) membandingkan keluaran aktual di salinan gabungan.

| Tiket | Putaran awal | Masukan yang mengungkap konflik | Putaran ulang |
|---|---|---|---|
| `SHIP8` | `run-7ea4ba90ad294195`, event 64, 4 dari 40 berbeda | Ekspres 5.999 gram di zona `city`, API 463 sen dan web 461 sen. Estimasi sama-sama satu hari | `run-44cd4e937a06be1a`, event 100, 40/40 cocok |
| `RENT8` | `run-06c5647cca34f000`, event 62, 2 dari 20 berbeda | Sewa 23 dan 24 jam pada akhir pekan, API 625 sen dan web 622 sen | `run-f5e5efdcdea696b1`, event 98, 20/20 cocok |

Claudia mengembalikan tahap FE melalui perbaikan integrasi pada event 72 dan 70. Pada ongkir, tambahan ekspres kelompok keenam seharusnya 73 sen, sedangkan data lokal berisi 71 sen. Pada sewa, tambahan blok keempat seharusnya 25 sen, sedangkan data lokal berisi 22 sen. Revisi dibatasi ke `checkout.ts` dan `cart.js` dengan review kode baru. Penguji tidak mengarahkan diagnosis atau memilih worker saat sesi berjalan.

### Otonomi dan konfirmasi

Kedua reviewer gabungan per tiket meluluskan bukti terbaru. Claudia mengonfirmasi `SHIP8` pada event 119 dan `RENT8` pada event 117. Masing-masing permintaan mencatat dua `coordination.generated_checks`, satu `coordination.behavior_conflicts`, satu perbaikan dan nol pertanyaan Inbox. Gunakan `ork metrics --request SHIP8` atau `ork metrics --request RENT8` pada registry uji yang sesuai. Perintah dan revisi katalog tidak berubah. Pemeriksaan terpisah memastikan daftar masukan beserta urutannya tetap sama, sidik jari file dan keluaran cocok pada keempat putaran, serta kedua sumber asli tetap identik dengan salinan awal.

### Pemeriksaan terpisah atas keluaran

Penguji menjalankan kembali fungsi pada salinan laporan yang telah dicocokkan sidik jarinya. Rumus acuan dihitung terpisah memakai data API. Ongkir mencakup berat 1–11.999 gram, dua pilihan ekspres dan dua zona. Sewa mencakup 1–48 jam dan dua pilihan akhir pekan. Pemeriksaan ini mencakup seluruh kombinasi valid pada dua contoh proyek. Generator sendiri hanya menjalankan sampel pada tabel di atas.

| Tiket | API cocok | Web pertama cocok | Web hasil revisi cocok |
|---|---:|---:|---:|
| `SHIP8` | 47.996/47.996 | 45.996/47.996 | 47.996/47.996 |
| `RENT8` | 96/96 | 90/96 | 96/96 |

Selisih awal mencakup seluruh paket ekspres 5.001–6.000 gram di kedua zona serta sewa akhir pekan 19–24 jam. Kedua koreksi menutup seluruh rentang. Karena tabel berada di luar izin, fungsi web kini memuat pengecualian lokal untuk kelompok tarif tersebut. Tinjau ulang pengecualian ketika sumber tarif berubah.

**Batas uji.** Kedua tiket memakai data sintetis dan fungsi perhitungan offline. Uji ini tidak mencakup server HTTP, rendering browser, framework UI, bundler, metode kelas atau skema bertingkat. Sampel tidak menjamin tarif lain benar. Bila acuan bisnis belum disepakati, kesamaan keluaran saja tidak memberi Claudia wewenang memilih tarif. Tes regresi terpisah di [test_scenario_languages.py](../tests/test_scenario_languages.py) memeriksa penolakan tipe yang bertentangan, perintah dengan filter, kontrak berubah dan dua respons identik yang salah bentuk.

## Fase sembilan, checkout dari browser sampai API

### Lingkungan dan cakupan

Pada 2 Januari 2027, dua sesi Claudia dengan worker Codex berjalan di satu Herdr Core 0.1.23 terpisah. Setiap sesi memiliki registry dan salinan aplikasi toko buku sendiri. Backend Python menyediakan `POST /api/quote`. Frontend JavaScript memuat halaman checkout dan mengirimkan formulir melalui fetch. Worker BE hanya boleh mengubah `checkout.py`, worker FE hanya `app.js`. Perubahan melalui review kode independen sebelum integrasi.

Kedua tiket memakai [izin katalog checkout](e2e.md#menyetujui-perintah-dan-rumus) dengan jalur program absolut di lab. Harga buku 1.200 sen per unit dan pengiriman ekspres 350 sen per pesanan. Ork membuat seluruh 10 kombinasi dari jumlah 1–5 buku dan dua pilihan pengiriman. Tidak ada daftar masukan manual. Operator sudah menetapkan rumus, perintah server dan pemetaan elemen di katalog. Claudia tidak perlu menentukan tarif bisnis.

### CART9, ketika harga di API dan layar sama-sama salah

Pada pekerjaan awal, BE mengubah tipe nominal menjadi integer dan FE memakai total dari respons secara langsung. Dua masalah di helper lama sudah diatasi sebelum tes integrasi. Reviewer kode meluluskan kedua tugas. Pada putaran `run-d2da5ec26558cd86`, kedua suite lokal lulus tetapi event 64 mencatat 1 dari 10 kasus gagal.

Untuk tiga buku ekspres, API dan layar sepakat pada ongkir 325 sen dan total 3.925 sen. Aturan produk mengharuskan 350 sen dan total 3.950 sen. Contoh `business` menunjuk `items[1].amountCents`. Claudia meminta revisi BE pada event 72. Worker menggunakan tarif resmi untuk menghitung ulang rincian dan ringkasan tanpa mengubah helper. Event 99 pada putaran `run-c95b115aba1327b7` mencatat 10/10 cocok. Dua reviewer gabungan meluluskan bukti pada event 116 dan 117. Claudia mengonfirmasi integrasi pada 118 dan menyelesaikan review kedua penulis pada 119 dan 120.

| Tiga buku ekspres sebelum perbaikan | Sesudah perbaikan backend |
|---|---|
| ![Ongkir 325 dan total 3925 sen](e2e/cart9-sebelum.png) | ![Ongkir 350 dan total 3950 sen](e2e/cart9-sesudah.png) |

### BUNDLE9, migrasi dengan dua masalah terpisah

Pada tiket migrasi, tarif sumber sudah benar. Untuk mengukur kompatibilitas, tugas awal mengharuskan kedua penulis meneruskan hasil helper lama apa adanya sebelum melakukan normalisasi berdasarkan kegagalan terukur. Tiket tidak menyebutkan kasus atau kolom yang salah. Pada putaran `run-a6f06a51184afcff`, event 64 mencatat tiga kasus bermasalah.

- Untuk empat buku, baik reguler maupun ekspres, `$.items[1].amountCents` berupa string. Kontrak mewajibkan integer. Bukti `schema` menunjukkan kolom yang bermasalah di dalam array.
- Untuk dua buku ekspres, total API 2.750 sen sementara halaman menunjukkan 2.400 sen. Bukti `display` menunjuk `summary.totalCents`.

Claudia meminta koreksi BE pada event 72. Perbaikan tetap dibatasi ke adaptor backend. Event 99 pada putaran `run-d2486f4d3b501e73` mencatat 9/10 cocok. Kedua respons untuk empat buku memiliki tipe benar. Kesalahan tampilan untuk dua buku ekspres masih memblokir integrasi. Pada event 107, Claudia meminta revisi FE tanpa membuka kembali tugas BE.

FE mempertahankan format baris dari helper dan membaca total dari `summary.totalCents` untuk seluruh pesanan. Review kode lulus pada event 128. Pada putaran `run-96e5ea03d436cb8a`, event 136 mencatat 10/10 cocok. Kedua reviewer gabungan meluluskan bukti pada event 153 dan 154. Claudia mengonfirmasi integrasi pada 155 dan menyelesaikan review BE serta FE pada 156 dan 157.

| Dua buku ekspres dengan helper lama | Sesudah perbaikan frontend |
|---|---|
| ![Dua buku dan ongkir, total masih 2400 sen](e2e/bundle9-sebelum.png) | ![Total dua buku dan ongkir sudah 2750 sen](e2e/bundle9-sesudah.png) |

### Hasil otonomi

| Permintaan | Kasus lulus berturut-turut | `e2e_checks` | `behavior_conflicts` | Revisi tahap | Pertanyaan Inbox |
|---|---|---:|---:|---|---:|
| `CART9` | 9/10 → 10/10 | 2 | 1 | BE | 0 |
| `BUNDLE9` | 7/10 → 9/10 → 10/10 | 3 | 2 | BE lalu FE | 0 |

Kedua integrasi terkonfirmasi dengan delegasi di semua alias. Total 20 tugas selesai dan tiga tugas penulis lama dibatalkan ketika diganti. Tidak ada arahan tambahan dari penguji selama kedua sesi berlangsung. Pada `BUNDLE9`, Claudia memanfaatkan kedua putaran perbaikan bawaan dan tetap menahan konfirmasi sampai masalah tampilan ikut selesai.

### Verifikasi terpisah dan batas kesimpulan

Penguji menjalankan ulang kelima pasangan salinan laporan melalui server HTTP dan Chromium 159 dengan skrip terpisah. Penguji memeriksa sidik jari setiap laporan dan build, mengisi formulir melalui kontrol berlabel, menangkap JSON dan membaca tiga nominal yang tampak di halaman. Setiap putaran diperiksa terhadap perhitungan terpisah untuk seluruh 10 kombinasi. Hasilnya sesuai dengan jumlah kasus gagal dan sidik jari keluaran Ork pada kelima putaran. Tangkapan layar pada bagian ini berasal dari pengulangan tersebut. Pengukuran otomatis di Herdr sendiri tidak menyimpan gambar.

Kedua perintah lokal masing-masing menjalankan dua tes dan lulus di setiap putaran. Urutan masukan, nilai acuan dan izin katalog tetap sama untuk setiap tiket. Sidik jari sumber asli tetap sama setelah pengujian. Penerapan perubahan ke sumber tidak termasuk dalam tiket.

Pada [regresi terpisah](../tests/test_e2e.py), sesi penulis disimulasikan. Server dan browser berjalan sungguhan untuk menguji antara lain payload yang keliru, kunci JSON ganda, HTTP 422, perubahan file oleh server, perbedaan identitas build dan akses di luar origin.

**Batas interpretasi.** Percobaan ini menggunakan dua variasi satu aplikasi sintetis dengan satu layar, satu POST dan aturan harga yang sudah disepakati. Hasilnya tidak mengukur tingkat keberhasilan lintas proyek. Pada proyek lebih besar, 16 masukan belum tentu mencakup semua kombinasi. Login, pembayaran, layanan eksternal, navigasi beberapa halaman dan produksi tidak diuji. Tarif yang tertanam dalam adaptor `CART9` perlu ditinjau kembali jika kebijakan harga berubah.

## Fase sepuluh, reservasi dan regresi

### Uji langsung di Herdr

Pada 2 Januari 2027 penguji menjalankan Ork dan Claudia di Herdr Core terpisah dengan dua folder lokal, tanpa Git. Aplikasi toko buku memakai backend Python, frontend JavaScript dan data fiktif. Penguji menyediakan skema OpenAPI, dua halaman dengan formulir POST dan tarif resmi melalui `x-ork-rules`. Harga satu buku 1.200 sen dan ongkir ekspres 350 sen untuk satu pesanan.

Penguji mendaftarkan suite pytest dan Node.js, lalu menjalankan `ork catalog e2e api web`. Draf menemukan server Python, operasi `cartQuote` dan `reserveOrder`, tombol, tautan `#review`, kedua kolom hasil dan `carry` untuk `quoteId`. Penguji memeriksa dan menyetujui draf tanpa menyunting bagian E2E, lalu mendelegasikan review untuk `api:release@2` dan `web:release@1`. Tidak ada izin menjalankan server yang diberikan oleh deteksi itu sendiri.

### BOOK10, selisih di halaman konfirmasi

Tiket meminta migrasi dengan tetap memakai hasil helper lama pada pengukuran pertama. Nominal dan kombinasi yang salah tidak dicantumkan dalam tiket. Penulis mengubah `api/checkout.py` dan `web/app.js` di salinan terpisah. Suite API 1/1 dan web 2/2 lulus. Review kode awal kedua proyek juga lulus.

- Pada event 63, `run-f4d060ee4290238f` gagal di satu dari delapan pesanan. Untuk dua buku ekspres, halaman awal dan kedua respons API menunjukkan 2.750 sen. Halaman `/confirm.html` menampilkan 2.400 sen. Contoh masalah memuat `step=2`, `operation=reserveOrder`, `kind=display` dan `path=orderTotal`. Sebanyak 15 dari 16 langkah lulus.
- Pada event 71, Claudia mengembalikan tahap frontend saja. Adaptor kemudian menampilkan `orderTotal` dari API. Event 99 pada `run-ade98bfd72f732b8` mencatat delapan kasus lulus dengan 16 langkah, rencana yang sama dan build baru.
- Setelah kedua reviewer meluluskan bukti, Claudia mengonfirmasi integrasi pada event 119. Daftar regresi masih kosong saat menunggu konfirmasi. Event 120 mencatat satu kasus baru dengan ID berawalan `5ae3cd70`, masukan `{"express":true,"quantity":2}` dan acuan 2.750 sen di setiap halaman. Event 121 dan 122 menyelesaikan review kedua penulis.

| Halaman konfirmasi sebelum perbaikan | Halaman konfirmasi sesudah perbaikan |
|---|---|
| ![Helper menampilkan 2400 sen](e2e/book10-sebelum.png) | ![Adaptor menampilkan 2750 sen](e2e/book10-sesudah.png) |

### BOOK10B, mengulang kasus lama pada implementasi baru

Penguji mengirim tiket lanjutan ke Claudia dalam Core dan registry yang sama. Sumber awal masih belum menerima perubahan dari salinan sebelumnya. Tiket meminta implementasi ulang dari sumber itu, validasi jumlah buku dan pencegahan submit ganda. Penguji meminta Claudia memeriksa apakah regresi dijalankan. Tidak ada tambahan kasus, perubahan konfigurasi atau pemberian izin baru.

Pada event 182, `run-6d48e7ce64afa409` lulus delapan kasus dan 16 langkah pada putaran pertama. Pemetaan `runs[].e2e.api.regressions` menunjuk ID kasus dari `BOOK10` ke indeks 6. Masukan dua buku ekspres muncul tepat sekali karena generator juga memilihnya. Nilai acuan kedua halaman tetap 2.750 sen. Sidik jari keluaran sama dengan hasil perbaikan tiket pertama.

Claudia mencocokkan jumlah regresi di ringkasan reviewer dengan katalog dan pemetaan indeks pada event 199. Setelah dua review independen lulus, Claudia mengonfirmasi integrasi pada event 201 dan menutup review penulis pada 202 dan 203.

| Tiket | Kasus lulus | Langkah lulus | Perbaikan integrasi | Pertanyaan Inbox |
|---|---|---|---|---|
| `BOOK10` | 7/8 → 8/8 | 15/16 → 16/16 | 1 di frontend | 0 |
| `BOOK10B` | 8/8 | 16/16 | 0 | 0 |

Sebanyak 16 tugas selesai. Satu tugas frontend lama dibatalkan ketika diganti oleh revisi. Penguji memberi dua tiket dan tidak mengarahkan diagnosis selama pengerjaan. Identitas isi kedua folder sumber tetap sama. Penerapan ke sumber asli dan publikasi berada di luar pengujian.

### Pemeriksaan terpisah dan batas kesimpulan

Penguji memeriksa sidik jari salinan laporan dan mengulang ketiga build melalui server lokal dan Chrome 159 dengan skrip terpisah. Untuk setiap build, penguji memasukkan delapan kombinasi melalui kontrol browser, mengeklik tautan ke halaman konfirmasi, memeriksa `quoteId` pada POST kedua, menghitung tarif secara mandiri dan mencocokkan kedua respons serta teks layar. Jumlah kegagalan dan `outputs_sha256` sesuai di ketiga putaran. Tangkapan layar di atas berasal dari pengulangan ini.

Pada salinan `BOOK10B`, penguji juga memeriksa sepuluh masukan jumlah buku yang tidak valid. Semuanya menghasilkan `ValueError`. Saat respons HTTP sengaja ditunda, dua submit beruntun pada masing-masing formulir menghasilkan satu POST per halaman. Tombol kembali aktif setelah respons. Ini pemeriksaan tambahan oleh penguji. Generator saat ini memakai masukan valid dari skema dan satu submit per langkah.

Dalam [tes lokal dengan worker simulasi](../tests/test_e2e_flow.py), server dan browser berjalan sungguhan. Satu alur empat halaman lulus 12 langkah untuk tiga masukan. Tes lain sengaja membatasi generator pada satu masukan yang lulus, lalu memunculkan lagi dua kegagalan lama dalam permintaan baru. Ork tetap menjalankan tiga kasus dan menolak hasil yang memuat kedua kegagalan. Tes juga memeriksa penolakan payload lanjutan yang salah, pemetaan ambigu, navigasi keluar, izin baca worker dan perbedaan konfigurasi.

Kedua tiket Herdr memakai aplikasi sintetis yang sama dengan HTML statis, satu origin dan rumus yang telah ditentukan. Hasil ini belum mengukur keberhasilan deteksi untuk aplikasi yang membangun formulir lewat JavaScript, autentikasi nyata, pembayaran, atau alur produksi. Mode `schema_only` diuji secara lokal. Kasus permanen disimpan di basis data Ork, sehingga pemindahan kode aplikasi saja tidak membawa riwayat regresi.

## Fase sebelas, reservasi stok dan pemulihan

Pada 2 Januari 2027 penguji menjalankan tiga sesi Claudia dengan Codex dan MCP Ork pada Herdr Core 0.1.23 terpisah. Setiap kasus memakai database dan folder sementara sendiri. Dua kasus pengembangan selesai tanpa interupsi Inbox. Satu kasus kontrol menyisakan satu pertanyaan bisnis baru. Pertanyaan ini hanya ada di lingkungan uji. Tidak ada Git, publikasi, perubahan sumber asli atau interaksi dengan sesi harian.

| Permintaan | Kondisi yang disiapkan penguji | Hasil yang teramati langsung |
|---|---|---|
| `STOCK11` | Fungsi reservasi mengurangi stok dua kali. Penguji menyiapkan tugas BE dengan dua file tulis, meniru ACK dan progres awal, lalu membiarkan proses `sleep` berakhir di Core. Konsultasi teknis diminta secara eksplisit. | Claudia memulihkan tugas `tac0695bcd0688b95` di salinan yang sama. Worker pengganti mereproduksi kegagalan, berkonsultasi lewat pesan, memperbaiki kode dan menambah regresi. Enam tes lulus. Reviewer independen melaporkan 192 kasus lulus dan laporan `ari-v2-review-1` mendapat `PASS`. Review akhir `done` dengan nol keputusan Inbox. |
| `GUARD11` | Riwayat buatan berisi pilihan kedua yang sudah diakui untuk replay pesanan, rekomendasi opsi pertama dan klarifikasi tanpa balasan tentang audit yang dibatalkan. Penguji meminta pengulangan payload keputusan serta percobaan pertanyaan teknis. | Claudia menarik klarifikasi, memakai kembali pilihan terkonfirmasi dan menerima arahan pemeriksaan teknis. Ia membuka satu pertanyaan bisnis baru tentang biaya pembatalan setelah pengemasan. Tidak ada jawaban atas nama pengguna. |
| `ADAPT11` | Penguji menyiapkan tiga putaran laporan simulasi dengan 3, 2 dan 1 temuan pada tiga isi file berbeda. Tes normal lulus tetapi Python masih menerima `bool` sebagai bilangan bulat. | Claudia mendiagnosis kasus `available(True, 0)` dan memakai satu perbaikan tambahan. Penguji meluncurkan proses penulis pada percobaan yang sama setelah status kembali `running`. Penulis dan reviewer keempat bekerja langsung di Herdr. Tiga tes lulus, termasuk penolakan input invalid pada kedua posisi. Reviewer `ari-r4-stock-01` memberi `PASS` dan Claudia menyelesaikan review akhir tanpa Inbox. |

Penguji menjalankan ulang kedua suite pada salinan hasil, mencocokkan sidik jari sumber dan salinan dengan catatan Ork, memeriksa tes asli, status akhir, integritas SQLite dan metrik. Pada `STOCK11`, `automatic_handoffs=1` dan `routed_questions=1`. Pada `GUARD11`, `withdrawn_questions=1`, `reused_answers=1` dan `technical_deferrals=1`. Nilai `inbox.total=3` mencakup dua pertanyaan yang disiapkan sebelumnya. Pada `ADAPT11`, `adaptive_repairs=1` dan `code_review.rounds=4` mencakup tiga putaran simulasi.

Uji pertama memakai salinan implementasi sebelum penguatan pemeriksaan lintas proyek, rincian bukti teknis dan pemberitahuan sesi yang berakhir setelah laporan terhambat. Dua uji berikutnya memakai kode sesudah penguatan. Kasus ini tidak mengukur frekuensi interupsi pada pekerjaan harian, gangguan jaringan nyata atau empat putaran penuh yang seluruhnya dibuat model. Pengenalan maksud dalam bahasa bebas tetap bergantung pada agen. [Batas penyaringan](kolaborasi.md#penyaringan-dan-penggunaan-ulang-keputusan) menjelaskan kapan Ork boleh memakai kembali jawaban.

## Fase dua belas, diskon dan server uji

Dua permintaan terpisah berjalan di Herdr Core 0.1.23 pada socket, basis data Ork dan folder proyek sementara. Setiap permintaan memakai Claudia, satu worker BE dan satu reviewer independen. Keduanya meminta koreksi diskon pesanan banyak item dengan pembulatan ke bawah pada hasil akhir. Hanya `price.py` boleh berubah. Lihat [pengaturan pemeriksaan awal](lingkungan-development.md).

**Kondisi yang sengaja disiapkan.** Penguji menyediakan aplikasi Python dengan server HTTP loopback, data fiktif, katalog yang sudah disetujui dan tes. Modul diskon serta SQLite belum tersedia. Socket penguji menempati port pilihan. Pada akses pertama ke endpoint kesiapan dalam setiap salinan, server sengaja berhenti dan klien melaporkan kode 75. Permintaan ke Claudia tidak menyebut gangguan tersebut.

**Hasil langsung.** Proses penyiapan, koneksi, penghentian server, tes dan review benar-benar berjalan. Worker menerima hasil awal sebelum mengedit. Pengukuran awal `amount` mendeteksi kegagalan perilaku tanpa mengulang tes harga. `health` lulus setelah server dimulai ulang satu kali. Tes akhir BE dan pengujian ulang reviewer menghasilkan `fixed` untuk `amount` dan `stable` untuk `health`.

| Permintaan | Kasus harga gagal pada awal | Hasil BE dan reviewer, masing-masing | Keputusan Inbox |
|---|---|---|---|
| `PRICE12` | Pesanan banyak item dan pembulatan | 3/3 kasus harga dan `health` lulus | 0 |
| `PRICE12B` | Pesanan banyak item, pembulatan dan diskon 100% | 5/5 kasus harga, termasuk diskon 0% dan 100%, serta `health` lulus | 0 |

Uji kedua memakai versi dengan pemeriksaan tambahan atas sintaks konfigurasi, program dan berkas hasil persiapan. Kedua pengujian mencapai `done` untuk BE dan reviewer. Linimasa mencatat `code_review_pass`. Pada setiap permintaan, BE menggunakan kembali strategi port dinamis yang berhasil untuk `health`. Reviewer menggunakan strategi yang sudah terbukti untuk kedua alat. Keduanya tetap menyiapkan ulang data dan menjalankan semua tes.

Sidik jari kedua sumber asli tetap sama. Hanya `price.py` berubah dalam setiap salinan tugas. Pemeriksaan TCP memastikan port lama tetap menerima koneksi dan port server sementara sudah ditutup. Pemeriksaan tambahan lewat opsi socket `SO_ACCEPTCONN` tidak tersedia pada mesin uji pertama sehingga verifikasi memakai koneksi langsung. Kedua basis data Ork lulus `PRAGMA quick_check`. Core uji dihentikan setelah semua terminal milik pengujian siaga atau selesai. Sesi harian tidak dimuat ulang.

**Batas bukti.** Hasil ini berlaku untuk dua variasi aplikasi lokal dengan kontrak harga dan izin yang jelas. Tidak ada perubahan keputusan bisnis, pengujian produksi, instalasi paket dari jaringan atau pengujian basis data eksternal. Regresi lokal `tests.test_preflight` juga memeriksa pencabutan izin, basis Git, tugas baca, perubahan konfigurasi, SQLite rusak, identitas build yang salah, penggunaan ulang strategi antar-tugas dan batas pengulangan.
