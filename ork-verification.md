# Verifikasi proyek Ork

Baca [peta fitur](ork-features.json) dan [panduan verifikasi](docs/verifikasi-tugas.md). Cocokkan alias dan revisi dengan `assignment.project_tools`. Gunakan hanya skenario yang sudah ditinjau pada `assignment.verification`. Simpan seluruh hasil uji di luar sumber dan salinan kerja.

- Untuk `inbox.manual-sync`, ikuti [contoh katalog](docs/katalog-proyek.md). Simulasi Node memeriksa satu panggilan setelah dua klik. Jangan menghubungi akun nyata.
- Untuk `review.content-change`, jalankan `python3 -B -m unittest tests.test_verification tests.test_changes` dengan Python Playwright. Periksa kegagalan pada build salah, perubahan isi dan artefak rusak.
- Untuk `integration.repair` dan `handoff.same-scope`, jalankan `python3 -B -m unittest tests.test_runs tests.test_scheduler tests.test_thread_delivery tests.test_handoff`. Periksa bahwa sumber tetap utuh dan izin tugas tidak bertambah. Untuk `integration_follow_up`, cocokkan ID tugas bantuan atau keputusan Inbox dengan linimasa.
- Untuk mengendalikan aplikasi contoh, baca [kontrak Lab](docs/laboratorium.md). Jalankan `python3 -B -m unittest tests.test_lab`. Periksa proses dengan port dan identitas build, migrasi SQLite, login fiktif dan pembersihan. Tes ini membuat server sementara sendiri.

Untuk mengulang empat contoh sekaligus di lokasi data sementara, jalankan `python3 -B -m tests.local_guides` dari sumber Ork tepercaya. Periksa empat hasil `PASS` dan batas audit.

Baca bukti dengan `ork verify status TASK`. Bandingkan dua ID lewat `--compare RUN_A RUN_B`. Jika ada kegagalan, periksa kondisi dan laporkan keterbatasan sebelum review.
