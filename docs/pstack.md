# Skill PStack untuk Claudia dan worker

[Indeks](README.md) · [Panduan penggunaan](panduan-penggunaan.md) · [Pemulihan](recovery.md)

Tulis tujuan pekerjaan di tab Claudia. Ork memuat panduan awal PStack berdasarkan peran. Claudia dan setiap worker memilih panduan tambahan sesuai tugas, termasuk saat menerima arahan baru. Kamu tidak perlu mengetik nama skill atau menjalankan `pstack`.

## Coba pada proyek latihan

Gunakan alias `latihan` dari [panduan penggunaan](panduan-penggunaan.md). Tulis di tab Claudia.

> Di proyek latihan, minta dua worker baca secara paralel. Minta QA memeriksa isi status.txt dan DOCS mengusulkan satu kalimat dokumentasi berdasarkan file itu. Jangan mengubah file. Tinjau kedua laporan dan sebutkan skill yang membantu.

Claudia membagi pekerjaan lewat MCP `ork`. Setiap worker menerima tugas dan panduan sendiri. Lihat **Herdr → Ork → Board → Detail tugas** untuk memeriksa ringkasan, bukti dan hasil pemeriksaan. Minta Claudia menjelaskan bagaimana suatu panduan memengaruhi keputusan jika diperlukan. Membaca panduan saja belum membuktikan bahwa hasilnya benar.

## Panduan awal

Semua sesi baru menerima bagian **Principles** dari `poteto-mode` dan isi `principle-prove-it-works` bila tersedia. Kode tugas menentukan satu panduan awal tambahan. Kode kustom tetap mendapat panduan umum dan akses ke katalog. Nama tampilan worker tidak memengaruhi pemilihan.

| Peran | Panduan tambahan |
|---|---|
| Claudia | `principle-sequence-verifiable-units` |
| FE | `principle-experience-first` |
| BE | `principle-boundary-discipline` |
| QA | `principle-test-behavior-not-implementation` |
| REVIEW | `blast-radius` |
| DOCS | `technical-writing` |
| DEVOPS | `principle-make-operations-idempotent` |
| DATA | `principle-model-the-domain` |
| DEV | `architect` |

Panduan awal tidak membatasi pilihan selanjutnya. Misalnya, worker FE dapat membaca `playbooks/investigation` untuk menelusuri masalah dan `principle-fix-root-causes` untuk mencari penyebabnya. Pemilihan tambahan dilakukan oleh Codex berdasarkan konteks. Skill Codex di luar katalog PStack tetap bergantung pada lingkungan agen. Ork tidak mengaktifkan plugin global.

## Cara kerja MCP

1. Claudia memanggil `status`. Worker memanggil `assignment` lalu `ack`. Respons MCP memuat `pstack.skills`, `pstack.playbooks`, isi panduan di `pstack.auto_loaded` dan nama panduan awal yang gagal dibaca di `pstack.missing`. Daftar ini berasal dari instalasi lokal, terpisah dari referensi tiket dan isi proyek.
2. Panggilan berulang dalam proses MCP yang sama mengembalikan nama di `already_sent` jika isi panduan masih sama. Worker menerima isi lengkap lagi saat revisi tugas berubah. Arahan baru tetap melalui `steer`, keputusan melalui `follow_up`.
3. Kedua peran dapat memanggil `pstack_read` di server `ork` dengan argumen seperti `{"name":"playbooks/investigation"}` atau `{"name":"architect"}`. Alat ini hanya membaca Markdown dari katalog lokal. Nama file bebas, symlink, file dengan tautan keras tambahan dan dokumen di atas 48 KiB ditolak. Panduan yang gagal dibaca tidak memberikan izin tambahan.
4. Ork mengambil aturan pemilihan prinsip dari Poteto Mode. Untuk `swarm`, Ork memakai langkah perencanaan dan pelaporan serta menyesuaikan pelaksanaan dengan `create_task`, `schedule`, `report`, `review_dependency` dan `review`. Panduan lain dapat memuat perintah untuk lingkungan lain. Agen harus mengikuti aturan Ork dan proyek, termasuk batas mode, daftar file, Inbox dan tes gabungan.

Dari sisi agen, hanya Claudia dapat menugaskan worker. Pengguna juga dapat menjadwalkan [workflow](workflow.md). Ork menjadwalkan reviewer independen untuk tugas yang mengaktifkan [review kode otomatis](review.md). Ork tidak menjalankan launcher PStack, memuat MCP `pstack_herdr` atau mengaktifkan subagent Codex. Sinkronisasi Inbox tetap berjalan melalui [proses konektor terpisah](connectors.md). Ork tidak menerapkan perubahan ke sumber, commit, push atau deploy secara otomatis. Proses Codex tetap memakai [Full Access](../README.md#full-access).

## Periksa instalasi dan sesi

Jalankan `ork doctor`. Pada bagian `pstack`, periksa `available`, direktori `root` dan jumlah `skills` serta `playbooks`. Jumlah dapat berubah saat instalasi PStack diperbarui. Nilai ini menunjukkan ketersediaan di disk. Untuk memeriksa sesi gunakan `ork status`.

| Kondisi | Tindakan |
|---|---|
| `pstack.available=false` | Baca `reason`. Pastikan instalasi lokal PStack tepercaya tersedia di `~/.local/share/pstack-herdr/upstream/skills` dan `poteto-mode/SKILL.md` memiliki bagian `## Principles`. Ork tetap berjalan tanpa panduan PStack. |
| Panduan tertentu hilang atau tidak terbaca | Periksa file skill atau playbook di instalasi PStack. Agen melanjutkan pekerjaan dalam batas tugas dan menyebutkan keterbatasan yang relevan. Katalog dibaca kembali saat permintaan MCP berikutnya. |
| `coordinator.runtime_current=false` | Simpan draf dan tunggu Claudia siaga. Pilih **Board → Perbarui Claudia → Lanjutkan** atau jalankan `ork start --refresh` untuk melanjutkan percakapan dengan alat terbaru. |
| `workers[].runtime_current=false` | Worker lama mempertahankan instruksi dan alat sebelumnya. Biarkan tugasnya selesai. Worker yang diluncurkan setelah pembaruan mendapat panduan baru. |
| `runtime_current=null` | Identitas sesi belum terverifikasi. Ikuti [panduan pemulihan](recovery.md). |

`pstack --doctor` memeriksa instalasi PStack mandiri. Ork memakai file panduannya secara langsung. Tidak ada perubahan pada konfigurasi PStack atau MCP global.
