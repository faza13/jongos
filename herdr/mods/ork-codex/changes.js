import { card, col, row, line, body, button, section, click, icon } from "./ui.js";

const size = bytes => Number.isFinite(bytes)
  ? bytes < 1024 ? bytes + " B" : Math.ceil(bytes / 1024) + " KiB" : "Belum terukur";
const changeType = {added: "Ditambah", modified: "Diubah", deleted: "Dihapus", blocked: "Dilindungi"};

function fileView(t, file, i, preview) {
  const selected = i === preview.index;
  const box = col(5).pt(6).border_t(1).border_color(t.border);
  box.child(click(row(), t, "file-" + i, () => {
    preview.index = selected ? null : i;
    preview.page = 0;
  }).child(icon(selected ? "chevron-down" : "chevron-right", t.muted))
    .child(body(file.task_id ? file.task_id + " · " + file.path : file.path, t.foreground).flex_1())
    .child(line(changeType[file.status] || file.status, file.violations?.length ? t.ansi1 : t.accent, 11)));
  if (!selected) return box;
  for (const issue of file.violations || []) box.child(body(issue, t.ansi1));
  if (file.before || file.after) {
    const info = entry => entry ? entry.mode + " · " + size(entry.size) : "—";
    box.child(body(info(file.before) + " → " + info(file.after), t.muted));
  }
  if (file.truncated) return box.child(body("Diff terlalu besar. Periksa salinan kerja.", t.blocked));
  if (file.binary) return box.child(body("File biner. Periksa salinan kerja.", t.blocked));
  if (!file.diff) return box.child(body("Tidak ada selisih teks yang bisa ditampilkan.", t.muted));
  const lines = file.diff.split("\n"), pos = preview.page * 60;
  for (const text of lines.slice(pos, pos + 60)) {
    const color = text.startsWith("+") ? t.done : text.startsWith("-") ? t.ansi1 :
      text.startsWith("@@") ? t.accent : t.muted;
    box.child(body(text || " ", color));
  }
  if (lines.length > 60) box.child(row()
    .child(button(t, "prev-diff", "Sebelumnya", pos > 0 && (() => preview.page--)))
    .child(line((preview.page + 1) + " / " + Math.ceil(lines.length / 60), t.muted))
    .child(button(t, "next-diff", "Berikutnya", pos + 60 < lines.length && (() => preview.page++))));
  return box;
}

