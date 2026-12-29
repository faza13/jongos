# Pengujian awal dengan PStack

Pada 28 Desember 2026, koordinator Codex t2 memulai dua worker terpisah sebelum membaca laporan mereka. Uji pertama berhenti di dialog folder. Setelah pengguna memilih trust untuk repo contoh, koordinator mengambil ulang hasil kedua terminal yang sama.

| Worker | Turn | HEAD | states.json |
|---|---|---|---|
| api · t3 | 1 | 9caa1f1ec61600f4307fd06fe691f97fdec54d94 | completed di baris 2, failed di baris 3 |
| ui · t6 | 1 | 7297fe5465fbc8fd462df5883c0a034011e2fa26 | completed di baris 2 |

Turn 2 koordinator menghasilkan selisih `failed`. Kedua checkout tetap bersih. Uji ini memeriksa adapter PStack bawaan. Hasil untuk ork dilaporkan terpisah.
