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

BE membalas dengan ID tugas FE dari `sender_task`, ID pesan baru dan `reply_to` berisi nomor event pertanyaan. Untuk membalas pesan dari Claudia, gunakan `task_id="Claudia"` dan `reply_to` berisi `event_id` pesan dengan `sender_task` kosong. Jika Claudia belum mengirim pesan, worker mencatat kekurangan bukti lewat `progress` dan `gaps` pada `submit_report`. Brief dan arahan pemulihan tidak memiliki ID pesan untuk dibalas. Claudia dapat membaca percakapan seluruh permintaan dan menanggapi peserta aktif melalui alat yang sama. Worker hanya melihat pesan yang dikirim atau ditujukan kepadanya. Pembacaan mengonfirmasi penerimaan di worker. Claudia memakai `ack_event`.

Pesan tidak mengubah izin file, revisi, jadwal atau hasil review. Jika tugas masih `review` dan pengguna meminta revisi, Claudia perlu [mengirim `steer` dengan ID laporan aktif](recovery.md#meminta-revisi-saat-tugas-ditinjau). Jika FE harus membaca hasil kerja BE, gunakan [review dependensi](smart-queue.md). Untuk keputusan pengguna, Claudia dan worker memanggil `request_decision` dan pengguna menjawab di **Inbox**. Jangan sertakan rahasia dalam pesan atau catatan.

## Keputusan pengguna di Inbox

Claudia dan worker wajib menggunakan MCP Ork `request_decision` untuk setiap konfirmasi pekerjaan. Claudia bisa bertanya sebelum membuat tugas. Pertanyaannya bersifat global. Worker harus sudah menerima revisi tugas aktif. Satu worker hanya bisa memiliki satu keputusan terbuka. Mengulang kiriman yang sama saat masih terbuka mengembalikan ID sebelumnya.

Claudia langsung mengirim pilihan yang memerlukan keputusanmu, seperti perubahan tujuan atau kriteria, pada giliran yang sama. Metode teknis, [bantuan investigasi](smart-queue.md#bantuan-investigasi) dan [diagnostik atau perbaikan tes usang](local-write.md#perubahan-skrip-tes-oleh-claudia) dalam kewenangannya tidak perlu konfirmasi. Untuk laporan `BLOCKED`, ikuti [aturan pemulihan](#keputusan-untuk-laporan-terhambat). Jika permintaan keputusan gagal disimpan, Claudia memeriksa percakapan yang ada dan memperbaiki kiriman sebelum menyatakan pertanyaan tersedia.

[Buka percakapan di Inbox](panduan-penggunaan.md#membandingkan-pilihan-jawaban) atau jalankan `ork inbox` untuk membaca data lokal. Konfirmasi muncul saat agen menyimpan pertanyaan melalui MCP. Ork tidak menyalin teks percakapan biasa atau dialog izin Codex. Contoh argumen berikut memakai data fiktif.

```json
{
  "context": "Sebagian akun lama hanya punya nama pengguna. Aplikasi baru meminta email.",
  "question": "Bagaimana menangani akun tanpa email?",
  "options": [
    {
      "label": "Izinkan email kosong",
      "explanation": "Pindahkan semua akun sekarang.",
      "example": "Rani langsung bisa masuk dengan nama pengguna."
    },
    {
      "label": "Tunda akun tanpa email",
      "explanation": "Pindahkan akun itu setelah alamat email tersedia.",
      "example": "Rani masuk daftar tindak lanjut dan belum bisa masuk ke aplikasi baru."
    }
  ],
  "recommendation": "1",
  "recommendation_reason": "Pengguna tetap bisa masuk selama migrasi.",
  "impact": "Pengguna yang belum mengisi alamat email belum bisa memulihkan kata sandi lewat email."
}
```

Semua kolom pada contoh wajib diisi. Gunakan 2 sampai 6 opsi dengan label berbeda. Ork memberi ID sesuai urutan, mulai dari `"1"`. Isi `recommendation` dengan ID opsi yang disarankan. Batas panjang `context` adalah 600 karakter, `question` 500 dan `label` 160. Setiap `explanation`, `example`, `recommendation_reason` dan `impact` dibatasi 400 karakter.

### Persetujuan cek ulang pengujian dan QA

Bila semua hasil cocok 100% dan bukti terbaru lengkap, worker langsung mengirim laporan dan Claudia memeriksanya. Untuk tugas tanpa rencana terukur, agen membandingkan hasil aktual dengan setiap kriteria yang diminta. Jika masih diperlukan keputusan untuk mengulang atau melengkapi cek dalam rencana, agen menyertakan `qa_recheck_task_id` pada `request_decision`. Claudia memakai ID tugas terkait dan worker memakai ID tugas sendiri. Untuk keputusan lain, termasuk pilihan desain atau perluasan cakupan, abaikan kolom itu.

- Jika [bukti rencana sudah lengkap](verifikasi-tugas.md#kapan-agen-langsung-melanjutkan), Ork mengembalikan `status=not_required` beserta `task_id`. Agen melanjutkan pekerjaan. Ork tidak membuat percakapan, mencatat jawaban atas namamu atau mengubah status tugas.
- Jika bukti belum lengkap, permintaan yang dikirim tetap masuk ke Inbox dengan `status=open`. Pertanyaan Claudia tetap bersifat global. `ork inbox` menampilkan `qa_recheck_task_id` untuk membedakan pertanyaan yang sama tentang tugas berbeda. Mengirim ulang pertanyaan terbuka untuk tugas yang sama tetap mengembalikan ID percakapan semula.

Jika Claudia mengajukan pertanyaan serupa untuk dua tugas, cari ID tugas di **Inbox** atau **Kanban**. Cocokkan **Cek ulang QA · ID_TUGAS** pada kartu pertanyaan Claudia, daftar pesan dan isi percakapan sebelum mengonfirmasi. Pertanyaan Claudia tetap terlihat saat kamu memilih proyek lain. Setelah kamu mengubah pencarian atau memilih proyek di Inbox, pembaruan mengikuti percakapan yang terlihat. Jika agen atau pengguna menjawab percakapan yang tersembunyi oleh filter, Inbox tetap menampilkan hasil pencarianmu.

### Bertanya dan memutuskan dari terminal kontrol

Baca `ork inbox`. Gunakan `id` dan `revision` dari pertanyaan berstatus `open`. Setiap pesan dan keputusan menaikkan revisi percakapan. Ganti ID dan nomor revisi berikut dengan nilai terbaru.

```sh
ork ask ID_KEPUTUSAN 1 -- 'Bagaimana Rani memulihkan kata sandinya?'
ork inbox
```

Setelah pengguna bertanya, `phase` menjadi `waiting_agent`. Agen asal membaca `decision_thread(decision_id)` dan menulis `reply_decision(decision_id, revision, message)`. Setelah balasan tersimpan, `phase` menjadi `discussing`. Kedua pesan terlihat berurutan dalam `messages`. Kamu bisa bertanya lagi. Jika sudah yakin, pilih **satu** dari kedua perintah berikut. Contoh ini memakai revisi 3 setelah satu pertanyaan dan satu balasan.

- `ork answer ID_KEPUTUSAN 3 2` mengonfirmasi pilihan dengan `options[].id` bernilai `"2"`. Kolom `answer` menyimpan ID opsi itu.
- `ork answer ID_KEPUTUSAN 3 --text='Tunda akun tanpa email dan buat daftar tindak lanjut.'` menyimpan jawaban sendiri di `custom_answer`.

Pesan diskusi dan jawaban sendiri dibatasi 2.000 karakter. Jangan memasukkan rahasia. Jawaban pada revisi yang sudah berubah ditolak. Jika kamu memutuskan saat masih menunggu balasan, Ork membatalkan pengiriman pertanyaan yang tertunda dan menolak balasan yang terlambat.

### Setelah konfirmasi

- **Worker** tetap berada di `needs_decision` selama diskusi. Saat kamu mengonfirmasi, Ork mencatat label pilihan atau jawaban sendiri dalam revisi baru instruksi, menandai keputusan `forwarded` dan mengantrekan `follow_up` ke sesi asal dalam satu transaksi. Worker membaca `assignment` dan memanggil `ack` untuk revisi baru. Tugas yang sama kembali ke `running` di folder semula. Alat `follow_up` milik Claudia masih tersedia untuk memulihkan jawaban worker lama yang berhenti di `answered`.
- **Claudia** menerima event `decision_confirm` untuk pertanyaannya sendiri. Ia membaca `decision_thread`, memanggil `ack_decision(decision_id, revision)` pada keputusan `answered`, lalu menjalankan langkah yang disepakati. Status menjadi `forwarded`. Event diskusi dan konfirmasi tidak bisa diselesaikan dengan `ack_event`.
- **Riwayat** menampilkan `phase=decided` selama menunggu tanda terima dan `phase=resumed` setelah agen mengakui keputusan. Periksa hasil pekerjaan di Board. `ork inbox` menampilkan semua pertanyaan terbuka dan hingga 200 percakapan tertutup terbaru. Riwayat yang lebih lama tetap tersimpan di basis data lokal.

Konfirmasi berlaku untuk pekerjaan dalam cakupan yang sudah diberikan. Untuk permintaan perubahan Git, Claudia [membuka PR atau MR](pengiriman-git.md) setelah review akhir tanpa konfirmasi tambahan di Inbox. Izin Codex, tes gabungan dan penerapan ke sumber tetap mengikuti jalurnya masing-masing. Lihat [pemulihan pengiriman](recovery.md#pesan-dan-pembatalan) bila agen belum menerima pesan.

### Keputusan untuk laporan terhambat

Jika perlu keputusanmu untuk [melanjutkan worker](recovery.md#pemulihan-worker-oleh-claudia), Claudia menambahkan `blocked_report_id` dan `resume_options` pada `request_decision`. Misalnya, untuk laporan `riwayat-01` dengan pilihan pertama menguji dua kondisi dan pilihan kedua menunda, gunakan `"blocked_report_id": "riwayat-01", "resume_options": ["1"]`. Setiap opsi menjelaskan tindakan dan hasil yang harus dibuktikan. Ork menampilkan **Lanjut otomatis** atau **Tetap terhambat** di awal penjelasan. Pertanyaan ini terpisah dari `qa_recheck_task_id`.

- **Konfirmasi & lanjutkan** menyimpan jawaban lebih dulu. Untuk opsi lanjut, Ork langsung mengirim label dan penjelasan yang dipilih ke sesi yang terikat laporan. Jawaban tetap tersimpan jika worker belum siap. Saat menerima `decision_confirm`, Claudia membaca `decision_thread` dan memanggil `ack_decision` pada revisi terbaru. Panggilan ini mencoba kembali pemulihan yang tertunda atau mengembalikan tanda terima yang sudah ada.
- Untuk **Jawaban sendiri**, Claudia mengisi `custom_action` pada `ack_decision`. Nilai `resume` meneruskan jawaban dalam batas semula. Nilai `hold` mempertahankan laporan, misalnya bila kamu menolak atau menunda. **Tanya lagi** hanya membuka diskusi.
- Pada keputusan terkait laporan, `recovery_state` membedakan arahan tercatat (`queued`), pengakuan worker (`acked`) dan tugas yang tetap terhambat (`held`). Periksa juga Linimasa dan laporan baru. Keputusan ini tidak memperluas akses atau meluluskan tes gabungan.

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
