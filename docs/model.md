# Model agen di Herdr

[Indeks](README.md) · [Monitor](monitor.md) · [Profil worker](pstack.md#profil-worker) · [Pemulihan](recovery.md)

Secara bawaan, Claudia memakai Codex. Semua worker mengikuti **provider, model dan tingkat penalaran Claudia**. Ork memakai satu kombinasi lengkap menurut urutan **tugas → peran → Claudia**. Misalnya, jika Claudia memakai Codex dan QA memakai Claude Code, satu tugas QA masih bisa memakai AGY. Saat pilihan tugas dihapus, tugas itu kembali memakai Claude Code.

## Mengatur peran

Buka **Herdr → Ork → Monitor → Pengaturan tugas → Model agen → Atur model**. Klik **Pilih** di samping peran. Pilih **Provider**, **Model** dan **Reasoning**, lalu klik **Simpan**. Perubahan berlaku di semua proyek dalam satu lokasi data Ork. **Batal** membuang perubahan di formulir.

| Peran di panel | CLI | Sesi | Cara menghapus pilihan khusus |
|---|---|---|---|
| Claudia | `planner` | Koordinator, termasuk saat membuat draf workflow | **Bawaan Codex → Simpan** |
| Pelaksana | `worker` | BE, FE, DEV, DOCS dan kode pekerjaan kustom | **Ikuti Claudia → Simpan** |
| Reviewer | `reviewer` | `job=REVIEW`, termasuk review kode independen | **Ikuti Claudia → Simpan** |
| QA | `qa` | `job=QA` | **Ikuti Claudia → Simpan** |

**Bawaan** di bagian **Model** atau **Reasoning** memakai pengaturan CLI provider tersebut. Pilih model tertentu untuk mengatur penalaran. Memilih **Bawaan** di dalam provider tertentu tetap menyimpan provider itu. Gunakan **Ikuti Claudia** untuk menghapus seluruh pilihan peran.

**Kapan pilihan berlaku.** Ork menyimpan pilihan saat mencadangkan sesi. Worker mengikuti konfigurasi peluncuran Claudia yang aktif. Bila belum ada Claudia aktif, Ork memakai pilihan Claudia berikutnya. Untuk sesi Codex lama tanpa catatan lengkap, Ork memakai model peluncuran yang tercatat dan melengkapi nilai bawaan dari konfigurasi lokal jika tersedia. Pilihan per peran Codex dari versi sebelumnya tetap dipakai sampai dihapus.

Mengubah pilihan untuk Claudia tidak memindahkan percakapan atau mengubah worker aktif. Pada **Board**, periksa keterangan **Saat diluncurkan**. Untuk memulai Claudia dengan pilihan baru, tunggu sampai siaga, simpan draf, akhiri sesi di tab lama lalu jalankan `ork start`. Jika Claudia masih aktif, perintah itu hanya memfokuskan sesi. **Perbarui Claudia** dan **Perbarui worker** hanya melanjutkan percakapan Codex dengan pilihan sebelumnya. Perubahan melalui perintah di dalam CLI seperti `/model` tidak mengganti pengaturan Ork.

## Mengatur satu tugas

1. Buka **Ork → Board → Detail tugas → Model tugas → Atur model** pada tugas berstatus `queued` yang belum diambil worker. Jika ingin memilih model sebelum penjadwalan otomatis, minta Claudia membuat tugas dan menunggu arahan sebelum menjadwalkannya.
2. Pilih provider, model dan penalaran. Klik **Simpan**. Panel menampilkan **Khusus tugas ini**. **Ikuti peran → Simpan** mengembalikan aturan peran.
3. Periksa **Model per peran** setelah worker diluncurkan. Reviewer independen dan tugas QA terpisah memakai pilihan tugas atau perannya sendiri.

Membuka formulir tidak menjeda [Smart Queue](smart-queue.md). Ork memeriksa kembali ID, revisi, peran, status dan pilihan terakhir sebelum menyimpan. Jika tugas sudah diambil atau pilihan berubah di jendela lain, segarkan Board. Menyimpan model tidak mengubah jadwal, prioritas, revisi tugas atau cakupan file. Pilihan melekat pada ID tugas, termasuk saat diluncurkan ulang dengan ID itu.

## Menyiapkan provider

Pasang CLI pilihan dan masuk ke akun masing-masing. Jalankan `ork doctor` untuk melihat versi CLI yang terdeteksi. `installed` pada `ork models` menunjukkan ketersediaan program di PATH. Akses akun dan keberhasilan inferensi baru dapat dipastikan pada sesi provider. Semua sesi memakai [Full Access](../README.md#full-access). Pastikan proyek boleh diproses oleh provider tujuan. Periksa dialog kepercayaan atau login pada terminal aslinya.

| Provider | Sumber pilihan | Cara Ork meneruskan pengaturan |
|---|---|---|
| Codex | Model `visibility=list` dan tingkat penalaran dari `$CODEX_HOME/models_cache.json` atau `~/.codex/models_cache.json`. Ork membaca `model` dan `model_reasoning_effort` di `config.toml`, termasuk profil aktif. | `--model` dan `-c model_reasoning_effort=...`. Jika penalaran bawaan tidak tersedia, Ork memakai bawaan model dari katalog. |
| Claude Code | Alias `sonnet`, `opus`, `fable` dan `haiku`. Ork membaca alias dan penalaran yang dikenali dari pengaturan CLI lokal. Daftar alias tidak memastikan akses akun. | `--model` dan `--effort`. Haiku memakai penalaran bawaan. Ork meneruskan MCP sesi lewat `--mcp-config`. |
| AGY | **Muat model AGY** atau **Segarkan model AGY** menjalankan `agy models` dan menyimpan daftar ID di Ork. Periksa halaman lain melalui **Berikutnya ›**. | `--model` dan `--effort`. Untuk ID yang berakhir dengan tingkat penalaran, misalnya `gemini-4-neon-high`, gunakan `high`. Untuk mengubah tingkat itu, pilih varian model lain. |

Ork meneruskan nilai yang diketahui. Jika nilai bawaan tidak dapat dipastikan, CLI menentukan nilai tersebut. Untuk hasil yang konsisten lintas folder, pilih model dan penalaran secara eksplisit di Claudia. Ork memeriksa kombinasi terhadap katalog lokal sebelum reservasi dan peluncuran. Jika pilihan yang tersimpan hilang atau CLI tidak tersedia, perbarui katalog, ubah pilihan atau hapus pilihan khusus. Ork tidak beralih diam-diam ke provider lain.

### Menghubungkan AGY sekali

Pilih **AGY → Hubungkan MCP AGY** bila diminta. Tombol ini mendaftarkan server `ork` di konfigurasi global [MCP AGY](https://antigravity.google/docs/mcp/?tab=cli) pada `~/.gemini/config/mcp_config.json`. Pendaftaran berlaku langsung, meskipun formulir model kemudian dibatalkan. Instalasi Ork dan pembukaan panel saja tidak mendaftarkan server.

- Setelah **MCP AGY terhubung** muncul, pilih **Muat model AGY**, tentukan model lalu **Simpan**. Status terhubung berarti entri konfigurasi cocok. Periksa `registered` dan `verified` pada koordinator serta status tugas worker untuk memastikan sesi benar-benar tersambung.
- Ork meluncurkan `agy --no-server` agar setiap terminal memakai proses sendiri. [Penghubung MCP](../bin/agy_mcp.py) hanya menawarkan alat pada terminal yang cocok dengan sesi AGY aktif. Di luar Ork daftar alat kosong. Identitas sesi tidak ditulis ke konfigurasi global. Alat [Playwright MCP tambahan](qa-browser.md#playwright-mcp-di-herdr) tersedia melalui peluncur Codex dan Claude Code. Worker QA AGY dapat menggunakan `browser_qa` melalui MCP Ork.
- Jika entri `ork` lain sudah ada, Ork mempertahankannya. Periksa `agy mcp list`. Bila lokasi instalasi berubah, tutup dahulu sesi AGY terkait. Hanya jika entri tersebut milik instalasi Ork yang lama, jalankan `agy mcp remove ork` lalu hubungkan kembali dari instalasi baru. Perintah yang sama juga melepas integrasi saat tidak diperlukan lagi.

## Mengatur lewat CLI

Jalankan `ork models` untuk membaca `providers` dan `settings`. Di setiap peran, `override` berisi pilihan khusus atau `null`, `effective` berisi kombinasi yang akan digunakan dan `source` menunjukkan asalnya. `available` dan `roles` tetap tersedia untuk kompatibilitas dengan pembaca lama. Gunakan `settings` untuk membedakan **Ikuti Claudia** dari pilihan provider dengan model bawaan.

Contoh berikut memilih Claude Code untuk Claudia berikutnya, lalu mengembalikan QA ke pengaturan Claudia. Tanpa `--provider`, perintah `set` memakai Codex.

```sh
ork models set planner sonnet --provider claude --effort high
ork models reset qa
ork models list
```

Untuk satu tugas pelaksana, ganti `ID_TUGAS` dan `3` dengan ID dan revisi terbaru dari `ork status`. Pilih ID model yang tersedia. Baris terakhir menghapus pilihan khusus tugas tersebut.

```sh
ork models connect agy
ork models discover agy
ork models list --task ID_TUGAS
ork models set worker gemini-4-neon-high --provider agy --effort high --task ID_TUGAS --revision 3
ork models reset worker --task ID_TUGAS --revision 3
```

Untuk melindungi perubahan bersamaan, sertakan `--token` dari `settings.<peran>.token` atau `task.token` pada `set` atau `reset`. Panel selalu mengirim nilai ini. Opsi lama `--expected` hanya memeriksa ID model sebelumnya atau `default` bila pilihan khusus kosong.

## Memeriksa model yang dipakai

Buka **Board → Detail tugas → Model per peran** atau jalankan `ork models history ID_TUGAS`. Gunakan ID dari `ork status`. Tugas yang dibuat langsung lewat CLI tanpa draf Claudia tidak memiliki baris perencana.

- `role`, `session_id` dan `task_id` mengidentifikasi peran, sesi dan tugas. Claudia memiliki `task_id=null`. Riwayat tugas tulis juga mencakup sesi reviewer untuk setiap putaran review kode independen.
- `provider`, `requested` dan `effort` mencatat CLI, model dan tingkat penalaran yang diminta saat peluncuran. Nilai `null` berarti informasi belum tercatat atau ditentukan CLI. Mengubah pilihan untuk sesi berikutnya tidak mengubah riwayat.
- Khusus Codex, `actual` dan `observed_at` menunjukkan model yang terukur dan waktu bukti dalam UTC. Jika worker berganti model, tiap model yang terukur mendapat satu baris dengan waktu terakhirnya. Untuk Claudia, Ork mengambil bukti terakhir sampai saat tugas dibuat atau draf disimpan. Giliran baru yang terdeteksi tanpa bukti penggunaan mengosongkan hasil untuk giliran tersebut.
- Jika `actual` masih `null`, belum ada bukti yang bisa dikaitkan. Untuk Codex, jalankan `ork usage` saat sesi masih aktif atau pilih **Monitor → Segarkan**, lalu buka kembali detail tugas. Model yang diminta bisa berbeda dari model yang terukur.

Untuk sesi Codex, Ork mencoba mengambil bukti saat Claudia membuat tugas atau menyimpan draf melalui MCP, saat worker mengirim laporan melalui MCP dan sebelum pelepasan worker. [Pengukuran Monitor](monitor.md#sumber-dan-privasi) juga mengambil sampel. Panel dapat ditutup selama pekerjaan berlangsung.

Ork memeriksa terminal Herdr, PID, file terbuka melalui `lsof`, ID percakapan serta direktori kerjanya. Ork membaca hingga 512 KiB terakhir dan menerima `token_usage_record` dengan ID percakapan yang cocok, jumlah token positif serta waktu dalam masa sesi. `turn_context` hanya menandai awal giliran Claudia. Catatan model menyimpan ID, waktu dan kaitan ke tugas serta sesi. Isi percakapan dan identitas akun tidak disalin. Bukti bisa terlewat bila log belum ditulis, formatnya berubah, sesi berhenti mendadak atau data sudah berada di luar rentang pembacaan.
