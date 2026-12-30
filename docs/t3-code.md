# Claudia per proyek di T3 Code

[Indeks](README.md) · [Backlog ORK-048 sampai ORK-059](backlog.md#claudia-per-proyek-di-t3-code) · [Mockup interaktif](t3-code/ork-t3.html)

**Status usulan.** Pengguna tetap bekerja di kolom chat T3 Code. Setiap proyek memiliki satu thread Claudia. Dari panel kanan, pengguna bisa membuka thread agen, memberi arahan langsung dan menyelesaikan konflik beberapa tugas tanpa kehilangan draf chat. Semua label tambahan di T3 Code memakai bahasa Inggris.

Mockup menggunakan data contoh. Untuk mencobanya, buka berkas `docs/t3-code/ork-t3.html` di browser dari salinan lokal repo. Pilih **Demo scenarios → Claudia · Two tasks** atau **BE-02 · Direct instruction**. Simulasi ini tidak membuka sesi agen, mengubah konfigurasi, atau menulis ke repo contoh.

![Thread Claudia di Academic dengan dua tugas dan empat konflik di panel kanan](t3-code/claudia.png)

## Satu repo dengan dua tugas aktif

Contoh permintaan di thread Claudia proyek **Academic**.

> Work on course registration and tuition payments in parallel in the Academic repo. Assign 2 backend and 3 frontend agents to each task.

| Tugas di panel | BE-01 | BE-02 | FE-01 | FE-02 | FE-03 |
|---|---|---|---|---|---|
| T-01 · Course registration | Registration API | Credit validation | Registration form | Course table | Class calendar |
| T-02 · Tuition payments | Billing API | Payment checks | Invoice list | Payment methods | Payment receipt |

**T-01 dan T-02 masing-masing mewakili satu permintaan Ork** (`request_id`). Setiap baris berisi lima penugasan worker dengan `task_id` tersendiri. Dengan begitu, satu sesi aktif per penugasan tetap sesuai dengan [skema Ork](../ork/schema.sql). Label seperti BE-02 hanya berlaku di dalam kelompoknya. Memilih **T-02 → BE-02** membuka pemeriksaan pembayaran, sedangkan **T-01 → BE-02** membuka validasi kredit.

Setiap penulis memakai [salinan kerja dan cakupan file sendiri](local-write.md). [Smart Queue](smart-queue.md) tetap menghitung slot, dependensi, QA dan reviewer. Mockup mengasumsikan sepuluh slot pelaksana tersedia. Dengan [batas bawaan empat worker](monitor.md#mengatur-batas), panel harus membedakan agen yang bekerja dari penugasan yang menunggu slot.

## Model Claudia dan agen

Usulan untuk proyek T3 Code baru memakai **Provider default** bagi worker. Misalnya, saat bawaan Codex adalah GPT-6.3 Astra Medium, mengganti Claudia dari GPT-6.3 Astra Ultra ke GPT-6.4 Astra Ultra tetap memberi worker baru GPT-6.3 Astra Medium selama bawaan Codex tetap sama. Nama dan tingkat penalaran ini hanya contoh simulasi. Agar sejalan dengan [Herdr](model.md#bawaan-subagen-codex), **Provider default** untuk worker Codex perlu mengutamakan `[agents].default_subagent_model` dan `[agents].default_subagent_reasoning_effort` di `config.toml`. Gunakan nilai utama untuk setiap nilai yang belum diatur.

| Pilihan | Dampak yang diharapkan |
|---|---|
| **Provider default** | Ikuti provider Claudia kecuali peran memilih provider lain. Gunakan model dan tingkat penalaran bawaan provider tersebut. |
| **Follow Claudia** | Ikuti provider, model dan tingkat penalaran Claudia dalam proyek tersebut saat peluncuran. |
| **Custom** | Pakai kombinasi yang dipilih untuk peran dalam satu proyek. |
| **This task** | Timpa pilihan peran untuk satu penugasan. Menghapus pilihan ini mengembalikan aturan peran. |

Pengguna juga bisa menyebut ketiganya secara eksplisit, misalnya *Use Codex Astra 6.3 High for T-01 BE-02*. Tampilkan target dan sumber pilihan sebelum peluncuran. Jika hanya BE-02 disebut dan ada dua kandidat, minta pengguna memilih tugas. Perubahan untuk penugasan berikutnya mempertahankan sesi aktif. Ketersediaan model harus diperiksa pada provider tujuan.

## Saat pengguna memberi arahan langsung

Pengguna membuka **Agents → T-01 → BE-02** dan menulis *Lower the semester credit limit from 24 to 22. Leave the other registration rules unchanged.* Agen menerima pesan di thread sendiri. Ork meneruskan perubahan aturan beserta sumber dan revisinya ke Claudia proyek itu secara otomatis. Pertanyaan biasa tetap menjadi diskusi.

| Status panel | Bukti yang diperlukan |
|---|---|
| **Sent to BE-02** | Pesan sampai ke thread tujuan. Perubahan batas kredit menunggu pemeriksaan Claudia. |
| **Synced with Claudia** | Claudia mencatat arahan dan worker terkait mengakui revisi yang sesuai. Hasil implementasi masih harus diuji. |
| **Conflict with BE-01** | Validator diminta memakai 22, sedangkan API masih harus mempertahankan 24. Tampilkan kedua sumber dan tunggu pilihan pengguna. |

Setelah **Sent**, hasil pemeriksaan bisa langsung **Synced** atau **Conflict**. Jika Claudia terputus, simpan arahan sebagai tertunda. Kirim ulang dengan ID yang sama setelah tersambung. [Lihat tiga keadaan panel BE-02](t3-code/arahan.png).

## Saat Claudia menangani empat konflik

Tab **Conflicts** mengelompokkan masalah per tugas. Klik judul untuk melihat pilihan atau nama agen untuk membuka thread sumber. **Agents** tetap menampilkan seluruh tim. **Resolved** menyimpan keputusan, sumber dan riwayat revisi.

| Tugas | Aturan | Instruksi pertama | Instruksi kedua |
|---|---|---|---|
| T-01 | Semester credit limit | BE-02 · 22 credits | BE-01 · 24 credits |
| T-01 | Overlapping classes | FE-02 · Warn only | FE-01 · Block submission |
| T-02 | Invoice visibility | FE-01 · Unpaid only | BE-01 · All invoices |
| T-02 | Receipt availability | FE-03 · On submission | BE-02 · After verification |

Memilih **Use 22 credits** menyelaraskan API dan validator T-01. Setelah keduanya mengakui arahan, **Conflicts** turun dari 4 ke 3 dan **Resolved** naik dari 0 ke 1. T-02 masih memiliki dua konflik. **Undo** membuka kembali keputusan melalui revisi baru. Riwayat dan perubahan file yang sudah terjadi tetap ada. [Bandingkan kedua tampilan panel](t3-code/konflik.png).

Selama aturan belum disepakati, tahan perubahan yang bergantung padanya. Pekerjaan independen dapat berlanjut. Bila bagian yang terdampak tidak bisa dipisahkan dengan aman, tahan penugasan terkait dan jelaskan alasannya. Keputusan tentang aturan tidak memperluas izin file atau menggantikan review, konfirmasi tes gabungan, penerapan maupun publikasi.

## Batas implementasi

Ork saat ini memakai satu koordinator aktif per basis data. [Pengaturan model Herdr](model.md) berlaku lintas proyek dengan urutan tugas → peran → bawaan provider Claudia. **Ikuti Claudia** tersedia sebagai pilihan eksplisit di Herdr. [Pesan antar-worker](kolaborasi.md) dibatasi pada permintaan yang sama. Hanya Claudia yang dapat [merevisi arahan melalui `steer`](recovery.md#meminta-revisi-saat-tugas-ditinjau). [Pemeriksaan konflik file](workflow.md#memeriksa-konflik-file) menangani jalur yang bertumpang tindih. Dua file berbeda masih bisa menerapkan batas kredit yang bertentangan.

**Usulan pembagian kerja.** Ork menyimpan penugasan, revisi, keputusan dan bukti. T3 Code menyediakan thread, kolom chat dan navigasi. Langkah pertama [ORK-048](backlog.md#ork-048-uji-jalur-integrasi-t3-code) menguji apakah antarmuka yang tersedia cukup untuk memasang panel dan menerima arahan sebelum agen bertindak. Jika perlu perubahan T3 Code, batasi pada penghubung dan panel yang dapat dinonaktifkan. Uji ulang saat versi T3 Code berubah. Sampai ada bukti langsung, dukungan panel terintegrasi dan sinkronisasi otomatis masih berupa rancangan.
