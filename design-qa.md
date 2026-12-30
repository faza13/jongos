# Pemeriksaan desain Inbox Ork

## Tampilan saat ini

![Inbox dengan enam folder dan dua pertanyaan Claudia untuk tugas QA berbeda](docs/inbox.png)

Gambar ini diambil dengan `herdr-app shot` dari jendela Inbox di macOS. Seluruh bingkai berukuran 1.308 × 754 poin pada skala 2×, atau 2.616 × 1.508 piksel. Herdr App merender mod di lingkungan uji terpisah dengan data fiktif. Tidak ada sinkronisasi akun atau pengiriman jawaban ke agen.

- Kolom kiri menampilkan **Perlu dijawab**, **Menunggu agen**, **Sudah dijawab**, **Dibatalkan**, **Ide** dan **Referensi**.
- Dua pertanyaan teratas memakai teks yang sama. Label **Cek ulang QA** masing-masing memuat `t14b5c01d52e68a90` dan `t24b5c01d52e68a96`. ID di kolom kanan cocok dengan pesan pertama yang dipilih.
- Pemeriksaan visual memakai tampilan native. Pencarian berdasarkan ID, kartu Kanban dan perpindahan pilihan saat filter berubah diuji terpisah dalam [simulasi panel](tests/panel.mjs).

## Perbandingan awal dengan acuan pengguna

Acuan akhir adalah lampiran pengguna `Screenshot 2026-12-29 at 23.55.53.png` di Desktop. Pada gambar 2.690 × 1.578 piksel, area dialog diambil dari posisi 36, 34 dengan ukuran 2.616 × 1.508 piksel. Gambar acuan asli tetap di luar paket karena memuat percakapan pengguna.

Pada pemeriksaan awal, gambar empat folder diambil dengan `herdr-app shot` dari jendela macOS 2.940 × 1.736 piksel. Dialog GPUI berukuran 1.308 × 754 poin pada skala 2×. Potongan 2.616 × 1.508 piksel dibandingkan dengan acuan pada lebar tampilan yang sama, 940 piksel, dengan rasio gambar tetap. Herdr memakai antarmuka native sehingga ukuran CSS dan `deviceScaleFactor` peramban tidak berlaku. Hasil berikut merujuk pada pemeriksaan awal tersebut.

- Pengguna memilih tampilan tiga kolom setelah melihat alternatif dua kolom dengan aksen hijau. Versi akhir mengembalikan warna tema Herdr, pencarian selebar dialog, pilihan proyek di kanan atas dan daftar folder tersendiri.
- Keadaan yang diuji adalah **Sudah dijawab**, empat pesan, pesan pertama dipilih dan status **Dilanjutkan**. Salinan uji memakai data fiktif dan menonaktifkan akses ke proses Ork. Angka referensi, jam, revisi dan isi teks berbeda sesuai data. Gambar untuk panduan tidak memuat isi terminal.
- Pada kedua gambar, pembatas vertikal terletak sekitar 185 dan 515 poin dari sisi kiri. Judul dan pencarian menempati 87 poin teratas. Baris terpilih, pratinjau terpotong, tombol **Sinkronkan** dan rincian jawaban berada di posisi yang sama. Perbandingan penuh cukup untuk memeriksa ketiga kolom dan kontrol tanpa potongan tambahan.
- Tidak ada perbedaan tata letak penting yang tersisa. `herdr-app check` lulus dan `herdr-app status` tidak mencatat kesalahan mod. Peralihan daftar dan pembaca pada ukuran sempit diuji lewat simulasi panel. Tidak ada pengiriman jawaban ke agen nyata atau sinkronisasi akun saat pemeriksaan visual.

[Langkah penggunaan](docs/panduan-penggunaan.md#inbox-dan-kanban-di-bilah-atas) · [Cakupan pengujian terbaru](docs/verification.md#regresi-qa-pemasangan-git-dan-inbox)

final result: passed
