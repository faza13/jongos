import { modelSettings } from "./providers.js";
import { automationSettings } from "./automation.js";
import { cleanupView } from "./changes.js";
import { div } from "gpui-kit";
import { notify, shared, setShared } from "herdr";
import { row, col, card, fold, line, body, dot, button, callout, stamp, scroll } from "./ui.js";

const HOST = "ork-codex.system";
const percent = n => Number.isFinite(n) && n >= 0 && n <= 100;
const decimal = n => String(Math.round(n * 10) / 10).replace(".", ",");
const gb = bytes => decimal(bytes / 1e9) + " GB";
const tokens = n => Number.isSafeInteger(n) ? String(n).replace(/\B(?=(\d{3})+(?!\d))/g, ".") : "—";

export function hostState() {
  const sample = shared(HOST);
  const age = Date.now() - sample?.sampled_at * 1000;
  if (!(age >= -1000 && age < 30000) || !Array.isArray(sample.alerts)) return null;
  return sample;
}

export function warnings(sample) {
  const notes = [];
  if (sample?.alerts.includes("disk") && Number.isFinite(sample.disk?.free_bytes)) {
    notes.push({key: "disk", title: "Disk hampir penuh", text: "Disk tersisa " + gb(sample.disk.free_bytes)});
  }
  if (sample?.alerts.includes("cpu") && percent(sample.cpu_percent)) {
    notes.push({key: "cpu", title: "Beban CPU tinggi", text: "CPU " + decimal(sample.cpu_percent) + "%"});
  }
  return notes;
}

// Only the title bar polls the host. It stays mounted with the sidebar closed.
// Share host readings, never quota, prompts or session details, with the sidebar.
export function pollHost(view, cx, ork) {
  if (view.closed || view.sampling) return;
  view.sampling = true;
  cx.spawn(async cx => {
    try {
      const result = await ork(["monitor", "--reap-finished"]);
      if (view.closed || result.code !== 0) return;
      const sample = JSON.parse(result.stdout);
      const active = warnings(sample);
      const previous = warnings(hostState());
      setShared(HOST, sample);
      view.notified ??= {};
      for (const item of active) {
        if (previous.some(old => old.key === item.key) || Date.now() - view.notified[item.key] < 300000) continue;
        notify({title: "Ork · " + item.title, body: item.text + ". Buka Ork → Monitor untuk melihat detail.",
          level: "warning", timeout: 8000});
        view.notified[item.key] = Date.now();
      }
    } catch {
      // A failed probe ages out. No false recovery or replay of actions.
    } finally {
      view.sampling = false;
      if (!view.closed) cx.notify();
    }
  });
}

export function pollUsage(view, cx, ork) {
  if (view.closed || view.readingUsage) return;
  view.readingUsage = true;
  cx.spawn(async cx => {
    try {
      const result = await ork(["usage"]);
      if (view.closed) return;
      const usage = result.code === 0 && JSON.parse(result.stdout);
      if (!Array.isArray(usage?.sessions)) throw new Error("usage");
      view.usage = usage;
      view.usageError = false;
    } catch {
      view.usageError = true;
    } finally {
      view.readingUsage = false;
      if (!view.closed) cx.notify();
    }
  });
}

function meter(t, title, value, suffix, warning) {
  const color = warning ? t.blocked : t.accent;
  return col(4)
    .child(row().child(line(title, t.foreground).flex_1().font_medium())
      .child(line(percent(value) ? decimal(value) + "%" : "Belum tersedia", percent(value) ? color : t.muted).font_semibold()))
    .when(percent(value), el => el.child(div().h(4).rounded(2).bg(t.hover).overflow_hidden()
      .child(div().h(4).w(value + "%").rounded(2).bg(color))))
    .when(!!suffix, el => el.child(body(suffix, t.muted).text_size(12)));
}

