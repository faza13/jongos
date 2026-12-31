# Meninjau dan menerapkan hasil tugas tulis

Jalankan perintah di terminal kontrol terpisah. Gunakan ID tugas tulis dari `ork status`.
Satu keputusan menerima atau menolak berlaku untuk semua perubahan dalam satu tugas. Setelah menerapkan, kamu dapat [meninjau pemulihan](#restaurasi-setelah-penerapan).
Review akhir oleh Claudia mempertahankan hasil di [salinan kerja](local-write.md).

Di **Board → Detail tugas → Lihat diff**, buka nama file untuk membaca perubahan dalam wadah monospace bernomor baris dengan sorotan warna tipis untuk baris penambahan (`+`), penghapusan (`-`) dan header hunk (`@@`). Untuk diff yang panjang, gunakan **Sebelumnya** dan **Berikutnya**. Periksa file biner atau teks yang terpotong langsung di salinan. Jika semua pemeriksaan lulus, pilih **Terima → Terapkan ke sumber** atau tombol destruktif **Tolak → Konfirmasi tolak**. Gunakan **Muat ulang** bila sumber atau salinan berubah.

Pada review dan sesudahnya, periksa `violations`. Ork memeriksa lagi isi yang dilaporkan dan [bukti wajib](verifikasi-tugas.md#konfirmasi-manual-dan-penghambat-review) di pratinjau dan saat penerapan. Mengganti isi pada jalur yang sama atau menghapus artefak wajib dapat menahan penerapan meski tugas sudah `done`.

## Periksa pratinjau

1. Ganti `ID_TUGAS` dengan ID tugas yang memiliki izin file.

   ```sh
   ork diff ID_TUGAS
   ```

   `ork diff ID_TUGAS --preview --json` memberikan hasil yang sama. Pratinjau tidak
   mengubah sumber, indeks Git, salinan, atau keputusan. Isi diff bisa memuat informasi privat.

2. Cocokkan `project`, `base_sha`, dan `report_id` dengan tugas. Periksa setiap entri
   dalam `files`. Kolom `path` berisi jalur relatif. Kolom `status` menunjukkan file baru
   (`added`), diubah (`modified`), dihapus (`deleted`), atau diblokir (`blocked`).
   Penggantian nama muncul sebagai penghapusan dan penambahan.
3. Baca `diff`. Baris berawalan `-` berasal dari sumber. Baris berawalan `+` berasal dari
   salinan. Untuk file yang bisa diperiksa, bandingkan `before` dan `after`. Keduanya
   memuat izin `mode` dalam oktal, ukuran `size` dalam byte, dan `sha256`.
   Nilai `null` berarti file tidak ada pada sisi itu.
4. Jika `diff` kosong, periksa perubahan izin dan ukuran. Untuk `binary=true` atau
   `truncated=true`, periksa file langsung di **Board → Detail tugas → Folder kerja**
   sebelum memutuskan. Ork melewati tampilan teks biner dan teks dengan ukuran gabungan
   di atas 256 KiB per file. Sidik jari tetap mencakup seluruh isi.
5. Periksa `violations` pada tugas dan pada setiap file. Ork menyembunyikan isi file yang
   diblokir. Jika pemeriksaan folder gagal, daftar `files` bisa kosong. Tunggu status
   `state="done"` dan periksa `can_apply` atau `can_reject` sebelum memilih tindakan.

## Pilih satu tindakan

Salin nilai lengkap `fingerprint` dari pratinjau yang sudah kamu periksa untuk mengganti
`FINGERPRINT`. Jangan mengambil sidik jari baru secara otomatis saat menjalankan tindakan.

- Jika `can_apply=true`, jalankan `ork diff ID_TUGAS --apply FINGERPRINT` untuk menerapkan
  perubahan ke sumber. `--accept` memiliki arti yang sama. Hasilnya `decision="applied"`.
  Periksa file di sumber. Untuk Git, gunakan `git status` dan `git diff`. File baru bisa
  berstatus untracked. Perintah `ork diff` tidak melakukan stage, commit, atau push.
- Jika `can_reject=true`, jalankan `ork diff ID_TUGAS --reject FINGERPRINT` untuk menolak.
  Hasilnya `decision="rejected"`. Sumber tetap utuh.

Kedua tindakan mempertahankan salinan dan status `done`. Setelah itu, `ork diff ID_TUGAS`
menampilkan keputusan, `fingerprint`, dan daftar `paths`. Ork tidak menyimpan teks diff
dalam keputusan. Nilai `files` menjadi `[]` dan kedua tindakan dinonaktifkan.

## Jika Ork memblokir tindakan

| Kondisi | Langkah berikutnya |
| --- | --- |
| Pratinjau usang | Jalankan `ork diff ID_TUGAS` lagi. Baca ulang perubahan, cakupan, dan laporan. |
| File di luar izin, tautan, file khusus, atau laporan berbeda | Periksa sumber dan salinan. Gunakan tugas baru jika cakupan berubah. |
| Git berubah | Periksa HEAD, perubahan lokal, file yang diabaikan Git di tujuan, dan indeks worktree. Ork membandingkan byte file sumber dengan blob basis. Filter Git atau konversi akhir baris bisa membuatnya berbeda. |
| Folder biasa berubah | Simpan pekerjaan lokal. Jika basis berubah, buat tugas baru dari sumber terkini. Perubahan di luar daftar izin juga mengubah sidik jari folder. |
| Beberapa tugas tulis dalam satu permintaan | Tunggu [tes gabungan dan review akhir](local-write.md) semua tugas terkait. Saat menerapkan tugas pertama, Ork memeriksa hasil gabungan dan mencatat hash tiap hasil. Untuk tugas berikutnya, Ork mencocokkan hasilnya dengan hash itu dan memeriksa basis sumber lagi. |

Untuk satu tugas tulis, Ork mencocokkan isi dengan hash yang dicatat saat review akhir.
Hasil lama tanpa hash tersebut tidak bisa diterapkan lewat panel atau CLI. Pertahankan salinan dan periksa hasil lama secara terpisah.

## Menerapkan beberapa tugas pada satu proyek

Jika `related_ids` terisi, klik **Tinjau bersama** atau jalankan perintah berikut. Ganti `FINGERPRINT` dengan nilai pratinjau gabungan setelah memeriksa seluruh file.

```sh
ork diff ID_TUGAS --group
ork diff ID_TUGAS --group --apply FINGERPRINT
```

Pratinjau menampilkan `task_ids` dan `task_id` pada setiap file. Ork memeriksa semua hasil tanpa keputusan pada proyek dan permintaan yang sama. Jalur yang bertumpang tindih, basis berbeda atau perubahan setelah pratinjau menghentikan penerapan. Ork menerapkan semua jalur bersama lalu mencatat keputusan per tugas. Dengan begitu, perubahan pertama tidak membuat basis tugas kedua usang.

Untuk menolak satu tugas, buka pratinjau tunggal tanpa `--group`, gunakan nilai `fingerprint` tunggal, lalu tinjau ulang sisa hasil sebelum menerapkan. Uji kembali kombinasi yang akan digunakan jika ada hasil yang ditolak. Ulangi pemeriksaan terpisah untuk setiap proyek lain.

## Jika penerapan terhenti

Hindari mengedit sumber selama penerapan. Ork memeriksa ulang tujuan dan menyimpan
file lama sementara di `.ork-diff-*` di akar sumber. Sistem file perlu mendukung
tautan keras untuk memasang file tanpa menimpa file baru. Ork membuat folder induk
yang diperlukan dan mempertahankan folder lama setelah penghapusan file.

Jika folder induk belum ada, Ork membuatnya di cadangan, mencatat perangkat
dan inode di `created.json`, lalu memindahkannya tanpa menimpa folder lain.
Langkah ini memerlukan `renameatx_np` di macOS atau `renameat2` di Linux
dengan dukungan pemindahan eksklusif. Jika tidak tersedia, penerapan yang
memerlukan folder baru berhenti. Saat pemulihan, Ork hanya menghapus folder
kosong yang identitasnya masih cocok. Folder pengganti dan isi lokal tetap ada.
Hindari penyuntingan sampai selesai karena pemeriksaan identitas dan penghapusan
merupakan dua langkah terpisah.

Sebelum memindahkan file pertama pada `--apply` atau `--restore`, Ork mencatat
rencana dan titik pemulihan di basis data privat. Satu proyek hanya bisa menjalankan
satu keputusan diff pada satu waktu. Bila penulisan gagal, Ork mencoba membatalkan
perubahan dalam urutan terbalik. Bila proses berhenti mendadak atau pembatalan
gagal, Ork menahan keputusan berikutnya di proyek itu sampai kamu memeriksa rencana.
Membuka Ork kembali tidak mengubah file sumber.

Ork menyiapkan isi dan izin seluruh file sebelum mengubah sumber. Jika proses
berhenti tepat sebelum pengaturan izin, file sumber masih utuh. Pratinjau dapat
menampilkan daftar pemulihan kosong. Periksa `violations` dan konfirmasikan
pemulihan untuk menutup catatan operasi sebelum mencoba lagi.

Pada catatan lama, Ork mungkin sudah memindahkan file sebelumnya. Ork dapat
mengembalikan file itu jika isi file persiapan terakhir cocok, izinnya masih
sesuai saat dibuat, dan file itu belum dipasang. Jika pemeriksaan gagal,
pertahankan cadangan. Jangan mengubah izin file secara manual untuk memaksa
pemulihan.

Di **Board → Detail tugas → Lihat diff**, pilih **Tinjau pemulihan**.
Untuk operasi yang terputus, periksa daftar file dan lokasi cadangan. Tombol
**Batalkan perubahan parsial** mengembalikan keadaan sebelum operasi yang
terputus. Jika keputusan sudah tersimpan, **Bersihkan sisa cadangan** menjaga
hasil di sumber. Bila panel masih memakai versi lama, gunakan CLI berikut.

1. Hentikan penyuntingan dan simpan salinan aman dari sumber serta folder cadangan.
2. Jalankan `ork diff ID_TUGAS --rollback`. Untuk diff gabungan gunakan salah satu
   ID tugas dalam kelompok tanpa `--group`. Periksa `interrupted`, `committed`,
   `task_ids`, `files`, `backup` dan `violations`. Gunakan pratinjau baru setelah
   pembaruan Ork. Pada operasi lama yang terputus, `unverified_directories`
   dapat memuat folder induk tanpa catatan identitas. Board menampilkan
   peringatan yang sama. Ork mempertahankannya karena folder itu mungkin
   sudah ada sebelum penerapan. Periksa isinya secara manual.
   - Jika `committed=false`, tindakan ini akan membatalkan operasi parsial.
     Untuk `interrupted=apply` sumber kembali seperti sebelum penerapan. Untuk
     `interrupted=restore` hasil penerapan dan titik pemulihan sebelumnya tetap tersedia.
   - Jika `committed=true`, Ork mempertahankan hasil keputusan dan membersihkan
     sisa cadangan. Untuk `interrupted=restore`, Ork juga menyelesaikan pembersihan
     folder kosong dari catatan penerapan, meski cadangan sudah terhapus.
3. Jika `can_restore=true` dan hasil sesuai, jalankan
   `ork diff ID_TUGAS --restore FINGERPRINT` menggunakan nilai dari langkah 2.
   Jawaban `decision=recovered` menandai selesainya pemulihan gangguan. Lihat
   keputusan tugas dengan `ork diff ID_TUGAS` sebelum mencoba operasi berikutnya.
   Mengulang konfirmasi yang sama segera setelah berhasil tidak menulis ulang file.
   Jika proses terhenti lagi, buat pratinjau baru.
4. Jika ada suntingan lain, cadangan berubah atau jalur meragukan, Ork menolak
   pemulihan. Pertahankan salinan lokal beserta cadangannya. Cocokkan `paths.json`
   dengan nomor file mulai dari nol. Misalnya, `0.old` menyimpan file lama jalur
   pertama dan `0.new` dapat berbagi isi dengan file yang terpasang. Pisahkan
   suntingan lokal sebelum meninjau ulang. Cadangan dari versi lama tanpa rencana
   tersimpan memerlukan pemeriksaan manual.

## Restaurasi setelah penerapan

Sebelum menerapkan file, Ork menyimpan isi lama, izin dan penanda file yang sebelumnya tidak ada di basis data privat Ork. Titik pemulihan mencakup satu penerapan, termasuk semua tugas pada diff gabungan. Titik ini tetap ada setelah pembersihan salinan. Perhitungkan ruang dan sifat rahasia isi file. Hanya penerapan baru yang memiliki titik pemulihan.

1. Pilih **Board → Detail tugas → Lihat diff → Tinjau pemulihan** atau jalankan `ork diff ID_TUGAS --rollback`. Periksa semua tugas, file dan perubahan balik.
2. Jika `can_restore=true`, pilih **Pulihkan ke sumber** atau jalankan `ork diff ID_TUGAS --restore FINGERPRINT` dengan nilai dari pratinjau pemulihan. Ork memeriksa kembali isi dan izin semua file. Perubahan baru, tautan, pergeseran HEAD atau perubahan indeks Git menghentikan pemulihan. Simpan pekerjaan terbaru secara terpisah dan tinjau ulang.
3. Pastikan `decision=restored` pada setiap tugas terkait. Ork memulihkan file yang terhapus, menghapus file yang ditambahkan serta mengembalikan isi dan izin sebelumnya. Ork mencoba menghapus hanya direktori yang dibuat oleh penerapan itu jika identitasnya masih cocok dan isinya kosong. Direktori yang sudah ada atau berisi file lain tetap dipertahankan. Ork menghapus isi titik pemulihan dari tabel setelah berhasil. Riwayat keputusan tetap ada. Untuk menerapkan hasil lain, mulai tugas baru.
