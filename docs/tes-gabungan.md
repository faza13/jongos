# Menguji beberapa hasil dan memperbaiki kegagalan

[Indeks](README.md) · [Workflow](workflow.md) · [Perubahan lokal](local-write.md)

Setiap penulis perlu meluluskan [cek wajib tugasnya](verifikasi-tugas.md) sebelum menyerahkan laporan lulus. Untuk membandingkan dua eksekusi gabungan yang mencakup tugas yang sama, gunakan `ork verify status TASK --compare RUN_A RUN_B`. Konfirmasi pengguna tetap diperlukan. Untuk permintaan dengan satu tugas tulis, lihat [izin perbaikan satu tugas](verifikasi-tugas.md#mengizinkan-perbaikan-satu-tugas).

## Menjalankan tes

### Tes otomatis oleh Claudia

Setelah [izin tes gabungan](katalog-proyek.md#izin-tes-gabungan) tersimpan sekali untuk setiap proyek, pengguna cukup memeriksa hasil akhir di **Board**. Biarkan Claudia aktif dengan [versi MCP terbaru](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan). Alur berlaku juga untuk permintaan yang sudah menunggu laporan ketika izin diberikan.

1. Ork menunggu sedikitnya dua tugas tulis yang tidak dibatalkan dalam permintaan yang sama. Semua harus berstatus **Ditinjau**. Laporan, cek wajib, review dependensi dan reviewer independen yang diwajibkan harus lulus. Tugas baca tidak menambah jumlah penulis.
2. Claudia memanggil `run_integration(request_id)`. MCP koordinator yang terverifikasi juga memeriksa antrean saat siaga. Ork menggabungkan salinan, lalu menjalankan satu perintah katalog per alias dalam urutan nama alias. Tiga penulis pada satu alias menjalankan satu perintah. **Board → Detail tugas → Tes gabungan** menampilkan status dan hasil terbaru.
3. Jika hasilnya `FAIL`, Claudia memeriksa bukti. Jika bukti kurang, Claudia [meminta bantuan worker lain](smart-queue.md#bantuan-investigasi). Bila tindakan sudah jelas, Claudia [menjadwalkan perbaikan dan tes ulang](#mengizinkan-perbaikan-terbatas). Ork menyediakan dua putaran awal. Saat jatah habis, Claudia dapat [menambah satu putaran](#jika-jatah-otomatis-habis) berdasarkan diagnosis. Hasil usang atau lingkungan bermasalah menghentikan percobaan ulang. Pilihan di luar kewenangan Claudia masuk ke Inbox.
4. Saat `PASS`, klik **Board → Tes gabungan siap dikonfirmasi**. Periksa salinan, tugas, revisi, perintah dan keluaran. Klik **Konfirmasi hasil ini** sekali untuk seluruh permintaan. Ork memeriksa ulang laporan, isi salinan, sumber dan revisi katalog. Claudia menerima konfirmasi untuk menyelesaikan review. Penerapan perubahan ke sumber tetap terpisah.

**Lihat hasil otomatis** menyegarkan hasil. Jika muncul **Tes gabungan belum diatur**, periksa proyek yang disebutkan dan izin katalognya. Draf, laporan dan instruksi agen tidak memberikan izin eksekusi. Jika tidak ada hasil, periksa juga apakah Claudia aktif dan seluruh reviewer selesai.

Untuk memeriksa dari terminal kontrol, gunakan `ork integration status R1`. Jika pemeriksaan antrean terlewat, `ork integration auto R1` memakai izin katalog yang sama dan menunggu tes yang dimulainya. Panggilan berulang mengembalikan putaran terakhir atau menguji ulang perbaikan yang siap. Panggilan itu tidak mengganti putaran manual, menambah jatah atau mengonfirmasi hasil.

### Saat katalog berubah

Jika operator sudah menyetujui revisi baru, misalnya mengganti npm dengan pnpm, Claudia membaca `integration_status(request_id)` lalu memanggil `refresh_integration_approval(request_id, run_id)`. Alat ini hanya menerima ID permintaan dan ID hasil otomatis terakhir yang sudah selesai dan belum dikonfirmasi. Ork mengambil perintah dan batas waktu langsung dari katalog aktif setiap proyek. Claudia tidak dapat menyetujui perintah sendiri.

Dari terminal kontrol, jalankan `ork integration status R1` lalu `ork integration refresh R1 ID_TES`. Ganti `ID_TES` dengan ID hasil terakhir. CLI menunggu hasil, sedangkan MCP mengembalikan `RUNNING` saat memulai tes. Periksa kembali status. Putaran baru menyimpan `parent`, referensi lama di `refreshed_from`, pemanggil di `refreshed_by` dan izin aktif di `automatic`. Mengulang panggilan dengan ID induk yang sama saat hasil baru masih terakhir mengembalikan putaran itu.

Ork menolak katalog yang sama, perintah yang dicabut, laporan belum lulus atau perubahan hasil di luar perbaikan yang diizinkan. Jika hanya katalog berubah, sisa jatah tetap. Jika tes mencakup revisi atau tambahan tugas yang memenuhi syarat, satu jatah terpakai. Hasil lama tetap tersimpan. Konfirmasikan hasil baru yang lulus di Board.

### Menjalankan tes dengan rencana manual

1. Tunggu laporan lulus dari semua tugas tulis dalam satu permintaan. Jalankan tes sebelum review akhir. Memulai tes baru membatalkan konfirmasi gabungan sebelumnya untuk permintaan itu. Periksa juga reviewer independen jika diaktifkan. Selesaikan review dependensi yang diperlukan.
2. Simpan rencana tes di luar proyek. Contoh `tes.json` ini memeriksa `states.json` pada alias `api` dan `ui` serta membandingkan hasilnya. Sesuaikan dengan proyekmu.

   ```json
   {
     "api": ["python3", "-m", "json.tool", "states.json"],
     "ui": ["node", "-e", "require('node:assert/strict').deepEqual(require('./states.json'),require('../api/states.json'))"]
   }
   ```

3. Dari terminal kontrol, jalankan `ork integration run R1 tes.json --timeout 120`. Ganti `R1` dengan ID permintaan. Bawaan 300 detik per perintah. Rentang 1 sampai 3600 detik. Untuk mengizinkan perbaikan, baca bagian berikut sebelum menjalankan tes.
4. Periksa `ork integration status R1`, atau klik banner **Tes gabungan siap dikonfirmasi** di atas **Board** (maupun **Board → Detail tugas → Tes gabungan**). Di kartu **Tes gabungan**, periksa daftar salinan per agen (klik baris salinan lain untuk meninjau detail tugas pasangannya), lalu pilih **1. Hasil tes otomatis → Lihat hasil otomatis**. Periksa daftar tugas terukur (`task_id`, revisi, basis) serta setiap perintah uji, status (`PASS`/`FAIL`) dan cuplikan keluarannya. Ork menyimpan hingga 4096 byte terakhir per perintah di basis data privat. Panel menampilkan putaran terakhir yang dimuat. Klik **Lihat hasil otomatis** lagi setelah tes selesai. Perintah `run` dan `retest` mengembalikan kode keluar 0 untuk `PASS`, 2 bila hasil tes bukan `PASS`, atau 1 jika pelaksanaan ditolak.
5. Hanya setelah memeriksa hasil `PASS`, pilih **Konfirmasi hasil ini** atau jalankan `ork confirm-integration R1 --run-id ID_TES`. Gunakan `id` dari hasil terbaru. Ork memeriksa ulang isi semua hasil sebelum mencatat bukti. Claudia tetap perlu menyelesaikan review akhir. Untuk tes terpisah di luar alur katalog, isi satu baris ringkasan pada **2. Bukti manual dari tes terpisah** lalu pilih **Catat tes lulus** ([panduan CLI](local-write.md#terminal-kontrol-opsional)). Satu konfirmasi berlaku untuk seluruh salinan dalam permintaan tersebut.

Satu larik argumen per alias tulis berjalan sesuai urutan di file, tanpa ekspansi shell. Ork menyiapkan satu direktori per proyek di bawah `ORK_INTEGRATION_ROOT`. Git memakai file indeks bersih tanpa metadata Git dan file yang diabaikan. Folder biasa mencakup file tersembunyi. Ork menggabungkan perubahan berbeda pada sumber yang sama, termasuk penghapusan. Semua perintah memakai salinan gabungan yang sama. Hindari tes yang menyunting kode sebelum tes lain. Sediakan dependensi yang diperlukan dalam lingkungan uji.

Gunakan perintah dan proyek tepercaya. Salinan sementara memisahkan file kerja, tetapi proses tetap memiliki akses akun lokal, lingkungan dan jaringan. Jangan sertakan kredensial dalam argumen atau keluaran. Ork membersihkan direktori sementara setelah proses selesai secara normal.

## Mengizinkan perbaikan terbatas

Rangkaian otomatis mendapat dua putaran tanpa opsi tambahan. Untuk tugas yang dibuat di luar workflow, Ork menyusun tahap dari ID tugas dan dependensi saat perbaikan pertama. Tahap mempertahankan proyek, peran, profil, izin file, rencana verifikasi dan reviewer. Ork menolak perluasan izin, dependensi yang tidak bisa dipetakan dan penugasan lama dengan izin tulis manual. Gunakan `tasks[].stage` pada hasil terbaru untuk menentukan tahap. Setelah revisi, ID tahap tetap sama meski ID tugas berubah.

Claudia dapat menugaskan [diagnostik atau perbaikan tes usang](local-write.md#perubahan-skrip-tes-oleh-claudia) tanpa menunggu Inbox. Ia memakai `heal_workflow` untuk skrip milik tahap yang diuji, termasuk ketika kegagalan muncul pada skenario lain di file itu. Untuk skrip baru yang belum dimiliki penulis, ia membuat tugas tambahan dengan izin per file. Perluasan lain memerlukan pilihan pengguna di Inbox. Setelah tugas tambahan dengan izin per file itu lulus dalam permintaan dan proyek yang sama, Ork menguji ulang seluruh hasil. Semua tugas dan laporan lama harus tetap ada dan isinya harus cocok. Tes ulang ini mengurangi satu jatah perbaikan. Periksa `additional_tasks` dan `parent` pada putaran baru. Membuat tugas baca saja tidak memicu tes ulang.

Untuk rencana manual pada workflow yang sudah dibuat, jalankan `ork integration run R1 tes.json --max-repairs 2` agar Claudia dapat meminta dua putaran perbaikan setelah tes awal. Bawaan 0. Batas tertinggi 5. Pertahankan Claudia aktif. Izin ini hanya berlaku untuk rangkaian tes tersebut.

- Saat `FAIL`, Claudia memeriksa log dan laporan. Jika penyebabnya jelas, ia mengirim diagnosis ke tahap tulis lewat `heal_workflow`. Ork mengganti tahap dan turunannya sesuai aturan revisi, mempertahankan daftar file dan kewajiban reviewer, lalu menjadwalkan kembali tugas yang sebelumnya sudah berjalan atau terjadwal. Sesi lama tetap tersedia. Periksa kapasitas sebelum menunggu worker.
- Setelah pemeriksaan hasil pengganti, Claudia memanggil `retest_integration` dengan ID tes gagal. Ork mengulang perintah yang sama dengan batas waktu semula. Panggilan MCP mengembalikan `RUNNING` dan meneruskan eksekusi di latar belakang. Tunggu event `integration_result`. CLI menunggu proses selesai. Satu tes gagal hanya dapat menghasilkan satu perbaikan. Jika `repairs_left=0`, Ork menolak perbaikan lanjutan sampai ada izin baru. Periksa `runs`, `repair` dan `parent` di riwayat.
- Jika perlu melanjutkan dari terminal, periksa `ork workflow status R1` serta `ork integration status R1`. Untuk kegagalan yang belum ditangani dan masih punya jatah, gunakan misalnya `ork integration heal R1 ID_TES be 'Status cancelled tidak ada pada respons API'`. Setelah semua laporan pengganti siap, jalankan `ork integration retest R1 ID_TES`. Jangan memakai ID putaran sebelumnya untuk tugas lain.
- `ERROR` menandai perintah yang tidak bisa dimulai atau melewati batas waktu. `STALE` menandai hasil yang berubah ketika tes berjalan. Keduanya menghentikan perbaikan. Jika proses terputus dan catatan tetap `RUNNING`, periksa proses serta direktori sementara sebelum memulai tes baru. Hasil itu tidak bisa dikonfirmasi.

## Jika jatah otomatis habis

Claudia memeriksa laporan dan bukti saat hasil otomatis terbaru masih `FAIL` dengan `repairs_left=0`. Bila penyebabnya jelas atau kekurangan log spesifik sudah terbukti dan tindakan diizinkan, Claudia memanggil `allow_integration_repair(request_id, run_id, diagnosis)` lewat MCP Ork. Diagnosis wajib berisi sedikitnya tiga kata dan maksimal 1000 karakter. Ork mencatat ID sesi di `repair_granted_by` dan diagnosis di `repair_diagnosis`. Board menampilkan **Diagnosis Claudia** pada putaran itu. Worker tidak memiliki alat ini. Jika masalah berulang tanpa kemajuan, Claudia berhenti dan menjelaskan kendalanya.

Jika ingin menambah jatah sendiri, pilih **Board → Detail tugas → Tes gabungan → Izinkan satu perbaikan lagi**. Tombol ini berlaku untuk hasil otomatis `FAIL` terbaru dengan `repairs_left=0`. Dari terminal kontrol, gunakan perintah berikut dengan ID permintaan dan `id` terakhir dari `runs`.

```sh
ork integration status R1
ork integration allow R1 ID_TES
```

Ork memeriksa izin katalog, basis, laporan dan isi salinan lama. Tugas tulis harus berada dalam status `review`. Tugas tambahan yang sudah melapor boleh ikut jika proyeknya sama dan izin tulisnya per file. Ork menolak ID lama, hasil manual, hasil yang sudah dikonfirmasi dan jatah yang belum habis.

Hasil lama tetap `FAIL`. Ork mencatat waktu izin di `repair_granted_at`, mengubah `repairs_left` menjadi 1 dan mencatat peristiwa `integration_budget`. Bila pengguna yang memberi izin, Ork juga meneruskan peristiwa itu kepada Claudia. Pengulangan pada ID yang sama tidak menumpuk jatah.

Izin ini tidak memperluas daftar file. Untuk skrip tambahan, Claudia memeriksa apakah tugas itu sudah ada dan menunggu laporan lulus. Selama belum ada perbaikan, `run_integration` dan `ork integration auto R1` tetap mengembalikan ID lama. Begitu perbaikan siap, tes ulang memakai perintah katalog yang sama dan mencatat `parent` serta `repairs_left=0`. Jika gagal lagi, Claudia memeriksa penyebab pada ID baru sebelum melanjutkan. Hasil `PASS` tetap memerlukan konfirmasi pengguna.
