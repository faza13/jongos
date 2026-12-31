# Katalog alat dan peta fitur

[Indeks](README.md) · [Peta proyek](peta-proyek.md) · [Profil worker](pstack.md#profil-worker) · [Laboratorium](laboratorium.md) · [Perubahan lokal](local-write.md)

Gunakan katalog untuk menemukan cara menguji proyek dan menghubungkan tindakan pengguna dengan tes yang bisa diulang. Pendaftaran proyek tetap memakai alias dan lokasi. Ganti `ork-app` dengan alias lokalmu dan `TASK` dengan ID tugas tulis.

## Membaca petunjuk dan membuat draf

```sh
ork project list
ork catalog scan ork-app
ork catalog draft ork-app
```

- `scan` menampilkan teknologi, jenis aplikasi, kandidat perintah, nama dependensi, petunjuk data uji dan titik masuk. Tiap petunjuk memiliki `app`, `path` dan `line`. Periksa semua pilihan pada `conflicts`, termasuk perbedaan perintah untuk keperluan yang sama. `missing` menunjukkan informasi yang masih perlu dilengkapi.
- Ork mengenali pola umum di Markdown, Makefile, skrip shell, `package.json`, `pyproject.toml`, `requirements.txt`, `go.mod`, `composer.json` dan sumber yang didukung [peta proyek](peta-proyek.md#periksa-cakupan-hasil). Katalog juga memeriksa tes, HTML dan fixture. Isi skrip di `package.json` dan nilai variabel lingkungan tidak dicetak. Jangan menyimpan rahasia di nama fitur, nama kasus, perintah atau dokumentasi. Pemindaian statis dapat melewatkan parameter perintah, jalur dinamis dan konfigurasi yang tidak didukung. Periksa `omitted` dan sumber asli.
- Untuk skrip `test`, `build`, `dev`, `start` dan `serve` di `package.json`, termasuk variasi seperti `test:ui`, Ork mengusulkan `pnpm run <skrip>`. Perintah setara yang ditulis dengan npm atau pnpm di Markdown, Makefile dan skrip shell menghasilkan kandidat yang sama. Setiap lokasi tetap tercantum di `commands`. Misalnya, `pnpm test` dan `pnpm run test` menghasilkan satu usulan tes di draf tanpa konflik. Perintah Yarn tetap mengikuti sumbernya.
- `draft` hanya menghasilkan JSON. `rules` memuat alat lama dan usulan berbasis perintah tes di root. Untuk beberapa aplikasi, periksa juga perintah per direktori di `scan`. `index` dan `map` berisi usulan fitur. `skill` berisi panduan verifikasi. Ork mempertahankan isi panduan yang sudah ada serta ID dan catatan fitur. Tinjau `omitted_proposals` dan kurangi entri yang belum diperlukan bila peta terlalu besar.
- Untuk menyimpan hasil, minta Claudia membuat [tugas tulis](local-write.md) dengan `paths` berisi `ork-features.json` dan `ork-verification.md` bila keduanya perlu diubah. Worker menyunting hanya file tersebut di salinan tugas. Periksa diff sebelum menerapkan. Pendaftaran, pemindaian dan draf tidak memasang paket, menjalankan perintah, menulis file proyek atau mengubah izin.

## Menyetujui alat dari terminal kontrol

Misalnya, untuk menguji Inbox pada proyek Ork, tinjau [nama kasus dan asersinya](../tests/panel.mjs). Simpan aturan berikut sebagai `alat.json` di luar proyek. Pastikan Node.js tersedia. Contoh ini memakai alias `ork-app` dan revisi awal 0.

```json
{
  "project": "ork-app",
  "revision": 0,
  "tools": [
    {
      "id": "inbox.manual-sync",
      "feature": "inbox",
      "expected": "Dua klik saat sibuk hanya meminta satu sinkronisasi dan satu penyegaran lokal.",
      "required": true,
      "simulation": true,
      "paths": ["herdr/*", "tests/panel.mjs"],
      "jobs": ["FE", "DEV"],
      "timeout": 60,
      "argv": ["node", "--test", "--test-reporter=tap", "--test-name-pattern=^Inbox sync requires a click", "tests/panel.mjs"],
      "case": "Inbox sync requires a click, runs once while busy and always reloads locally"
    }
  ]
}
```

```sh
ork catalog list ork-app
ork catalog approve ork-app alat.json --preview
ork catalog approve ork-app alat.json
ork verify preview ork-app --job FE --path tests/panel.mjs
```

Periksa `before` dan `after`. Tanpa `--preview`, persetujuan **mengganti seluruh daftar perintah** di penyimpanan privat Ork dan menaikkan revisi. Gunakan `revision` terbaru dari `list` sebelum mengubahnya lagi. Daftar kosong mencabut semua alat perintah. Aturan QA, manual, arsitektur dan regresi lab dikelola terpisah. Revisi lama atau proyek lain ditolak. Perubahan alat dapat menahan tugas lama yang masih menggunakan revisi sebelumnya. Selesaikan tugas terkait sebelum mengganti alat.

Gunakan maksimal 64 alat dengan ID unik, `expected`, boolean `required` dan larik `argv`. Tanpa filter `jobs` atau `paths`, semua peran atau file tugas tulis cocok. Bila keduanya ada, keduanya harus cocok. Pola mengikuti `fnmatchcase` sehingga `*` juga dapat melintasi garis miring. Filter memilih tes dan tidak memberi izin file. `timeout` menerima 1–3600 detik. Untuk Node dengan filter nama, sertakan `--test-reporter=tap` dan `case` yang persis. Untuk satu kasus Python, gunakan `"argv": ["python3", "-B", "-m", "unittest", "-v", "tests.test_runs.Runs.test_one_repair_then_pass_still_needs_confirmation"]` dengan `"case": "tests.test_runs.Runs.test_one_repair_then_pass_still_needs_confirmation"`. Gunakan keluaran teks standar yang memuat nama lengkap dan hasil pada satu baris. Kode keluar 0 tanpa kasus target tidak lulus. Jika `unittest` melaporkan tes dilewati atau kegagalan yang diharapkan, periksa kembali cakupan sebelum melanjutkan.

Pilih perintah dan proyek tepercaya. Kode pada salinan uji dapat mengakses akun dan jaringan lokal. Periksa skrip dan data fiktif sebelum menyetujui. Teks tiket, draf dan peta tidak menjadi perintah tepercaya.

## Izin tes gabungan

Setujui satu perintah khusus per alias dengan `"integration": true` dan `"required": true`. Alat ini hanya berjalan pada salinan gabungan. Jangan gunakan `jobs`, `paths`, `case` atau `simulation: true`. Tes biasa tetap berlaku per tugas. Pastikan perintah menyediakan dependensi yang diperlukan dan mengembalikan kode keluar bukan nol jika gagal.

Contoh untuk alias `aplikasi` yang memiliki tes Node.js di `tests/integration.mjs` dan katalog kosong. Simpan sebagai `alat.json` di luar proyek.

```json
{
  "project": "aplikasi",
  "revision": 0,
  "tools": [{
    "id": "gabungan",
    "integration": true,
    "required": true,
    "expected": "Semua tes integrasi aplikasi lulus.",
    "timeout": 300,
    "argv": ["node", "--test", "tests/integration.mjs"]
  }]
}
```

Periksa `ork catalog list aplikasi`. Jika sudah ada alat, pertahankan entri yang diperlukan dari berkas persetujuan dan gunakan revisi saat ini. Jalankan `ork catalog approve aplikasi alat.json --preview`, periksa seluruh daftar, lalu `ork catalog approve aplikasi alat.json`. Persetujuan mengganti daftar dan dapat langsung memulai [tes gabungan](tes-gabungan.md) untuk permintaan yang siap. Untuk mencabut izin, setujui daftar baru tanpa entri gabungan. Mengganti katalog membuat hasil otomatis lama tidak berlaku untuk konfirmasi dan tes ulang biasa. Claudia dapat [memulai putaran dengan izin terbaru](tes-gabungan.md#saat-katalog-berubah) tanpa mengubah katalog.

Untuk mengizinkan Claudia mengonfirmasi hasil bersama agen reviewer, gunakan [delegasi per revisi](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer) dari terminal kontrol. Untuk perubahan Git, [seluruh tes katalog yang lulus](tes-gabungan.md#dari-tes-gabungan-ke-pr) tanpa reviewer aktif langsung dikonfirmasi Ork. Pastikan perintah menandai tes yang dilewati dengan kode keluar bukan nol jika Ork tidak mengenali format hasilnya.

## Mengulang tes

Setelah penulis membaca `assignment` dan melakukan `ack`, ia memanggil MCP `run_scenario` dengan `scenario_id` dari rencana. Dari terminal kontrol, reviewer dapat menjalankan ulang tes pada tugas yang sama.

```sh
ork verify run --help
ork verify run TASK inbox.manual-sync
ork verify status TASK
ork verify status TASK --compare RUN_PERTAMA RUN_KEDUA
```

Periksa `run_id`, `content_hash`, `state`, `exit_code`, `actual` dan `report_path`. Kode keluar CLI 0 berarti lulus, 2 berarti ada hasil yang tidak lulus dan 1 berarti permintaan ditolak atau terjadi kesalahan. Untuk kasus hilang, cocokkan nama persis dengan hasil TAP. Bila lingkungan belum tersedia, periksa executable dan dependensi. Sesudah mengganti isi tugas, ulangi tes sebelum review. Simulasi Inbox tidak memakai akun eksternal. Untuk pengujian langsung dengan migrasi, data fiktif, pemeriksaan kesiapan proses dan build, langkah login, pengumpulan bukti dan pembersihan, ikuti [contoh aplikasi lokal](laboratorium.md#dari-laporan-ke-reproduksi).

## Membaca peta versi kerja

```sh
ork catalog map ork-app
ork catalog map ork-app --task TASK --feature inbox
ork catalog skill ork-app --task TASK
```

[Peta awal Ork](../ork-features.json) memuat Inbox, review isi, perbaikan tes gabungan dan serah terima. Setiap fitur memiliki `id`, `goal`, beberapa `entries`, `role`, `prerequisites`, `data`, `steps`, `expected`, `limits`, `scenarios` dan `sources`. Opsional, cantumkan `selectors` dan nama tes di `sources[].test`. Gunakan file biasa UTF-8 hingga 256 KiB dan entri fitur hingga 24.000 karakter. Lengkapi draf dan periksa prasyarat sebelum pengujian. Hilangkan penanda `draft` setelah meninjau isinya. ID fitur tidak memberi izin mengeksekusi perintah.

`assignment.project_tools` memuat alat, revisi dan hingga 50 ringkasan fitur dengan prioritas skenario tugas. Worker memakai MCP `project_catalog` pada alias dan salinan tugas sendiri. Misalnya, kirim `{"action":"map","feature_id":"inbox"}`. Claudia menyertakan `project` dan dapat menambahkan `task_id`. Pilihan lain meliputi `list`, `scan`, `skill`, `draft`, `audit` dan `impact`. Untuk hasil besar, sambung `json_fragment` dengan mengirim `offset` senilai `next_offset` sampai habis. Ulangi dari awal bila sumber berubah. Semua petunjuk proyek perlu ditinjau. [Keputusan yang disetujui pengguna](kolaborasi.md) tetap tersimpan terpisah.

## Merawat katalog

```sh
ork catalog audit ork-app
ork catalog audit ork-app --task TASK
ork recurring catalog periksa-peta ork-app --every-minutes 1440
ork recurring history periksa-peta
```

Periksa `skill_findings` untuk panduan yang hilang, tautan relatif dan revisi alat. Periksa `unmapped`, ID ganda, tautan sumber, tes yang hilang dan selector per fitur. Pencocokan selector bersifat statis. Pola dinamis dapat memerlukan pemeriksaan langsung. `untested`, `history` dan `direct_tested` membedakan kasus tanpa hasil, simulasi, observasi manual dan uji langsung terdahulu. Audit tidak memeriksa kesiapan runtime dan tidak meluluskan tugas.

Jika menu berubah, periksa panduan dan rute. Jika alat tidak lagi menemukan elemen, uji ulang kendalinya. Jika perilaku gagal, periksa bukti dan ulangi kasus pada versi perbaikan. Lihat `unmapped_regressions` untuk kegagalan yang ID skenarionya tidak lagi tercantum di peta. Cocokkan `task_id` dan `run_id` lalu pulihkan kaitannya dan uji ulang. Perubahan dokumentasi, pembatalan, tes yang hilang dan gangguan lingkungan tidak menutup regresi. Audit mempertahankan kegagalan terakhir sampai ada hasil lulus untuk proyek, ID skenario dan mode yang sama dengan artefak lengkap dan utuh. Gunakan tugas tulis terpisah untuk memperbaiki file terkait dengan cakupan yang jelas. [Jadwal audit](jadwal-berkala.md#audit-katalog-tanpa-worker) hanya melaporkan hasil.

Jalankan `python3 -B -m unittest tests.test_catalog tests.test_graph tests.test_profiles tests.test_recurring` untuk mengulang pengujian sumber, CLI, MCP lokal, perintah di salinan sementara dan jadwal simulasi. Pengujian [adapter lokal](../tests/test_lab.py) juga menjalankan aplikasi uji secara langsung.

Dari sumber Ork yang sudah kamu tinjau, jalankan `python3 -B -m tests.local_guides`. [Pengujian panduan](../tests/local_guides.py) memakai lokasi data sementara. Hasil yang diharapkan adalah `PASS` untuk empat skenario awal dan tidak ada temuan pada keempat entri peta. Skenario memakai simulasi panel atau worker. Pemindaian tetap melaporkan batas ukuran file.
