# Menguji beberapa hasil dan memperbaiki kegagalan

[Indeks](README.md) · [Workflow](workflow.md) · [Perubahan lokal](local-write.md)

Setiap penulis perlu meluluskan [cek wajib tugasnya](verifikasi-tugas.md) sebelum menyerahkan laporan lulus. Untuk membandingkan dua eksekusi gabungan yang mencakup tugas yang sama, gunakan `ork verify status TASK --compare RUN_A RUN_B`. Untuk perubahan Git, lihat [kapan Claudia membuka PR](#dari-tes-gabungan-ke-pr). Untuk permintaan dengan satu tugas tulis, lihat [izin perbaikan satu tugas](verifikasi-tugas.md#mengizinkan-perbaikan-satu-tugas).

## Menjalankan tes

### Agen pelaksana tes gabungan

Setelah [izin tes gabungan](katalog-proyek.md#izin-tes-gabungan) tersimpan sekali untuk setiap proyek, Claudia menugaskan satu agen baca `INTEGRATION` untuk seluruh permintaan per putaran. Sediakan satu slot worker. Agen ini memakai pengaturan model pelaksana dan bekerja terpisah dari reviewer. Biarkan Claudia aktif dengan [versi MCP terbaru](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan). Alur berlaku juga untuk permintaan yang sudah menunggu laporan ketika izin diberikan.

1. Ork menunggu sedikitnya dua tugas tulis yang tidak dibatalkan dalam permintaan yang sama. Semua harus berstatus **Ditinjau**. Laporan, cek wajib, review dependensi dan reviewer independen yang diwajibkan harus lulus. Tugas baca tidak menambah jumlah penulis.
2. Claudia memanggil `run_integration(request_id)` atau MCP koordinator yang terverifikasi memeriksa antrean saat siaga. Saat `QUEUED`, Claudia bisa melanjutkan pekerjaan lain. Panggilan ulang memakai tugas yang sama. Agen menerima `assignment.integration_runner`, mengakui revisi lewat `ack`, lalu memanggil `execute_integration()` tanpa argumen. Ork menggabungkan salinan sementara dan menjalankan satu perintah katalog per alias, sesuai urutan nama alias. Tiga penulis pada satu alias menjalankan satu perintah. Agen tidak dapat memilih perintah atau memasukkan hasil lulus sendiri.
3. Jika hasilnya `FAIL`, Claudia memeriksa bukti. Jika bukti kurang, Claudia [meminta bantuan worker lain](smart-queue.md#bantuan-investigasi). Bila tindakan sudah jelas, Claudia [menjadwalkan perbaikan dan tes ulang](#mengizinkan-perbaikan-terbatas). Ork menyediakan dua putaran awal. Saat jatah habis, Claudia dapat [menambah satu putaran](#jika-jatah-otomatis-habis) berdasarkan diagnosis. Hasil usang atau lingkungan bermasalah menghentikan percobaan ulang. Pilihan di luar kewenangan Claudia masuk ke Inbox.
4. Untuk perubahan Git yang lulus seluruh tes katalog, Claudia melanjutkan ke review akhir setelah [reviewer yang aktif](#konfirmasi-otomatis-dengan-reviewer) lulus. Untuk folder biasa tanpa delegasi atau rencana manual, klik **Board → Tes gabungan siap dikonfirmasi**. Periksa salinan, tugas, revisi, perintah dan keluaran. Klik **Konfirmasi hasil ini** sekali untuk seluruh permintaan. Ork memeriksa ulang laporan, isi salinan, sumber dan revisi katalog. Claudia menerima konfirmasi untuk menyelesaikan review. Penerapan perubahan ke sumber tetap terpisah.

Buka **Board → Detail tugas → Tes gabungan** atau jalankan `ork integration status R1`. Ganti `R1` dengan ID permintaan. Selama **Agen tes gabungan dijadwalkan**, lihat `runner.task_id`, `runner.task_state` dan `runner.queue_error`. Putaran baru muncul di `runs` saat tes mulai. Selama menunggu tes ulang, putaran terakhir masih menunjukkan hasil sebelumnya.

Saat `RUNNING`, proses MCP agen menjalankan tes di latar belakang. Ork mencatat `runner_task_id`, `runner_attempt_id`, hasil serta laporan pelaksanaan. Tugas pelaksana `done` berarti proses selesai. Periksa `runs` untuk membedakan `PASS`, `FAIL`, `ERROR` atau `STALE`. Untuk `PASS` dengan delegasi, Ork langsung menjadwalkan reviewer tanpa membangunkan Claudia untuk hasil sementara. Claudia menerima laporan reviewer untuk penilaian akhir. Kegagalan dan hambatan dikirim ke Claudia agar ia memutuskan tindak lanjut.

**Lihat hasil otomatis** menyegarkan hasil. Jika muncul **Tes gabungan belum diatur**, periksa proyek yang disebutkan dan izin katalognya. Draf, laporan dan instruksi agen tidak memberikan izin eksekusi. Jika tidak ada hasil, periksa juga apakah Claudia aktif dan seluruh reviewer selesai.

Untuk memeriksa dari terminal kontrol, gunakan `ork integration status R1`. Jika agen belum dijadwalkan, `ork integration auto R1` menjalankan tes langsung di terminal dengan izin katalog yang sama. Tunggu agen yang sudah dijadwalkan agar tidak memulai tes ganda. Panggilan berulang mengembalikan putaran terakhir atau menguji ulang perbaikan yang siap. Panggilan itu tidak mengganti putaran manual atau menambah jatah. Hasil katalog mengikuti aturan konfirmasi yang sama dengan hasil agen.

### Dari formulir sampai respons API

Bila alat backend memiliki [konfigurasi `e2e`](e2e.md), Ork menjalankan server lokal yang disetujui serta browser pada salinan sementara kedua alias. Lihat `runs[].e2e` melalui `ork integration status R1`. Hasil ini wajib lulus bersama perintah per proyek dan pemeriksaan lain. Kontrak, masukan, aturan serta jalur target tetap terikat saat tes ulang biasa. Gunakan `examples[].kind` untuk membedakan masalah payload, respons, aturan bisnis dan tampilan. Bila API dan layar sama-sama salah, periksa rumus yang sudah disetujui.

Pada [alur beberapa halaman](e2e.md#menguji-beberapa-halaman), setiap masukan harus menuntaskan seluruh langkah. `examples[].step` menunjukkan lokasi pertama yang gagal. Sesudah konfirmasi perbaikan, Ork [menyimpan dan mengulang masukan bermasalah](e2e.md#menyimpan-dan-mengulang-regresi) dalam integrasi otomatis yang sesuai. Periksa `regressions` dan `failed_indexes` pada alias backend.

### Skenario otomatis lintas bahasa

Jika dua penulis mengubah perhitungan yang harus sama, Ork bisa menguji fungsi itu pada masukan yang sama lewat [perintah penemuan tes yang disetujui](katalog-proyek.md#penemuan-tes-lintas-bahasa). Setiap proyek boleh memakai bahasa dan runner berbeda. Perintah, batas waktu dan izin tulis tetap sama. Tidak perlu `behavior`, `contract_keys`, skrip pembanding atau daftar kasus khusus. Alat dengan `behavior` eksplisit mengikuti masukan operator. Rencana CLI manual `ork integration run` tidak mengaktifkan generator.

**Mencocokkan lewat API.** Misalnya, backend Python menghitung ongkir dengan `quote_shipping(parcel: Parcel) -> Quote`. Frontend TypeScript menyediakan `export function quoteShipping(parcel: Parcel): Quote`. Masing-masing proyek sudah memiliki `openapi.json` di akar proyek untuk `POST /shipping/quote` dengan `operationId` bernama `quoteShipping`. Jika berat 1–11.999 gram, zona `city` atau `outer` dan opsi `express` wajib, Ork dapat mencoba paket ekspres 5.999 gram di kedua zona meski tes lokal tidak punya satu pun contoh bersama.

- Ork membaca kontrak OpenAPI 3 yang tidak diubah worker. Rute, operasi dan skema masukan serta respons yang dikenali harus sama. Nama fungsi dicocokkan tanpa membedakan kapital dan garis bawah. Hanya POST dengan `application/json` pada `requestBody` dan respons `200` yang didukung. Skema boleh ditulis langsung atau memakai satu rujukan lokal `#/components/schemas/Nama`. Ork tidak mengunduh referensi.
- Masukan berupa objek datar dengan 1–6 properti wajib. Gunakan integer dengan `minimum` dan `maximum` dalam rentang ±1 miliar, boolean, atau string dengan `enum` berisi 1–24 nilai pendek. Masukan bertingkat dan properti opsional dilewati. Respons boleh berisi objek dan array bertingkat, termasuk referensi lokal pada `items`. Objek memerlukan 1–6 properti dan semuanya wajib. Ork memeriksa nama kolom secara tepat. Untuk array, `minItems` dan `maxItems` boleh diisi dalam 0–128, dengan bawaan 0 dan 128. Kedalaman maksimal lima langkah dari akar dan 64 simpul skema per masukan atau respons. Ork juga membandingkan tipe, rentang dan enum yang dikenali.
- Fungsi bisa menerima satu objek atau parameter posisi dengan nama sesuai properti. Ork menyesuaikan urutan argumen tiap fungsi. Ork memeriksa anotasi skalar, `dict` Python, `array` PHP dan kolom sederhana `TypedDict`, `interface` atau `type` lokal TypeScript bila tersedia. Analisis ini tidak menjalankan pemeriksa tipe proyek.

**Mencocokkan lewat contoh.** Tanpa operasi yang cocok, Ork mencari fungsi dengan nama dan urutan 1–6 parameter posisi yang sama. Nama fungsi boleh berbeda. Diperlukan dua contoh masukan dan hasil yang sama di semua target, dengan sedikitnya dua hasil berbeda antarkasus. Ork hanya membaca tes yang tidak diubah worker.

| Runner | Pola contoh yang dikenali |
|---|---|
| unittest | `test*.py` dengan `from modul import fungsi` dan `self.assertEqual(fungsi(...), nilai)` |
| pytest | `test_*.py` atau `*_test.py` dengan impor serupa dan `assert fungsi(...) == nilai` atau metode unittest |
| Node.js | `*.test.js`, `*.test.mjs` atau `*.test.ts` dengan impor bernama tunggal dari `./modul.js`, `.mjs` atau `.ts` dan `assert.equal(fungsi(...), nilai)` atau `assert.strictEqual` |
| PHPUnit | `tests/*Test.php` dengan satu `require_once dirname(__DIR__) . '/modul.php'` dan `$this->assertSame(nilai, fungsi(...))` |

Gunakan literal integer nonnegatif pendek, boolean atau string 1–32 karakter berupa huruf, angka, garis bawah atau tanda hubung. Tipe setiap parameter harus konsisten. Misalnya, dua paket menguji sewa 1 jam pada hari kerja dan 48 jam pada akhir pekan. Ork mencoba juga 23, 24 dan 25 jam dengan kedua opsi.

**Pelaksanaan dan bukti**

1. Target berupa fungsi publik sederhana di file yang diubah langsung di akar tiap proyek. Gunakan fungsi Python biasa, deklarasi `export function` JavaScript atau TypeScript, atau fungsi global PHP. Ork memeriksa hingga 32 berkas contoh per proyek dan membaca file hingga 128 KiB. Tiap kelompok memerlukan minimal dua tugas berbeda, maksimal 12 file dan satu fungsi yang cocok per file.
2. Ork mengambil hingga 24 contoh bersama atau batas dan pilihan dari kontrak. Untuk integer, Ork mencoba titik tengah, batas, ambang yang dikenali dalam kode dan nilai tetangga yang masih dalam rentang. Untuk boolean, kedua nilai dicoba. String memakai nilai yang sudah terlihat atau tercantum di enum. Maksimal 24 pilihan per parameter, empat kelompok per putaran dan 128 masukan per kelompok dalam 16 KiB. Jalur contoh dilewati jika tidak menghasilkan kasus baru.
3. Ork menambahkan satu modul sementara per proyek peserta, yaitu `test_ork_*.py`, `ork*.test.mjs` atau `tests/Ork*Test.php`. Setiap modul memanggil fungsi lokal untuk seluruh masukan. Ork memeriksa ringkasan suite, sidik jari modul dan file target, serta kelengkapan keluaran. Modul dan hasil mentah dibuang bersama salinan gabungan.
4. Buka `ork integration status R1` dan periksa `runs[].generated_scenarios`. Lihat `frameworks`, `parameters`, `functions`, `targets` dan `inputs`. Untuk jalur API, `seeds=0`, `contract` berisi operasi dan skema, serta `bindings` menjelaskan cara setiap fungsi menerima masukan. Untuk jalur contoh, `seeds` menghitung contoh awal. `cases` menghitung masukan yang dijalankan. `suite_size` menghitung tes runner, termasuk satu tes untuk seluruh kasus tambahan. Event `behavior_check` pada `ork timeline R1` memiliki `detail.generated=true`.

Semua tes proyek dapat lulus dan integrasi tetap `FAIL`. Baca `examples` dan `mismatches` seperti pada [perbandingan katalog](#memeriksa-perilaku-lintas-worker). `invalid_responses` menghitung keluaran yang melanggar skema per target, termasuk ketika semua fungsi sama-sama salah. Claudia memeriksa acuan produk sebelum memilih tahap untuk `heal_workflow`. Tes ulang biasa mempertahankan fungsi, parameter, pemetaan, kontrak, runner dan masukan awal. Bukti hilang atau rusak menahan konfirmasi.

**Batas cakupan.** Gunakan proyek tepercaya dan data uji. Analisis sintaks Python dan pola teks JS, TS serta PHP menyaring sejumlah efek samping tanpa menjamin kemurnian fungsi. Dekorator, metode kelas, banyak bentuk pemanggilan, parameter bawaan dan sintaks kompleks dapat menyebabkan fungsi dilewati. Kesetaraan dalam sampel tidak menjamin seluruh domain benar. Bila `generated_scenarios` tidak tersedia, periksa izin, pola tes, fungsi dan kontrak. Tes katalog biasa tetap berlaku. Gunakan `behavior` eksplisit untuk normalisasi khusus, runner lain atau kasus wajib yang ditentukan operator.

### Memeriksa perilaku lintas-worker

Pada tes gabungan otomatis dengan [`behavior` di katalog](katalog-proyek.md#menyiapkan-masukan-lintas-worker), Ork mencocokkan daftar target dengan file yang benar-benar berubah. Ketika sedikitnya dua tugas tulis berbeda menyumbang target, perintah menerima `ORK_BEHAVIOR_INPUTS` dan `ORK_BEHAVIOR_TARGETS` sebagai JSON. Variabel `ORK_INTEGRATION_ROOT` menunjuk folder sementara berisi semua alias. Konfigurasi eksplisit didahulukan pada alias tersebut. Proyek tanpa `behavior` tetap menjalankan tes biasa dan dapat mengikuti [pembuatan skenario otomatis](#skenario-otomatis-lintas-bahasa). Rencana CLI manual tidak mengaktifkan pemeriksaan ini.

Jalankan `ork integration status R1` dengan ID permintaan. Baca `runs[].checks[].behavior` pada putaran terbaru. `targets` menghubungkan file ke ID tugas. `files_sha256` mencatat sidik jari kode yang diperiksa. Ork memeriksa ulang isi target selama putaran dan mengikat hasil pada laporan, revisi katalog dan salinan gabungan. `outputs_sha256` merangkum seluruh keluaran yang dibandingkan.

| Status | Arti dan tindak lanjut |
|---|---|
| `PASS` | Semua target aktif memberi keluaran sama pada `cases` masukan. Kesamaan tidak membuktikan semua implementasi benar. Tes acuan dan review tetap diperlukan. |
| `FAIL` | `mismatches` menghitung masukan dengan keluaran berbeda. `examples` menyimpan paling banyak tiga contoh berisi `index` mulai dari nol, `input` dan `actual` tiap target. Satu selisih menggagalkan integrasi walaupun kode keluar 0. |
| `ERROR` | Bukti tidak tersedia atau tidak sah. Periksa `error`, status proses dan log. Kegagalan perintah biasa tetap mengikuti aturan tes gabungan. |
| `INACTIVE` | Kurang dari dua tugas berbeda menyumbang target. Hanya tes biasa yang dinilai. |

Objek JSON dibandingkan tanpa memperhitungkan urutan kunci. Urutan larik dan representasi nilai sesudah serialisasi JSON diperhitungkan. Misalnya `false`, `0`, `0.0` dan `"0"` berbeda. Bandingkan keluaran yang memang wajib sama.

Pada selisih teknis, Claudia membaca bukti dan spesifikasi yang berlaku, memilih `tasks[].stage` lalu memanggil `heal_workflow`. Tahap pengganti tetap dibatasi izin awal. Tes ulang memakai masukan dan izin yang sama. Target yang telah dibandingkan tidak boleh hilang pada tes ulang biasa. Perubahan katalog memerlukan [penyegaran izin](#saat-katalog-berubah). Bila acuan produk belum jelas, Claudia meminta keputusan melalui Inbox. Periksa event `behavior_check` dengan `ork timeline R1` dan [metrik](kolaborasi.md#mengukur-interupsi-inbox) lewat `ork metrics --request R1`.

### Dari tes gabungan ke PR

Untuk permintaan aktif dengan perubahan Git, biarkan Claudia berjalan. Tidak perlu klik **Konfirmasi hasil ini** setelah seluruh tes katalog lulus. Contohnya, jika dua penulis mengubah proyek `api` dalam permintaan `R1`, periksa hasilnya dengan perintah berikut.

```sh
ork integration status R1
ork timeline R1
ork delivery show R1 api
```

1. Putaran terbaru harus selesai dengan tepat satu cek `PASS` dan `exit_code=0` per proyek, termasuk folder biasa yang ikut diuji. Perintah dan batas waktu harus sesuai izin katalog. Ork memeriksa ulang revisi, laporan, basis dan isi salinan. Untuk `python -m unittest` dan `node --test` dengan ringkasan TAP atau spec, tes kosong atau dilewati menahan kelulusan. Untuk perintah lain, pastikan skrip mengembalikan kode bukan nol bila ada tes gagal atau dilewati.
2. Putaran yang lulus mencatat alias Git yang berubah di `git_projects`. Jika `required_reviewers=[]`, Ork langsung mencatat `confirmed=true`. Jika ada reviewer wajib, Claudia memeriksa seluruh laporan mereka dahulu. Event `integration` meminta Claudia menyelesaikan review akhir setiap tugas tulis.
3. Setelah seluruh penulis aktif berstatus `done`, hasil `review` terakhir dan linimasa memuat `delivery_ready`. Untuk setiap repo yang boleh dikirim, Claudia memeriksa status, menyiapkan draf dan [menerbitkan satu PR GitHub atau MR GitLab](pengiriman-git.md). Jalankan `delivery show` setelah draf ada. Saat `state=published`, periksa `url` dan `commit_sha`. Instruksi “cukup lokal, jangan push” tetap berlaku.

### Konfirmasi otomatis dengan reviewer

Mode ini berlaku per proyek untuk satu revisi perintah katalog. Bawaannya nonaktif. Aktifkan dari terminal kontrol setelah memeriksa perintah. Misalnya, untuk alias `aplikasi` dengan `tool_ref` bernilai `aplikasi:gabungan@1`, jalankan perintah berikut.

```sh
ork integration reviewer aplikasi
ork integration reviewer aplikasi --enable aplikasi:gabungan@1
ork integration status R1
```

Perintah pertama menampilkan `tool_ref` dan `enabled`. Gunakan referensi persis dari katalog aktif. Untuk perubahan Git, aktifkan reviewer sebelum tes selesai. Ork menyimpan alias yang mengaktifkannya di `required_reviewers` pada putaran tersebut. Untuk permintaan yang hanya mengubah folder biasa, aktifkan di semua alias tulis agar Claudia dapat mengonfirmasi hasil katalog yang masih menunggu. Rencana manual tetap memerlukan konfirmasi pengguna.

1. Biarkan [Claudia versi terbaru](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) aktif dan sediakan slot worker. Setelah `PASS`, MCP Claudia memeriksa hasil dan menjadwalkan satu tugas baca `REVIEW` per alias yang memerlukan reviewer. Panggilan ulang `run_integration` memakai tugas yang sama. **Board → Review tes gabungan oleh Claudia** menampilkan ID dan status reviewer.
2. Reviewer memeriksa hasil yang diharapkan di katalog, perintah, cuplikan keluaran, revisi, berkas, cek dan keterbatasan laporan proyeknya melalui `assignment.integration_review`. Ia menilai bukti yang sudah tersedia tanpa menjalankan ulang seluruh tes. Catatan kegagalan lama perlu dibandingkan dengan bukti terbaru. Hanya laporan reviewer `PASS` dengan cek yang semuanya lulus dan `gaps=[]` yang memenuhi syarat.
3. Claudia membaca laporan dan menilai bukti secara terpisah. Bila setuju, ia menyelesaikan `review` setiap tugas baca lalu memanggil `accept_reviewed_integration(request_id, run_id, report_ids, verdict)`. Hanya sesi Claudia aktif yang memiliki alat ini. Ork memeriksa ulang seluruh izin, hasil tes, laporan, revisi, sumber dan isi salinan dalam satu transaksi. Panggilan ulang tidak menggandakan konfirmasi.
4. Periksa `confirmed=true` di `ork integration status R1`. Putaran menyimpan `reviewers`, `review_reports`, `confirmed_by`, `confirmed_at` dan `review_verdict`. Sesudah event `integration`, Claudia menyelesaikan review akhir tugas tulis secara terpisah. Konfirmasi tidak menerapkan perubahan ke sumber. [Pengiriman Git](pengiriman-git.md) tetap mengikuti aturan permintaan.

Jika muncul **Review tes gabungan terhambat**, periksa `reviewers` di status, laporan dan [antrean](recovery.md#jika-tes-gabungan-berhenti). Bila ada temuan, kekurangan bukti atau perbedaan penilaian, Claudia menyelidikinya dan meminta keputusan yang diperlukan lewat Inbox. Konfirmasi otomatis tertahan. Untuk menonaktifkan reviewer pada putaran berikutnya, jalankan `ork integration reviewer aplikasi --disable`. Langkah ini tidak menghapus syarat reviewer pada putaran Git yang sudah lulus. Aktifkan kembali izin yang sama untuk melanjutkan review yang tertunda. Mengubah katalog juga menghentikan delegasi untuk revisi baru. Periksa perintah dan aktifkan kembali menggunakan referensi yang baru bila diinginkan.

### Saat katalog berubah

Jika operator sudah menyetujui revisi baru, misalnya mengganti npm dengan pnpm, Claudia membaca `integration_status(request_id)` lalu memanggil `refresh_integration_approval(request_id, run_id)`. Alat ini hanya menerima ID permintaan dan ID hasil otomatis terakhir yang sudah selesai dan belum dikonfirmasi. Ork mengambil perintah dan batas waktu langsung dari katalog aktif setiap proyek. Claudia tidak dapat menyetujui perintah sendiri.

Dari terminal kontrol, jalankan `ork integration status R1` lalu `ork integration refresh R1 ID_TES`. Ganti `ID_TES` dengan ID hasil terakhir. CLI menunggu hasil. MCP menjadwalkan agen baru dengan status `QUEUED` dan referensi katalog terbaru. Periksa kembali status. Putaran baru menyimpan `parent`, referensi lama di `refreshed_from`, pemanggil di `refreshed_by` dan izin aktif di `automatic`. Mengulang panggilan dengan ID induk yang sama saat hasil baru masih terakhir mengembalikan putaran itu.

Ork menolak katalog yang sama, perintah yang dicabut, laporan belum lulus atau perubahan hasil di luar perbaikan yang diizinkan. Jika hanya katalog berubah, sisa jatah tetap. Jika tes mencakup revisi atau tambahan tugas yang memenuhi syarat, satu jatah terpakai. Hasil lama tetap tersimpan. Konfirmasikan hasil baru di Board atau aktifkan delegasi untuk revisi baru.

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
- Setelah pemeriksaan hasil pengganti, Claudia memanggil `retest_integration` dengan ID tes gagal. Ork mengulang perintah yang sama dengan batas waktu semula. Untuk tes katalog, MCP menjadwalkan agen `INTEGRATION` baru dan mengembalikan `QUEUED`. Untuk rencana manual, MCP memulai tes langsung di latar belakang dengan status `RUNNING`. CLI menunggu proses selesai. Satu tes gagal hanya dapat menghasilkan satu perbaikan. Jika `repairs_left=0`, Ork menolak perbaikan lanjutan sampai ada izin baru. Periksa `runs`, `repair` dan `parent` di riwayat.
- Jika perlu melanjutkan dari terminal, periksa `ork workflow status R1` serta `ork integration status R1`. Untuk kegagalan yang belum ditangani dan masih punya jatah, gunakan misalnya `ork integration heal R1 ID_TES be 'Status cancelled tidak ada pada respons API'`. Setelah semua laporan pengganti siap, jalankan `ork integration retest R1 ID_TES`. Jangan memakai ID putaran sebelumnya untuk tugas lain.
- `ERROR` menandai perintah yang tidak bisa dimulai, melewati batas waktu atau menghasilkan cek `SKIP`. `STALE` menandai hasil yang berubah ketika tes berjalan. Keduanya menghentikan perbaikan. Jika proses terputus dan catatan tetap `RUNNING`, periksa proses serta direktori sementara sebelum memulai tes baru. Hasil itu tidak bisa dikonfirmasi.

## Jika jatah otomatis habis

Claudia memeriksa laporan dan bukti saat hasil otomatis terbaru masih `FAIL` dengan `repairs_left=0`. Bila penyebabnya jelas atau kekurangan log spesifik sudah terbukti dan tindakan diizinkan, Claudia memanggil `allow_integration_repair(request_id, run_id, diagnosis)` lewat MCP Ork. Diagnosis wajib berisi sedikitnya tiga kata dan maksimal 1000 karakter. Ork mencatat ID sesi di `repair_granted_by` dan diagnosis di `repair_diagnosis`. Board menampilkan **Diagnosis Claudia** pada putaran itu. Worker tidak memiliki alat ini. Jika masalah berulang tanpa kemajuan, Claudia berhenti dan menjelaskan kendalanya.

Jika ingin menambah jatah sendiri, pilih **Board → Detail tugas → Tes gabungan → Izinkan satu perbaikan lagi**. Tombol ini berlaku untuk hasil otomatis `FAIL` terbaru dengan `repairs_left=0`. Dari terminal kontrol, gunakan perintah berikut dengan ID permintaan dan `id` terakhir dari `runs`.

```sh
ork integration status R1
ork integration allow R1 ID_TES
```

Ork memeriksa izin katalog, basis, laporan dan isi salinan lama. Tugas tulis harus berada dalam status `review`. Tugas tambahan yang sudah melapor boleh ikut jika proyeknya sama dan izin tulisnya per file. Ork menolak ID lama, hasil manual, hasil yang sudah dikonfirmasi dan jatah yang belum habis.

Hasil lama tetap `FAIL`. Ork mencatat waktu izin di `repair_granted_at`, mengubah `repairs_left` menjadi 1 dan mencatat peristiwa `integration_budget`. Bila pengguna yang memberi izin, Ork juga meneruskan peristiwa itu kepada Claudia. Pengulangan pada ID yang sama tidak menumpuk jatah.

Izin ini tidak memperluas daftar file. Untuk skrip tambahan, Claudia memeriksa apakah tugas itu sudah ada dan menunggu laporan lulus. Selama belum ada perbaikan, `run_integration` dan `ork integration auto R1` tetap mengembalikan ID lama. Begitu perbaikan siap, tes ulang memakai perintah katalog yang sama dan mencatat `parent` serta `repairs_left=0`. Jika gagal lagi, Claudia memeriksa penyebab pada ID baru sebelum melanjutkan. Hasil `PASS` mengikuti mode konfirmasi yang berlaku.
