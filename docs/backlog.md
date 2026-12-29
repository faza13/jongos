# Backlog pengembangan Ork

[Indeks dokumentasi](README.md) · [Riwayat pengembangan](riwayat-pengembangan.md) · [Hasil verifikasi](verification.md)

Per 29 Desember 2026, **ORK-001 dan ORK-002 selesai**. Tersisa sembilan usulan fitur, enam prioritas tinggi dan tiga prioritas sedang. Versi rilis dan jadwal belum ditetapkan. Pencatatan di sini tidak menjalankan worker.

## Usulan fitur

**Sebagian tersedia** berarti hanya pekerjaan yang tersisa pada kolom terakhir yang perlu dijadwalkan. **Diusulkan** berarti alur lengkapnya masih perlu dibuat.

### Prioritas tinggi

| ID | Fitur | Status | Kriteria selesai |
|---|---|---|---|
| ORK-003 | Komunikasi antar-worker | Diusulkan | FE dapat menanyakan kontrak API kepada BE dalam satu permintaan. Claudia dapat melihat, menanggapi, dan menelusuri jawabannya. Pesan tidak mengubah izin atau menggantikan keputusan pengguna di Inbox. |
| ORK-004 | Review kode otomatis | Diusulkan | Setelah implementasi, reviewer independen memeriksa perubahan dan tes. Temuan dengan lokasi file kembali ke pelaksana untuk diperbaiki. Hasil revisi diperiksa lagi sebelum review akhir. |
| ORK-005 | Workflow Builder | Diusulkan | Tampilkan tahapan, dependensi, cabang paralel, dan penyebab tugas tertahan. Uji alur BE dan FE → QA → review → dokumentasi, termasuk pengembalian revisi. Gunakan ORK-001 dan ORK-002 untuk mengatur urutannya. |
| ORK-006 | Diff Viewer | Diusulkan | Tampilkan perubahan per file dan tandai pelanggaran cakupan. Pengguna dapat menerima atau menolak perubahan. Sebelum menerapkan hasil, periksa ulang basis dan cegah penimpaan perubahan lokal. Uji repo Git dan folder biasa. |
| ORK-007 | ClickUp to Task | Diusulkan | Dari referensi di [Inbox](connectors.md), pilih proyek dan periksa draf tugas beserta tautan tiket. Tampilkan tugas terkait agar tidak dobel. Buat tugas hanya setelah pengguna mengonfirmasi. |
| ORK-008 | Project Memory | Diusulkan | Pengguna dapat meninjau, menyunting, dan menghapus keputusan arsitektur, aturan bisnis, dan kontrak API per proyek. Worker berikutnya hanya menerima catatan yang disetujui untuk proyek tersebut. |

### Prioritas sedang

| ID | Fitur | Status | Kriteria selesai |
|---|---|---|---|
| ORK-009 | Workflow Templates | Diusulkan | Sediakan templat perbaikan bug, implementasi fitur, review MR, RCA, dan audit UI. Pengguna dapat menyesuaikan tahapan dan pekerja di ORK-005 sebelum memulai. |
| ORK-010 | Resource Monitor | Sebagian tersedia | Lengkapi rincian per worker dengan durasi, jumlah tugas, dan pemakaian sumber daya yang dapat dikaitkan ke prosesnya. Tampilkan biaya hanya bila ada sumber tarif dan data penggunaan yang memadai. Tandai data yang belum tersedia. |
| ORK-011 | Workspace Cleanup | Diusulkan | Tampilkan pratinjau sesi selesai, worktree atau salinan lama, serta ruang yang bisa dibebaskan. Lindungi sesi aktif dan hasil yang belum diamankan. Bersihkan hanya pilihan yang dikonfirmasi pengguna. |

## Sudah tersedia

### ORK-001 · Tugas tulis BE dan FE saling menunggu

- [x] Claudia dapat memeriksa hasil BE sebelum FE berjalan. Hanya hasil tulis yang lulus dan masih sesuai pemeriksaan dapat dipakai. Review akhir untuk beberapa tugas tulis tetap memerlukan bukti tes gabungan dari pengguna. [Tes regresi](../tests/test_dependencies.py).

### ORK-002 · Smart Queue

- [x] Saat ada slot, tugas terjadwal yang siap berjalan sesuai prioritas dan urutan pembuatan. Reservasi serentak tetap mematuhi batas worker dan tidak menggandakan tugas. Sesi aktif dipertahankan. [Panduan](smart-queue.md) · [Tes gabungan dengan ORK-001](../tests/test_scheduler.py) · [Hasil verifikasi](verification.md#smart-queue-dan-review-dependensi).

### Monitor

Empat hasil berikut sudah tercatat dalam [panduan Monitor](monitor.md) dan [hasil pengujian](verification.md#monitor-dan-kapasitas-worker).

- [x] **Batas worker paralel** dapat diatur dari 1 sampai 32 dengan nilai awal 4. Penurunan batas mempertahankan sesi yang sedang aktif.
- [x] **Pelacakan penggunaan Codex** menampilkan kuota lokal, waktu reset bila tersedia, token per percakapan Ork yang terukur, dan total tercatat.
- [x] **Peringatan disk** muncul saat volume data Ork mencapai ambang pemakaian. Nilai awal 90%.
- [x] **Peringatan CPU** muncul saat beban seluruh komputer mencapai ambang secara berkelanjutan. Nilai awal 90% selama sekitar 20 detik.

**Tindak lanjut dokumentasi ORK-010.** Sematkan tangkapan layar **Monitor** dan **Atur batas** yang sudah diambil ke panduan setelah memeriksa data yang terlihat.
