# Notifikasi tugas di macOS

[Indeks dokumentasi](README.md) · [Panduan penggunaan](panduan-penggunaan.md) · [Monitor](monitor.md) · [Pemulihan](recovery.md)

Notifikasi tugas bersifat opsional dan awalnya mati. Saat aktif, macOS dapat menampilkan alias proyek dan ID tugas di layar terkunci. Ork tidak menyertakan isi instruksi, laporan, pertanyaan atau jawabannya.

## Menyalakan dan mencoba

1. Pastikan launcher dan mod Herdr sudah [diperbarui](panduan-penggunaan.md#1-periksa-instalasi). Gunakan macOS 11 atau lebih baru dengan Command Line Tools untuk Xcode. Buka **Herdr → Ork → Monitor → Notifikasi macOS → Aktifkan** atau jalankan perintah berikut dari terminal kontrol.

   ```sh
   ork notifications enable
   ork notifications status
   ```

2. Saat aktivasi pertama, Ork membangun **Ork Notifications.app** dari [kode lokal](../ork/Notifications.m) dengan `clang` dan menandatanganinya secara lokal menggunakan `codesign`. Aplikasi tersimpan di subfolder `desktop-…` dalam lokasi data Ork. Izinkan notifikasi ketika macOS bertanya. Periksa `enabled=true` dan `last_error=null`.
3. Buka layout `ork-codex` di Herdr. Minta Claudia menjalankan [tugas baca latihan](panduan-penggunaan.md#3-buka-claudia-dan-minta-analisis) baru dan meninjau hasilnya sampai selesai. Tunggu pemeriksaan berikutnya, biasanya sekitar 10 detik. Setelah status menjadi `done`, contoh pemberitahuan berjudul **Ork · Tugas selesai** dengan isi `latihan · ID_TUGAS`.
4. Klik pemberitahuan untuk membuka **Herdr → Ork → Board → Detail tugas** terkait. Jika panel tidak tersedia di layout sekarang, Herdr beralih ke `ork-codex`. Ork menampilkan keadaan terbaru tugas tanpa mengirim instruksi ke terminal. Jika panel sedang menampilkan draf alur, catatan, langkah serah terima atau bukti tes yang belum disimpan, selesaikan draf lalu pilih **Buka tugas** di bilah notifikasi panel. Untuk menjawab pertanyaan, buka **Inbox** dan periksa pilihannya.

## Kapan pemberitahuan muncul

| Kondisi | Pemberitahuan |
|---|---|
| Review akhir selesai (`done`) | Tugas selesai |
| Tugas berstatus `failed` | Tugas gagal |
| Tugas terhambat (`blocked`) | Tugas terhambat |
| Masih ada pertanyaan terbuka (`needs_decision`) | Perlu keputusan |
| Laporan menunggu review dengan cek `FAIL` | Pemeriksaan tugas gagal |
| Smart Queue mencatat `queue_error` dan tugas masih antre atau mulai | Kendala peluncuran tugas |

Bilah atas layout `ork-codex` memanggil `ork monitor` meski sidebar kanan tertutup. Menjalankan perintah itu sendiri juga memeriksa notifikasi. Tanpa pemeriksaan ini pengiriman tertunda. Saat dilanjutkan, Ork memeriksa kondisi terbaru dan memproses hingga 20 pemberitahuan per pemeriksaan. Peringatan CPU dan disk di [Monitor](monitor.md#peringatan-disk-dan-cpu) tetap berjalan secara terpisah.

## Memeriksa gangguan atau mematikan

- `ork notifications status` menampilkan `last_event`, nomor event terakhir yang telah diperiksa. Ork mulai dari event baru setelah aktivasi. Dua pemeriksaan bersamaan atau pembukaan ulang Herdr tidak mengulang pengiriman event yang sama.
- Jika `last_error` terisi atau banner tidak muncul, periksa **Pengaturan Sistem → Notifikasi → Ork Notifications**, mode Fokus dan layout Herdr. Jalankan ulang `ork notifications enable` setelah memperbarui aplikasi, kemudian coba tugas baru. Saat hasil pengiriman meragukan, Ork tidak mengirim ulang event yang sama. Periksa **Board**, **History** dan **Inbox** untuk melihat status sebenarnya.
- Klik berlaku untuk 256 pemberitahuan terbaru di lokasi data yang menerbitkannya. Panel dan CLI perlu memakai lokasi data yang sama, biasanya `~/.local/share/ork`. Jika detail belum muncul, buka **Board** lalu klik **Segarkan**. Untuk melihat data tugas lama di luar 250 tugas terbaru, jalankan `ork dashboard --detail ID_TUGAS` dan cari ID itu di `tasks`.
- Pilih **Monitor → Notifikasi macOS → Nonaktifkan** atau jalankan `ork notifications disable` untuk menghentikan pengiriman dan menonaktifkan tautan lama. Perintah ini tidak mengubah izin macOS atau menghapus tugas. Untuk mengaktifkan kembali, jalankan `ork notifications enable`.
