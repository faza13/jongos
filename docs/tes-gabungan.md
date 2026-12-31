# Menguji beberapa hasil dan memperbaiki kegagalan

[Indeks](README.md) · [Workflow](workflow.md) · [Perubahan lokal](local-write.md)

Setiap penulis perlu meluluskan [cek wajib tugasnya](verifikasi-tugas.md) sebelum menyerahkan laporan lulus. Untuk membandingkan dua eksekusi gabungan yang mencakup tugas yang sama, gunakan `ork verify status TASK --compare RUN_A RUN_B`. Konfirmasi pengguna tetap diperlukan. Untuk permintaan dengan satu tugas tulis, lihat [izin perbaikan satu tugas](verifikasi-tugas.md#mengizinkan-perbaikan-satu-tugas).

## Menjalankan tes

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
5. Hanya setelah memeriksa hasil `PASS`, pilih **Konfirmasi hasil ini** atau jalankan `ork confirm-integration R1 --run-id ID_TES`. Gunakan `id` dari hasil terbaru. Ork memeriksa ulang isi semua hasil sebelum mencatat bukti. Claudia tetap perlu menyelesaikan review akhir. Untuk tes terpisah, isi satu baris ringkasan pada **2. Bukti manual dari tes terpisah** lalu pilih **Catat tes lulus** ([panduan CLI](local-write.md#terminal-kontrol-opsional)). Satu konfirmasi berlaku untuk seluruh salinan dalam permintaan tersebut.

Satu larik argumen per alias tulis berjalan sesuai urutan di file, tanpa ekspansi shell. Ork menyiapkan satu direktori per proyek di bawah `ORK_INTEGRATION_ROOT`. Git memakai file indeks bersih tanpa metadata Git dan file yang diabaikan. Folder biasa mencakup file tersembunyi. Ork menggabungkan perubahan berbeda pada sumber yang sama, termasuk penghapusan. Semua perintah memakai salinan gabungan yang sama. Hindari tes yang menyunting kode sebelum tes lain. Sediakan dependensi yang diperlukan dalam lingkungan uji.

Gunakan perintah dan proyek tepercaya. Salinan sementara memisahkan file kerja, tetapi proses tetap memiliki akses akun lokal, lingkungan dan jaringan. Jangan sertakan kredensial dalam argumen atau keluaran. Ork membersihkan direktori sementara setelah proses selesai secara normal.

## Mengizinkan perbaikan terbatas

Untuk workflow yang sudah dibuat, jalankan `ork integration run R1 tes.json --max-repairs 2` agar Claudia dapat meminta dua putaran perbaikan setelah tes awal. Bawaan 0. Batas tertinggi 5. Pertahankan Claudia aktif. Izin ini hanya berlaku untuk rangkaian tes tersebut.

- Saat `FAIL`, Claudia memeriksa log dan laporan. Jika penyebabnya jelas, ia mengirim diagnosis ke tahap tulis lewat `heal_workflow`. Ork mengganti tahap dan turunannya sesuai aturan revisi, mempertahankan daftar file dan kewajiban reviewer, lalu menjadwalkan kembali tugas yang sebelumnya sudah berjalan atau terjadwal. Sesi lama tetap tersedia. Periksa kapasitas sebelum menunggu worker.
- Setelah pemeriksaan hasil pengganti, Claudia memanggil `retest_integration` dengan ID tes gagal. Ork mengulang perintah yang sama dengan batas waktu semula. Panggilan MCP mengembalikan `RUNNING` dan meneruskan eksekusi di latar belakang. Tunggu event `integration_result`. CLI menunggu proses selesai. Satu tes gagal hanya dapat menghasilkan satu perbaikan. Jika `repairs_left=0`, Ork menolak perbaikan lanjutan. Periksa `runs`, `repair` dan `parent` di riwayat.
- Jika perlu melanjutkan dari terminal, periksa `ork workflow status R1` serta `ork integration status R1`. Untuk kegagalan yang belum ditangani dan masih punya jatah, gunakan misalnya `ork integration heal R1 ID_TES be 'Status cancelled tidak ada pada respons API'`. Setelah semua laporan pengganti siap, jalankan `ork integration retest R1 ID_TES`. Jangan memakai ID putaran sebelumnya untuk tugas lain.
- `ERROR` menandai perintah yang tidak bisa dimulai atau melewati batas waktu. `STALE` menandai hasil yang berubah ketika tes berjalan. Keduanya menghentikan perbaikan. Jika proses terputus dan catatan tetap `RUNNING`, periksa proses serta direktori sementara sebelum memulai tes baru. Hasil itu tidak bisa dikonfirmasi.
