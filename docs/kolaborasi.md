# Pesan antar-worker dan memori proyek

[Indeks](README.md) · [Smart Queue](smart-queue.md) · [Pemulihan sesi](recovery.md)

## Menanyakan kontrak API

Minta Claudia menjalankan dua tugas yang dapat bekerja paralel. Kedua worker perlu aktif dalam permintaan yang sama. Contoh pesan untuk Claudia berikut memakai alias `api` dan `ui`.

> Jalankan BE di api dan FE di ui untuk memeriksa status pesanan. Minta FE menanyakan ejaan status pembatalan kepada BE lewat pesan. Periksa balasannya dan rangkum file yang mendukung jawaban itu.

Sesudah `ack`, FE membaca `assignment.peers` dan memakai ID tugas BE. Contoh argumen alat MCP `send_message` berikut memakai ID contoh `tBE`.

```json
{"task_id":"tBE","message_id":"status-1","message":"Apa ejaan status pembatalan dan di file mana?"}
```

Ork mengembalikan `event_id`. Jika pengiriman perlu diulang, kirim argumen yang sama dengan `message_id` yang sama. Isi pesan dibatasi 2.000 karakter. Terminal menerima pemberitahuan event. Worker mengambil teks melalui `messages(request_id, after)`. Mulai dari `after=0`, lalu gunakan `event_id` terakhir untuk halaman berikutnya jika mendapat 50 baris.

BE membalas dengan ID tugas FE dari `sender_task`, ID pesan baru dan `reply_to` berisi nomor event pertanyaan. Untuk membalas pesan dari Claudia, gunakan `task_id="Claudia"` saat `sender_task` kosong. Claudia dapat membaca percakapan seluruh permintaan dan menanggapi peserta aktif melalui alat yang sama. Worker hanya melihat pesan yang dikirim atau ditujukan kepadanya. Pembacaan mengonfirmasi penerimaan di worker. Claudia memakai `ack_event`.

Pesan tidak mengubah izin file, revisi, jadwal atau hasil review. Jika FE harus membaca hasil kerja BE, gunakan [review dependensi](smart-queue.md). Untuk keputusan pengguna, worker tetap memanggil `request_decision` dan pengguna menjawab di **Inbox**. Jangan sertakan rahasia dalam pesan atau catatan.

## Menyimpan keputusan proyek

1. Buka **Board → Memori proyek**. Pilih alias jika Board menampilkan semua proyek. Periksa alias di atas formulir.
2. Pilih **Arsitektur**, **Aturan bisnis** atau **Kontrak API**. Isi catatan, lalu pilih **Simpan draf**.
3. Periksa isi dan revisi. Pilih **Setujui** agar catatan tersedia di `assignment.project_memory` milik worker proyek tersebut.
4. **Edit → Simpan draf** mengembalikan catatan ke draf. Setujui lagi setelah memeriksa isinya. Untuk menghapus catatan, pilih **Hapus → Ya, hapus**.

Dari terminal kontrol, gunakan salah satu jenis `architecture`, `business` atau `api`. Ganti `ID` dan `REVISI` dengan nilai `id` dan `revision` terbaru setiap kali menjalankan perintah.

```sh
ork memory add api api 'Status pesanan yang dibatalkan adalah cancelled.'
ork memory list api
ork memory approve api ID REVISI
ork memory edit api ID REVISI 'Gunakan cancelled pada kolom order.status.'
ork memory approve api ID REVISI
ork memory delete api ID REVISI
```

Batas satu catatan adalah 2.000 karakter. Jumlah seluruh catatan yang disetujui per proyek maksimal 12.000 karakter. Bila revisi berubah, pilih **Muat ulang** dan periksa catatan terbaru. Ork mencatat aksi, alias dan ID di riwayat. Perubahan berlaku pada pembacaan penugasan berikutnya. Isi yang sudah masuk ke percakapan lama dapat tetap tersimpan di sana.

## Linimasa permintaan

Untuk menelusuri hasil tes, cocokkan ID tugas dan `run_id` pada event dengan **Board → Detail tugas → Riwayat verifikasi**. Bandingkan dua percobaan lewat `ork verify status TASK --compare RUN_A RUN_B`. Lihat [arti status dan jenis bukti](verifikasi-tugas.md#menguji-dan-membaca-hasil).

Di **Board → Detail tugas**, pilih **Linimasa** diikuti ID permintaan. Ork menampilkan 40 aktivitas terbaru lintas proyek dalam permintaan tersebut. Aktivitas terbaru muncul paling atas. Pilih **Aktivitas sebelumnya** untuk menambah 40 entri hingga 200. Saat panel diperbarui, daftar mengikuti kejadian baru. **Tutup linimasa** mengembalikan tampilan detail biasa.

Setiap baris menampilkan nomor event, waktu lokal, worker, ID sesi, proyek dan tugas asal bila ada. Bila nama worker dipakai ulang, bandingkan ID sesi. Pesan mengikuti pengirim. Peristiwa tingkat permintaan seperti tes gabungan ditandai **Seluruh permintaan**. Aktivitas sistem dan tugas sebelum worker ditetapkan memakai label Ork. Event lama bisa tidak memiliki rekaman sesi asal.

Worker mengirim `progress` saat mencapai tahap penting. Kolom `files` dan `checks` mencatat file dan tes yang dilaporkan. Isi setiap daftar maksimal 30 entri. Contoh argumen MCP berikut mengirim progres tanpa mengubah izin file.

```json
{"phase":"Tes","summary":"Kontrak pesanan cocok","files":["orders.go"],"checks":["go test ./... · PASS"]}
```

Periksa laporan dan diff untuk bukti akhir. Ork tidak merekam setiap perintah terminal. Diskusi, permintaan keputusan, hasil tes dan kendala berasal dari event yang tercatat.

Untuk membaca dari awal, jalankan `ork timeline R1`. CLI mengembalikan maksimal 50 event dari yang terlama. Bila ID terakhir 85, lanjutkan dengan `ork timeline R1 --after 85`. Ulangi dengan ID terbaru untuk melihat aktivitas berikutnya. Claudia memakai `timeline(request_id, after)`. Worker hanya menerima pesan sesuai [aturan percakapan](#menanyakan-kontrak-api).
