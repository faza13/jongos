# Serah terima tugas worker

[Indeks dokumentasi](README.md) · [Pemulihan sesi](recovery.md) · [Perubahan lokal](local-write.md) · [Review kode](review.md)

Saat worker berhenti sebelum pekerjaan selesai, kamu bisa melanjutkan tugas yang sama dengan worker baru. ID tugas, permintaan, profil, prasyarat, basis, folder kerja dan izin file tetap sama. Pengganti memiliki ID sesi sendiri dan menerima ringkasan dari catatan Ork. Percakapan mentah Codex tidak disalin.

Jika worker masih aktif dan hanya perlu alat baru, pilih [Perbarui worker](recovery.md#memperbarui-worker-tanpa-kehilangan-percakapan) agar percakapan dan percobaan yang sama tetap digunakan. Untuk memperbaiki laporan yang sedang ditinjau, gunakan [arahan revisi melalui Claudia](recovery.md#meminta-revisi-saat-tugas-ditinjau).

## Pemulihan oleh Claudia

Dalam permintaan aktif, Claudia dapat mengganti satu worker biasa yang berhenti tanpa meminta klik Board. Ia memeriksa event `blocked`, status, linimasa, instruksi pengguna dan kebutuhan tugas. Jika sesi masih hidup, ikuti [pemulihan laporan](recovery.md#pemulihan-worker-oleh-claudia). Jika tugas sudah tidak diperlukan, jangan menjalankan pengganti.

1. Claudia memakai `recover_worker(task_id, attempt_id, revision, next_steps)` untuk memperoleh pratinjau. Ia memeriksa basis, salinan, izin, perubahan, bukti, keputusan dan tes yang tersisa.
2. Bila aman, Claudia memanggil alat yang sama dengan argumen identik ditambah `fingerprint`. Ork memeriksa ulang semua syarat saat memesan slot. Event `handoff` mencatat `detail.automatic=true`. Periksa ID percobaan baru, ACK dan laporan sebelum menilai hasilnya.
3. Jika peluncuran meragukan, periksa `ork status` dan `ork recover --preview`. Jangan mengulangi peluncuran sebelum memastikan hasilnya.

Jalur otomatis mensyaratkan sesi lama tercatat `closed`, instruksi terakhir sudah diakui dan belum ada serah terima sebelumnya. Ork menolak sesi hilang tanpa kepastian, pembaruan sesi tertunda, verifikasi berjalan, keputusan terkait yang belum selesai, riwayat jeda review, hasil dependensi yang sudah terikat serta alur khusus seperti pasangan QA, reviewer otomatis, workflow dan tugas berkala. Izin penulisan, pemeriksaan perubahan, kapasitas dan dependensi tetap berlaku. Jika perlu penilaian operator, langkah manual berikut tetap tersedia.

## Sebelum mengganti worker

1. Pilih tugas **Terhambat** di **Herdr → Ork → Board → Detail tugas**. Periksa **Linimasa** dan laporan terakhir. Untuk penyerahan yang direncanakan, minta worker mencatat progres, file dan hasil tes lalu menyerahkan laporan `BLOCKED` dengan langkah tersisa di `gaps`.
2. Periksa `ork status` dan `ork recover --preview` dari terminal kontrol. Jika worker lama sudah berhenti, ikuti [pemulihan](recovery.md#saat-pekerjaan-tampak-berhenti). Jika worker sudah melaporkan kendala, siaga dan aman ditutup, pilih **Monitor → Worker aktif → Lepas sesi → Ya, lepas** atau jalankan `ork release ID_SESI`. Bila [Claudia sudah melepas worker yang macet](monitor.md#penilaian-claudia-saat-worker-macet), periksa alasan di **Linimasa** dan lanjutkan ke langkah berikutnya. Gunakan ID sesi dari `workers[].session_id`. Pelepasan dapat mengisi slot dengan tugas antrean lain.
3. Tunggu sampai sesi lama tidak aktif. Jangan melepas paksa proses yang belum jelas identitasnya. Jika worker masih berjalan dan hanya perlu arahan, gunakan [steering](recovery.md#steering-melalui-mcp).

## Melanjutkan dari Board

Pada bagian **Serah terima**, tulis langkah selanjutnya, misalnya *Periksa kembali JSON, jalankan tes dan laporkan seluruh perubahan*. Pilih **Tinjau serah terima**. Periksa sesi lama, instruksi, basis, izin, file yang berubah, progres, keputusan dan temuan reviewer bila ada. Untuk tugas tulis tinjau juga **Lihat diff**.

Pilih **Jalankan pengganti**. Pada **Detail tugas**, pastikan **Percobaan** sudah berubah dan **Dilanjutkan dari** menunjukkan sesi lama. Tunggu konfirmasi dari worker. Periksa progres terbaru melalui **Linimasa**. Jika peluncuran belum terkonfirmasi, mulai dari `ork recover --preview` sebelum mencoba lagi.

## Melanjutkan dari terminal kontrol

Ganti `ID_TUGAS` dengan ID tugas terhambat. Perintah pertama hanya menampilkan pratinjau. Setelah memeriksanya, ganti `FINGERPRINT` dengan seluruh nilai `fingerprint` dan pertahankan teks langkah berikutnya.

```sh
ork handoff ID_TUGAS --next 'Uji ulang JSON dan laporkan semua perubahan'
ork handoff ID_TUGAS --next 'Uji ulang JSON dan laporkan semua perubahan' --confirm FINGERPRINT
```

Hasil peluncuran berisi `task_id` yang sama dan `attempt_id` baru. Konfirmasi hanya berlaku untuk isi, langkah dan revisi yang diperiksa. Perubahan file setelah pratinjau, konflik dengan penulis aktif, sumber Git kotor, basis bergeser, hasil dependensi berubah atau slot penuh menghentikan peluncuran. Pertahankan salinan lama dan periksa penyebab sebelum meninjau ulang. Untuk cakupan atau basis baru, buat tugas terpisah.

Kelulusan percobaan terdahulu menjadi `STALE`. Worker baru membaca rencana, mengakui arahan dan [mengulang tes wajib](verifikasi-tugas.md#menguji-dan-membaca-hasil) pada salinan yang sama. Lihat riwayat kedua percobaan di `ork verify status ID_TUGAS`.

## Konteks yang diterima

- Worker membaca `assignment.handoff` melalui MCP. Isinya mencakup instruksi terakhir, alasan berhenti, hingga lima catatan progres terbaru, tes, keputusan, ringkasan laporan terakhir, temuan reviewer, file terkait dan langkah berikutnya. Keputusan memuat label pilihan atau jawaban sendiri yang sudah dikonfirmasi. Pesan diskusi tetap tersedia di Inbox. Jawaban yang belum ada tetap kosong. Bila masih diperlukan, worker mengajukan pertanyaan baru melalui Inbox.
- `files` membantu menemukan bahan rujukan. Hanya `paths` pada penugasan yang membatasi perubahan. Tugas baca tetap hanya baca. Reviewer independen memakai hasil pelaksana yang diperiksa ulang beserta sidik jarinya.
- Worker baru wajib mengonfirmasi revisi instruksinya, menguji hasil dan memakai ID laporan baru. Semua file yang berubah sejak basis asli harus dilaporkan, termasuk hasil worker lama. Aturan review, tes gabungan dan penerapan diff tetap berlaku.
- Proses Codex tetap memakai [Full Access](../README.md#full-access). Gunakan proyek tepercaya. Hindari memasukkan rahasia ke catatan progres, laporan maupun langkah tersisa.