export function diffView(t, view, task) {
  const preview = view.diff?.id === task.id ? view.diff : null;
  const ready = !view.busy && !view.error;
  const load = (group, rollback=false) => cx => {
    view.diff = null;
    const args = ["diff", task.id, rollback ? "--rollback" : "--preview"];
    if (group) args.push("--group");
    view.sync(cx, {args, result:data => {
      if (data.task_id !== task.id || !Array.isArray(data.files) || !data.fingerprint) throw new Error("diff");
      if (view.detail?.id === task.id) view.diff = {id:task.id, data, index:0, page:0};
    }});
  };
  const box = card(t).child(row()
    .child(line("Perubahan file", t.foreground).font_semibold().flex_1())
    .child(button(t, "preview-diff", preview ? "Muat ulang" : "Lihat diff", ready && load(false))));
  if (!preview) return box;
  const {data, confirm} = preview;
  if (!data.decision && data.related_ids?.length) box
    .child(body("Proyek ini juga diubah oleh " + data.related_ids.join(", ") + ". Tinjau bersama sebelum menerapkan.",t.muted))
    .child(button(t,"group-diff","Tinjau bersama",ready && load(true)));
  if (data.task_ids?.length > 1) box.child(body("Kelompok tugas · " + data.task_ids.join(", "),t.accent));
  for (const issue of data.violations || []) box.child(body(issue, t.blocked));
  data.files.forEach((file, i) => box.child(fileView(t, file, i, preview)));
  if (data.interrupted && !data.rollback) {
    if (data.task_ids?.includes(task.id))
      box.child(button(t, "rollback-diff", "Tinjau pemulihan", ready && load(false,true)));
    return box;
  }
  if (data.decision) {
    const labels = {applied:"Sudah diterapkan.", rejected:"Sudah ditolak.", restored:"Sudah dipulihkan."};
    box.child(body(labels[data.decision], t.muted));
    if (data.decision === "applied" && data.checkpoint)
      box.child(button(t, "rollback-diff", "Tinjau pemulihan", ready && load(false,true)));
    return box;
  }
  if (data.rollback) {
    let label = "Pulihkan ke sumber";
    if (data.interrupted) {
      box.child(body(data.committed ? "Keputusan sudah tercatat. Isi sumber dipertahankan." :
        "Kembalikan file ke keadaan sebelum operasi terputus.", t.blocked));
      if (data.backup) box.child(body("Cadangan · " + data.backup, t.muted));
      if (data.unverified_directories?.length)
        box.child(body("Direktori tanpa catatan identitas tetap disimpan. Periksa " +
          data.unverified_directories.join(", ") + ".", t.blocked));
      label = data.committed ? "Bersihkan sisa cadangan" : "Batalkan perubahan parsial";
    } else box.child(body("Pemulihan mencakup semua file yang diterapkan bersama.", t.blocked));
    if (data.can_restore) box.child(button(t,"restore-diff",label,ready && (cx => {
      if (view.detail?.id !== task.id || view.diff !== preview) return;
      view.diff = null;
      view.sync(cx,{args:["diff",task.id,"--restore",data.fingerprint],result:reply => {
        if (reply.decision !== (data.interrupted ? "recovered" : "restored"))
          throw new Error("restore");
        view.message = reply.committed ? "Sisa cadangan dibersihkan." : "File sumber dipulihkan.";
      }});
    }),true));
    return box;
  }
  if (!data.can_apply && !data.can_reject)
    return box.child(body("Periksa cakupan, sumber dan review akhir sebelum mengambil keputusan.", t.muted));
  if (!confirm) return box.child(row().justify_end()
    .child(button(t, "reject-diff", "Tolak", ready && data.can_reject && (() => {preview.confirm = "reject";})))
    .child(button(t, "apply-diff", "Terima", ready && data.can_apply && (() => {preview.confirm = "apply";}), true)));
  const apply = confirm === "apply";
  return box.child(body(apply ? "Terapkan seluruh perubahan ke sumber proyek " + task.project + "?" :
    "Tolak seluruh perubahan? Salinan kerja tetap disimpan.", t.blocked))
    .child(row().justify_end()
      .child(button(t, "cancel-diff", "Batal", () => {preview.confirm = null;}))
      .child(button(t, "confirm-diff", apply ? "Terapkan ke sumber" : "Konfirmasi tolak", ready && (cx => {
        if (view.detail?.id !== task.id || view.diff !== preview || confirm !== preview.confirm) return;
        view.diff = null;
        view.sync(cx, {args:["diff",task.id,"--" + confirm,data.fingerprint,...(data.task_ids ? ["--group"] : [])], result:reply => {
          if (reply.decision !== (apply ? "applied" : "rejected")) throw new Error("decision");
          view.message = apply ? "Perubahan diterapkan ke sumber." : "Perubahan ditolak.";
        }});
      }), true)));
}