function limitControls(t, view, limits) {
  const draft = view.limitDraft;
  const ready = !view.busy && !view.error;
  const stale = draft && draft.version !== limits.version;
  const currentDraft = () => view.tab === "Monitor" && !view.folded?.has("monitor-workers") &&
    !view.closed && !view.busy && !view.error && draft === view.limitDraft && draft.version === view.data.limits?.version;
  const change = (key, value) => ready && !stale && (() => {
    if (currentDraft()) view.limitDraft = {...draft, [key]: value};
  });
  const autoRelease = limits.auto_release === true;
  const enabled = draft?.auto_release ?? autoRelease;
  const box = card(t).gap(8)
    .child(row().child(dot(limits.available_workers ? t.done : t.blocked))
      .child(body(limits.available_workers ? limits.available_workers + " slot tersedia"
        : "Slot penuh. Tugas berikutnya menunggu.", t.muted).flex_1())
      .when(!draft, el => el.child(button(t, "edit-limits", "Atur batas", ready && (() => {
        view.limitDraft = {...limits, auto_release: autoRelease};
      })))));
  const releaseSetting = row().child(line("Lepas otomatis", t.foreground).flex_1())
    .child(line(enabled ? "Aktif" : "Nonaktif", enabled ? t.done : t.muted));
  if (draft) {
    releaseSetting.child(button(t, "toggle-auto-release", enabled ? "Nonaktifkan" : "Aktifkan",
      change("auto_release", !enabled)));
  }
  box.child(releaseSetting);
  if (draft) {
    box.child(body("Tutup sesi siaga setelah tugas selesai, gagal, atau dibatalkan. Berlaku juga untuk sesi yang sudah ada. " +
      "Saat review, lepas secara manual. Smart Queue bisa langsung mengisi slot.", t.muted));
  }
  if (enabled) {
    const lead = view.data.coordinator;
    if (!lead) box.child(body("Jalankan ork start agar Claudia bisa melepas sesi.", t.blocked));
    else if (lead.runtime_current === false) box.child(body("Perbarui Claudia saat siaga di Board agar pelepasan otomatis berjalan.", t.blocked));
    else if (!lead.verified) box.child(body("Menunggu verifikasi sesi Claudia.", t.blocked));
    else if (lead.registered === false) box.child(body("Minta Claudia membaca status lewat MCP Ork untuk menyambungkan sesinya.", t.blocked));
  }
  const plan = view.data.queue_plan;
  if (plan) {
    box.child(body("Siap " + plan.ready + " · Slot untuk reviewer " + plan.reserved_for_review, t.muted));
    if (plan.next_tasks.length) box.child(body("Berikutnya · " + plan.next_tasks.join(", "),t.foreground));
    if (plan.waiting_for_qa)
      box.child(body("Siapkan dua slot untuk pelaksana dan QA.", t.blocked));
    else if (plan.waiting_for_pair || (plan.reviewers_ready && limits.max_workers === 1))
      box.child(body("Siapkan dua slot untuk pelaksana dan reviewer.", t.blocked));
  }
  for (const worker of view.data.workers || []) {
    const {session_id:id, release_turn:turn, release_target:target, terminal,
      task_id:task, blocked_report:report} = worker;
    const title = (worker.display_name || id) + " · " + worker.project;
    if (worker.awaiting_registration || worker.refresh_pending || !worker.verified || !id || !turn || (report && !target) ||
        (target != null && (typeof target !== "string" || !target.trim()))) {
      if (worker.awaiting_registration || worker.refresh_pending || worker.runtime_current === false)
        box.child(body(title, t.foreground).font_medium()).child(view.workerUpgradeNotice(t, worker));
      continue;
    }
    // A resumed worker can keep its session ID and return to the same turn.
    // Bind even an old, tokenless confirmation to the terminal it displayed.
    const selected = () => view.releaseChoice?.id === id && view.releaseChoice.turn === turn &&
      view.releaseChoice.target === target && view.releaseChoice.terminal === terminal &&
      view.releaseChoice.task === task && view.releaseChoice.report === report;
    const current = () => view.tab === "Monitor" && !view.folded?.has("monitor-workers") && !view.closed && !view.busy && !view.error &&
      view.data.workers.some(w => w.session_id === id && w.verified && w.release_turn === turn &&
        w.release_target === target && w.terminal === terminal && !w.refresh_pending && !w.awaiting_registration &&
        w.task_id === task && w.blocked_report === report);
    const offer = resume => ready && (() => {
      if (!current()) return;
      view.workerUpgrade = null;
      view.releaseChoice = {id,turn,target,terminal,task,report,resume};
    });
    if (!selected()) {
      const actions = row();
      if (report) {
        box.child(body(title + " · Terhambat", t.blocked));
        if (worker.job === "QA") actions.child(button(t,"resume-" + id,"Lanjutkan QA",offer(true)));
      } else actions.child(body(title,t.foreground).flex_1());
      box.child(actions.child(button(t,"offer-" + id,"Lepas sesi",offer(false),"danger")));
    } else {
      const resume = view.releaseChoice.resume;
      const question = resume ? "Ulangi QA pada sesi " + title + " dengan cakupan semula?"
        : report ? "Tutup sesi " + title + "? Laporan tetap tersimpan. Untuk melanjutkan tugas terhambat, gunakan Serah terima."
        : "Tutup sesi siaga " + title + "? Tugas terjadwal bisa langsung berjalan.";
      box.child(callout(t, resume ? t.blocked : t.ansi1, question))
        .child(row().justify_end()
          .child(button(t,"cancel-release","Batal",() => {view.releaseChoice = null;}))
          .child(button(t,"confirm-release",resume ? "Ya, lanjutkan" : "Ya, lepas",ready && (cx => {
            if (!selected() || view.releaseChoice.resume !== resume || !current()) return;
            view.releaseChoice = null;
            const args = resume
              ? ["resume-qa",task,report,"monitor-" + id + "-" + worker.brief_revision,
                 "Ulangi QA sesuai penugasan dan izin semula. Laporkan bukti terbaru dan kendala yang tersisa."]
              : ["release",id];
            args.push("--expected-turn",String(turn));
            if (target != null) args.push("--expected-target",target);
            view.sync(cx,{args,result:data => {
              if (data.closed === id) view.message = "Sesi dilepas. Salinan kerja tetap tersedia.";
              if (resume && data.attempt_id === id) view.message = "Arahan QA tercatat. Periksa penerimaan di Linimasa.";
            }});
          }), resume ? true : "danger-solid")));
    }
    if (!selected() && worker.runtime_current === false) box.child(view.workerUpgradeNotice(t, worker));
  }
  if (!draft) return box;
  for (const [key, name, max] of [["max_workers","Maksimum worker",32], ["disk_percent","Peringatan disk",100], ["cpu_percent","Peringatan CPU",100]]) {
    const adjust = delta => draft[key] + delta >= 1 && draft[key] + delta <= max && change(key, draft[key] + delta);
    box.child(row().child(line(name, t.foreground).flex_1())
      .child(button(t, "less-" + key, "−", adjust(-1)))
      .child(line(draft[key] + (key === "max_workers" ? "" : "%"), t.foreground).w(42).text_center())
      .child(button(t, "more-" + key, "+", adjust(1))));
  }
  const fields = ["max_workers","disk_percent","cpu_percent"];
  const releaseChanged = enabled !== autoRelease;
  const changed = releaseChanged || fields.some(key => draft[key] !== limits[key]);
  if (stale) box.child(body("Pengaturan berubah. Batalkan dan buka kembali untuk memakai nilai terbaru.", t.blocked));
  if (draft.max_workers < limits.active_workers) box.child(body("Menurunkan batas tidak menghentikan tugas yang sedang berjalan.", t.blocked));
  return box.child(row().justify_end()
    .child(button(t, "cancel-limits", "Batal", ready && (() => { view.limitDraft = null; })))
    .child(button(t, "save-limits", "Simpan", ready && !stale && changed && (cx => {
      if (!currentDraft()) return;
      const args = ["limits", "--expected-version", String(draft.version),
        "--max-workers", String(draft.max_workers), "--disk-percent", String(draft.disk_percent),
        "--cpu-percent", String(draft.cpu_percent)];
      if (releaseChanged) args.push("--auto-release", enabled ? "on" : "off");
      view.sync(cx, {args});
    }), true)));
}

