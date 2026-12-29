# Model Codex per peran

[Indeks](README.md) · [Monitor](monitor.md) · [Profil worker](pstack.md#profil-worker) · [Pemulihan](recovery.md)

Buka **Herdr → Ork → Monitor → Model Codex → Atur model**. Klik **Pilih** di samping peran lalu pilih model dari daftar. **Bawaan** menghapus pilihan khusus untuk peran tersebut. Pengaturan berlaku untuk semua proyek dalam satu lokasi data Ork.

| Peran di CLI | Sesi yang memakai pilihan |
|---|---|
| `planner` | Claudia, termasuk saat menyusun draf workflow |
| `worker` | Pelaksana seperti BE, FE, DOCS dan kode pekerjaan kustom |
| `reviewer` | Worker dengan `job=REVIEW`, termasuk review kode independen |
| `qa` | Worker dengan `job=QA` |

Perubahan berlaku saat sesi berikutnya diluncurkan. Sesi aktif tetap berjalan. Memfokuskan Claudia dengan `ork start` tidak mengganti model. Bila ingin memulai percakapan baru, tunggu Claudia siaga, simpan draf, jalankan `/exit` pada terminal Claudia lalu jalankan `ork start` dari terminal kontrol. Ikuti [panduan pemulihan](recovery.md) jika terminal lama masih terdaftar.

## Mengatur lewat CLI

Jalankan `ork models` di terminal kontrol. `available` berisi ID model yang ditampilkan katalog lokal Codex. `roles` menampilkan pilihan yang tersimpan. Nilai `null` berarti Ork mengikuti bawaan Codex. Contoh berikut memakai ID ilustrasi `contoh-model`. Ganti dengan ID dari `available`.

```sh
ork models set qa contoh-model
ork models list
ork models reset qa --expected contoh-model
```

Sesudah `set`, nilai `roles.qa` menjadi `contoh-model`. Sesudah `reset`, nilainya kembali ke `null`. Untuk melindungi pilihan dari suntingan bersamaan, sertakan `--expected` pada `set` atau `reset` dengan ID sebelumnya, atau `default` jika masih bawaan. Bila pilihan berubah, baca ulang `ork models` sebelum mencoba lagi.

Ork hanya membaca entri `visibility=list` dengan ID valid dari `$CODEX_HOME/models_cache.json`, atau `~/.codex/models_cache.json` bila `CODEX_HOME` kosong. Pembacaan dibatasi 8 MiB dan menolak symlink pada file katalog. Katalog lokal bisa tertinggal setelah akun atau akses model berubah. Bila daftar kosong, periksa katalog melalui Codex. Bila model tersimpan hilang dari daftar, pilih model yang tersedia atau jalankan `ork models reset qa` untuk contoh di atas. Ork memeriksa ulang pilihan sebelum peluncuran dan hanya mengirim `--model` untuk pilihan khusus. Konfigurasi global Codex tetap sama.

## Memeriksa model yang dipakai

Buka **Board → Detail tugas → Model per peran** atau jalankan `ork models history ID_TUGAS`. Gunakan ID dari `ork status`. Tugas yang dibuat langsung lewat CLI tanpa draf Claudia tidak memiliki baris perencana.

- `role`, `session_id` dan `task_id` mengidentifikasi peran, sesi dan tugas. Claudia memiliki `task_id=null`. Riwayat tugas tulis juga mencakup sesi reviewer untuk setiap putaran review kode independen.
- `requested` memuat ID yang diminta Ork saat peluncuran. Nilai `null` berarti tidak ada pilihan khusus yang tercatat, termasuk sesi lama. Mengubah pilihan untuk sesi berikutnya tidak mengubah riwayat.
- `actual` dan `observed_at` menunjukkan model yang terukur dan waktu bukti dalam UTC. Jika worker berganti model, tiap model yang terukur mendapat satu baris dengan waktu terakhirnya. Untuk Claudia, Ork mengambil bukti terakhir sampai saat tugas dibuat atau draf disimpan. Giliran baru yang terdeteksi tanpa bukti penggunaan mengosongkan hasil untuk giliran tersebut.
- Jika `actual` masih `null`, belum ada bukti yang bisa dikaitkan. Jalankan `ork usage` saat sesi masih aktif atau pilih **Monitor → Segarkan**, lalu buka kembali detail tugas. Model yang diminta bisa berbeda dari model yang terukur.

Ork mencoba mengambil bukti saat Claudia membuat tugas atau menyimpan draf melalui MCP, saat worker mengirim laporan melalui MCP dan sebelum pelepasan worker. [Pengukuran Monitor](monitor.md#sumber-dan-privasi) juga mengambil sampel. Panel dapat ditutup selama pekerjaan berlangsung.

Ork memeriksa terminal Herdr, PID, file terbuka melalui `lsof`, ID percakapan serta direktori kerjanya. Ork membaca hingga 512 KiB terakhir dan menerima `token_usage_record` dengan ID percakapan yang cocok, jumlah token positif serta waktu dalam masa sesi. `turn_context` hanya menandai awal giliran Claudia. Catatan model menyimpan ID, waktu dan kaitan ke tugas serta sesi. Isi percakapan dan identitas akun tidak disalin. Bukti bisa terlewat bila log belum ditulis, formatnya berubah, sesi berhenti mendadak atau data sudah berada di luar rentang pembacaan.
