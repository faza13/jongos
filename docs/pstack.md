# Skill PStack untuk Claudia dan worker

[Indeks](README.md) · [Panduan penggunaan](panduan-penggunaan.md) · [Pemulihan](recovery.md)

Tulis tujuan pekerjaan di tab Claudia. Ork memuat panduan awal PStack berdasarkan peran. Claudia dan setiap worker memilih panduan tambahan sesuai tugas, termasuk saat menerima arahan baru. Kamu tidak perlu mengetik nama skill atau menjalankan `pstack`.

## Memilih mode PStack

Di instalasi lokal ini, pilih cara menjalankan PStack dari folder proyek. Dua peluncur mandiri dipasang terpisah dari Ork. `install.py` hanya memasang Ork dan integrasi Ork yang dipilih.

| Tujuan | Mulai | Pelaksana tugas paralel | Periksa instalasi |
|---|---|---|---|
| Bekerja langsung di Codex | `pstack` atau `pstack-native` | Subagen bawaan Codex | `pstack --doctor` |
| Membuka worker di terminal Herdr Core | `pstack-herdr` | Worker Codex melalui MCP `pstack_herdr` pada sesi itu | `pstack-herdr --doctor` |
| Memakai Claudia, Board dan Inbox | `ork start` | Worker yang ditugaskan Claudia melalui MCP `ork` | `ork doctor` |

Di menu tambah agen Herdr, pilih **PStack · Codex native** atau **PStack · Herdr Core**. Mengetik `pstack` di terminal Herdr tetap memakai subagen Codex. Dari luar Herdr, `pstack-herdr` membuka terminal Core dan menyambungkan tampilan. Dari dalam Herdr, perintah itu memakai terminal saat ini.

Untuk membandingkan dua mode mandiri, jalankan salah satu contoh berikut dari folder proyek tepercaya.

```sh
pstack 'Gunakan satu subagen untuk membaca README.md. Laporkan cara menjalankan tes tanpa mengubah file.'
pstack-herdr 'Gunakan satu worker baca untuk memeriksa README.md. Laporkan ID terminal dan cara menjalankan tes.'
```

Pada contoh pertama, hasil subagen muncul di sesi Codex. Pada contoh kedua, worker punya terminal Herdr sendiri. Untuk menjalankan koordinator Herdr di latar belakang, gunakan `pstack-herdr --bg 'tugas'`. Simpan nilai `address` dari JSON dan gunakan `hc attach ID` untuk menyambung. Perintah lama `pstack --bg` menampilkan petunjuk pindah dan tidak memulai sesi.

Di percakapan Codex biasa, `$pstack-native`, `$poteto-mode` dan `$swarm` memakai mode native. Di sesi `pstack-herdr`, `$pstack-herdr` mengatur worker dan dua skill umum itu mengikuti mode Herdr. Jika konektor tidak tersedia, buka sesi baru dengan `pstack-herdr`. Jangan mengirim tugas yang sama dua kali. Claudia dan worker Ork tetap mengikuti peran masing-masing lewat MCP `ork`.

## Autocomplete PStack di Codex CLI

Di instalasi lokal ini, ketik `$pstack-` di kolom pesan Codex, lanjutkan dengan beberapa huruf nama skill, lalu tekan **Tab** untuk memasukkan pilihan yang disorot. Misalnya, ketik `$pstack-arch` lalu tekan **Tab**. Setelah muncul `$pstack-architect`, tambahkan tugasmu dan kirim pesan.

Autocomplete memakai deskripsi bahasa Inggris persis dari `SKILL.md` asli. Contoh `/architect` dalam deskripsi mengikuti penulisan Cursor. Di Codex, pilih `$pstack-architect`. Jika terminal memotong deskripsi panjang, buka `~/.local/share/pstack-native/docs/skills.md` untuk membaca teks lengkapnya. Petunjuk adaptasi Codex ditulis terpisah dalam bahasa Inggris.