function period(minutes, fallback) {
  if (!minutes) return fallback;
  if (!(minutes % 1440)) return minutes / 1440 + " hari";
  if (!(minutes % 60)) return minutes / 60 + " jam";
  return minutes + " menit";
}

function workerStats(t, session) {
  const seconds = session.duration_seconds;
  const elapsed = Number.isSafeInteger(seconds)
    ? Math.floor(seconds / 3600) + "j " + Math.floor(seconds / 60) % 60 + "m " + seconds % 60 + "d"
    : "belum terukur";
  const cpu = Number.isFinite(session.cpu_percent) ? decimal(session.cpu_percent) + "%" : "—";
  const ram = Number.isFinite(session.rss_bytes) ? decimal(session.rss_bytes / 1048576) + " MiB" : "—";
  return col(2)
    .child(body("Durasi " + elapsed + " · " + session.task_count + " tugas", t.foreground))
    .child(body("CPU " + cpu + " · RAM " + ram, t.muted));
}

function usageCard(t, view) {
  const data = view.usage, quota = data?.quota;
  const box = card(t).gap(8);
  if (view.usageError) box.child(body("Gagal memperbarui penggunaan. Segarkan untuk mencoba lagi.", t.blocked));
  if (!data) return box.child(line(view.readingUsage ? "Memuat penggunaan…" : "Belum ada data Codex.", t.muted));
  if (data.budgets?.length) {
    box.child(fold(view, t, "monitor-budgets", "Anggaran token", data.budgets.length, el => {
      for (const item of data.budgets) {
        const scope = {project:"Proyek",request:"Permintaan",worker:"Worker"}[item.scope];
        const title = [scope,item.display_name,item.key].filter(Boolean).join(" · ");
        const warning = item.state === "reached" ? "Batas tercapai" : item.state === "warning" ? "Mendekati batas" : "";
        const missing = item.unmeasured ? item.unmeasured + "/" + item.sessions + " sesi belum terukur" : "";
        const usage = (item.tokens == null ? "Belum terukur" : tokens(item.tokens)) + " dari " + tokens(item.limit) + " token";
        el.child(col(3).child(body(title,t.foreground).font_semibold())
          .child(body([warning,usage,missing].filter(Boolean).join(" · "), warning || missing ? t.blocked : t.muted)));
      }
      el.child(body("Peringatan mulai 80%. Worker tetap berjalan.", t.muted));
    }));
  }
  if (quota) {
    for (const [key, fallback] of [["primary", "Utama"], ["secondary", "Kedua"]]) {
      const q = quota[key];
      if (!percent(q?.used_percent)) continue;
      const title = "Kuota " + period(q.window_minutes, fallback);
      if (q.resets_at != null && q.resets_at * 1000 <= Date.now()) {
        box.child(body(title + " · Periode berakhir. Menunggu data baru.", t.muted));
        continue;
      }
      const reset = q.resets_at ? " · Reset " + stamp(q.resets_at) : "";
      box.child(meter(t, title + " terpakai", q.used_percent,
        "Sisa " + decimal(100 - q.used_percent) + "%" + reset, q.used_percent >= 90));
    }
    box.child(body("Riwayat Codex lokal · " + stamp(quota.timestamp) + ". Termasuk sesi di luar Ork.", t.muted));
  } else box.child(body("Kuota belum tersedia di riwayat Codex lokal.", t.muted));
  box.child(fold(view, t, "monitor-tokens", "Token Ork", data.measured + "/" + data.active + " sesi aktif terukur", el => {
    el.child(row().child(line("Sesi aktif", t.muted).flex_1()).child(line(tokens(data.active_tokens), t.foreground).font_semibold()))
      .child(row().child(line("Total tercatat", t.muted).flex_1()).child(line(tokens(data.total_tokens), t.foreground).font_semibold()));
    for (const session of data.sessions) {
      el.child(col(3).pt(6).border_t(1).border_color(t.border)
        .child(row().child(line(session.display_name, t.foreground).font_medium().flex_1())
          .child(line(tokens(session.total_tokens), t.accent).font_semibold()))
        .when(!!session.task_id, el => el.child(workerStats(t, session)))
        .when(!!session.task_id && !!session.session_id, el => el.child(body("ID sesi · " + session.session_id, t.muted)))
        .child(body(session.total_tokens == null ? "Belum terukur" :
          "Masuk " + tokens(session.input_tokens) + " · Keluar " + tokens(session.output_tokens) +
          " · Cache " + tokens(session.cached_input_tokens) + " · " + stamp(session.timestamp), t.muted)));
    }
    el.child(body("CPU dan RAM hanya untuk proses Codex worker. Tanda — berarti belum terukur. Biaya belum tersedia.", t.muted));
  }));
  return box;
}