export function cleanupView(t, view) {
  const plan = view.cleanup;
  const ready = !view.busy && !view.error;
  const box = card(t).child(row()
    .child(line("Salinan kerja", t.foreground).font_semibold().flex_1())
    .child(button(t, "preview-cleanup", plan ? "Muat ulang" : "Periksa ruang", ready && (cx => {
      view.cleanup = null;
      view.sync(cx, {args:["cleanup","--preview"], result:data => {
        if (!Array.isArray(data.checkouts) || !data.digest) throw new Error("cleanup");
        if (view.tab === "Monitor") view.cleanup = {...data, selected:new Set()};
      }});
    }))));
  if (!plan) return box.child(body("Lihat ruang yang bisa dibebaskan tanpa menghapus file.", t.muted));
  const finished = plan.sessions.filter(a => !a.active && a.task_id);
  box.child(body("Bisa dibebaskan · " + size(plan.reclaimable_bytes), t.accent))
    .child(body(finished.length + " sesi berakhir. Riwayat tetap disimpan.", t.muted));
  if (finished.length) box.child(button(t,"show-finished",plan.show ? "Tutup daftar sesi" : "Lihat sesi",
    () => {plan.show = !plan.show;}));
  if (plan.show) for (const a of finished) box.child(body([a.display_name,a.task_id,a.state].join(" · "),t.muted));
  const candidates = plan.checkouts.filter(item => plan.selected.has(item.id));
  box.child(section(t, "Salinan", plan.checkouts.length));
  for (const item of plan.checkouts) {
    box.child(row().child(line(item.project + " · " + size(item.size_bytes), t.foreground).flex_1())
      .when(item.removable, el => el.child(button(t, "pick-" + item.id, plan.selected.has(item.id) ? "Dipilih" : "Pilih",
        ready && !plan.confirm && (() => {
          if (plan.selected.has(item.id)) plan.selected.delete(item.id);
          else plan.selected.add(item.id);
        }),plan.selected.has(item.id)))))
      .child(body(item.id + " · " + item.checkout, t.muted));
    if (!item.removable) box.child(body(item.reason || "Dilindungi", t.blocked));
  }
  if (!candidates.length) return box;
  if (!plan.confirm) return box.child(button(t,"delete-selection","Hapus pilihan",ready && (() => {plan.confirm = true;})));
  const ids = candidates.map(item => item.id);
  return box.child(body("Hapus permanen salinan " + ids.join(", ") + "?", t.ansi1))
    .child(row().justify_end()
      .child(button(t,"cancel-cleanup","Batal",() => {plan.confirm = false;}))
      .child(button(t,"confirm-cleanup","Ya, hapus",ready && (cx => {
        if (view.tab !== "Monitor" || plan !== view.cleanup || !plan.confirm) return;
        view.cleanup = null;
        view.sync(cx,{args:["cleanup","--apply","--confirm",plan.digest,...ids.flatMap(id => ["--id",id])],
          result:reply => {view.message = reply.removed.length + " salinan dihapus · " + size(reply.removed_bytes);}});
      }),true)));
}

export function reviewView(t, view, task) {
  const box = card(t).child(line("Review kode otomatis", t.foreground).font_semibold());
  const ready = !view.busy && !view.error;
  if (!task.code_review) {
    return box.child(body("Setelah laporan lulus, reviewer independen memakai satu slot worker untuk memeriksa perubahan dan tes.",t.muted))
      .child(button(t,"enable-review","Aktifkan review kode",ready && (cx => {
        if (view.detail?.id !== task.id || view.data.byId.get(task.id)?.revision !== task.revision) return;
        view.sync(cx,{args:["code-review","enable",task.id,String(task.revision)],
          result:data => {if (data.enabled) view.message = "Review kode aktif untuk tugas ini.";}});
      })));
  }
  const round = task.code_review;
  if (!round.review_task_id) return box.child(body("Aktif · Menunggu laporan pelaksana.", t.accent));
  const reviewer = view.data.byId.get(round.review_task_id);
  const result = reviewer?.report?.outcome || round.state;
  box.child(body("Putaran " + round.round + " · " + result, result === "PASS" ? t.done : t.blocked));
  if (reviewer) box.child(button(t, "open-review", "Lihat tugas reviewer", () => view.select(view.tab, {id:reviewer.id})));
  else box.child(body(round.review_task_id,t.muted));
  return box;
}
