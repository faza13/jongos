# Menelusuri pemanggil endpoint lintas proyek

[Indeks dokumentasi](README.md) · [Pendaftaran proyek](panduan-penggunaan.md#menggunakan-proyek-sendiri)

Sebelum mengubah kontrak API, jalankan `ork graph` di terminal kontrol. Ork membaca file sumber lokal di root alias aktif, termasuk perubahan yang belum di-commit. Pemindaian tidak menulis ke proyek, menjalankan kode proyek, atau menghubungi layanan.

## Cari dampak perubahan

1. Periksa alias dengan `ork project list`. Sertakan proyek penyedia API dan calon pemanggilnya.
2. Ganti `api` dan `ui` dengan alias yang sesuai. Ulangi `--project` untuk setiap alias.

   ```sh
   ork graph --project api --project ui --endpoint 'GET /orders/:id'
   ```

3. Buka file di `impact.definitions` untuk memeriksa deklarasi rute. Periksa setiap lokasi di `impact.callers` sebelum mengubah kontrak. `project` menunjukkan alias, `path` relatif terhadap root proyek, dan `line` dimulai dari 1.
4. Periksa `truncated`, `omitted`, dan `limitations`. Daftar kosong berarti pemindaian tidak menemukan kecocokan dalam cakupan tersebut. Pemanggil lain masih mungkin ada.

Misalnya, baris pertama `api/router.go` berisi `router.GET("/orders/:id", show)`. Baris pertama `ui/client.ts` berisi ``await $fetch(`/orders/${id}`)``. Hasil memuat deklarasi di `router.go` dan satu entri berikut di `impact.callers`.

```json
{
  "source": "service:ui",
  "target": "endpoint:GET /orders/:param",
  "kind": "calls",
  "project": "ui",
  "path": "client.ts",
  "line": 1
}
```

Untuk mencari semua metode pada jalur yang sama, jalankan `ork graph --endpoint '/orders/{id}'`. Tanpa `--project`, Ork memeriksa alias aktif dalam urutan nama hingga batas pemindaian. Tanpa `--endpoint`, `ork graph` mengembalikan peta dengan `impact` bernilai `null`.

## Meminta bantuan Claudia

> Claudia, periksa dampak perubahan GET /orders/:id di api dan ui. Tunjukkan definisi, layanan pemanggil, file dan nomor baris. Jelaskan yang masih perlu diperiksa.

Claudia memakai MCP `project_graph` dengan `projects` berisi alias yang dipilih. Jika `endpoint` dipakai, alat ini mengembalikan relasi `defines` dan `calls` yang cocok di `edges`. MCP mengirim hingga 50 relasi dan simpul terkait per halaman. Claudia mengisi `offset` dengan `next_offset` sampai nilainya `null`. Setiap halaman membaca ulang sumber. Ulangi pencarian jika file berubah selama pemeriksaan.

## Baca peta

`nodes` memuat `id`, `kind`, dan `name`. Setiap relasi di `edges` menghubungkan ID `source` dan `target` dengan bukti file dan baris. Opsi `--endpoint` menambahkan ringkasan `impact` tanpa menyaring peta.

| Relasi | Asal dan tujuan | Bukti |
|---|---|---|
| `contains` | `project` ke `service` | Temuan pertama di `services/NAMA/`, `apps/NAMA/`, atau `cmd/NAMA/`. Di luar pola itu, layanan memakai alias proyek. |
| `defines` | `service` ke `endpoint` | Deklarasi Go seperti `GET`, `Group`, dan `HandleFunc`, atau Laravel seperti `Route::get` dan `Route::prefix`. |
| `calls` | `service` ke `endpoint` | Panggilan seperti `fetch`, `$fetch`, `useFetch`, `axios.get`, dan `http.Get` di Go. |
| `uses` | `service` ke `database` | Kolom `reference` pada simpul tujuan membedakan `driver` dari `sql.Open`, `connection` dari `DB::connection`, dan `table` dari SQL atau pemanggilan seperti `DB::table`. |

Ork menyatukan parameter satu segmen seperti `:id`, `{order}`, dan `${orderId}` menjadi `:param`. Pencarian `GET /orders/:id` juga mencakup `GET /orders/42`. Kedua jalur ini tetap punya ID simpul berbeda. Metode rute `ANY` cocok dengan semua metode. Periksa alamat tujuan di kode karena Ork membuang nama host, query, dan fragmen. Nama tabel atau koneksi yang sama bisa merujuk ke server berbeda.

## Periksa cakupan hasil

Ork membaca sumber UTF-8 berakhiran `.py`, `.go`, `.php`, `.sql`, `.ts`, `.tsx`, `.js`, `.jsx`, `.mjs`, dan `.vue`. Ork melewati repo Git bersarang, symlink, file dengan beberapa hard link, file khusus, dan nama tersembunyi. Filter nama juga melewati dependensi, hasil build, konfigurasi, tes, serta pola kredensial yang dikenali. Hasil hanya memuat nama dan lokasi yang dikenali. Hindari menaruh rahasia di nama file, jalur endpoint, atau nama koneksi.

Jika `truncated` bernilai `true`, kunci dalam `omitted` menunjukkan penyebabnya. Angka menunjukkan berapa kali Ork melewati data atau menghentikan penelusuran karena batas tersebut. Jumlah relasi yang terlewat bisa lebih besar.

| Kunci | Batas atau penyebab |
|---|---|
| `projects` | 20 proyek per perintah |
| `entries` | 30.000 entri direktori, termasuk nama yang disaring |
| `depth` | 20 tingkat direktori di bawah root |
| `files` | 2.000 kandidat file sumber |
| `file_bytes` | 256 KiB per file |
| `bytes` | 16 MiB total sumber |
| `edges` | 4.000 relasi, termasuk `contains` |
| `unavailable` | Root berubah menjadi symlink, file gagal dibaca, atau teks tidak valid sebagai UTF-8 |

Jika batas gabungan tercapai, ulangi perintah dengan lebih sedikit alias.

Pengenalan pola membatasi jalur hingga 1.024 karakter dan segmen literal hingga 64 karakter. Ork memeriksa hingga 1.024 karakter dalam objek opsi pemanggilan. Pola yang tidak dikenali tidak menambah hitungan `omitted`. Untuk awalan implisit Laravel, URL gabungan, opsi dari variabel, atau fungsi pembungkus, telusuri juga kode secara langsung.

## Memilih tes dari perubahan

Untuk proyek Python, peta juga mengenali deklarasi fungsi dan kelas (`declares`), beberapa pendaftaran perintah CLI atau alat MCP dengan nama literal (`exposes`), deklarasi rute seperti `@router.get("/orders/{id}")` dan panggilan seperti `requests.get("/orders/7")`. Kode Python dibaca melalui AST tanpa mengimpor modul proyek. Kode yang belum valid atau pemanggilan dinamis dapat terlewat.

Gunakan [katalog proyek](katalog-proyek.md) untuk membandingkan sumber dengan salinan kerja. Ganti alias, path, ID tugas dan ID permintaan sesuai proyekmu.

```sh
ork catalog impact api --path main.py --include ui
ork catalog impact api --task TASK --include ui
ork catalog impact api --request R1 --include ui
```

- `root` memeriksa path pilihan pada sumber. `checkout` memakai perubahan aktual pada salinan tugas. `integration` merakit ulang hasil tugas tulis dalam permintaan yang laporannya siap. Salinan gabungan sementara dibuang setelah pemindaian. Operasi ini tidak menjalankan atau mengonfirmasi tes gabungan.
- `--include` menambah alias yang dipindai, misalnya pemanggil FE. Ork membandingkan definisi dan pemanggil dengan path dan titik masuk pada peta fitur. `suggestions` menggabungkan lokasi untuk ID tes yang sama di satu proyek. `reviewed` mencatat ketersediaan aturan yang ditinjau. Periksa lagi filter peran dan path melalui `ork verify preview`.
- Bila rute baru belum dipetakan, rute dihapus, pemanggil dinamis atau pemindaian terpotong, pertimbangkan `wider_suite`. Hasil kosong tidak mengubah rencana atau menghapus pemeriksaan wajib. Tes pada alias lain memerlukan penugasan pada proyek yang sesuai.