export function monitorView(t, view) {
  const system = hostState(), disk = system?.disk;
  const limits = view.data.limits;
  const panel = scroll("monitor").gap(12);
  if (!limits) return panel.child(body("Segarkan untuk membaca batas worker.", t.muted));
  panel.child(fold(view, t, "monitor-workers", "Worker aktif", limits.active_workers + " / " + limits.max_workers,
    el => el.child(limitControls(t, view, limits)), () => {
      view.releaseChoice = null;
      view.workerUpgrade = null;
    }))
    .child(fold(view, t, "monitor-system", "Komputer", system ? stamp(system.sampled_at) : "Menunggu pengukuran",
      el => el.child(card(t).gap(12)
        .child(meter(t, "Disk data Ork", disk?.used_percent,
          (disk ? "Sisa " + gb(disk.free_bytes) + " dari " + gb(disk.total_bytes) + " · " : "") +
          "Batas " + limits.disk_percent + "%", system?.alerts.includes("disk")))
        .child(meter(t, "CPU keseluruhan", system?.cpu_percent,
          "Batas " + limits.cpu_percent + "% selama sekitar 20 detik", system?.alerts.includes("cpu"))))))
    .child(fold(view, t, "monitor-settings", "Pengaturan tugas",
      view.folded?.has("monitor-settings") ? "Model · Notifikasi · Jadwal · Salinan" : null,
      el => el.child(modelSettings(t, view))
        .children(automationSettings(t, view))
        .child(cleanupView(t, view)), () => {
        if (view.typing && Object.values(view.automation || {}).includes(view.typing)) view.typing.blur();
        if (view.cleanup) view.cleanup.confirm = false;
        view.modelEditor = null;
      }))
    .child(fold(view, t, "monitor-usage", "Penggunaan Codex", null, el => el.child(usageCard(t, view))));
  return panel;
}

export { tokens };
