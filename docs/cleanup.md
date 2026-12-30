# Membersihkan salinan kerja Ork

Jalankan perintah dari terminal kontrol di luar folder kerja yang ingin dihapus. Simpan dahulu hasil yang masih diperlukan. Status `done` tidak memindahkan [perubahan lokal](local-write.md) ke proyek sumber.

Di **Monitor → Salinan kerja**, klik **Periksa ruang**. Klik **Lihat sesi** untuk memeriksa sesi yang berakhir. Periksa ID, lokasi dan ukuran tiap salinan. Klik **Pilih** pada salinan yang tidak diperlukan, kemudian **Hapus pilihan**. Periksa lagi daftar ID sebelum menekan **Ya, hapus**. Penghapusan permanen hanya berlaku untuk salinan yang dipilih. Riwayat sesi tetap tersedia. Jika data berubah, pilih **Muat ulang**.

## 1. Periksa sesi dan ruang yang bisa dibebaskan

```sh
ork cleanup --preview
```

`ork cleanup` juga menampilkan pratinjau. Kedua perintah ini tidak menghapus file atau menutup sesi.

| Kolom JSON | Cara membacanya |
|---|---|
| `sessions` | Lihat `id`, `task_id`, `display_name`, `active` dan status tugas `state`. Sesi yang sudah dilepas memiliki `active=false`. Semua sesi tetap disimpan sehingga `removable=false` dan `size_bytes=0`. |
| `checkouts` | Cocokkan `id` tugas, `request_id`, `project`, `kind` (`git` atau `folder`), `state`, `revision` dan lokasi `checkout`. Pilih hanya baris dengan `removable=true`. Baca `reason` untuk baris yang dilindungi. |
| `size_bytes` | Jumlah ukuran file biasa di salinan, termasuk file tersembunyi. Nilai `null` berarti Ork tidak dapat mengukur dengan aman. |
| `reclaimable_bytes` | Total perkiraan untuk seluruh salinan yang bisa dihapus. Ruang disk yang benar-benar bebas dapat berbeda karena cara sistem berkas menyimpan data. |
| `digest` | Nilai konfirmasi untuk seluruh pratinjau. Gunakan nilai lengkap ini, bukan `fingerprint` masing-masing salinan. |

Entri di `$ORK_HOME/checkouts` yang belum memiliki izin tercatat juga ditampilkan. Nilai `id` mengikuti nama entri. Ukuran dan revisi bernilai `null`. Kedua jenis entri berikut dilindungi dari penghapusan dan tidak dihitung dalam `reclaimable_bytes`.

- `preparing` berarti lokasi sudah dipesan. Tunggu persiapan yang masih berjalan. Jika terputus, ulangi [permintaan asal](local-write.md) dengan cakupan yang sama.
- `unregistered` berarti pemilik belum diketahui. Cocokkan lokasi dengan sesi dan proyek secara manual. Ork tidak menelusuri isi entri ini.

## 2. Pilih salinan yang sudah tidak terpakai

Ork hanya mempertimbangkan salinan tugas tulis dengan izin yang tercatat di `$ORK_HOME/checkouts/ID_TUGAS`. Lokasi bawaan berada di `~/.local/share/ork/checkouts/`. Ork menilai kesiapan dari status dan isi salinan tanpa batas umur. Folder tanpa catatan izin tidak masuk daftar.

- Tunggu sampai tugas berstatus `done`, `failed` atau `cancelled`. Periksa sesi yang masih aktif lewat `ork status`. Ikuti [panduan pemulihan](recovery.md) jika status sesi meragukan.
- Selesaikan [tugas yang bergantung pada hasil ini dan tes gabungan](smart-queue.md). Ork memeriksa rantai dependensi, tugas tulis lain dalam permintaan yang sama, jadwal dan keputusan terbuka.
- Untuk folder biasa, pastikan sumber masih cocok dengan sidik jari awal dan salinan sama dengan sumber. Ork melindungi perubahan meski sudah lolos review.
- Untuk Git, periksa `git status --ignored` dan `git reflog` di worktree. Ork memerlukan indeks dan file yang bersih serta `HEAD` terlepas di commit awal. Commit awal, riwayat `HEAD` yang tersedia dan `ORIG_HEAD` harus sudah masuk ke riwayat `HEAD` sumber. Ork memeriksa pendaftaran dua arah di `.git/worktrees/ID_TUGAS` pada repo utama. Ork melindungi worktree yang terkunci atau memakai susunan metadata lain.
- Jika lokasi berbeda, memuat symlink atau juga terdaftar sebagai proyek, periksa riwayat tugas. Jangan mengubah jalur di basis data untuk memaksa penghapusan.

## 3. Konfirmasi ID tugas

Penghapusan bersifat permanen. Hentikan penulisan ke salinan sebelum melanjutkan. Ork memeriksa ulang setiap pilihan, tetapi tidak dapat mengunci editor atau proses lain di luar Ork.

Ganti `ID_TUGAS` dan `DIGEST` dengan nilai dari pratinjau yang sama.

```sh
ork cleanup --apply --id ID_TUGAS --confirm DIGEST
```

Untuk memilih dua salinan, ulangi `--id` dengan ID yang berbeda.

```sh
ork cleanup --apply --id ID_TUGAS_1 --id ID_TUGAS_2 --confirm DIGEST
```

Jika pratinjau berubah atau ada ID ganda, tidak dikenal atau dilindungi, Ork menolak pilihan sebelum menghapus apa pun. Ambil pratinjau baru dan periksa lagi setiap ID. Untuk worktree, Ork menjalankan `git worktree remove` tanpa `--force`. File proyek sumber tetap di tempatnya.

## 4. Periksa hasil

Saat berhasil, JSON berisi `mode="apply"`, `digest`, daftar ID `removed` dan perkiraan ukuran total `removed_bytes`. Jalankan `ork cleanup --preview` lagi. Salinan yang berhasil dihapus tidak muncul lagi. Ork mempertahankan sesi, tugas, izin, laporan dan riwayat.

Jika pemeriksaan ulang atau penghapusan gagal, Ork berhenti pada ID tersebut. Salinan yang sudah dihapus tidak dapat dipulihkan oleh perintah ini. Periksa pesan kesalahan, isi folder yang tersisa dan **History**. Ork mencatat permintaan sebagai `cleanup_requested`, penghapusan sebagai `cleanup_removed` dan kegagalan yang ditangani sebagai `cleanup_failed`. Jika proses terputus setelah permintaan tercatat, cocokkan riwayat dengan kondisi disk sebelum mengambil pratinjau baru.
