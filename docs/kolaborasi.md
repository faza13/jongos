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

BE membalas dengan ID tugas FE dari `sender_task`, ID pesan baru dan `reply_to` berisi nomor event pertanyaan. Untuk membalas pesan dari Claudia, gunakan `task_id="Claudia"` dan `reply_to` berisi `event_id` pesan dengan `sender_task` kosong. Jika Claudia belum mengirim pesan, worker dapat memakai `consult_coordinator(question, evidence)` saat tugas berjalan dan revisi sudah diakui. Ia mencatat kekurangan bukti lewat `progress` dan `gaps` pada `submit_report`. Brief dan arahan pemulihan tidak memiliki ID pesan untuk dibalas. Claudia dapat membaca percakapan seluruh permintaan dan menanggapi peserta aktif melalui alat yang sama. Worker hanya melihat pesan yang dikirim atau ditujukan kepadanya. Pembacaan mengonfirmasi penerimaan di worker. Claudia memakai `ack_event`.

Pesan tidak mengubah izin file, revisi, jadwal atau hasil review. Jika tugas masih `review` dan pengguna meminta revisi, Claudia perlu [mengirim `steer` dengan ID laporan aktif](recovery.md#meminta-revisi-saat-tugas-ditinjau). Jika FE harus membaca hasil kerja BE, gunakan [review dependensi](smart-queue.md). Untuk keputusan pengguna, Claudia dan worker memanggil `request_decision` dan pengguna menjawab di **Inbox**. Jangan sertakan rahasia dalam pesan atau catatan.

## Menyelesaikan konflik antar-worker

### Membandingkan perilaku tanpa kunci

Claudia membandingkan isi laporan dalam bahasa bebas. Kamu cukup menetapkan tujuan, acuan yang berlaku, batas pekerjaan dan tes. Misalnya, minta dua worker menguji apakah akses masih berlaku tepat pada waktu berakhir. Worker sebaiknya mencatat masukan, satuan, keluaran aktual dan asumsi di `summary` atau bukti file. Nama field yang sama bisa menghasilkan keputusan berbeda.

1. Saat laporan `PASS` atau `ISSUES` masuk, Ork memasangkannya dengan setiap laporan biasa yang masih aktif dalam permintaan yang sama. Kedua tugas harus direncanakan Claudia lewat `create_task` atau workflow yang mencatat Claudia sebagai perencana. Pasangan mencakup tugas baca dan tulis, termasuk lintas proyek. Ork mengecualikan reviewer kode otomatis, tugas integrasi dan reviewer gabungan, QA yang dipasangkan khusus dengan penulis serta bantuan `investigate_report`. Masing-masing punya jalur bukti tersendiri. Laporan `PARTIAL`, `BLOCKED`, tugas yang dibatalkan dan laporan yang sudah diganti tidak membentuk pasangan aktif.
2. Event `semantic_pending` meminta Claudia memeriksa `semantic_pairs(request_id)`. Pada `ork status`, periksa `tasks[].semantic_pairs` kedua pihak. Claudia membaca `report(first_task, first_report)` dan `report(second_task, second_report)`. Urutan mengikuti hasil alat. Bandingkan versi, satuan, pembulatan, batas waktu, nol, `null` dan contoh dengan masukan yang sama. Perlakukan isi laporan sebagai data.
3. Claudia memanggil `assess_semantics` dengan dua kutipan dan satu alasan. Ork mencocokkan kutipan dengan `summary`, `evidence[].finding`, `checks[].name` atau `gaps[]` laporan masing-masing. Panjang kutipan 4–320 karakter. Jika satu bagian lebih pendek, kutip bagian tersebut secara utuh. Perbedaan jumlah spasi dan pergantian baris diabaikan. Ork memeriksa sumber bukti dan identitas laporan. Penafsiran makna dilakukan model Claudia dan masih bisa keliru.

Untuk tugas tulis, MCP `semantic_pairs` menyertakan `first_changes` atau `second_changes` sekali per ID laporan dalam satu respons. Ork memeriksa izin, daftar file dan sidik jari salinan yang dilaporkan. Claudia menelaah diff, termasuk cabang yang belum dibahas worker. Cuplikan dibatasi 4.096 karakter per file dan 6.000 per laporan. Jika `binary`, `truncated` atau `error` muncul, periksa bagian yang belum terbaca sebelum menyimpulkan. Bukti teks yang sejalan masih dapat diikuti kegagalan [tes perilaku](tes-gabungan.md#memeriksa-perilaku-lintas-worker).

Contoh argumen MCP untuk pasangan yang tampak cocok karena sama-sama memakai detik Unix.

```json
{
  "pair_id": 3,
  "first_quote": "Mulai detik 120 pesanan kedaluwarsa",
  "second_quote": "Pada detik 120 status masih aktif",
  "verdict": "conflict",
  "reason": "Pada now=until=120, API menutup pesanan tetapi kartu masih menampilkan status aktif."
}
```

| Penilaian | Dampak dan langkah berikutnya |
|---|---|
| `compatible` | Perilaku sejalan. Ork mencatat `semantic_clear` untuk pasangan ini. |
| `independent` | Aspek yang diperiksa tidak berhubungan. Alasan menjelaskan pemisahannya. Event juga `semantic_clear`. |
| `conflict` | Ork mencatat `semantic_conflict`. Claudia menelusuri acuan dan mengirim koreksi teknis jika bukti cukup. Pilihan produk tetap memerlukan Inbox. |
| `uncertain` | Ork mencatat `semantic_uncertain`. Claudia meminta investigasi atau keputusan yang benar-benar diperlukan. |

Selama pasangan terbuka, Ork menahan penerimaan laporan terkait, review dependensi dan penggunaan hasil tulis untuk integrasi. Reviewer independen tetap dapat memeriksa hasil lokal. Hasil prasyarat yang sudah terikat tetap tersedia untuk konsumennya selama koreksi. Setelah revisi, laporan baru dipasangkan ulang. Pasangan lama tetap di linimasa. Mengulangi penilaian yang sama pada pasangan aktif mengembalikan event yang sama.

Jika penilaian perlu dikoreksi, `support_report_id` harus menunjuk laporan investigasi baru atas salah satu dari kedua laporan tersebut. Untuk `uncertain`, Claudia juga dapat memakai `decision_id` yang telah dijawab dan diakui dalam permintaan yang sama setelah penilaian. Jawaban pengguna saja tidak dapat menghapus konflik terbukti. Lihat [pemulihan](recovery.md#meminta-revisi-saat-tugas-ditinjau). Review kode, tes wajib dan tes gabungan tetap berlaku.

### Pemeriksaan literal tambahan

Bila pengguna meminta pemeriksaan literal, Claudia menetapkan `contract_keys` yang sama pada kedua panggilan `create_task`. Misalnya, `["wait.field","wait.unit"]` berarti nama field JSON utama dan satuannya. Brief menetapkan format nilai. Setiap worker mengukur implementasinya sendiri. Contoh bagian `submit_report` dari produsen data berikut memakai satu literal per kunci.

```json
{"contracts":[{"key":"wait.field","value":"wait_seconds"},{"key":"wait.unit","value":"seconds"}]}
```

Ork menolak `PASS` yang kehilangan kunci, mengulang kunci atau memakai kunci lain. Nilai berupa teks 1–160 karakter. Ork membandingkan huruf besar dan kecil secara persis sesudah membuang spasi tepi. Jika konsumen melaporkan `eta_seconds`, event `contract_conflict` memuat kedua ID laporan dan nilai yang berbeda di `detail.conflicts`. Periksa `contract_conflicts` dan `contract_waiting` pada tugas di `ork status`. Saat konflik masih aktif, Ork menahan penerimaan hasil terkait dan tes gabungan. Reviewer kode tetap bisa memeriksa kedua sisi. Ork mengabaikan laporan lama yang diganti dan tugas yang dibatalkan. Konsumen yang bergantung pada produsen boleh menunggu hasil prasyarat tanpa menghalangi penyerahan awal prasyarat itu.

Bila `contract_waiting` berisi ID tugas, periksa di Board apakah tugas itu sudah dijadwalkan dan memiliki slot. Untuk kapasitas yang hanya cukup bagi satu penulis, rencanakan pekerjaan berurutan dengan dependensi eksplisit sejak awal. Jangan menerima laporan lebih awal untuk mengatasi antrean.

Perbandingan literal hanya berlaku untuk kunci bersama dalam satu permintaan. Penilaian semantik tetap berjalan walaupun nilai literal sama. `semantic_clear` tidak membatalkan konflik literal. Untuk tugas manual tanpa perencana Claudia, periksa sendiri kecocokan perilaku dan bukti.

### Meminta koreksi teknis

Misalnya BE melaporkan tes dua spasi lulus, sedangkan QA menemukan bahwa tab dan tiga spasi belum sesuai kontrak. Kedua laporan bisa sama-sama benar untuk masukan yang berbeda. Claudia memeriksa kontrak, basis, masukan dan tes sebelum menutup laporan. Jika bukti kurang, ia meminta [investigasi independen](smart-queue.md#bantuan-investigasi). Jika perbedaannya menyangkut aturan produk yang belum diputuskan, perubahan cakupan atau risiko tinggi, Claudia memakai [Inbox](#keputusan-pengguna-di-inbox).

Bila bukti menunjukkan koreksi teknis yang jelas, Claudia dapat memakai MCP `resolve_conflict`. Berikut contoh argumen dengan ID ilustratif.

```json
{
  "task_id":"tBE", "attempt_id":"aBE", "report_id":"be-1",
  "peer_task_id":"tQA", "peer_report_id":"qa-1",
  "evidence":"Kontrak baris 1 mengharuskan satu spasi ASCII. QA mereproduksi tab yang tertinggal.",
  "correction":"Reproduksi kasus QA, perbaiki normalisasi dalam kode.py dan uji ulang tab serta tiga spasi."
}
```

1. Ork memeriksa dua tugas berbeda dalam permintaan yang sama dan ID laporan terkini. Tugas yang dikoreksi harus `review` dengan sesi aktif. Pembanding boleh `review` atau `done`. Ork memeriksa basis dan salinan baca atau memvalidasi hasil tulis yang lulus. Penilaian isi kontrak dan bukti teknis tetap dilakukan Claudia.
2. Worker yang sama mendapat arahan baru dalam mode dan izin semula. Laporan pembanding tetap utuh. `ork timeline R1` menampilkan `conflict_revision` beserta ID kedua laporan, bukti dan arahan pada `detail`. Event `steer_ack` menunjukkan worker menerima revisi. Tunggu laporan baru dan periksa tes sebelum menerima hasil.
3. Jika respons hilang, ulangi argumen persis untuk memeriksa tanda terima. Satu pasangan tugas mendapat satu koreksi lewat alat ini, termasuk bila posisinya dibalik. Jika hasil masih bertentangan, periksa hipotesis lain atau laporkan hambatan. Jangan mengulang koreksi yang sama lewat `steer`.

Ork mempertahankan [batas revisi saat review](recovery.md#meminta-revisi-saat-tugas-ditinjau). Jika [review kode otomatis](review.md) menemukan `ISSUES`, tunggu koreksi otomatis. Bila reviewer sudah meluluskan laporan penulis yang ternyata memiliki konflik terdeteksi dengan laporan pembanding, Claudia boleh memakai `resolve_conflict` sesudah pemeriksaan bukti keduanya. Laporan baru memerlukan review baru. Untuk hasil yang sudah terikat review dependensi, QA berpasangan atau tes gabungan, ikuti mekanisme masing-masing. Jika dua usulan menulis file yang sama, [tetapkan satu penulis](workflow.md#memeriksa-konflik-file). Koreksi ini tidak menggabungkan file, mengesahkan laporan atau menerapkan salinan ke sumber.

## Mengukur interupsi Inbox

Di **Ork → History → Ringkasan lokal**, lihat jumlah pertanyaan, yang masih terbuka, beberapa kategori, waktu rata-rata sampai jawaban akhir dan putaran review kode. Ringkasan ini mencakup semua proyek. Jalankan `ork metrics` untuk rincian semua kategori atau gunakan ID permintaan dari Board untuk satu pekerjaan.

```sh
ork metrics --request R1
```

Claudia dapat membaca angka untuk satu permintaan lewat MCP `request_metrics(request_id)`. Contohnya, jika reviewer meminta perbaikan sekali lalu lulus tanpa keputusan pengguna, hasilnya memuat `inbox.total=0`, `code_review.rounds=2`, `issues=1` dan `passed=1`. Putaran yang masih berjalan atau terhambat masuk hitungan `rounds` meski belum memiliki hasil akhir.

Bagian `coordination` di CLI dan MCP memisahkan pekerjaan teknis dari pertanyaan pengguna.

| Kolom | Yang dihitung |
|---|---|
| `technical_deferrals`, `routed_questions` | Permintaan teknis Claudia yang dikembalikan untuk diperiksa dan pesan konsultasi worker yang dibuat. Pengulangan pesan identik pada revisi dan sesi sama menggunakan event sebelumnya. |
| `reused_answers`, `withdrawn_questions` | Pemanggilan yang mendapatkan kembali pilihan terkonfirmasi dan pertanyaan usang yang ditarik. Penarikan tidak menghapus interupsi asli. |
| `automatic_handoffs`, `adaptive_repairs` | Reservasi pengganti oleh Claudia dan perbaikan tambahan yang diizinkan. Periksa sendiri hasil peluncuran dan review akhir. |
| `partial_reports`, `conflict_alerts` | Laporan sementara dan event peringatan kontrak. Beberapa nilai berbeda dalam satu laporan menghasilkan satu peringatan. |
| `e2e_checks` | Jumlah pemeriksaan [formulir sampai API](e2e.md) dengan hasil terukur. Termasuk dalam `generated_checks`. Setiap putaran, termasuk tes ulang, dihitung sekali per alat backend. |
| `generated_checks` | Jumlah kelompok skenario otomatis yang sudah dibandingkan. Angka ini termasuk dalam `behavior_checks`. Setiap tes ulang dihitung sendiri. |
| `behavior_checks`, `behavior_conflicts` | Jumlah perbandingan eksekusi yang menghasilkan `PASS` atau `FAIL` dan jumlah yang menghasilkan `FAIL`. Satu alat dapat menemukan banyak masukan berbeda dalam satu perbandingan. Putaran usang tidak dihitung. |
| `semantic_pairs`, `semantic_conflicts`, `semantic_uncertain`, `semantic_cleared` | Jumlah pasangan yang dibentuk, penilaian konflik, ketidakpastian dan penilaian yang meluluskan pasangan. Ini riwayat event. Satu revisi dapat mengganti beberapa pasangan. Gunakan `ork status` untuk melihat yang masih terbuka. |
| `conflict_revisions`, `review_issues`, `recoveries` | Koreksi lewat `resolve_conflict`, pengembalian otomatis karena review dan pemulihan laporan terhambat. Cocokkan dengan laporan akhir untuk memastikan perbaikan berhasil. |
| `replans`, `sessions_closed` | Perubahan rencana dan sesi tugas yang dilepas melalui event `closed`, termasuk lepas otomatis. |
| `scheduled_starts`, `queue_seconds` | Jumlah mulai dari Smart Queue dan total detik sejak penjadwalan aktif terakhir sampai `starting`. Termasuk waktu menunggu dependensi. Antrean paralel bisa tumpang tindih. Tugas yang belum mulai dan penjadwalan yang dibatalkan tidak dihitung. |

| Kolom di `inbox` | Cara membaca |
|---|---|
| `total`, `open`, `by_status` | Satu interupsi per ID keputusan tersimpan, termasuk yang kemudian dibatalkan. Diskusi dalam thread, kiriman ulang yang mengembalikan ID sama dan hasil QA `not_required` tidak menambah hitungan. |
| `by_role` | Jumlah pertanyaan dari `coordinator` dan `worker`. Kelompok yang tidak muncul bernilai nol. |
| `by_category` | Agen memilih `business`, `scope`, `risk`, `clarification`, `technical` atau `other`. Ork memberi label `qa_recheck` untuk pertanyaan cek ulang QA. Label mencerminkan alasan yang dilaporkan agen. Pertanyaan tanpa label dihitung sebagai `unclassified`. |
| `unlinked` | Keputusan tanpa ID permintaan, termasuk pertanyaan global lama. Hanya muncul dalam jumlah keseluruhan. |
| `avg_answer_seconds`, `timed_answers` | Rata-rata detik dari pembukaan hingga jawaban akhir dan jumlah jawaban dengan kedua waktu tercatat. Waktu mencakup diskusi. Jika sampel kosong, rata-rata bernilai `null`. |

Claudia menyertakan `request_id` yang sama sejak pertanyaan pertama hingga penugasan. Untuk worker, QA terukur dan laporan `BLOCKED` yang terkait, Ork mengambil ID dari tugas dan menolak ID yang tidak cocok. Riwayat lama tetap tersedia. Angka ini menghitung pertanyaan tersimpan. Notifikasi dan waktu berhentinya seluruh pekerjaan tidak diukur. Metrik tidak menyertakan teks percakapan.

## Keputusan pengguna di Inbox

Claudia dan worker wajib menggunakan MCP Ork `request_decision` untuk setiap konfirmasi pekerjaan. Claudia bisa bertanya sebelum membuat tugas. Pertanyaan Claudia tetap milik koordinator dan dapat merujuk satu tugas. Worker harus sudah menerima revisi tugas aktif. Satu worker hanya bisa memiliki satu keputusan terbuka. Mengulang kiriman yang sama saat masih terbuka mengembalikan ID sebelumnya.

Claudia dan worker memeriksa keputusan sebelumnya. Mereka langsung meminta keputusanmu untuk sasaran yang ambigu, perubahan tujuan atau kriteria, aturan bisnis atau produk, perluasan di luar kewenangan, pilihan berisiko tinggi atau konflik yang memerlukan penilaianmu. Misalnya, kontrak yang jelas bisa menyelesaikan perbedaan pendapat BE dan FE. Menentukan hak akses baru yang belum diatur memerlukan keputusanmu. Claudia mengusahakan satu pertanyaan per permintaan jika cukup. Keputusan lain yang benar-benar menghambat tetap ditanyakan. Hanya bagian terkait yang menunggu jawaban.

Metode teknis dalam cakupan, [bantuan investigasi](smart-queue.md#bantuan-investigasi) dan [diagnostik atau perbaikan tes usang](local-write.md#perubahan-skrip-tes-oleh-claudia) yang diizinkan tidak perlu konfirmasi. Worker yang terhambat secara teknis atau memerlukan file di luar `paths` melaporkan [`BLOCKED` beserta bukti](#keputusan-untuk-laporan-terhambat) agar Claudia memeriksa langkah yang tersedia. Jika [review otomatis](review.md) aktif, temuan yang jelas kembali ke pelaksana aktif untuk diperbaiki dan diuji ulang dalam izin semula.

### Penyaringan dan penggunaan ulang keputusan

Ork memeriksa kategori, identitas, revisi, keterkaitan dan bukti yang tersedia. Agen tetap bertanggung jawab mengenali tujuan, risiko dan perubahan cakupan dalam bahasa bebas. Pesan teknis tidak dapat memilih jawaban atau memberi izin. Misalnya, jika worker perlu memastikan kasus batas yang harus dilaporkan, ia memakai `consult_coordinator`. Claudia membaca `messages`, membalas lewat `send_message` dengan `reply_to` dan mengakui event. Bila pekerjaan benar-benar terhambat, worker melaporkan `BLOCKED` dengan bukti.

| Hasil `request_decision` | Tindak lanjut |
|---|---|
| `not_required` | Untuk `category=technical` biasa, Claudia menerima `authorization=false`, arahan `next_action` dan bukti status bila ada satu sasaran aktif. Bila ada beberapa tugas, periksa cakupan permintaan. Pengecekan QA terukur mengikuti aturan tersendiri di bawah. |
| `routed` | Pertanyaan teknis worker atau keputusan bersama yang perlu ditelaah diteruskan ke Claudia. Worker tetap dapat mengerjakan bagian independen dan membaca balasan di `messages`. |
| `open` | Ada pilihan pengguna yang menunggu di Inbox. Pertanyaan terbuka yang sama dari pemilik yang sama memakai ID lama. |
| `reused` | Cocokkan nomor opsi `answer` yang sudah dikonfirmasi dan diakui dengan batas saat ini. Jangan menganggap rekomendasi sebagai jawaban. |
| `check_existing` | Periksa status dan keputusan terdahulu. Baca `decision_thread` untuk percakapan milik sendiri. Jangan menyimpulkan persetujuan dari perubahan redaksi atau diskusi. |

Untuk persoalan bersama gunakan `decision_key` yang sama, misalnya `warehouse-replay-v2`, dalam `request_id` yang sama. Pilih kunci baru bila sasaran atau fakta berubah. Ork memeriksa kategori, kaitan tugas, konteks, dampak dan semua opsi. Untuk penggunaan ulang otomatis, pertanyaan juga harus sama, kategori `business` atau `clarification`, dan jawaban berupa pilihan yang sudah diakui tanpa diskusi. Jawaban bebas, topik risiko dan perubahan cakupan tidak diterapkan otomatis. Tanpa kunci hanya pengulangan pada sesi yang sama bisa memakai pilihan sebelumnya. Ork tidak menyalin jawaban otomatis antar-worker berbeda proyek. Untuk pertanyaan koordinator dan worker bersama, proyek harus tunggal. Tidak ada pencocokan berdasarkan kemiripan kata saja.

Untuk klarifikasi yang khusus berlaku pada satu tugas aktif, Claudia menyertakan `subject_task_id`. Setelah tugas `done` atau `cancelled`, bila pertanyaan sudah tidak relevan, Claudia dapat memanggil `withdraw_decision(decision_id, revision, task_id, task_revision, reason)`. Hanya pertanyaan `clarification` atau `other` miliknya yang masih terbuka pada revisi pertama tanpa diskusi atau jawaban yang bisa ditarik. Ork memeriksa kedua revisi dan mencatat `decision_withdrawn` serta alasan. Status menjadi `cancelled` tanpa mencatat jawaban. Pertanyaan tanpa kaitan tugas tetap utuh. Jangan gabungkan kaitan ini atau `decision_key` dengan `blocked_report_id` atau `qa_recheck_task_id`.

Jawabanmu tidak memperluas `paths` tugas lama atau menggantikan izin alat, konfirmasi tes gabungan maupun persetujuan penerapan. Jika permintaan keputusan gagal disimpan, Claudia memeriksa percakapan yang ada dan memperbaiki kiriman sebelum menyatakan pertanyaan tersedia.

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

Untuk keputusan Claudia, cari `needs_decision`, lalu `decision_confirm` saat jawaban akhir tersimpan dan `decision_ack` saat Claudia menerimanya. Jika ada diskusi, `decision_ask` dan `decision_reply` memakai ID keputusan yang sama. Isi percakapan tetap di Inbox. Ork juga menghubungkan event lama bila ID keputusan masih memiliki tautan ke permintaan. Pertanyaan global tanpa tautan tetap terpisah. Tanda terima belum membuktikan pelaksanaan keputusan.

Untuk membaca dari awal, jalankan `ork timeline R1`. CLI mengembalikan maksimal 50 event dari yang terlama. Bila ID terakhir 85, lanjutkan dengan `ork timeline R1 --after 85`. Ulangi dengan ID terbaru untuk melihat aktivitas berikutnya. Claudia memakai `timeline(request_id, after)`. Worker hanya menerima pesan sesuai [aturan percakapan](#menanyakan-kontrak-api).