| Contoh pesan | Hasil yang diharapkan |
|---|---|
| `$pstack-architect Design the notification module boundaries without editing code.` | Codex mengusulkan pembagian tanggung jawab dan antarmuka modul. |
| `$pstack-blast-radius Check what else this change could break.` | Codex menelusuri pemanggil dan memeriksa risiko regresi. |
| `$pstack-tdd Write a failing regression test before fixing this bug.` | Codex menunjukkan tes yang gagal sebelum perbaikan dan hasil uji ulang. |

Setiap nama di [katalog PStack](https://github.com/cursor/plugins/tree/af458a9b16b38f5777f6961c27cd628910380dfa/pstack/skills) mendapat awalan `pstack-` di `~/.agents/skills/`. Misalnya, `$pstack-unslop` menyunting tulisan, sedangkan `$unslop` lokal menangani desain UI. Entri baru memakai panduan asli di `~/.local/share/pstack-native/upstream/skills/`. Pertahankan folder itu agar referensi dan playbook tetap terbaca. Jika saran belum muncul di sesi lama, buka sesi Codex baru dan coba `/skills`.

Pendaftaran ini berlaku untuk akun pengguna di semua proyek. Paket otomasi Benny dikecualikan. Di profil worker dan pada `pstack_read` di Ork, tetap gunakan nama asli seperti `architect`.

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

Panduan awal tidak membatasi pilihan selanjutnya. Misalnya, worker FE dapat membaca `playbooks/investigation` untuk menelusuri masalah dan `principle-fix-root-causes` untuk mencari penyebabnya. Setiap agen memilih panduan tambahan sesuai konteks tugas.

## Aplikasi, plugin dan server MCP Codex

Ork menyiapkan server MCP `ork` saat meluncurkan Codex, Claude Code dan AGY. Periksa di tab agen bahwa server sudah terhubung. Panduan PStack tersedia lewat server itu. Saat memilih [provider lain](model.md), periksa alat yang tersedia pada CLI tujuan. Aplikasi dan plugin Codex tidak ikut berpindah.

Untuk sesi Codex, Ork hanya menonaktifkan fitur `multi_agent`. Aplikasi, plugin, skill dan server MCP lain mengikuti konfigurasi Codex CLI di folder kerja masing-masing. Ork tidak memasang plugin atau mengaktifkan layanan yang dinonaktifkan. Daftar alat dapat berbeda antaragen dan bergantung pada dukungan CLI, izin serta koneksi akun.

Untuk melihat alat yang dimuat, ketik `/mcp` di tab Codex saat agen siaga. Cari server `ork` dan periksa layanan yang kamu perlukan. Ketik `/plugins` untuk memeriksa plugin Codex. Perintah `ork tools` di terminal kontrol hanya menampilkan sumber sinkronisasi Inbox.

Jika [Playwright MCP](qa-browser.md#playwright-mcp-di-herdr) dipasang, daftar ini juga memuat `ork_browser` dan `ork_chrome`. Claudia dan worker diarahkan memakai `ork_browser` untuk penjelajahan biasa. Minta Chrome secara eksplisit untuk menggunakan akun yang sudah login. Setujui koneksi Playwright Extension hanya untuk sesi yang diminta. Bila profil tidak terhubung, agen harus melaporkan kendala dan mempertahankan profil pilihan. Pemeriksaan QA yang diwajibkan oleh tugas tetap berlaku.

Contoh permintaan bila Context7 tersedia pada worker

> Di proyek latihan, minta worker DOCS memakai Context7 untuk membaca dokumentasi Python tentang `tomllib`. Ringkas cara membaca konfigurasi dari teks tanpa mengubah file atau mengirim isi proyek.

Worker melaporkan hasil atau kendala akses. Agen hanya boleh membaca sumber eksternal yang diminta dan diizinkan. Ketersediaan alat tidak memperluas izin menulis, menerbitkan hasil atau mengakses produksi.

## Cara kerja MCP

1. Claudia memanggil `status`. Worker memanggil `assignment` lalu `ack`. Respons MCP memuat `pstack.skills`, `pstack.playbooks`, isi panduan di `pstack.auto_loaded` dan nama panduan awal yang gagal dibaca di `pstack.missing`. Daftar ini berasal dari instalasi lokal, terpisah dari referensi tiket dan isi proyek.
2. Panggilan berulang dalam proses MCP yang sama mengembalikan nama di `already_sent` jika isi panduan masih sama. Worker menerima isi lengkap lagi saat revisi tugas berubah. Arahan baru tetap melalui `steer`. Claudia dan worker memakai [diskusi Inbox](kolaborasi.md#keputusan-pengguna-di-inbox) lewat `request_decision` bila perlu keputusan pengguna. Jika [pengujian dan QA sudah cocok 100%](kolaborasi.md#persetujuan-cek-ulang-pengujian-dan-qa), agen melanjutkan tanpa meminta persetujuan cek ulang. Ork meneruskan keputusan akhir secara otomatis.
3. Kedua peran dapat memanggil `pstack_read` di server `ork` dengan argumen seperti `{"name":"playbooks/investigation"}` atau `{"name":"architect"}`. Alat ini hanya membaca Markdown dari katalog lokal. Nama file bebas, symlink, file dengan tautan keras tambahan dan dokumen di atas 48 KiB ditolak. Panduan yang gagal dibaca tidak memberikan izin tambahan.
4. Ork mengambil aturan pemilihan prinsip dari Poteto Mode. Untuk `swarm`, Ork memakai langkah perencanaan dan pelaporan serta menyesuaikan pelaksanaan dengan `create_task`, `schedule`, `report`, `review_dependency` dan `review`. Panduan lain dapat memuat perintah untuk lingkungan lain. Agen harus mengikuti aturan Ork dan proyek, termasuk batas mode, daftar file, Inbox dan tes gabungan.

Dari sisi agen, hanya Claudia dapat menugaskan worker. Pengguna juga dapat menjadwalkan [workflow](workflow.md). Ork menjadwalkan reviewer independen untuk tugas yang mengaktifkan [review kode otomatis](review.md). Semua penugasan agen tetap melalui MCP `ork`. Instruksi Ork melarang penggunaan launcher PStack, MCP `pstack_herdr`, subagen bawaan provider atau alat lain untuk mendelegasikan pekerjaan, sekalipun alatnya tersedia. Sinkronisasi Inbox tetap berjalan melalui [proses konektor terpisah](connectors.md). Setelah review akhir, hanya Claudia yang mendapat alat MCP untuk [membuat branch dan commit, melakukan push serta membuka PR atau MR](pengiriman-git.md). Penerapan ke sumber, persetujuan PR atau MR, merge dan deploy tetap di luar alur ini. Setiap agen tetap memakai [Full Access](../README.md#full-access).

## Periksa instalasi dan sesi

Jalankan `ork doctor`. Pada bagian `pstack`, periksa `available`, direktori `root` dan jumlah `skills` serta `playbooks`. Jumlah dapat berubah saat instalasi PStack diperbarui. Nilai ini menunjukkan ketersediaan di disk. Untuk memeriksa sesi gunakan `ork status`.

| Kondisi | Tindakan |
|---|---|
| `pstack.available=false` | Baca `reason`. Pastikan instalasi lokal PStack tepercaya tersedia di `~/.local/share/pstack-herdr/upstream/skills` dan `poteto-mode/SKILL.md` memiliki bagian `## Principles`. Ork tetap berjalan tanpa panduan PStack. |
| Panduan tertentu hilang atau tidak terbaca | Periksa file skill atau playbook di instalasi PStack. Agen melanjutkan pekerjaan dalam batas tugas dan menyebutkan keterbatasan yang relevan. Katalog dibaca kembali saat permintaan MCP berikutnya. |
| `coordinator.runtime_current=false` | Pada sesi Codex, simpan draf dan tunggu Claudia siaga. Pilih **Board → Perbarui Claudia → Lanjutkan** atau jalankan `ork start --refresh` untuk melanjutkan percakapan dengan alat terbaru. |
| `workers[].runtime_current=false` | Worker lama mempertahankan instruksi dan alat sebelumnya. Saat worker Codex siaga, pilih [Perbarui worker → Lanjutkan](recovery.md#memperbarui-worker-tanpa-kehilangan-percakapan) untuk memuat alat terbaru. |
| `runtime_current=null` | Identitas sesi belum terverifikasi. Ikuti [panduan pemulihan](recovery.md). |

Katalog native ada di `~/.local/share/pstack-native/upstream/skills`. PStack Herdr dan Ork membaca katalog di `~/.local/share/pstack-herdr/upstream/skills`. Kedua salinan dapat diperbarui terpisah. Ork membaca file panduan langsung tanpa menjalankan peluncur mandiri. Konektor `pstack_herdr` tidak didaftarkan secara global. Ork tidak mengubah konfigurasi PStack. Pendaftaran global [MCP AGY](model.md#menghubungkan-agy-sekali) hanya dilakukan saat kamu memilih **Hubungkan MCP AGY**.

## Profil worker

Simpan instruksi spesialis sekali di terminal kontrol. Gunakan nama singkat tanpa spasi. Setiap profil memuat instruksi dan hingga 12 nama skill. Pilih nama dari katalog PStack yang tersedia di lingkungan worker.

```sh
ork profile add go 'Periksa kontrak HTTP dan jalankan go test ./...' --skill architect
ork profile add qa 'Uji alur formulir dengan data fiktif.' --skill principle-test-behavior-not-implementation
ork profile list
```

Pada pembuatan pertama, profil Go memiliki `ref` berupa `go@1`. Periksa `instructions` dan `skills` di hasil daftar. Di **Board → Alur kerja dan templat**, buka draf lalu klik **Edit** pada tahap. Pilih **go@1**, periksa instruksi dan skill di bawah kolom profil, lalu **Simpan tahap → Pratinjau**. Kosongkan kolom profil bila tidak diperlukan.

Untuk tugas tunggal, gunakan `ork queue R1 api kontrak 'Cek respons pesanan' --job BE --profile go@1`. Atau minta Claudia menunjukkan daftar `worker_profiles` sebelum memakai revisi pilihanmu di `create_task` atau `plan_workflow`. Worker menerima `assignment.profile` dan membaca panduan yang tersedia lewat `pstack_read`. Laporkan skill yang belum tersedia. Profil tidak menambah izin atau menentukan `job`.

```sh
ork profile edit go@1 'Periksa pemanggil dan jalankan go test ./...' --skill architect
ork profile delete go@2
```

`edit` mengganti instruksi dan seluruh daftar skill. `delete` mengeluarkan profil dari daftar. Tugas yang sudah dibuat dan revisi tahapnya tetap memakai instruksi lama. Draf baru yang menunjuk versi usang harus diperbarui. Jika nama yang sama dibuat lagi, nomornya berlanjut. Profil tanpa alat proyek berlaku untuk semua proyek di lokasi data Ork. Hindari kredensial dan informasi privat proyek.

## Alat verifikasi per proyek

Setelah menyetujui [katalog proyek](katalog-proyek.md#menyetujui-alat-dari-terminal-kontrol), gunakan `ork catalog list ork-app` untuk membaca `tool_ref`. Contoh berikut memakai revisi pertama.

```sh
ork profile add panel 'Periksa perilaku Inbox.' --tool ork-app:inbox.manual-sync@1
ork profile list
```

Pilih `panel@1` ketika membuat tugas untuk alias `ork-app`. Ulangi `--tool` untuk maksimal 12 alat perintah dari satu proyek. `profile edit` juga mengganti seluruh pilihan alat. Ork menolak proyek atau revisi alat yang berbeda. `assignment.project_tools` menampilkan referensi alat dan panduan proyek yang tersedia. Worker dapat membaca panduan lokal via `project_catalog` dengan `action=skill`. Periksa isi panduan sebagai data proyek. Eksekusi tetap mengikuti rencana tugas, batas izin dan persetujuan alat pengguna.
