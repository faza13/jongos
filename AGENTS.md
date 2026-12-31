# Aturan kerja Ork

Berlaku untuk seluruh proyek Ork.

**Setiap penambahan, perubahan atau penghapusan fitur dan setiap perbaikan bug wajib disertai pembaruan dokumentasi di `docs/` dalam pekerjaan yang sama.** Jangan nyatakan pekerjaan selesai sebelum dokumentasi sesuai dengan implementasi. Pembaruan `README.md` di root saja belum memenuhi kewajiban ini.

## Sebelum mengubah kode

Baca [indeks dokumentasi](docs/README.md) dan panduan yang terkait. Tentukan file dokumentasi yang perlu diubah. Jika tugas memakai daftar `paths` terbatas, sertakan file tersebut dan `SHA256SUMS` saat menyusun cakupan tugas.

## Dependensi Node.js

Gunakan **pnpm** sebagai pengelola paket standar untuk `node_modules`. Jalankan `pnpm install` untuk memasang dependensi dan `pnpm add <paket>` untuk menambah paket.

## Dokumentasi yang diperbarui

- Catat apa yang berubah, alasan dan dampaknya di [riwayat pengembangan](docs/riwayat-pengembangan.md). Untuk perubahan internal tanpa dampak pada cara pakai, cukup jelaskan perubahan teknis dan cara memeriksanya di sana. Jangan mengarang nomor versi atau mengaitkan perubahan baru dengan rilis lama.
- Jika cara pakai berubah, perbarui [panduan penggunaan](docs/panduan-penggunaan.md). Sertakan perintah atau jalur menu yang tepat, contoh dan hasil yang diharapkan. Hapus instruksi yang sudah tidak berlaku dari panduan aktif.
- Sesuaikan panduan khusus yang terdampak, termasuk [perubahan lokal](docs/local-write.md), [pemulihan](docs/recovery.md) dan [konektor](docs/connectors.md). Jika topik baru memerlukan dokumen tersendiri, tambahkan tautannya ke [indeks](docs/README.md).
- Tulis dalam bahasa Indonesia. Pertahankan nama perintah, opsi, kolom dan label antarmuka sesuai implementasi. Simpan bukti pengujian lama sebagai catatan historis dan bedakan hasil uji langsung dari simulasi.

## Sebelum menyatakan selesai

1. Cocokkan perubahan kode dengan dokumentasi. Periksa contoh, tautan relatif dan ringkasan di [README utama](README.md). Jalankan pemeriksaan yang relevan dan sebutkan bagian yang belum diuji.
2. Sesuaikan entri `SHA256SUMS` untuk file paket yang ditambah, diubah, dipindahkan atau dihapus. Jalankan `shasum -a 256 -c SHA256SUMS` dari root proyek.
3. Dalam laporan akhir, sebutkan dokumen yang diperbarui dan hasil verifikasi.
