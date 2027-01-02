# Menguji satu tugas sebelum review

[Indeks](README.md) · [Katalog](katalog-proyek.md) · [QA browser](qa-browser.md) · [Tes gabungan](tes-gabungan.md)

## Menentukan kriteria

Gunakan proyek tepercaya dan data fiktif. Proses tes memakai hak akses akun lokal dan jaringan. Simpan rencana di luar proyek. Pilih salah satu atau gabungkan cara berikut.

- Untuk tes dari skrip proyek, [tinjau dan setujui perintah](katalog-proyek.md#menyetujui-alat-dari-terminal-kontrol) dengan `ork catalog approve`.
- Untuk regresi API, [buktikan gejala dan perbaikan](laboratorium.md#meninjau-dan-memakai-kembali-skenario) sebelum memilih kasus itu lagi.
- Untuk QA, konfirmasi manual dan [aturan arsitektur](mutu.md#meninjau-aturan-python), gunakan `ork verify rules`. Berkas JSON mengganti seluruh daftar ketiga jenis aturan itu untuk tugas baru. Pertahankan aturan yang masih dibutuhkan. Larik kosong menghapus daftar.

Contoh `aturan.json` berikut memilih dua kriteria untuk perubahan formulir pada alias `ui`. Sesuaikan nama file dan alamat aplikasi lokal.

```json
[
  {
    "id": "form.save",
    "kind": "qa",
    "feature": "save",
    "jobs": ["FE"],
    "paths": ["src/*.js"],
    "reason": "Perubahan formulir",
    "expected": "Sesudah Simpan, status menampilkan Tersimpan",
    "required": true,
    "allow_manual": true,
    "plan": {
      "url": "http://127.0.0.1:8000/",
      "steps": [
        {"action": "click", "selector": "button"},
        {"action": "expect_text", "selector": "#hasil", "text": "Tersimpan"}
      ]
    }
  },
  {
    "id": "form.colors",
    "kind": "manual",
    "paths": ["src/*.js"],
    "reason": "Tinjauan visual",
    "expected": "Status bisa dibaca saat fokus berada di tombol",
    "required": false
  }
]
```

```sh
ork verify rules ui aturan.json --preview
ork verify rules ui aturan.json
ork verify preview ui --job FE --path src/form.js
ork verify preview ui --job FE --path src/form.js --scenario form.save
```

Periksa perubahan pada `before` dan `after` sebelum menyimpan aturan. Pada pratinjau pertama, dua skenario cocok. Pada pratinjau kedua, `excluded` berisi `form.colors`. Tanpa pilihan, Ork memakai semua aturan yang cocok. Ulangi `--scenario` untuk memilih beberapa ID. Kriteria wajib tetap dipilih. Untuk workflow, `"scenarios":[]` memilih hanya kriteria wajib. Filter `paths` dan `jobs` berlaku bersama bila diisi. Pola `*` dapat melintasi pemisah direktori.

`version` menunjukkan versi aturan dan katalog. `hash` mengikat pilihan, cakupan dan isi rencana termasuk revisi alat. Gunakan hasil terakhir sebagai `HASH`. Draf Claudia tetap memuat uraian `test_plan`.

```sh
ork queue R1 ui edit 'Perbaiki Simpan' --job FE --path src/form.js --scenario form.save --plan-hash HASH
```

Claudia dapat menggunakan MCP `preview_tests` lalu `create_task` dengan `scenarios` dan `plan_hash`. Ork menolak ID ganda, asing dan hash usang. Tugas yang sudah dibuat mempertahankan rencananya. Jika revisi alat dicabut, tinjau alat pengganti dan buat tugas baru. Teks tiket, hasil pemindaian, memori dan keluaran tes tidak memberi izin eksekusi.

Untuk tugas baca, tugas lama dan perubahan tanpa skenario yang cocok, periksa `limitation`. Tinjau bukti dari laporan worker. Ork tidak menganggap laporan tersebut sebagai eksekusi terukur. Untuk tugas tulis baru, isi saat laporan diserahkan juga harus cocok saat review.

## Bukti sebelum perubahan

Pada `ack` pertama tugas tulis, periksa [pengukuran awal dan cara membacanya](lingkungan-development.md#membaca-hasil) di `preflight`. Bandingkan dengan `runs[].baseline_comparison` pada `ork verify status TASK`. Penyiapan otomatis dan satu kali pengulangan setelah server terputus tidak mengubah jatah perbaikan kode. Hanya hasil akhir yang masih berlaku dapat memenuhi kriteria wajib.

## Menguji dan membaca hasil

Setelah worker membaca `assignment.verification` dan memanggil `ack` untuk arahan terbaru, ia dapat memanggil `run_scenario` dengan `scenario_id`. Pengguna dan reviewer dapat mengulang dari terminal kontrol. Ganti `TASK` dan `RUN` dengan ID sebenarnya.

```sh
ork verify status TASK
ork verify run TASK form.save
ork verify status TASK --compare RUN_A RUN_B
ork verify cancel RUN
```

1. Untuk QA pada aplikasi yang sudah berjalan, bangun aplikasi uji dari isi tugas saat ini dengan identitas `input.content_hash`. Pastikan server mengembalikan `X-Ork-Build` yang sesuai pada halaman dan respons API. Jangan menyalin hash ke server versi lain. Jika aplikasi memerlukan hasil tugas prasyarat, gunakan [server salinan gabungan](#memeriksa-qa-dengan-hasil-prasyarat). Setelah tindakan terakhir, periksa dampaknya dengan `expect_text`, `expect_cell`, `expect_visible` atau `expect_in_viewport`.
2. Buka **Board → Detail tugas → Riwayat verifikasi**. Pilih dua ID untuk membandingkan harapan, hasil, jenis bukti, kasus dan lokasi laporan. Klik **Muat ulang bukti** setelah tes. Gunakan **Linimasa** untuk menelusuri event. MCP `verification_status` membaca bukti yang sama. Periksa juga `lab`, `browser` dan `integration` untuk bukti terkait.
3. Cocokkan `task_id`, `attempt_id`, revisi arahan `revision`, `base_sha`, `content_hash`, `plan_hash`, `scenario_id` dan `run_id`. Periksa `duration_ms`, `exit_code`, `cases`, `counts` dan `cause`. Nilai `mode` membedakan `simulation`, `direct` dan `manual`. Kasus bernama memerlukan satu hasil TAP atau `unittest -v` yang cocok dan lulus. Rangkaian `unittest` tanpa `case` dan perintah umum tanpa format kasus dihitung sebagai satu cek. Pada `unittest`, nol tes atau kasus dilewati tidak meluluskan cek.
4. Untuk membatalkan, gunakan `cancel` selama tes atau Ctrl+C di terminal pelaksana. Tunggu hasil akhir. Bila proses Ork terputus dan status tertinggal di `RUNNING`, [batalkan eksekusi yang tertinggal](recovery.md#memulihkan-tes-yang-terputus) sebelum mengulang. Eksekusi perintah dan lab memeriksa permintaan pembatalan saat berjalan. Pemeriksaan lain dapat menyelesaikan operasi aktif lebih dahulu. Perintah `run` dan `manual` keluar dengan kode 0 untuk `PASS`, 2 untuk hasil lainnya dan 1 untuk kesalahan permintaan.

Perintah berjalan tanpa ekspansi shell di salinan sementara tanpa metadata Git. Siapkan dependensi di luar checkout atau gunakan [persiapan yang disetujui di katalog](lingkungan-development.md#mengizinkan-pemulihan-untuk-satu-alat). Setelah tes, Ork membuang salinan sementara dan menyimpan JSON beserta cuplikan keluaran di lokasi privat `$ORK_HOME`. Laporan memuat hingga 4.096 karakter log dan 100 rincian kasus TAP. Angka total mencakup semua kasus yang terbaca. Keluaran TAP atau `unittest` di atas 1 MiB tidak dapat membuktikan kelulusan. Pola kredensial yang dikenali disamarkan. Gunakan hanya data fiktif karena gambar dan keluaran yang tidak dikenali dapat memuat data layar. Laporan dan bukti tetap tersedia setelah sesi dilepas.

## Memeriksa QA dengan hasil prasyarat

Misalnya, tugas DEV mengubah tabel dan tugas QA memperbarui acuan visual. Tugas QA memiliki izin tulis sendiri dan bergantung pada hasil DEV. Sesudah Claudia menerima review dependensi DEV, operator dapat menjalankan server sementara saat tugas QA berstatus `running` dan worker sudah mengakui revisi terbaru.

```sh
ork qa TASK PLAN.json --server SERVER.json
ork verify status TASK
```

Ganti `TASK` dengan ID tugas QA. [Siapkan kedua berkas di luar proyek](qa-browser.md#menjalankan-server-untuk-salinan-gabungan). Jika ada skenario QA terpilih, gunakan rencana persis seperti yang sudah ditinjau. Ork mencatat cek wajib untuk rencana langsung tanpa skenario QA terpilih hanya setelah [pemeriksaan kesiapan server](qa-browser.md#memeriksa-kesiapan-server) berhasil dan pengukuran dimulai.

Jika isi tugas, percobaan, revisi atau status berubah selama pemeriksaan `HEAD` untuk rencana langsung baru, Ork membatalkan persiapan tanpa mencatat cek wajib. Periksa kembali `ork verify status TASK`, siapkan build yang sesuai dan ulangi perintah.

Periksa hasil verifikasi dengan membedakan dua identitas berikut.

- `content_hash` mengidentifikasi isi salinan tugas itu sendiri. Cocokkan dengan `input.content_hash`.
- `server.build_hash` mengidentifikasi gabungan yang dibuat dari salinan tugas dan dependensi tulis yang sudah ditinjau dalam proyek dan permintaan yang sama. Cocokkan `build_id` dengan nilai ini. Lihat `server.dependencies` untuk ID tugas, ID laporan dan sidik hasil tiap prasyarat. `server.config_digest` mengidentifikasi konfigurasi peluncuran server.

Jika hasil prasyarat berubah, bukti sebelumnya bisa menjadi `STALE`. Tinjau ulang hasil terkait dan ulangi uji. Untuk rencana langsung yang selalu gagal saat membuka halaman tanpa identitas build, operator bisa [memperinci target tabel atau posisi gulir](qa-browser.md#memperinci-rencana-yang-terhenti-saat-membuka-halaman). Hanya bukti baru yang masih sah dan lulus dapat menggantikan penghambat lama. Lihat `refines` pada hasil baru dan `refinements` pada status verifikasi untuk mencocokkan kedua ID percobaan.

Sejak pengukuran pertama dengan `--server` dimulai, ulangi skenario itu dengan `--server`, termasuk bila skenario sudah terpilih dalam rencana tugas. Ork menolak pengulangan melalui `ork verify run`, `run_scenario` atau QA biasa untuk skenario tersebut. Jika versi lama mencatat `PASS` dari satu tugas setelah uji gabungan, hasil itu kini terbaca sebagai `STALE`. Periksa `criteria[].retry` dan ganti nama berkas contoh dengan jalur berkas sebenarnya. Untuk mengulang perincian, pertahankan juga rencana awal.

```sh
ork qa TASK PLAN.json --server SERVER.json --refine-from LAMA.json
```

Pada status `review` atau `done`, operator hanya dapat mengulang skenario yang pernah diukur dengan `--server`. Isi salinan harus tetap cocok dengan laporan yang lulus dan belum ada keputusan diff. Uji ulang menyimpan bukti baru tanpa mengubah status tugas atau keputusan review. Skenario baru dan skenario yang baru diuji pada satu tugas memerlukan tugas berstatus `running` untuk pengukuran pertama dengan `--server`.

Alur ini memeriksa satu tugas tulis. Selesaikan [tes gabungan](tes-gabungan.md) dan konfirmasi hasilnya sebelum review akhir bila ada beberapa penulis. Untuk QA yang hanya membaca salinan penulis, gunakan alur `qa_for` di bawah.

## Menggunakan worker QA terpisah

Sediakan sedikitnya dua slot. Buat kedua tahap sebelum penulis mulai. Contoh ini memakai aturan formulir tadi.

```json
{
  "request_id": "R2",
  "test_plan": "Buktikan status setelah penyimpanan.",
  "stages": [
    {"id":"edit","project":"ui","job":"FE","brief":"Perbaiki Simpan","paths":["src/form.js"],"depends_on":[]},
    {"id":"qa","project":"ui","job":"QA","brief":"Periksa status dengan data fiktif","depends_on":["edit"],"qa_for":"edit"}
  ]
}
```

1. [Tinjau dan buat workflow](workflow.md). Di luar workflow, gunakan `ork queue R2 ui qa 'Periksa status' --job QA --depends-on TASK_PENULIS --qa-for TASK_PENULIS` setelah membuat penulis dan sebelum menjalankannya. Gunakan satu cara pembuatan saja.
2. Sesudah perubahan siap, penulis memanggil `ready_for_qa`. Operator dapat menjalankan `ork verify ready TASK_PENULIS`. Ork menyiapkan satu salinan baca privat di `$ORK_HOME/qa-inputs` untuk isi tersebut. Batas baca mengikuti aturan Full Access. QA tidak memperoleh grant tulis. Dependensi biasa tetap menunggu review.
3. QA membaca `dependency_results`, mengakui arahan dan menjalankan `run_scenario`. Untuk mengulang dari CLI, pakai `ork verify run TASK_QA form.save`. Bukti mencantumkan penulis dan percobaan QA. Bila isi atau arahan penulis berubah, siapkan ulang salinan dan ulangi QA.
4. Periksa bukti sebelum laporan `PASS` dan review. Perubahan isi salinan QA, build yang berbeda dan PNG hilang menahan kelulusan. Jika QA perlu menguji ulang dalam sesi yang sama, ikuti [alur perbaikan sebelum laporan akhir](#mengizinkan-perbaikan-satu-tugas). Untuk laporan akhir, gunakan `ISSUES` jika masih ada masalah atau `BLOCKED` jika ada hambatan.

Selama tugas penulis belum `done`, `failed` atau `cancelled`, Ork menolak pembatalan QA terpisah jika rencana penulis memuat skenario QA wajib. Pasangan, revisi dan bukti tetap utuh. Untuk membatalkan seluruh pekerjaan, batalkan penulis terlebih dahulu.

Jika versi lama membatalkan QA wajib sebelum pernah memulai sesinya, periksa `ork status`. Saat penulis masih `queued`, `starting` atau `running`, jalankan `ork retry-read TASK_QA REVISI_QA`. Misalnya, `ork retry-read t0123456789abcdef 2` mengembalikan QA ke `queued` pada revisi 3 dengan ID yang sama. Setelah penulis aktif dan perubahan siap, jalankan `ork verify ready TASK_PENULIS`, lalu `ork schedule TASK_QA 3` jika revisinya masih 3. Periksa `criteria[].retry` melalui `ork verify status TASK_PENULIS`. Perintah uji ulang harus merujuk ke QA tersebut. Pemulihan tidak memberikan hasil lulus.

## Bukti sementara dan hasil akhir

Saat membuat tugas dengan MCP `create_task`, Claudia dapat menetapkan `required_checks`, misalnya `["smoke","suite"]`. Ia menjelaskan perintah dan kriteria masing-masing di brief. Worker membaca ID dari `assignment.required_checks`. Nama pada `checks[].name` harus sama persis. Satu daftar dapat berisi hingga 16 ID unik sepanjang 1–80 karakter dengan huruf, angka, titik, garis bawah atau tanda hubung dan diawali huruf atau angka. Kunci kontrak mengikuti aturan ID yang sama. Pengulangan pembuatan tugas harus mempertahankan kedua daftar.

| Hasil penulis | Perilaku Ork |
|---|---|
| `PARTIAL` | Setidaknya satu cek tahap lulus, seluruh cek yang dicantumkan lulus dan `gaps` menyebut pekerjaan tersisa. Tugas tetap `running`. Ork mencatat `partial_report` di linimasa dan mengembalikan `continue_work=true`. |
| `PASS` | Semua cek yang dilaporkan lulus, minimal satu cek tersedia dan semua ID wajib tercantum. Untuk tugas dengan aturan laporan atau bukti sementara, `gaps` harus kosong. Setelah `PARTIAL`, laporkan juga cek yang belum ada di tahap terakhir. |
| `ISSUES` atau `BLOCKED` | Laporkan kegagalan atau hambatan. Jangan menyembunyikan tes gagal dalam hasil sementara. |

Contoh alur untuk `smoke` dan `suite` adalah mengirim `submit_report` dengan `outcome="PARTIAL"`, `checks=[{"name":"smoke","result":"PASS"}]` dan `gaps=["suite belum dijalankan"]`. Lanjutkan dalam sesi yang sama. Sesudah suite lulus, kirim ID laporan baru untuk `PASS`, sertakan kedua cek, `gaps=[]`, bukti file dan [nilai kontrak](kolaborasi.md#menyelesaikan-konflik-antar-worker) bila ditugaskan. Catat contoh aktual di `summary` agar Claudia dapat [membandingkan makna laporan](kolaborasi.md#membandingkan-perilaku-tanpa-kunci) walau tidak ada kunci literal. Claudia bisa membaca tahap lama lewat `report(task_id, report_id)`. Tahap itu tidak mengaktifkan reviewer, membuka dependensi atau menjadi masukan integrasi.

Pada tugas tanpa aturan laporan dan tanpa tahap sementara, `gaps` masih bisa memuat batas pengujian seperti pengujian server di luar tugas lokal. Untuk pekerjaan baru, tulis batas di luar cakupan di `summary`. ID cek membuktikan kelengkapan daftar yang dilaporkan worker. Untuk memeriksa pelaksanaan perintah pada isi salinan, gunakan skenario katalog wajib dan reviewer independen.

Laporan tugas dan cek lokal tidak dapat menyatakan [tes perilaku lintas-worker](tes-gabungan.md#memeriksa-perilaku-lintas-worker) lulus. Ork membandingkan keluaran perintah katalog pada salinan gabungan setelah review yang diwajibkan.

Apabila konfigurasi [end-to-end](e2e.md) aktif, periksa juga hasil browser pada putaran integrasi terbaru. Cek per tugas tidak mencakup formulir lintas alias.

Jika perintah menggunakan [penemuan umum yang didukung](katalog-proyek.md#penemuan-tes-lintas-bahasa), periksa juga [skenario otomatis](tes-gabungan.md#skenario-otomatis-lintas-bahasa). Ork memakai contoh tes atau kontrak OpenAPI yang tidak diubah worker, lalu menjalankan kasus tambahan di salinan gabungan.

## Bukti laporan baca

Untuk semua laporan tugas baca, isi `changed_files=[]`, termasuk saat hasilnya `BLOCKED`. Jika worker mencantumkan file, Ork menolak laporan sebelum merekamnya. Tugas tetap `running`. Kosongkan daftar dan kirim ulang `submit_report` dengan ID yang sama.

Untuk `BLOCKED`, jelaskan kendalanya di `summary`. Daftar `evidence` dan `checks` boleh kosong. Setelah laporan diterima, status tugas menjadi `blocked`. Pada tugas tulis, cantumkan seluruh file yang sudah berubah agar [Claudia dapat melanjutkan sesi](recovery.md#pemulihan-worker-oleh-claudia). Ork menyimpan sidik isi salinan bila dapat dibaca. Pemulihan memerlukan pengakuan revisi, pengujian ulang dan laporan baru.

Laporan `PASS` dan `ISSUES` memerlukan `evidence` berisi jalur file relatif, baris dan temuan, atau setidaknya satu pemeriksaan yang benar-benar lulus. Laporan `PASS` juga ditolak bila ada cek `FAIL`. Tugas reviewer independen tetap mengikuti [syarat review kode](review.md).

Misalnya, saat tes gagal pada baris pertama `data.txt`, kirim `ISSUES`, catat cek `FAIL` dan sertakan bukti berikut dalam `evidence`.

```json
[{"path":"data.txt","line":1,"finding":"Status masih pending setelah penyimpanan."}]
```

Bila Ork menolak laporan karena bukti kosong, tugas masih `running`. Lengkapi bukti dan ulangi `submit_report` dengan ID yang sama. Jika tidak dapat memverifikasi, laporkan `BLOCKED` dan jelaskan kendalanya. Jangan membuat cek lulus fiktif. Review tetap memeriksa sumber, basis dan kriteria wajib. Untuk laporan lama yang terlanjur masuk `review`, lihat [cara meminta revisi](recovery.md#meminta-revisi-saat-tugas-ditinjau).

## Kapan agen langsung melanjutkan

Claudia dan worker melanjutkan pekerjaan tanpa meminta persetujuan cek ulang bila hasil aktual cocok 100% dengan seluruh kriteria yang diminta. Pada [permintaan cek ulang di Inbox](kolaborasi.md#persetujuan-cek-ulang-pengujian-dan-qa), Ork juga memeriksa bukti yang tersimpan untuk rencana tugas.

- Periksa `criteria` di `ork verify status TASK`. Harus ada setidaknya satu cek. Semua kriteria terpilih, termasuk yang opsional, harus memiliki hasil terbaru `PASS` untuk isi dan revisi saat ini. Daftar `blockers` bisa kosong walaupun cek opsional belum berjalan.
- Cek otomatis memerlukan hasil langsung dengan artefak yang masih sesuai. Simulasi atau pengamatan manual tidak dapat menggantikan eksekusi langsung. Kriteria jenis `manual` yang sudah dikonfirmasi lulus tidak perlu dikonfirmasi lagi. Hasil yang bertentangan perlu diperiksa.
- Jika penulis atau QA yang ditunjuk sudah melapor, laporan aktif harus lulus dengan semua cek `PASS` dan tanpa kekurangan pada `gaps`. Bila ada `SKIP`, periksa tes yang belum dijalankan dan jelaskan kendalanya. Persyaratan review, tes gabungan dan penerapan tetap berlaku.

## Konfirmasi manual dan penghambat review

```sh
ork verify manual TASK form.colors PASS 'Status terbaca saat tombol mendapat fokus'
ork verify manual TASK form.save PASS 'Berhasil di perangkat uji' --reason 'Pengamatan dilakukan di browser lain'
```

Gunakan perintah pertama bila `form.colors` dipilih. Kriteria `manual` memakai hasil pengguna. Untuk cek otomatis dengan `allow_manual: true`, pengamatan disimpan terpisah. Jika hasil bertentangan, sertakan `--reason`. Hasil manual tidak mengganti cek otomatis wajib.

Hanya hasil terbaru `PASS` yang cocok dan lengkap dapat memenuhi setiap kriteria wajib. `PENDING`, `RUNNING`, `SKIP`, `FAIL`, `ERROR`, `TIMEOUT`, `CANCELLED` dan `STALE` menahan kelulusan. Periksa `blockers` dan perintah `retry`. Perubahan isi, percobaan, arahan atau artefak dapat membuat bukti usang. Perbaiki kondisi dan uji ulang sebelum melapor. Sesudah laporan, jika perubahan diperlukan, ikuti alur [revisi](workflow.md) atau siapkan tugas baru. Tugas dengan beberapa penulis tetap memerlukan [konfirmasi tes gabungan](tes-gabungan.md).

## Mengizinkan perbaikan satu tugas

```sh
ork verify allow TASK 2
ork verify status TASK
ork verify heal TASK RUN 'Status lama masih dipakai sesudah penyimpanan'
```

Batas awal 0. Pilih 1–5 sebelum perbaikan pertama. Hanya satu tugas tulis dalam permintaan yang boleh memakai jalur ini. Bila tes gagal, periksa penyebab sebelum penulis mengirim laporan. Claudia memakai `heal_task` dengan `task_id`, `run_id` dan `diagnosis` saat penyebab perilaku sudah jelas. Ork meneruskan diagnosis, hasil aktual dan harapan ke sesi yang sama. Percobaan itu hanya dapat dipakai sekali.

Worker membaca arahan baru, memanggil `ack`, memperbaiki dalam daftar file semula dan mengulang tes. Periksa `parent`, `repairs.history` dan `repairs.remaining`. Perintah, batas waktu, cakupan, rencana dan kewajiban reviewer tetap sama. Hentikan perbaikan bila jatah habis, diagnosis meragukan, bukti usang atau lingkungan bermasalah. Setelah lulus, selesaikan review. Untuk permintaan perubahan Git, setelah review akhir Claudia bisa [mengirim hasil ke PR atau MR](pengiriman-git.md) tanpa menerapkan perubahan ke folder asal.

**Jika QA terpisah menemukan masalah**, berikan jatah perbaikan pada tugas penulis. Agar QA bisa menguji ulang dalam sesi yang sama, lakukan langkah berikut sebelum laporan akhir.

1. Saat `run_scenario` menghasilkan `FAIL` karena perilaku aplikasi, QA mencatat fase `ISSUES` lewat `progress` dan mengirim `run_id`, hasil aktual serta harapan ke penulis lewat `send_message`. Biarkan tugas QA tetap berjalan.
2. Setelah memastikan penyebabnya, Claudia memanggil `heal_task` dengan ID tugas penulis dan `run_id` yang gagal. Penulis mengakui revisi baru, memperbaiki perubahan dan memanggil `ready_for_qa` lagi.
3. QA menjalankan skenario yang sama pada salinan baru. Pastikan `parent` merujuk ke pengujian yang gagal dan semua kriteria wajib lulus sebelum melaporkan `PASS`. Jika [review otomatis](review.md) aktif, laporan penulis yang lulus memulai review.

Lihat [hasil uji langsung beserta bukti sebelum dan sesudah perbaikan](verification.md#perbaikan-setelah-qa-browser-menemukan-masalah).
