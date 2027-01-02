# Memulai development dengan Ork

[Indeks](README.md) · [Panduan penggunaan](panduan-penggunaan.md) · [Pemulihan](recovery.md) · [Bukti pemeriksaan](#pemeriksaan-2-januari-2027)

Gunakan alur ini saat memasang perubahan Ork atau ketika akan mengerjakan proyek Git yang sudah berjalan. Selesaikan pekerjaan lokal terlebih dahulu. Tentukan izin pengiriman secara terpisah. Claudia dan worker baru mempunyai **Full Access**. Gunakan sumber dan perintah yang tepercaya.

## 1. Periksa instalasi dan sesi

Di folder sumber Ork, periksa versi yang akan dipakai. Untuk pemasangan ulang, gunakan interpreter Python 3.12+ yang memiliki Playwright jika QA browser diperlukan.

```sh
git status -sb
git log -1 --oneline
shasum -a 256 -c SHA256SUMS
herdr-app check herdr/mods/ork-codex
command -v ork
ork doctor
ork limits
ork project list
ork status
ork recover --preview
```

- Harapkan seluruh checksum cocok, `database=ok`, CLI provider dan Core tersedia serta slot worker mencukupi. Periksa kapasitas disk untuk worktree, build dan data uji. Selidiki tugas lama yang `blocked` berdasarkan ID sebelum melakukan pemulihan. Hindari membatalkan pekerjaan hanya untuk mengosongkan antrean.
- Jika paket berubah, buat [cadangan](#3-cadangkan-dan-uji-pemulihan), lalu ikuti [instalasi ulang](../README.md#instalasi-ulang-dan-data). Pemasangan memperbarui peluncur dan panel. Proses MCP yang masih hidup tetap memegang kode lama.
- Bila belum ada koordinator, jalankan `ork start`. Pastikan `coordinator.verified`, `registered` dan `runtime_current` bernilai `true`. Periksa `workers[].runtime_current` untuk setiap worker aktif. Nilai `null` belum membuktikan kecocokan.
- Untuk koordinator Codex lama, simpan draf dan tunggu sampai siaga. Periksa kembali `coordinator.refresh_target`. Gunakan **Board → Perbarui Claudia → Lanjutkan** atau `ork start --refresh --refresh-target SESI/GILIRAN` dengan target persis yang baru diperiksa. Periksa lagi `ork status` sesudah registrasi MCP. [Prosedur lengkap](recovery.md#memperbarui-claudia-tanpa-kehilangan-percakapan) mencakup sesi yang belum siap.
- Jika Codex meminta kepercayaan terhadap folder, periksa direktori akar yang disebut dan konfigurasi lokal. Persetujuan folder Git dapat berlaku untuk semua worktree repo itu. Lihat [profil penalaran](model.md#profil-penalaran-saat-peluncuran) bila peluncuran reviewer tertahan.

## 2. Siapkan verifikasi per proyek

Contoh memakai alias `proyek`. Jalankan perintah dari direktori privat di luar repo. Periksa cabang dan SHA yang harus dipakai bersama pemilik pekerjaan.

```sh
ork project info proyek
ork project base proyek
ork catalog scan proyek
ork catalog list proyek
ork catalog audit proyek
ork catalog draft proyek > usulan.json
ork integration reviewer proyek
ork verify preview proyek --job BE --path backend/internal/shared/nimformat/capacity_test.go
```

Baca `AGENTS.md`, panduan kontribusi, manifest, lockfile dan skrip tes di revisi tersebut. Uji perintah pada salinan bersih sebelum memakainya sebagai syarat kelulusan. Pastikan data fiktif, port, cache, dependensi dan kredensial tes terpisah. Catat kegagalan yang sudah ada pada basis sebelum menilai perubahan worker. Hasil lokal yang hijau tidak menggantikan integrasi yang gagal.

`usulan.json` memuat hasil penemuan. Untuk [persetujuan katalog](katalog-proyek.md#menyetujui-alat-dari-terminal-kontrol), siapkan dokumen berisi `project`, `revision` dan `tools`. Pertahankan perintah aktif yang masih diperlukan. Contoh satu alat untuk proyek Go dengan `go` yang tersedia di lingkungan worker dapat ditambahkan ke `tools` setelah ditinjau.

```json
{
  "id": "nimformat.unit",
  "argv": ["go", "-C", "backend", "test", "-count=1", "./internal/shared/nimformat"],
  "paths": ["backend/internal/shared/nimformat/*"],
  "required": true,
  "timeout": 120,
  "expected": "Seluruh tes paket nimformat lulus tanpa basis data."
}
```

Jalankan `ork catalog approve proyek proyek.json --preview`. Periksa `saved=false`, `before`, `after` dan revisinya. Setelah persetujuan operator, `ork catalog approve proyek proyek.json` mengganti daftar aktif. Periksa kembali `ork verify preview`. Perubahan revisi mengharuskan [peninjauan ulang delegasi](tes-gabungan.md#konfirmasi-otomatis-dengan-reviewer). Jalankan `ork integration reviewer proyek` untuk melihat referensi terbaru. Bila alat hanya berlaku untuk integrasi, tugas penulis tetap perlu tes per tugas yang sesuai.

Untuk aplikasi dua alias, gunakan [deteksi E2E](e2e.md#mendeteksi-konfigurasi) jika kontrak dan HTML memenuhi syarat. Pada aplikasi yang memerlukan autentikasi, beberapa origin atau persiapan basis data khusus, gunakan suite aplikasi yang sudah ditinjau. Jangan menganggap pemeriksaan skema saja sebagai pengujian aturan bisnis.

## 3. Cadangkan dan uji pemulihan

Simpan perubahan Ork yang sudah ditinjau dalam commit lokal. Git bundle hanya membawa isi yang telah di-commit dan dapat dijangkau dari referensi yang dicadangkan. Cadangan lokal dapat memuat data sensitif. Batasi akses dan simpan salinan terlindung di media terpisah bila diperlukan.

Contoh berikut dijalankan dari repo Ork pada macOS dengan data standar. Tunggu pekerjaan berhenti menulis sebelum menyalin berkas pendamping. Gunakan lokasi cadangan baru setiap kali.

```sh
set -eu
umask 077
data="${ORK_HOME:-$HOME/.local/share/ork}"
test -f "$data/state.sqlite3"
mkdir -p "$data/backups"
backup=$(mktemp -d "$data/backups/operasional.XXXXXX")
git bundle create "$backup/ork.bundle" HEAD --branches --tags
git bundle verify "$backup/ork.bundle"
sqlite3 -readonly "$data/state.sqlite3" ".backup '$backup/state.sqlite3'"
sqlite3 "file:$backup/state.sqlite3?immutable=1" 'PRAGMA integrity_check; PRAGMA foreign_key_check;'
printf '%s\n' "$backup"
```

Harapkan `ok` tanpa baris pelanggaran foreign key. Gunakan `immutable=1` hanya pada snapshot tertutup yang tidak lagi berubah. SQLite Backup API atau `.backup` menyertakan data WAL yang sudah di-commit. Menyalin file database utama langsung saat dipakai berisiko kehilangan transaksi.

Simpan juga `installation.json` beserta file yang dicatatnya, artefak QA, bukti, workspace dan checkout yang perlu dipertahankan. Untuk worktree, catat `git rev-parse HEAD`, simpan `git diff --binary HEAD` dan file baru yang belum dilacak. Pertahankan repo asal dengan objek Git terkait. File `.git` pada worktree mengacu ke lokasi di repo asal. Jangan mengandalkan salinan file itu saja. Percakapan Codex dan akun provider dikelola terpisah.

Uji hasilnya pada lokasi baru dan jangan memulai koordinator dari salinan database yang masih memuat identitas sesi asli.

```sh
uji=$(mktemp -d)
git clone "$backup/ork.bundle" "$uji/sumber"
git -C "$uji/sumber" fsck --full
(cd "$uji/sumber" && shasum -a 256 -c SHA256SUMS)
mkdir -m 700 "$uji/data"
cp "$backup/state.sqlite3" "$uji/data/state.sqlite3"
HC_SOCKET="$uji/nonaktif.sock" ork --home "$uji/data" doctor
HC_SOCKET="$uji/nonaktif.sock" ork --home "$uji/data" project list
```

Cocokkan SHA, jumlah tugas, proyek, laporan, katalog dan metadata dengan snapshot. Untuk menguji perubahan worktree, gunakan salinan basis yang tepat serta `git apply --check` sebelum menerapkan patch di salinan uji. Periksa kembali isi setiap file. Pada pemulihan sungguhan, hentikan semua penulis terlebih dahulu, pertahankan direktori lama utuh, pulihkan ke lokasi kosong dan hindari mencampur database dengan WAL atau SHM dari waktu lain. Tinjau lokasi absolut, izin, identitas proyek, sesi dan `ork recover --preview` sebelum melanjutkan. Untuk mengembalikan berkas aplikasi yang pernah diterapkan, ikuti [pemulihan diff](diff.md#restaurasi-setelah-penerapan).

## 4. Mulai dari tiket terbatas

> Claudia, periksa basis Git dan tes proyek. Tambahkan satu regresi untuk perilaku yang sudah disepakati di file tes yang saya tentukan. Jalankan suite terkait dan review independen. Beri tahu saya bila perlu keputusan produk atau perluasan lingkup. Cukup lokal, jangan terapkan ke sumber, commit, push, atau buka PR.

Periksa `ork timeline ID_PERMINTAAN`, `ork metrics --request ID_PERMINTAAN`, `ork verify status ID_TUGAS` dan diff di Board. Harapkan tes yang benar-benar dijalankan pada revisi terbaru, review independen lulus, file sesuai cakupan dan sumber asli tetap utuh. Periksa jumlah pertanyaan Inbox dan catat juga intervensi operator di luar Inbox.

## Pemeriksaan 2 Januari 2027

### Regresi fase 1–10

Seluruh 835 tes Python dan 115 tes panel lulus. Pemeriksaan arsitektur lulus pada 18 tes struktur, 18 P0, 8 P1 dan 11 P2. Angka ini mencakup tes yang juga dijalankan dalam suite Python. Empat panduan lokal lulus dalam mode simulasi. Ruff lulus untuk empat file Python yang diubah dalam perbaikan operasional. Pemeriksaan seluruh repo masih melaporkan sepuluh temuan di empat file lain.

| Fase | Perilaku yang diperiksa | Contoh modul tes di `tests/` |
|---|---|---|
| 1–2 | Batas keputusan pada instruksi, hitungan Inbox, koreksi dan review ulang | `test_skill_routing`, `test_decision_threads`, `test_reviews` |
| 3–4 | Perubahan dependensi dan prioritas, konflik antarpenulis, bukti sementara dan kontrak eksplisit | `test_scheduler`, `test_steer`, `test_report_contracts` |
| 5–6 | Konflik tanpa kunci, pemeriksaan keluaran meski proses keluar dengan kode nol dan uji ulang | `test_semantics`, `test_behavior` |
| 7–8 | Pembentukan skenario, pemetaan parameter, batas nilai dan perubahan skema | `test_auto_scenarios`, `test_scenario_languages` |
| 9–10 | Permintaan HTTP, respons dan tampilan, deteksi konfigurasi, navigasi dan regresi setelah konfirmasi | `test_e2e`, `test_e2e_flow` |

Uji Herdr di bawah memakai satu jenis tiket pengembangan. Untuk skenario lain yang telah dijalankan sebelumnya, lihat [evaluasi otonomi](evaluasi-otonomi.md) dan [pengujian E2E](e2e.md).

### Pemulihan dan instalasi

Commit lokal `97b9bde` menyimpan 80 berkas perubahan fase 1–10 sebelum perbaikan operasional. Penguji memulihkan Git bundle di lokasi baru, memeriksa riwayat, 302 checksum pada titik itu, 20 file pemasangan sebelumnya, SQLite berisi dua proyek dan 40 tugas, dan tiga checkout berdasarkan commit aslinya. Isi hasil pemulihan cocok dengan snapshot. Database yang dipulihkan lulus pemeriksaan integritas dan foreign key serta dapat dibaca oleh `ork doctor`. Penguji tidak mengganti database aktif atau memulihkan akun provider.

### Uji langsung di Herdr Core

Penguji memakai klon Git lokal Academic pada `08666fc` tanpa remote. Setiap tiket memakai registry uji terpisah, satu worker BE, satu reviewer independen dan satu worktree. Cakupan hanya `backend/internal/shared/nimformat/capacity_test.go`. Acuannya adalah enam batas lebar serial NIM, yaitu −1, 0, 1, 18, 19 dan 20. Perintah katalog menjalankan Go 1.26 dalam lingkungan terpisah dengan pengambilan modul dari jaringan dimatikan.

| Tiket | Hasil | Intervensi di luar Inbox |
|---|---|---|
| `P0NIM` | Tes paket dan review akhir lulus. Aktivitas review gagal mulai di event 27 lalu pulih di event 29. Review independen lulus pada 37 dan penulis selesai pada 38. | Penguji memeriksa dan mempercayai klon baru, memperbaiki validasi profil Ork, lalu mengonfirmasi serah terima reviewer pada tugas dan checkout yang sama. |
| `P0ULANG` | Di proses baru, tes paket lulus pada event 17 dan 28, review independen lulus pada 30 dan tugas selesai pada 31. | Tidak ada. Reviewer dijadwalkan otomatis memakai profil yang sudah memuat pilihan kepercayaan. |

Kedua tiket mencatat nol keputusan Inbox. Penguji mengulang tes Go di kedua worktree dan mencocokkan basis, diff serta file yang berubah. Pada `P0ULANG`, koordinator, penulis dan reviewer terverifikasi, sudah mendaftarkan MCP dan memiliki `runtime_current=true`. Tidak ada perubahan yang diterapkan ke repo aplikasi, commit aplikasi, push atau PR. Core uji dihentikan setelah seluruh sesi siaga. Status pengujian ini hanya berlaku bagi sesi uji tersebut. Periksa versi sesi harian secara terpisah sebelum menerima tiket.

### Pemeriksaan terpisah atas katalog

Dua draf lokal lulus `ork catalog approve --preview` tanpa mengganti izin harian. Draf Academic mempertahankan perintah gabungan dan menambahkan tes paket NIM. Draf Repository UID pada basis `17dd66f` memakai manifest dan lockfile yang diperiksa. Di salinan bersih, pemasangan pnpm offline berhasil dan tujuh tes unit lulus. Cakupan UID tidak mencakup Rust, MySQL atau penyimpanan objek.

Penguji menjalankan perintah katalog aktif `academic.r1` revisi 2 di luar Herdr pada tiga salinan bersih `08666fc` tanpa perubahan dari worker. Setiap percobaan memakai basis data uji sementara. Go dan build web lulus pada ketiganya.

| Percobaan | Hasil browser |
|---|---|
| 1 | Terhenti pada tahap I14 daftar Mahasiswa. Nama tahap mencakup beberapa asersi sehingga penyebab spesifik belum diketahui. |
| 2 | Melewati I14 lalu gagal menunggu fokus pada pilihan mata kuliah paket di formulir kebijakan keuangan. |
| 3 | R1 dan integrasi master lulus tanpa perubahan kode atau kriteria. |

Hanya satu dari tiga percobaan penuh yang lulus. Perlakukan dua kegagalan ini sebagai gejala yang belum terjelaskan pada basis awal. Jika terulang, simpan bukti, bandingkan basis dan hasil worker dalam kondisi yang sama, lalu selidiki sebelum menyetujui integrasi. Pertahankan seluruh asersi dan persyaratan review.
