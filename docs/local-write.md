# Perubahan lokal dengan izin otomatis

## Pendaftaran dan penugasan

Di Herdr, pilih [**Ork → Board → Semua proyek → Tambah proyek**](panduan-penggunaan.md#menambahkan-proyek-di-herdr). Pemilihan hanya memeriksa lokasi dan jenis folder. **Simpan proyek** memeriksa ulang lokasi dan jenisnya, lalu mendaftarkan alias tanpa membuat tugas atau menyalin isi folder.

[Edit alias](panduan-penggunaan.md#mengubah-alias-proyek) atau `ork project rename api backend` mengubah nama yang dipakai Ork. Folder, salinan kerja, cabang Git dan isi file tetap di tempatnya. Titik pemulihan yang sudah ada mengikuti alias baru. Buka ulang pratinjau sebelum menerapkan atau memulihkan perubahan. Referensi alat seperti `api:cek@1` menjadi `backend:cek@1` dengan revisi yang sama.

[Hapus proyek](panduan-penggunaan.md#menghapus-proyek-dari-daftar) menonaktifkan alias. Ork mempertahankan folder sumber, salinan kerja, konfigurasi dan riwayat. Untuk mengosongkan ruang, periksa [pembersihan salinan](cleanup.md).

Semua alias menerima tugas analisis dan perubahan. Daftarkan dengan `ork project add ALIAS PATH`, tambahkan `--no-git` untuk folder biasa. Proyek lama langsung tersedia. Flag lama `--mode write` masih diterima untuk kompatibilitas skrip. Flag pendaftaran `--mode read` ditolak agar skrip lama yang mengharapkan pembatasan baca berhenti dengan jelas.

Sebelum membuat tugas tulis, periksa [rencana tes](verifikasi-tugas.md) dengan `ork verify preview ALIAS --job DEV --path FILE`. Persetujuan alat atau aturan tidak memperluas `paths`. Tes otomatis memakai salinan sementara. Hasil dan gambar disimpan di luar proyek. Salinan baca untuk QA terpisah berada di `$ORK_HOME/qa-inputs` dan dipertahankan untuk pencocokan bukti. Gunakan hanya proyek dan perintah tepercaya karena proses berjalan dengan hak akun lokal.

Pada [penemuan tes lintas bahasa](tes-gabungan.md#skenario-otomatis-lintas-bahasa), Ork dapat menambahkan modul tes sementara dan berkas keluaran di salinan gabungan. Izin file penulis tetap sama. Untuk [tes end-to-end](e2e.md), Ork menyalin dua alias ke direktori sementara tersendiri dan memeriksa kembali isi file setelah server berhenti. Proses server menjalankan kode lokal dengan hak akses pengguna. Pakai hanya server tepercaya dan data uji. Draf E2E hanya membaca sumber. Kasus regresi yang disimpan setelah konfirmasi masuk ke metadata Ork lokal tanpa menambah file di proyek atau memperluas izin penulis.

Untuk tugas perubahan, Claudia menyertakan `paths` pada `create_task`. Ork menentukan sendiri SHA atau sidik jari saat ini. Tiap path merujuk satu file relatif. Direktori, glob, symlink, komponen `..` dan metadata Git ditolak. Tugas baru, izin dan event `auto_grant` dicatat dalam transaksi SQLite yang sama. Ork mencatat tujuan persiapan secara terpisah sebelum menyalin folder atau membuat worktree Git. Proses lain masih bisa menulis ke SQLite selama penyalinan. Ini juga berlaku ketika cakupan pertama kali diberikan lewat `dispatch` atau persetujuan manual.

Jika persiapan gagal, tugas baru dan izin baru belum aktif. Lihat [`ork cleanup --preview`](cleanup.md) lalu ulangi permintaan semula. Ork memeriksa identitas proyek, lokasi, basis dan cakupan sebelum memakai kembali salinan bersih. Jika isi berbeda, amankan hasil dan periksa pemiliknya. Jangan menimpa salinan atau mengubah catatan basis data.

Sesi yang sudah berjalan tetap memakai modul yang sudah dimuat. Proses lama masih dapat menahan kunci tulis saat menyiapkan salinan dan tidak membuat catatan persiapan. Gunakan proses CLI baru untuk memperoleh perilaku baru tanpa menutup Claudia atau worker aktif.

Pengulangan dengan request, proyek, bagian, pekerjaan dan cakupan yang sama memakai tugas serta salinan lama. Perubahan daftar file memerlukan tugas baru. Ork memeriksa basis dan kondisi salinan sebelum worker diluncurkan, lalu membandingkan hasil dengan daftar yang disetujui saat review.

Ork [memeriksa konflik file](workflow.md#memeriksa-konflik-file) sebelum peluncuran. Setelah penerapan, gunakan [pratinjau pemulihan](diff.md#restaurasi-setelah-penerapan) bila ingin mengembalikan file.

## Perubahan skrip tes oleh Claudia

Dalam permintaan perubahan yang aktif, Claudia boleh memutuskan sendiri dua tindakan pada skrip tes yang langsung terkait di proyek yang sama.

- **Diagnostik.** Jika bukti kurang, Claudia meminta pemeriksaan independen. Bila log belum bisa membedakan dua kegagalan, ia boleh menugaskan pencatatan tahap dan jenis galat meski penyebab utamanya belum terbukti. Hindari isi respons, token dan data pribadi. Uji bahwa galat tetap menggagalkan tes.
- **Tes usang.** Cocokkan kontrak dan reproduksi terpisah. Misalnya, jika filter memang baru berlaku setelah klik **Cari**, uji pilihan sementara dan hasil sesudah klik. Buktikan juga bahwa hasil yang keliru tetap ditolak.

Claudia tetap mematuhi batas eksplisit pengguna. Dua tindakan itu tidak mencakup perubahan perilaku produk, data acuan, snapshot, hak akses, perintah, timeout, retry atau pelemahan asersi. Keputusan untuk mengubah kriteria atau menambah cakupan lain masuk ke [Inbox](kolaborasi.md#keputusan-pengguna-di-inbox). Tugas baca tetap hanya-baca.

Jika skrip sudah dimiliki tahap yang gagal diuji, Claudia menggunakan [jalur revisi tahap](tes-gabungan.md#mengizinkan-perbaikan-terbatas) dan mempertahankan pekerjaan sebelumnya. Untuk skrip tambahan, Claudia menugaskan worker tulis baru dengan daftar file persis setelah memeriksa konflik. Ork tetap memeriksa cakupan file setiap tugas. Claudia menilai hubungan skrip dengan tujuan dan bukti teknis saat memeriksa laporan dan diff.

## Melanjutkan salinan lama

Jika worker masih aktif, [perbarui sesinya saat siaga](recovery.md#memperbarui-worker-tanpa-kehilangan-percakapan) untuk memuat alat baru. Untuk revisi laporan yang masih ditinjau, minta Claudia [mengirim arahan dengan ID laporan aktif](recovery.md#meminta-revisi-saat-tugas-ditinjau). Folder kerja, SHA atau sidik jari basis, izin dan ID percobaan tetap sama. Worker mengulang pemeriksaan pada revisi baru dan melaporkan seluruh perubahan sejak basis awal.

Jika worker terhenti, gunakan [serah terima](serah-terima.md) setelah sesi lama dilepas. Saat konfirmasi, Ork memeriksa ulang sidik jari diff, cakupan, dependensi dan slot sebelum memberikan salinan yang sama ke worker baru. Tugas, basis dan izin file tetap. Perubahan yang sudah ada termasuk dalam laporan baru. Peluncuran biasa tetap memerlukan salinan awal yang bersih.

## Menggunakan hasil tugas lain

Pada [Smart Queue](smart-queue.md), `schedule` memberi izin menjalankan satu revisi tugas. Tugas tulis harus sudah memiliki izin file. Ork memeriksa ulang cakupan, basis dan kondisi awal salinan saat reservasi. Jadwal tidak memperluas `paths`.

Untuk tugas yang saling bergantung dalam satu permintaan, Claudia memeriksa laporan dan memanggil `review_dependency` setelah hasil tulis dan semua pemeriksaan lulus. Ork mengikat catatan ini dengan percobaan, basis, laporan dan isi perubahan. Worker yang bergantung langsung menerima `dependency_results` berisi `task_id`, `project`, `report_id`, `checkout`, `base_sha`, `changed_files` dan `read_only=true`. Ia hanya boleh membaca hasil itu. Aturan ini mengikuti batas Full Access yang sama dengan tugas baca. Ork memeriksa ulang hasil saat reservasi, pembacaan penugasan, tes gabungan dan review akhir.

Review sementara juga memungkinkan pengguna melepas sesi siaga ketika tugas tulis lain dalam permintaan yang sama masih antre. Ork mempertahankan hasil di salinan semula. Status tugas tetap `review` dan konfirmasi tes gabungan tetap wajib untuk beberapa tugas tulis.

Untuk [QA dengan server sementara](qa-browser.md#menjalankan-server-untuk-salinan-gabungan), operator dapat menguji hasil tugas aktif bersama hasil tulis prasyarat yang terikat review dari proyek dan permintaan yang sama. Ork membuat salinan terpisah dan memeriksa ulang bukti prasyarat saat memeriksa kelulusan. Izin file worker tetap sama. Bila worker melapor `BLOCKED`, [Claudia memeriksa hasil dan melanjutkan sesi](recovery.md#pemulihan-worker-oleh-claudia) dengan izin semula. Ork memeriksa daftar file dan sidik isi laporan tulis baru sebelum membuka kembali salinan.

## Tugas tulis lama tanpa daftar file

Jika sesi sudah memakai alat terbaru, Claudia dapat melanjutkan tugas tulis yang diminta pengguna. Kolom `approval=needs_scope` pada status menunjukkan data yang belum lengkap. Claudia menentukan file, lalu memanggil MCP `dispatch` dengan `task_id`, `revision` dan `paths`. Contoh argumen untuk tugas dokumentasi yang sudah terdaftar

```json
{"task_id":"t0123456789abcdef","revision":1,"paths":["README.md"]}
```

Ork memeriksa status antrean, revisi, dependensi, kapasitas dan ketiadaan percobaan sebelumnya. Ork mencatat satu izin otomatis dan memeriksa kondisi salinan sebelum meluncurkan worker. Pengulangan dengan daftar file berbeda ditolak. Jika izin sudah ada, Claudia memanggil `dispatch` tanpa `paths`. Bila worker sudah mulai, cukup baca statusnya. Tugas lama tanpa jadwal tetap di antrean manual saat aplikasi dibuka.

## Terminal kontrol opsional

Untuk menjalankan proses yang sama dari CLI, gunakan `ork queue R1 ALIAS docs 'Perbaiki panduan' --path README.md`. Ulangi `--path` untuk setiap file. Untuk tugas tulis lama yang belum memiliki izin, perintah setara dengan pemulihan oleh Claudia adalah `ork dispatch ID_TUGAS REVISI --path README.md`. Perintah lama `ork approve-write` tetap tersedia untuk skrip yang sengaja menggunakan persetujuan manual.

Untuk beberapa tugas tulis, Claudia menugaskan [agen tes gabungan](tes-gabungan.md#agen-pelaksana-tes-gabungan) untuk menjalankan perintah katalog yang disetujui pada salinan sementara. Agen mendapat tugas baca tanpa izin menulis ke sumber. Untuk perubahan Git, setelah seluruh tes katalog dan reviewer aktif lulus, [Claudia menyelesaikan review dan membuka PR atau MR](tes-gabungan.md#dari-tes-gabungan-ke-pr) tanpa klik Board. Untuk tes manual atau folder biasa tanpa delegasi, setelah memeriksa hasil lulus, pilih **Board → Tes gabungan siap dikonfirmasi → Konfirmasi hasil ini**. Dari terminal kontrol, gunakan `ork confirm-integration R1 --run-id ID_TES`. Untuk tes terpisah pada alur manual, tersedia **Catat tes lulus** atau `ork confirm-integration ID_PERMINTAAN 'Nama tes, hasil dan bukti'`. Ork mengikat hasil pada isi salinan, laporan dan basis, kemudian memeriksa ulang saat review.

## Folder biasa

- Sidik jari menggabungkan nama relatif, jenis, izin dan hash isi file. Perubahan waktu tanpa perubahan isi diabaikan. Dalam mode baca, Ork mencatat target teks symlink tanpa membukanya dan melewati metadata `.git` di repo bersarang.
- Mode tulis membuat satu salinan di direktori data privat. Folder sumber dan salinan harus terpisah, bebas symlink, berkas khusus dan repo Git bersarang. Ork menguji kesamaan isi sebelum worker dijalankan. Isi tersembunyi ikut disalin, termasuk file konfigurasi lokal. Pilih folder yang sesuai.
- Daftar persetujuan membatasi perubahan yang dapat lolos review. Direktori kerja worker adalah salinan proyek. Codex berjalan dengan Full Access dan secara teknis dapat mengakses file di luar salinan. Aktifkan [review kode otomatis](review.md) sebelum laporan pertama jika diperlukan. Setelah review akhir, buka **Board → Detail tugas → Lihat diff** untuk [menerapkan atau menolak hasil](diff.md). Status `done` sendiri tidak mengubah sumber. Periksa [panduan pembersihan](cleanup.md) sebelum menghapus salinan.
- Ork menolak hasil bila sumber berubah, ada perbedaan di luar cakupan, atau daftar file laporan tidak cocok. Untuk permintaan dengan beberapa tugas tulis, termasuk campuran Git dan folder, jalankan tes gabungan dan catat hasilnya di Herdr. Ork memeriksa kembali hasil saat review.

## Menyiapkan pengiriman

Untuk proyek Git yang didukung, sesudah review akhir Claudia membuat branch dan commit dari salinan yang sudah ditinjau, melakukan push dan membuka PR atau MR. Pertahankan salinan sampai pengiriman selesai karena Ork memeriksa bukti lagi. Branch aktif, indeks dan file kerja sumber tetap utuh. Jika ingin mengirim sendiri, minta Claudia berhenti setelah review lokal lalu gunakan `ork delivery draft R1 api`. [Panduan pengiriman Git](pengiriman-git.md) menjelaskan kedua alur.

## Git worktree

`ork.worktrees` uses Python 3.12's standard library and the local Git executable.
Ork captures the commit ID and file list when preparing an automatic or
manual grant. The caller serializes preparation in a SQLite transaction.

```python
from ork.worktrees import prepare, verify_changes

checkout = prepare(root, base_sha, paths, destination)
# The caller edits files and runs tests in checkout.
report = verify_changes(checkout, base_sha, paths)
```

## Preparing the checkout

Pass `pathlib.Path` objects for the repository root and an absent destination
outside it. Use physical paths without symlink components or `..`. Even an
empty existing destination is occupied. The full lowercase commit ID must
match the current HEAD. Git must report a clean source, including untracked
files. Ignored files in the source stay there. Tracked symlinks are rejected
even outside the approved paths.

`paths` is a nonempty list of exact, case-sensitive, repository-relative file
names such as `["src/app.py", "tests/test_app.py"]`. New files are allowed.
Use forward slashes. Directories, glob patterns, Git pathspecs, `.git`,
absolute paths, empty components and traversal are invalid.

`prepare` returns the destination with a separate index and detached HEAD.
Git registers the worktree in the shared repository. The original working
files, index and branch stay in place.

## Reading the result

Pass the same approved commit and paths to `verify_changes`. Both calls raise
`ValueError` for invalid arguments or failed Git commands. Treat errors and
`ok=False` as failures.

| Field | Meaning |
| --- | --- |
| `changed_files` | Sorted, distinct staged, unstaged and untracked names, including ignored output, deletions and both ends of renames. If HEAD moved, also includes its diff against the base. |
| `violations` | Sorted names outside the grant, unsafe file paths or indexed symlinks, and `HEAD changed or attached` if the checkout left the detached base. |
| `ok` | True when there are no violations. A clean checkout also passes. |

Simpan keluaran tes di luar checkout. Untuk Python, jalankan
`PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests`.
Tambahkan `-B` juga pada proses anak dengan `-I` karena proses itu mengabaikan
variabel lingkungan Python. Jika alat tetap menulis berkas, gunakan salinan
uji terpisah. Lihat juga [tes pada tugas baca](panduan-penggunaan.md#tes-python-pada-tugas-baca).

Verification checks the current Git and filesystem state. It cannot detect
reverted edits or prevent concurrent writes. Use a trusted local repository
and Git configuration. Worktrees share objects and refs and provide no OS
sandbox. The caller owns test results and worktree cleanup.
