import { filterMail, inboxView, reconcileMail } from "./inbox.js";
import { decisionView, closeComposer, reconcileThreads } from "./threads.js";
import { verificationView } from "./verification.js";
import { View, div, svg } from "gpui-kit";
import { InputState, Input, ScrollHandle, h_flex, v_flex } from "gpui-base";
import { checking, openOverlay, closeOverlay, shared, setShared, exec, home, layout, props, run, settings, theme, watchFolder, window } from "herdr";
import { dashboard, filterData, verified, verifiedTarget, workerRefreshKey, ideaProblem, lanes, label, agentName,
  needsReply, qaTarget, syncSummary, referenceLink, phaseLabel } from "./model.js";
import { row, col, line, mono, monoLine, agentLine, body, card, accentCard, icon, agentIcon, dot, scroll, click, button, section, empty, folderHint,
  status, stamp, reportView, fold, foldHeader, pill, tint, callout, folderName } from "./ui.js";

import { automationFields, handoffView } from "./automation.js";
import { modelHistory, modelSettings, launchSummary, providerTag } from "./providers.js";
import { addProjectButton, closeProjectForm, projectActions, projectFormView, reconcileProjectForm } from "./projects.js";
import { openNotes, notesView } from "./memory.js";
import { openWorkflow, workflowFields, workflowView } from "./workflow.js";
import { diffView, reviewView } from "./changes.js";
import { explorerSnapshot, explorerView } from "./explorer.js";
import { hostState, monitorView, pollHost, pollUsage, tokens, warnings } from "./monitor.js";

const integrationLabels = {
  RUNNER: "Agen tes gabungan dijadwalkan", RUNNER_BLOCKED: "Agen tes gabungan terhambat",
  WAITING: "Menunggu Claudia memulai tes", RUNNING: "Tes gabungan sedang berjalan",
  REVIEWING: "Review tes gabungan oleh Claudia", REVIEW_BLOCKED: "Review tes gabungan terhambat",
  REPAIRING: "Perbaikan tes gabungan", PASS: "Tes gabungan siap dikonfirmasi",
  FAIL: "Tes gabungan gagal", ERROR: "Tes gabungan terhenti", STALE: "Hasil tes sudah usang",
  UNCONFIGURED: "Tes gabungan belum diatur", CONFIRMED: "Tes gabungan sudah dikonfirmasi",
};

function integrationHint(info) {
  if (!info) return "Periksa hasil tes untuk seluruh salinan.";
  const left = info.run?.repairs_left || 0;
  switch (info.state) {
    case "RUNNER":
    case "RUNNER_BLOCKED": return "INTEGRATION · " + info.runner.task_id + " · " +
      (info.runner.queue_error || label(info.runner.task_state));
    case "WAITING": return "Claudia akan menugaskan agen tes setelah laporan dan review wajib lulus.";
    case "RUNNING": return info.run?.runner_task_id ? "INTEGRATION · " + info.run.runner_task_id +
      " sedang menjalankan tes gabungan." : "Tunggu hasil tes. Board akan memuat hasil terbaru.";
    case "REPAIRING": return "Claudia menunggu laporan perbaikan untuk menguji ulang. " +
      (info.run.repair?.diagnosis || "Tes ulang akan mencakup tugas tulis tambahan.");
    case "REVIEWING": return "Claudia akan mengonfirmasi hasil setelah memeriksa semua laporan reviewer yang diwajibkan.";
    case "REVIEW_BLOCKED": return "Periksa tugas reviewer dan kendala di Inbox bersama Claudia.";
    case "PASS": return "Periksa hasil di bawah. Satu konfirmasi berlaku untuk seluruh salinan.";
    case "FAIL": return left ? "Jika perbaikan perlu izin tambahan, periksa Inbox. Sisa perbaikan · " + left
      : info.run?.automatic ? "Jatah habis. Claudia bisa menambah satu perbaikan setelah memeriksa penyebabnya."
      : "Batas perbaikan tercapai. Periksa keluaran bersama Claudia.";
    case "ERROR": return info.run.error || "Periksa lingkungan dan batas waktu tes bersama Claudia.";
    case "STALE": return "Periksa perubahan pada salinan, laporan atau izin tes bersama Claudia.";
    case "CONFIRMED": return "Hasil sudah diteruskan ke Claudia untuk review akhir.";
    default: return info.message || "Periksa pengaturan tes gabungan.";
  }
}

const tabs = ["Board", "History", "Monitor"];
const boardSections = [
  ["all", "Semua"],
  ["lead", "Koordinator"],
  ["agents", "Agen"],
  ["tasks", "Tugas"],
];
const searchHint = "Cari tugas, nama, peran, atau ID";
const INBOX_COUNT = "ork.inbox.pending";
function showPanel(tab, extra = {}) {
  openOverlay({ mod: "ork-codex", kind: "dialog", width: 0.89, height: 0.87,
    props: { part: tab, ...extra } });
}

const sidebar = { id: "ork-codex" };
const hideLabel = "Tutup sidebar Ork";

function queueLabel(task) {
  if (task.queue_error) return "Smart Queue dijeda · Prioritas " + task.priority;
  return task.auto_dispatch ? "Smart Queue · Prioritas " + task.priority : "Antrean manual";
}

function showSummary(task) {
  return !!task.summary && (task.state !== "queued" ||
    (task.summary !== task.queue_error && task.summary !== queueLabel(task)));
}

function queueDetails(t, task, data) {
  const box = card(t).child(line(queueLabel(task), t.foreground, 13).font_semibold());
  if (task.queue_error) {
    box.child(body(task.queue_error, t.blocked))
      .child(body("Setelah masalah teratasi, minta Claudia menjadwalkan ulang ID yang sama.", t.muted));
  } else if (task.auto_dispatch && data.limits?.available_workers === 0) {
    box.child(body("Slot worker penuh.", t.blocked));
  }
  if (task.depends?.length) {
    box.child(section(t, "Dependensi", task.depends.length));
    for (const id of task.depends) {
      const dep = data.byId.get(id);
      const state = dep?.state === "review" && dep.dependency_review
        ? "Review dependensi tercatat" : dep ? label(dep.state) : "Status tidak tersedia";
      box.child(body([dep?.project, id, state].filter(Boolean).join(" · "), t.muted));
    }
  }
  return box;
}

function findSidebar(node) {
  if (node?.id === sidebar.id) return node;
  for (const child of node?.children ?? []) {
    const found = findSidebar(child);
    if (found) return found;
  }
}

function sidebarButton(t) {
  const panel = findSidebar(layout());
  if (!panel) return div();
  const hint = panel.hidden ? "Buka sidebar Ork" : hideLabel;
  const color = warnings(hostState()).length ? t.blocked : panel.hidden ? t.foreground : t.accent;
  const count = shared(INBOX_COUNT) || 0;
  const open = (tab, symbol) => {
    const label = "Buka " + tab;
    return click(row(5).h(28).px(7).rounded(6), t, "open-" + tab, () => showPanel(tab))
      .accessibility_label(label).tooltip(label).child(icon(symbol, t.muted, 14))
      .child(line(tab, t.foreground, 12).font_medium())
      .when(tab === "Inbox" && count > 0, el => el.child(line(count > 99 ? "99+" : count, t.blocked, 11).font_semibold()));
  };
  const divider = () => div().h(14).w(1).bg(t.border);
  return row(4).size_full().justify_end().pr(8)
    .child(open("Inbox", "archive")).child(divider())
    .child(open("Kanban", "layers")).child(divider()).child(
    click(row(6).h(28).px(9).rounded(7).bg(panel.hidden ? t.hover : t.selected),
      t, "ork-toggle", () => run("layout.toggle", sidebar))
      .tooltip(hint).accessibility_label(hint)
      .child(icon("panel-right", color, 15))
      .child(line("Ork", color, 12).font_medium()));
}

async function ork(args) {
  if (checking()) return null;
  const timeout = args[0] === "sync" || args[0] === "notifications" && args[1] === "enable" ? 240000
    : ["start","handoff","refresh-worker"].includes(args[0]) || args.includes("--reap-finished") ? 180000 : 30000;
  return exec(home() + "/.local/bin/ork", args, { timeout });
}

export default class OrkCodex extends View {
  init(_props, cx) {
    // The title bar stays mounted even when the dashboard is hidden.
    this.toggleOnly = props()?.part === "toggle";
    if (this.toggleOnly) {
      if (!checking()) {
        pollHost(this, cx, ork);
        cx.timer.every(10000, current => pollHost(this, current, ork));
      }
      return;
    }
    this.folded = new Set();
    this.explorer = props()?.part === "explorer";
    if (this.explorer) {
      this.width = 288;
      this.collapsed = new Set();
      if (checking()) return;
      this.sync(cx);
      // Live focus and activity are reactive. Only relative time needs a clock.
      cx.timer.every(30000, current => {
        if (!this.closed && window()?.visible) current.notify();
      });
      return;
    }
    const part = props()?.part;
    this.overlay = props()?.overlay;
    if (!this.overlay) this.folded.add("monitor-settings");
    this.tab = this.overlay && ["Kanban", "Inbox"].includes(part) ? part : "Board";
    this.boardSection = "all";
    if (this.tab === "Inbox" && props().question != null)
      this.mail = { folder:"open", id:props().question };
    this.project = props()?.project || "";
    this.inboxSource = "";
    this.limit = 40;
    this.width = this.overlay ? 1000 : 402;
    this.lanes = ScrollHandle.new();
    this.flowFields = workflowFields(this);
    this.automation = automationFields(this);
    this.search = InputState.new({ placeholder: this.tab === "Inbox" ? "Cari pesan, agen, atau referensi"
      : this.overlay ? searchHint : "Cari tugas atau agen" });
    this.projectAlias = InputState.new({ placeholder: "Nama pendek proyek" });
    this.note = InputState.new({ placeholder: "Isi catatan tanpa kredensial" });
    this.idea = InputState.new({ placeholder: "Tulis ide untuk koordinator" });
    this.checks = InputState.new({ placeholder: "Nama tes dan bukti hasil" });
    for (const field of [this.search, this.idea, this.checks, this.note, this.projectAlias]) {
      field.on("change", (_e, cx) => {
        if (field === this.search) this.filterChanged();
        if (field !== this.projectAlias) this.limit = 40;
        cx.notify();
      });
      field.on("focus", (_e, cx) => { this.typing = field; cx.notify(); });
      field.on("blur", (_e, cx) => { if (this.typing === field) this.typing = null; cx.notify(); });
    }
    this.search.on("submit", () => this.search.blur());
    if (checking()) return;
    this.sync(cx);
    if (this.overlay) return;
    pollUsage(this, cx, ork);
    cx.timer.every(30000, current => pollUsage(this, current, ork));
  }

  watch(cx, dir) {
    this.watchDir = dir;
    cx.spawn(async cx => {
      while (!this.closed) {
        try {
          this.pending = watchFolder(dir);
          const paths = await this.pending;
          if (this.closed) return;
          this.watchError = false;
          if (paths.length) this.sync(cx);
          else await cx.sleep(1000);
        } catch {
          this.watchError = true;
          cx.notify();
          await cx.sleep(15000);
          if (!this.closed && window()?.visible) this.sync(cx);
        }
      }
    });
  }

  async close() {
    closeComposer(this, true);
    this.closed = true;
    this.pending?.cancel();
  }

  // One in-flight operation per copy. A notification during a read requests
  // another snapshot, never a replay of an action.
  sync(cx, action) {
    if (checking() || this.closed) return;
    if (this.busy) {
      if (this.explorer && action?.target) this.focusAfterRead = action;
      if (!action) this.again = true;
      return;
    }
    if (action && (!this.data || this.error)) return;
    this.busy = true;
    this.savingProject = action?.projectForm;
    this.syncingMine = !!action?.mine;
    if (this.syncingMine) this.message = "";
    cx.notify();
    cx.spawn(async cx => {
      try {
        if (action?.mine) {
          await this.syncMine();
          cx.notify();
        } else if (action?.args) await this.write(action);
        do {
          this.again = false;
          const args = [this.explorer ? "explorer" : "dashboard", "--json"];
          if (!this.explorer && this.pinnedTask && this.pinnedTask === this.detail?.id)
            args.push("--detail", this.pinnedTask);
          if (this.timeline && !this.explorer) args.push("--timeline", this.timeline, "--timeline-limit", String(this.timelineLimit));
          const result = await ork(args);
          if (result.code !== 0) {
            this.error = "Ork gagal memuat data (kode " + result.code + "). Coba segarkan.";
            return;
          }
          try {
            const parse = this.explorer ? explorerSnapshot : dashboard;
            this.data = parse(result.stdout, this.data?.revision ?? 0);
          } catch {
            this.error = "Data lama atau format tidak sesuai. Coba segarkan.";
            return;
          }
          this.error = "";
          this.updated = Date.now();
          if (this.explorer && !this.closed) {
            const count = this.data.decisions.filter(needsReply).length;
            if (shared(INBOX_COUNT) !== count) setShared(INBOX_COUNT, count);
          }
          const target = !this.explorer && !this.overlay && this.data.notification_target;
          if (target && !this.closed && this.data.byId.has(target.task_id)) {
            // A click only identifies a task. Never route it to a terminal, or
            // consume a newer click that arrived during this dashboard read.
            const ack = await ork(["notifications","ack",target.token]);
            if (!this.closed && !ack.code && JSON.parse(ack.stdout).acknowledged) {
              this.pinnedTask = target.task_id;
              if (this.projectForm || this.modelEditor?.draft || this.flow || this.book || this.choice?.field || this.checks?.value().trim() || this.automation?.next.value().trim()) {
                this.pendingTask = target.task_id;
              } else {
                this.select("Board", {id:target.task_id});
              }
            }
          }
          if (!this.watchDir && this.data.notify_dir && !this.closed) {
            this.watch(cx, this.data.notify_dir);
            // Also pick up changes between the first dashboard read and watch registration.
            this.again = true;
          }
          reconcileProjectForm(this);
          if (this.project && !this.data.projects.some(p => p.alias === this.project)) {
            this.project = "";
            this.limit = 40;
          }
          if (!this.explorer) reconcileThreads(this);
          if (this.tab === "Inbox") reconcileMail(this);
          if (this.upgrade !== this.data.coordinator?.refresh_target) this.upgrade = null;
          if (this.workerUpgrade && !this.data.workers.some(w => workerRefreshKey(this.data, w) === this.workerUpgrade))
            this.workerUpgrade = null;
        } while (this.again && !this.closed);
        if (action?.target && !this.closed && !this.focusAfterRead) {
          if (!verifiedTarget(this.data, action.target)) {
            this.message = "Terminal berubah atau belum terverifikasi. Pilih kembali agennya.";
            return;
          }
          try {
            run(action.peek ? "terminal.peek" : "agent.focus", { terminal: action.target.terminal });
          } catch {
            this.message = "Terminal tidak dapat dibuka. Segarkan lalu coba lagi.";
          }
        }
      } catch {
        this.error = "Ork tidak merespons. Periksa ~/.local/bin/ork lalu segarkan.";
      } finally {
        this.savingProject = null;
        this.syncingMine = false;
        this.busy = false;
        cx.notify();
        const focus = this.focusAfterRead;
        this.focusAfterRead = null;
        if (focus && !this.error) this.sync(cx, focus);
        else if (this.again) this.sync(cx);
      }
    });
  }

  openReference(cx, item) {
    const url = referenceLink(item);
    if (!url || checking() || this.closed) return;
    cx.spawn(async cx => {
      try {
        if ((await exec("/usr/bin/open", [url])).code === 0) return;
      } catch {}
      this.message = "Tautan tidak bisa dibuka.";
      cx.notify();
    });
  }

  async syncMine() {
    try {
      const result = await ork(["sync", "--mine"]);
      this.message = [0, 2].includes(result.code) ? syncSummary(result.stdout) : "Sinkronisasi gagal. Data sebelumnya tetap ada. Periksa dengan ork sync --mine.";
    } catch {
      this.message = "Hasil sinkronisasi tidak dapat dikonfirmasi. Periksa referensi sebelum mencoba lagi.";
    }
  }

  async write({ args, result: receive }) {
    if (receive) {
      this.message = "";
      try {
        const response = await ork(args);
        if (response.code === 0) receive(JSON.parse(response.stdout));
        else this.message = response.stderr?.trim().slice(0, 400) || "Periksa data terbaru lalu coba lagi.";
      } catch {
        this.message = "Hasil belum terkonfirmasi. Periksa status dan muat ulang sebelum mencoba lagi.";
      }
      return;
    }
    if (args[0] === "limits") {
      this.message = "Batas belum tersimpan. Periksa pengaturan terbaru.";
      try {
        if ((await ork(args)).code === 0) {
          this.limitDraft = null;
          this.message = "Pengaturan worker tersimpan.";
        }
      } catch {}
      return;
    }
    if (args[0] === "start") {
      this.message = "Pembaruan belum terkonfirmasi. Periksa sesi Claudia di Board.";
      try {
        const result = await ork(args);
        if (result.code === 0 && JSON.parse(result.stdout).action === "refreshed") {
          this.message = "Claudia sudah diperbarui. Percakapan dilanjutkan.";
        }
      } catch {}
      return;
    }
    const idea = args[0] === "idea";
    const integration = args[0] === "confirm-integration";
    try {
      const result = await ork(args);
      if (integration) {
        if (result.code !== 0) {
          this.message = "Hasil belum tercatat. Periksa versi data, perubahan file dan laporan tes.";
          return;
        }
        if (this.checks.value().trim() === args[args.length - 1]) this.checks.set_value("");
        this.message = "Hasil tes gabungan tercatat dan diteruskan ke Claudia.";
        return;
      }
      if (result.code !== 0) {
        this.message = idea ? "Ide ditolak. Periksa teksnya." : "Jawaban ditolak. Periksa keputusan terbaru.";
        return;
      }
      if (idea && this.idea.value().trim() === args[args.length - 1]) {
        this.idea.set_value("");
        this.idea.blur();
      }
      this.message = idea ? "Ide tersimpan." : "Jawaban tersimpan.";
    } catch {
      this.message = "Belum ada konfirmasi dari Ork. Periksa Inbox sebelum mengirim ulang.";
    }
  }

  sendIdea(cx) {
    const raw = this.idea.value();
    if (raw.trim() && !ideaProblem(raw)) this.sync(cx, { args: ["idea", "--", raw.trim()] });
  }

  select(tab, detail = null) {
    this.modelEditor = null;
    closeComposer(this);
    this.upgrade = null;
    this.workerUpgrade = null;
    this.releaseChoice = null;
    if (this.detail?.id !== detail?.id) {
      this.handoff = null;
      this.automation?.next.set_value("");
      this.detailExpandedTitle = false;
      this.detailExpandedPaths = false;
    }
    this.detailSection = detail?.section || "all";
    this.diff = null;
    this.cleanup = null;
    this.flow = null;
    this.book = null;
    this.tab = tab;
    if (this.detail?.id !== detail?.id && this.checks) {
      this.checks.blur();
      this.checks.set_value("");
    }
    this.timeline = null;
    this.detail = detail;
    closeProjectForm(this);
    this.picking = false;
    this.limit = 40;
    this.search.blur();
    this.idea.blur();
  }

  input(t, field) {
    return div().flex_1().min_w(0).h(29).px(8).flex().items_center().rounded(7).bg(t.background)
      .border_1().border_color(this.typing === field ? t.accent : t.input).cursor_text()
      .child(Input.new(field).h_full().text_size(12).text_color(t.foreground));
  }

  terminal(t, worker, coordinator = false) {
    const target = { ...worker, coordinator, attempt_id: this.data.byId.get(worker.task_id)?.attempt_id };
    const ready = !this.busy && !this.error;
    const name = coordinator && agentName(worker);
    return row(8).flex_none()
      .child(icon("terminal", t.muted, 16))
      .when(!!name, el => el.child(line(name, t.foreground, 13).max_w(104).font_semibold().tooltip(name)))
      .child(line(worker.terminal, name ? t.muted : t.foreground).flex_1().tooltip(worker.terminal || ""))
      .when(!verified(worker), el => el.child(line("Belum terverifikasi", t.blocked, 11)))
      .when(verified(worker), el => el
        .child(button(t, "peek-" + worker.terminal, "Intip", ready && (cx => this.sync(cx, { target, peek: true }))))
        .child(button(t, "focus-" + worker.terminal, "Fokus", ready && (cx => this.sync(cx, { target })), true)));
  }

  filters(t) {
    const project = this.project || "Semua proyek";
    const input = this.input(t, this.search);
    if (!this.overlay) input.h(32).rounded(8).tooltip(searchHint).accessibility_label(searchHint);
    return row(this.overlay ? 6 : 8)
      .child(input)
      .when(!!this.search.value(), el => el.child(click(row(0).size(this.overlay ? 20 : 24).justify_center().rounded(6),
        t, "clear", () => this.search.set_value(""))
        .accessibility_label("Hapus pencarian").tooltip("Hapus pencarian").child(icon("x", t.muted))))
      .child(click(row(6).px(8).h(this.overlay ? 29 : 32).rounded(this.overlay ? 6 : 8)
        .bg(this.project ? t.selected : t.hover), t, "projects", () => { this.picking = !this.picking; this.addedProject = ""; })
        .role("button").tooltip(project).accessibility_label("Pilih proyek, " + project)
        .child(line(project, t.foreground, this.overlay ? 11.5 : 12).max_w(110))
        .child(icon("chevron-down", t.muted, this.overlay ? 11 : 12)));
  }

  header(t) {
    const revision = this.data ? "r" + this.data.revision + "  ·  " + stamp(this.updated) : "Lokal";
    const alerts = this.overlay ? [] : warnings(hostState());
    return col(this.overlay ? 9 : 8).pt(this.overlay ? 12 : 8).px(12).pb(this.overlay ? 10 : 12)
      .bg(t.surface).border_b(1).border_color(t.border)
      .child(row(8)
        .child(this.overlay
          ? row(0).size(26).rounded(7).justify_center().bg(t.accent).child(icon(this.tab === "Inbox" ? "archive" : "layers", t.accent_foreground, 16))
          : icon("layers", t.accent, 16))
        .child(line(this.overlay ? this.tab : "Ork", t.foreground, 15).font_semibold())
        .child(div().flex_1())
        .child(dot(this.error || this.watchError ? t.blocked : this.data ? t.done : t.muted))
        .child(line(revision, t.muted, 11).tooltip(revision))
        .child(row(2).flex_none()
          .when(this.busy, el => el.child(row(0).size(26).justify_center().child(icon("spinner", t.working, 15).spin(900))))
          .when(!this.busy, el => el.child(click(row(0).size(26).rounded(6).justify_center(),
            t, "refresh", cx => {
              this.sync(cx);
              if (this.tab === "Monitor") pollUsage(this, cx, ork);
            }).accessibility_label("Segarkan").tooltip("Segarkan")
            .child(svg("mods/ork-codex/refresh.svg").size(16).text_color(t.foreground))))
          .child(this.overlay
            ? click(row(0).size(26).rounded(6).justify_center(), t, "close-dialog", () => closeOverlay(this.overlay))
              .accessibility_label("Tutup " + this.tab).tooltip("Tutup " + this.tab).child(icon("x", t.foreground, 16))
            : click(row(0).size(26).rounded(6).justify_center(), t, "ork-hide", () => run("layout.hide", sidebar))
              .accessibility_label(hideLabel).tooltip(hideLabel).child(icon("chevron-right", t.foreground, 16)))))
      .when(!this.overlay, outer => outer.child(row(4).role("tab_list").p(4).rounded(8).bg(t.chrome)
        .children(tabs.map(tab => {
          const on = this.tab === tab;
          return click(row(0).flex_1().h(28).rounded(4).justify_center(), t, "tab-" + tab, cx => {
            this.select(tab);
            if (tab === "Monitor") pollUsage(this, cx, ork);
          })
            .role("tab").aria_selected(on).accessibility_label(tab)
            .when(on, el => el.bg(t.selected).font_semibold())
            .child(line(tab, on ? t.foreground : t.muted, 12));
        }))))
      .when(!!alerts.length, el => el.child(click(row().rounded(6).px(8).py(5).bg(t.hover),
        t, "host-warning", () => this.select("Monitor"))
        .child(dot(t.blocked)).child(line(alerts.map(a => a.text).join(" · "), t.blocked, 11.5).flex_1().font_medium())
        .child(icon("chevron-right", t.blocked, 12))))
      .when(!!this.detail, el => el.child(row()
        .child(button(t, "back", "‹  " + this.tab, () => this.select(this.tab)))
        .child(line(this.detail.terminal ? "Detail agen" : "Detail tugas", t.muted))))
      .when(!this.detail && !this.flow && !this.book && !this.projectForm && !!this.data && this.tab !== "Monitor", el => el.child(this.filters(t)))
      .when(!!this.error && !!this.data, el => el.child(body("Data lama. " + this.error, t.ansi1)))
      .when(!!this.watchError && !this.error, el => el.child(line("Notifikasi terputus. Ork akan mencoba lagi.", t.blocked, 11)))
      .when(!!this.pendingTask, el => el.child(row()
        .child(line("Notifikasi · " + this.pendingTask,t.accent).flex_1())
        .child(button(t,"open-notification","Buka tugas",cx => {
          this.select("Board",{id:this.pendingTask});
          this.pendingTask = null;
          this.sync(cx);
        }))))
      .when(!!this.message, el => el.child(click(row().rounded(6).p(6).bg(t.selected), t, "notice", () => { this.message = ""; })
        .child(body(this.message, t.foreground).flex_1()).child(icon("x", t.muted, 12))));
  }

  filterChanged() {
    closeComposer(this);
    if (this.tab === "Inbox") filterMail(this);
  }

  projects(t) {
    if (this.projectForm) return projectFormView(this, t, ork);
    const choose = name => {
      this.project = name;
      this.picking = false;
      this.addedProject = "";
      this.limit = 40;
      this.filterChanged();
    };
    const projects = this.data.projects;
    const added = projects.find(p => p.alias === this.addedProject);
    const list = added ? [added, ...projects.filter(p => p !== added)] : projects;
    const box = scroll("projects-list").child(section(t, "Pilih proyek", projects.length + " alias aktif"));
    if (!this.overlay) box.child(addProjectButton(this, t));
    if (added) box.child(body(added.alias + " berhasil ditambahkan. Filter " + this.tab +
      " tetap " + (this.project || "Semua proyek") + ".", t.done));
    return box.child(click(row(8).h(36).flex_none().px(12).rounded(8)
      .when(!this.project, el => el.bg(t.selected)), t, "all-projects", () => choose(""))
      .role("button").accessibility_label("Semua proyek")
      .child(icon("layers", t.muted, 16))
      .child(line("Semua proyek", t.foreground, 13).flex_1())
      .when(!this.project, el => el.child(icon("check", t.done))))
      .children(list.map((p, i) => row(8).flex_none()
        .child(click(card(t).flex_1().when(p === added, el => el.bg(tint(t.done, "18"))),
          t, "project-" + i, () => choose(p.alias))
          .role("button").accessibility_label(p.alias + ", " + p.root)
          .child(row().child(icon("folder", t.muted, 16))
            .child(line(p.alias, t.foreground, 13).flex_1().font_semibold().tooltip(p.alias))
            .child(line(p.kind === "folder" ? "Folder" : "Git", t.muted, 11))
            .when(p.alias === this.project, el => el.child(icon("check", t.done))))
          .child(line(p.root, t.muted, 11)).tooltip(String(p.root)))
        .when(!this.overlay, el => el.child(projectActions(this, t, p)))))
      .when(!this.overlay, el => el.child(body("Explorer menampilkan proyek yang punya worker. Semua proyek terdaftar bisa dipilih di sini.", t.muted)));
  }

  more(t, count, id) {
    return button(t, "more-" + id, "Lihat lagi  ·  " + (count - this.limit) + " tersisa", () => { this.limit += 40; });
  }

  taskCard(t, task, compact = false) {
    const tone = ["blocked", "failed", "error"].includes(task.state) ? t.blocked : t[task.lane.tone];
    const phase = phaseLabel(task.phase);
    const state = task.lane.key === "attention" ? "Perlu dijawab" : task.threadStatus || label(task.state);
    const titleLimit = compact ? 170 : 94;
    const title = task.title.length > titleLimit ? task.title.slice(0, titleLimit - 3).trim() + "…" : task.title;
    const heading = [state, phase].filter(Boolean).join(" · ");
    const modeTag = !compact && task.mode ? (task.mode === "write" ? "Tulis" : "Baca") : "";
    const box = compact ? card(t).gap(5) : card(t).p(11).gap(6);
    return click(box, t, "task-" + task.id, () => this.select(this.tab, { id: task.id }))
      .role("button").accessibility_label([task.project, task.title, task.agent, heading].filter(Boolean).join(", "))
      .child(row(5)
        .when(compact, el => el.child(dot(tone)).child(line(task.project, t.muted, 11).flex_1().font_medium().tooltip(task.project)))
        .when(!compact, el => el
          .child(row(4).flex_none().px(6).py(1).rounded(5).bg(t.surface).border_1().border_color(t.border)
            .child(icon("folder", t.muted, 11))
            .child(line(task.project, t.foreground, 10.5).max_w(110).font_medium().tooltip(task.project)))
          .when(!!modeTag, m => m.child(pill(t, modeTag, task.mode === "write" ? t.accent : t.muted,
            task.mode === "write" ? tint(t.accent, "18") : t.surface, false,
            task.mode === "write" ? tint(t.accent, "40") : t.border)))
          .child(div().flex_1()))
        .child(monoLine(t, task.request_id || task.id, t.muted, 10.5).max_w(compact ? 102 : 115).tooltip(String(task.request_id || task.id))))
      .child(body(title, t.foreground).font_semibold().tooltip(task.title))
      .when(!!task.agent, el => el.child(compact ? agentLine(t, task.agent)
        : row(5).child(agentIcon(t.accent, 12)).child(agentLine(t, task.agent).flex_1())))
      .when(task.state === "queued" && task.auto_dispatch, el => el.child(line(queueLabel(task), t.accent, 11)))
      .when(task.state === "queued" && !!task.queue_error, el => el.child(line("Kendala antrean", t.blocked, 11)))
      .when(!compact && showSummary(task), el => el.child(line(task.summary, t.muted).tooltip(task.summary)))
      .child(row().when(!compact, el => el.pt(6).border_t(1).border_color(t.border).child(dot(tone)))
        .child(line(heading, tone, 11).flex_1().tooltip(heading))
        .child(monoLine(t, stamp(task.updated_at), t.muted, compact ? 10.5 : 11).flex_none()));
  }

  upgradeNotice(t, coord) {
    const target = coord.refresh_target;
    if (coord.provider && coord.provider !== "codex") return card(t).child(body(
      "Claudia memakai versi lama. Simpan draf, tunggu sampai siaga, lalu akhiri sesi dan jalankan ork start.", t.blocked));
    const box = card(t).child(body("Claudia masih memakai versi lama. Perbarui saat siaga untuk memuat pilihan provider, panduan PStack dan verifikasi tugas. Jika berganti provider, mulai sesi baru.", t.blocked));
    if (!verified(coord) || !/^c[0-9a-f]{16}\/\d+$/.test(target ?? "")) {
      return box.child(body("Segarkan Board saat Claudia sudah siaga.", t.muted));
    }
    const ready = !this.busy && !this.error;
    if (this.upgrade !== target) {
      return box.child(button(t, "upgrade", "Perbarui Claudia", ready && (() => { this.upgrade = target; })));
    }
    return box.child(body("Simpan draf dulu. Tab lama akan ditutup dan percakapan yang tersimpan akan dilanjutkan. Worker tetap berjalan.", t.foreground))
      .child(row().child(button(t, "upgrade-cancel", "Batal", () => { this.upgrade = null; }))
        .child(button(t, "upgrade-resume", "Lanjutkan", ready && (cx => {
          const section = this.boardSection || "all";
          const hidden = section !== "all" && section !== "lead" || (section === "all" && this.folded?.has("board-lead"));
          if (this.upgrade !== target || this.data.coordinator?.refresh_target !== target ||
              (this.data.coordinator.provider ?? "codex") !== "codex" ||
              this.tab !== "Board" || this.detail || hidden || this.closed || this.busy || this.error) return;
          this.upgrade = null;
          this.sync(cx, {args: ["start", "--refresh", "--refresh-target", target]});
        }), true)));
  }

  workerUpgradeNotice(t, worker) {
    if (worker.provider && worker.provider !== "codex") return body(
      "Worker memakai versi lama. Selesaikan tugas ini sebelum memulai sesi baru.", t.blocked);
    const { session_id: id, refresh_target: target, task_id, terminal } = worker;
    const pending = worker.refresh_pending === true;
    const name = agentName(worker) || id;
    if (worker.awaiting_registration) return body(
      "Menunggu sambungan MCP. Jika belum tersambung, minta worker membaca assignment saja di tabnya.", t.blocked);
    const key = workerRefreshKey(this.data, worker);
    const box = col(5).px(5);
    if (!key) return box.child(body(pending
      ? "Pembaruan belum selesai. Periksa terminal lalu segarkan panel."
      : "Versi lama. Segarkan panel saat worker sudah siaga dan terverifikasi.", t.blocked));
    const { tab, detail } = this;
    const ready = !this.busy && !this.error;
    const group = detail ? "detail-agents" : tab === "Monitor" ? "monitor-workers" : "board-agents";
    const valid = () => {
      const section = this.boardSection || "all";
      const detailSection = this.detailSection || "all";
      const hidden = tab === "Board" && !detail
        ? (section !== "all" && section !== "agents") || (section === "all" && this.folded?.has(group))
        : detail
          ? (detailSection !== "all" && detailSection !== "activity") || (detailSection === "all" && this.folded?.has(group))
          : this.folded?.has(group);
      return !hidden && !this.closed && !this.busy && !this.error && this.tab === tab && this.detail === detail &&
        this.data.workers.some(w => workerRefreshKey(this.data, w) === key);
    };
    if (this.workerUpgrade !== key) return box.child(row()
      .child(body(pending ? "Pembaruan tertunda" : "Versi lama", t.blocked).flex_1())
      .child(button(t, "upgrade-" + id, pending ? "Lanjutkan pembaruan" : "Perbarui worker", ready && (() => {
        if (!valid()) return;
        this.releaseChoice = null;
        this.workerUpgrade = key;
      }))));
    return box.child(body(pending ? "Lanjutkan pembaruan " + name + " dengan percakapan dan folder kerja yang sama?"
      : "Simpan draf " + name + " dulu. Ork akan mengganti proses worker dan melanjutkan percakapan yang tersimpan. Progres dan folder kerja tetap sama.", t.foreground))
      .child(row().justify_end()
        .child(button(t, "upgrade-cancel-" + id, "Batal", () => { this.workerUpgrade = null; }))
        .child(button(t, "upgrade-resume-" + id, "Lanjutkan", ready && (cx => {
          if (this.workerUpgrade !== key || !valid()) return;
          this.workerUpgrade = null;
          this.sync(cx, {args:["refresh-worker", id, "--refresh-target", target], result:data => {
            this.message = data.notice || (data.action === "refreshed"
              ? name + " sudah diperbarui. Percakapan dilanjutkan."
              : "Pembaruan belum terkonfirmasi. Periksa sesi " + name + " lalu segarkan panel.");
            if (detail && this.detail === detail && detail.id === task_id && detail.terminal === terminal && data.terminal)
              detail.terminal = data.terminal;
          }});
        }), true)));
  }

  stageFilters(t, tasks) {
    const groups = lanes.map(lane => ({...lane, count: tasks.filter(task => task.lane === lane).length}))
      .filter(group => group.count || this.stage === group.key);
    if (!groups.length) return null;
    // Keep the filter positions stable when a selected lane shows its clear icon.
    const split = groups.length === 4 && this.width < 448;
    const dense = groups.length === 3 && this.width < 360;
    const buttons = groups.map(({key, label, count, tone}) => {
      const on = this.stage === key;
      const color = t[tone];
      const control = row(dense ? 2 : 5).h(28).px(dense ? 5 : 8).rounded(7)
        .bg(on ? tint(color, "1f") : t.surface)
        .border_1().border_color(on ? tint(color, "55") : t.border);
      if (split) control.flex_1();
      else control.flex_grow(1);
      const hint = (on ? "Hapus filter " : "Tampilkan ") + label;
      return click(control, t, "stage-" + key, () => { this.stage = on ? null : key; this.limit = 40; })
        .role("button").tooltip(hint).accessibility_label(hint + ", " + count)
        .child(row(0).w(dense ? 10 : 12).flex_none().justify_center().child(on ? icon("x", color, 11) : dot(color)))
        .child(line(label, on ? color : t.foreground, 11).font_medium().flex_grow(1))
        .child(monoLine(t, count, on ? color : t.muted, 10.5).font_semibold().flex_none());
    });
    return split ? col(5).child(row(5).children(buttons.slice(0, 2))).child(row(5).children(buttons.slice(2)))
      : row(5).children(buttons);
  }

  projectMeta(alias) {
    if (!alias) return null;
    return this.data?.projects?.find(p => p.alias === alias) || null;
  }

  setBoardSection(next) {
    const current = this.boardSection || "all";
    const target = current === next && next !== "all" ? "all" : next;
    this.boardSection = target;
    this.limit = 40;
    if (target !== "all" && target !== "lead") this.upgrade = null;
    if (target !== "all" && target !== "agents") this.workerUpgrade = null;
  }

  boardNav(t, agentCount, taskCount) {
    const active = this.boardSection || "all";
    const dense = this.width < 350;
    const counts = { agents: agentCount, tasks: taskCount };
    return row(3).flex_none().role("tab_list").p(3).rounded(8).bg(t.chrome).border_1().border_color(t.border)
      .children(boardSections.map(([key, title]) => {
        const on = active === key;
        const count = counts[key];
        const hint = key === "all" ? "Tampilkan semua bagian Board" : "Fokus pada " + title;
        const item = row(dense ? 3 : 4).h(26).px(dense ? 4 : key === "lead" ? 7 : 6).rounded(6).justify_center()
          .border_1().border_color(on ? tint(t.accent, "44") : "#00000000")
          .when(key === "lead", el => el.flex_grow(1.25))
          .when(key !== "lead", el => el.flex_1())
          .when(on, el => el.bg(t.selected))
          .child(line(title, on ? t.foreground : t.muted, 11).font_medium().when(on, el => el.font_semibold()))
          .when(count != null, el => el.child(monoLine(t, count, on ? t.accent : t.muted, 10).font_semibold().flex_none()));
        return click(item, t, "board-section-" + key, () => this.setBoardSection(key))
          .role("tab").aria_selected(on).tooltip(hint)
          .accessibility_label(title + (count == null ? "" : ", " + count));
      }));
  }

  boardLead(t, box, count, focused) {
    const coord = this.data.coordinator;
    const capacity = this.data.limits;
    const leadCard = card(t).gap(8);
    let hasLeadCard = false;
    if (coord) {
      hasLeadCard = true;
      leadCard.child(this.terminal(t, coord, true))
        .when(coord.runtime_current === false, el => el.child(this.upgradeNotice(t, coord)))
        .when(!!coord.provider || !!coord.root, el => el.child(col(3).pt(6).border_t(1).border_color(t.border)
          .when(!!coord.provider, meta => meta.child(body(launchSummary(coord), t.muted).text_size(11.5)))
          .when(!!coord.root, meta => meta.child(row(5).child(icon("folder", t.muted, 12))
            .child(monoLine(t, coord.root, t.muted, 11).flex_1().tooltip(coord.root))))));
    }
    if (capacity) {
      const ratio = capacity.max_workers > 0
        ? Math.min(100, Math.round((capacity.active_workers / capacity.max_workers) * 100)) : 0;
      const tone = capacity.available_workers ? t.done : t.blocked;
      const slotRow = click(col(5).flex_none().p(8).rounded(7).bg(t.surface).border_1().border_color(t.border),
        t, "worker-slots", () => this.select("Monitor"))
        .role("button").accessibility_label("Slot worker semua proyek, " + capacity.active_workers + " dari " + capacity.max_workers)
        .child(row(7)
          .child(dot(tone))
          .child(line("Slot worker · semua proyek", t.foreground, 12).flex_1())
          .child(monoLine(t, capacity.active_workers + " / " + capacity.max_workers, t.foreground, 11.5).font_semibold())
          .child(icon("chevron-right", t.muted, 12)))
        .child(div().h(3).rounded(2).bg(t.hover).overflow_hidden()
          .child(div().h(3).w(ratio + "%").rounded(2).bg(capacity.available_workers ? t.accent : t.blocked)));
      if (hasLeadCard) leadCard.child(slotRow);
      else { hasLeadCard = true; leadCard.child(slotRow); }
    }
    if (hasLeadCard) box.child(leadCard);
    if (!coord || !count) box.child(card(t)
      .when(!coord, el => el
        .child(body("Jalankan perintah ini di terminal dari folder mana pun.", t.foreground))
        .child(monoLine(t, "ork start", t.accent, 12)))
      .when(!count, el => el
        .child(addProjectButton(this, t))
        .child(body("Daftarkan tiap proyek sekali saja. Untuk repositori Git, gunakan perintah berikut.", t.foreground))
        .child(monoLine(t, "ork project add alias /path/repo", t.accent, 12))
        .child(folderHint(t))
        .child(body("Ganti alias dan lokasi contoh dengan nama dan lokasi proyek Anda.", t.muted)))
      .when(!coord, el => el.child(body("Ketik permintaan di tab koordinator.", t.muted))));
    if (count) box.child(row(8)
      .child(button(t, "open-flow", "Alur kerja dan templat", !this.busy && !this.error && (cx => openWorkflow(this,cx))).h(28).flex_grow(1))
      .child(button(t, "open-notes", "Memori proyek", !this.busy && !this.error && (cx => {
        if (this.project) openNotes(this,cx,this.project);
        else this.book = {};
      })).h(28).flex_grow(1)));
    if (focused && count) {
      box.child(section(t, "Proyek terdaftar", count));
      for (const [i, p] of this.data.projects.entries()) {
        const activeAgents = this.data.workers.filter(w => w.project === p.alias).length;
        const totalTasks = this.data.tasks.filter(task => task.project === p.alias).length;
        const selected = this.project === p.alias;
        const kind = p.kind === "folder" ? "Folder" : "Git";
        box.child(click(card(t).gap(4).when(selected, el => el.border_color(tint(t.accent, "66")).bg(tint(t.accent, "12"))),
          t, "board-project-" + i, () => {
            this.project = selected ? "" : p.alias;
            this.limit = 40;
            this.filterChanged();
          })
          .role("button").tooltip(String(p.root || p.alias))
          .accessibility_label([p.alias, kind, activeAgents + " agen", totalTasks + " tugas"].join(", "))
          .child(row(6)
            .child(icon("folder", selected ? t.accent : t.muted, 13))
            .child(line(p.alias, selected ? t.accent : t.foreground, 12.5).font_semibold().flex_1())
            .child(pill(t, kind, t.muted, t.surface, false, t.border))
            .when(selected, el => el.child(icon("check", t.done, 13))))
          .when(!!p.root, el => el.child(monoLine(t, p.root, t.muted, 11).tooltip(p.root)))
          .child(row(8)
            .child(monoLine(t, activeAgents + " agen", activeAgents ? t.accent : t.muted, 10.5))
            .child(monoLine(t, totalTasks + " tugas", t.muted, 10.5))));
      }
    }
  }

  boardAgents(t, box, f, focused) {
    if (!f.workers.length) {
      box.child(empty(t, "Belum ada agen" + (this.project || this.search.value() ? " yang cocok." : "."),
        this.project || this.search.value() ? "Ubah filter proyek atau kata pencarian." : "Worker aktif akan muncul dikelompokkan per proyek."));
      return;
    }
    const groups = new Map();
    for (const [index, worker] of f.workers.entries()) {
      const alias = worker.project || "";
      if (!groups.has(alias)) groups.set(alias, []);
      groups.get(alias).push({ index, worker });
    }
    for (const [alias, entries] of groups.entries()) {
      const proj = this.projectMeta(alias);
      const kind = proj ? (proj.kind === "folder" ? "Folder" : "Git") : "";
      const base = proj?.root ? folderName(proj.root) : "";
      const showBase = !!base && base !== alias && base !== proj.root;
      const groupCard = card(t).p(0).gap(0).overflow_hidden();
      const header = col(4).px(10).py(7).bg(t.surface).border_b(1).border_color(t.border)
        .child(row(6)
          .child(icon("folder", t.accent, 13))
          .child(line(alias || "Tanpa proyek", t.foreground, 12).font_semibold().tooltip(proj?.root || alias || ""))
          .when(!!kind, el => el.child(pill(t, kind, t.muted, t.background, false, t.border)))
          .when(showBase, el => el.child(monoLine(t, base, t.muted, 10.5).flex_1().tooltip(proj.root)))
          .when(!showBase, el => el.child(div().flex_1()))
          .child(monoLine(t, entries.length + " agen", t.muted, 10.5).flex_none()));
      if (focused && (proj?.root || alias)) {
        const sub = row(6).items_center();
        if (proj?.root) sub.child(monoLine(t, proj.root, t.muted, 10.5).flex_1().tooltip(proj.root));
        else sub.child(div().flex_1());
        if (alias && this.data.projects.some(p => p.alias === alias)) {
          sub.child(button(t, "agent-notes-" + alias, "Memori",
            !this.busy && !this.error && (cx => openNotes(this, cx, alias))).h(24).px(8).text_size(11));
        }
        header.child(sub);
      }
      groupCard.child(header);
      for (const [pos, { index: i, worker: w }] of entries.entries()) {
        const task = this.data.byId.get(w.task_id);
        const name = agentName(w, task);
        const title = task?.title || w.task_id || "Tanpa tugas";
        const info = [w.project, w.terminal, verified(w) ? "" : "Belum terverifikasi"].filter(Boolean).join(" · ");
        const phase = phaseLabel(task?.phase);
        const modeLabel = task?.mode === "write"
          ? (task.paths?.length ? "Tulis · " + task.paths.length + " file" : "Tulis")
          : task?.mode === "read" ? "Baca" : "";
        const providerLabel = w.provider ? providerTag(w) : "";
        const checkoutName = task?.checkout ? folderName(task.checkout) : "";
        const hasTags = !!(phase || modeLabel || providerLabel);
        const item = col(4).px(10).py(8)
          .when(pos > 0, el => el.border_t(1).border_color(t.border))
          .child(row(6)
            .child(agentIcon(verified(w) ? t.accent : t.muted, 14))
            .child(line(name || title, t.foreground, 12.5).font_semibold().flex_1().tooltip(String(name || title)))
            .child(status(t, w.status))
            .child(icon("chevron-right", t.muted, 12)))
          .when(!!name, el => el.child(line(title, t.foreground, 12).tooltip(String(title))))
          .when(focused && task && showSummary(task), el => el.child(line(task.summary, t.muted, 11.5).tooltip(task.summary)))
          .when(hasTags, el => el.child(row(4).flex_wrap().pt(1)
            .when(!!phase, p => p.child(pill(t, phase, t.foreground, t.surface, false, t.border)))
            .when(!!modeLabel, p => p.child(pill(t, modeLabel,
              task.mode === "write" ? t.accent : t.muted,
              task.mode === "write" ? tint(t.accent, "18") : t.surface, false,
              task.mode === "write" ? tint(t.accent, "44") : t.border)))
            .when(!!providerLabel, p => p.child(pill(t, providerLabel, t.muted, t.surface, true, t.border)))))
          .child(row(6)
            .child(monoLine(t, info, verified(w) ? t.muted : t.blocked, 11).flex_1().tooltip(proj?.root ? info + " · " + proj.root : info))
            .when(!!checkoutName, el => el.child(monoLine(t, "Salinan · " + checkoutName, t.accent, 10.5)
              .max_w(136).tooltip(task.checkout))));
        groupCard.child(click(item, t, "worker-" + i,
          () => this.select(this.tab, { id: w.task_id, terminal: w.terminal }))
          .role("button").accessibility_label([name, title, info, label(w.status), phase, modeLabel].filter(Boolean).join(", ")));
        if (w.runtime_current === false || w.refresh_pending || w.awaiting_registration) {
          groupCard.child(col(0).px(5).pb(8).child(this.workerUpgradeNotice(t, w)));
        }
      }
      box.child(groupCard);
    }
  }

  boardTasks(t, box, f, tasks, filtered) {
    const filters = this.stageFilters(t, f.tasks);
    if (filters) box.child(filters);
    if (!tasks.length) box.child(empty(t, filtered ? "Tidak ada tugas yang cocok" : "Belum ada tugas",
      filtered ? "Ubah filter atau kata pencarian." : "Tugas dari koordinator akan muncul di sini."));
    box.children(tasks.slice(0, this.limit).map(task => this.taskCard(t, task)));
    if (tasks.length > this.limit) box.child(this.more(t, tasks.length, "board"));
  }

  board(t, f) {
    const tasks = f.tasks.filter(task => !this.stage || task.lane.key === this.stage);
    const filtered = this.project || this.search.value() || this.stage;
    const activeSection = this.boardSection || "all";
    const board = scroll("board").gap(10);
    const waiting = f.open.filter(needsReply).length;
    if (waiting) {
      board.child(click(row(8).flex_none().rounded(8).px(12).h(36).bg(tint(t.blocked, "1c"))
        .border_1().border_color(tint(t.blocked, "4d")), t, "review", () => showPanel("Inbox", {
        project:this.project, question:f.open.find(needsReply)?.id
      }))
        .role("button").accessibility_label("Buka Inbox, " + waiting + " keputusan menunggu jawaban")
        .child(dot(t.blocked)).child(line(waiting + " keputusan menunggu jawaban", t.foreground).font_medium().flex_1())
        .child(icon("chevron-right", t.muted)));
    }
    const integrationPending = [];
    const seenRequests = new Set();
    for (const task of f.tasks) {
      if (task.integration_group?.length > 1 && task.request_id && !seenRequests.has(task.request_id)) {
        seenRequests.add(task.request_id);
        if (this.data.integrations?.[task.request_id]?.state !== "CONFIRMED") integrationPending.push(task);
      }
    }
    if (integrationPending.length) {
      const target = integrationPending.find(t => this.data.integrations?.[t.request_id]?.state === "PASS")
        || integrationPending[0];
      const info = this.data.integrations?.[target.request_id];
      const moreRequests = integrationPending.length - 1;
      const heading = (integrationLabels[info?.state] || "Tes gabungan") + " · " +
        target.integration_group.length + " salinan";
      board.child(click(row(8).flex_none().rounded(8).px(12).py(8).bg(tint(t.accent, "18"))
        .border_1().border_color(tint(t.accent, "4d")), t, "board-integration",
        () => this.select("Board", { id: target.id, section: "integration" }))
        .role("button").accessibility_label("Buka tes gabungan, " + heading)
        .child(dot(t.accent))
        .child(col(1).flex_1()
          .child(line(heading, t.foreground, 12).font_medium())
          .child(monoLine(t, target.request_id, t.muted, 10.5).tooltip(target.request_id))
          .when(moreRequests > 0, el => el.child(line(moreRequests + " permintaan lain", t.muted, 11))))
        .child(icon("chevron-right", t.muted)));
    }
    board.child(this.boardNav(t, f.workers.length, tasks.length));
    const pending = this.data.deliveries || [];
    if (pending.length) {
      board.child(callout(t, t.blocked, pending.length + " pesan menunggu konfirmasi" +
        (pending.some(d => ["uncertain", "sending"].includes(d.state)) ? " · Periksa terminal" : "")));
    }
    const count = this.data.projects.length;
    if (activeSection === "lead") {
      const box = col(8).child(section(t, "Koordinator global", count + " alias aktif"));
      this.boardLead(t, box, count, true);
      board.child(box);
      return board;
    }
    if (activeSection === "agents") {
      const box = col(8).child(section(t, "Agen", f.workers.length));
      this.boardAgents(t, box, f, true);
      board.child(box);
      return board;
    }
    if (activeSection === "tasks") {
      const box = col(8).child(section(t, "Tugas", tasks.length));
      this.boardTasks(t, box, f, tasks, filtered);
      board.child(box);
      return board;
    }
    board.child(fold(this, t, "board-lead", "Koordinator global", count + " alias aktif",
      box => this.boardLead(t, box, count, false), () => { this.upgrade = null; }));
    board.child(fold(this, t, "board-agents", "Agen", f.workers.length,
      box => this.boardAgents(t, box, f, false), () => { this.workerUpgrade = null; }));
    board.child(fold(this, t, "board-tasks", "Tugas", tasks.length,
      box => this.boardTasks(t, box, f, tasks, filtered)));
    return board;
  }

  kanban(t, f) {
    const groups = lanes;
    const visible = Math.min(groups.length, Math.max(1, Math.floor((this.width - 16) / 212)));
    const width = (this.width - 16) / visible - 8;
    const panel = v_flex().size_full().min_h(0);
    if (groups.length > visible) {
      panel.child(row(4).flex_none().flex_wrap().px(12).pt(9).children(groups.map((l, i) =>
        click(row(4).flex_none().px(7).h(26).bg(t.hover).rounded(6).justify_center(), t, "jump-" + l.key,
          () => this.lanes.scroll_to_item(i)).tooltip(l.label)
          .child(dot(t[l.tone])).child(line(l.label, t.foreground, 10.5)))));
    }
    return panel.child(div().flex_1().min_h(0).child(h_flex().id("kanban-scroll").size_full().items_start()
      .overflow_x_scrollbar().track_scroll(this.lanes).p(12).gap(8).children(groups.map(l => {
        const tasks = f.tasks.filter(task => task.lane === l);
        const questions = l.key === "attention" ? f.open.filter(q => needsReply(q) && !this.data.byId.has(q.task_id)) : [];
        if (l.key === "queue" && Array.isArray(this.data.queue_plan?.next_tasks)) {
          const order = new Map(this.data.queue_plan.next_tasks.map((id, i) => [id, i]));
          tasks.sort((a,b) => (order.get(a.id) ?? Infinity) - (order.get(b.id) ?? Infinity));
        }
        const key = "lane-" + l.key;
        const lane = v_flex().w(width).flex_none().min_h(0).rounded(9).bg(t.chrome)
          .child(row(4).px(6).h(35).flex_none().child(dot(t[l.tone]))
            .child(foldHeader(this, t, key, l.label, tasks.length + questions.length).flex_1()));
        if (this.folded.has(key)) return lane;
        return lane.h_full()
          .child(div().flex_1().min_h(0).child(scroll(key).p(6)
            .when(!tasks.length && !questions.length, el => el.child(empty(t,
              this.project || this.search.value() ? "Tidak ada yang cocok" :
                l.key === "attention" ? "Tidak ada pertanyaan" : "Belum ada tugas")))
            .children(questions.map(q => click(card(t), t, "question-" + q.id,
              () => showPanel("Inbox", {question:q.id})).child(line(q.owner_name || q.project || "Claudia", t.accent))
              .when(!!q.qa_recheck_task_id, el => el.child(body(qaTarget(q), t.accent)))
              .child(body(q.question, t.foreground).font_semibold()).child(line("Buka di Inbox", t.muted, 11))))
            .children(tasks.slice(0, this.limit).map(task => this.taskCard(t, task, true)))
            .when(tasks.length > this.limit, el => el.child(this.more(t, tasks.length, l.key)))));
      }))));
  }

  decision(t, q) {
    return decisionView(this, t, q);
  }

  event(t, e, i) {
    const task = this.data.byId.get(e.task_id);
    const name = agentName(e) || task?.agent;
    const item = col(4).p(8).rounded(8)
      .child(row(8).child(line(label(e.kind), t.foreground).font_medium().tooltip(label(e.kind)))
        .child(name ? line(name, t.muted).flex_1().tooltip(name) : div().flex_1())
        .child(line(stamp(e.at), t.muted, 11).flex_none()))
      .child(body(e.summary, t.foreground));
    if (!task || this.detail) return item;
    return click(item, t, "event-" + i, () => this.select(this.tab, { id: task.id }))
      .child(row(8).child(line(task.title || task.id, t.muted, 11).flex_1().tooltip(String(task.title || task.id)))
        .child(line(task.project, t.muted, 11).max_w(100).tooltip(task.project)).child(icon("chevron-right", t.muted, 12)));
  }

  history(t, f) {
    const m = this.data.metrics;
    const seconds = v => v == null ? "—" : String(v).replace(".", ",") + " dtk";
    const metric = (title, value) => row(8).child(line(title, t.muted).flex_1())
      .child(monoLine(t, value, t.foreground, 12).font_medium().flex_none());
    return scroll("history").gap(12)
      .when(!!m, el => el.child(fold(this, t, "history-summary", "Ringkasan lokal", "Semua proyek", box => box
        .child(card(t).p(12).gap(5)
          .child(metric("Tugas selesai", m.tasks.done ?? 0))
          .child(metric("Gagal", m.tasks.failed ?? 0))
          .child(metric("Terhambat", m.tasks.blocked ?? 0))
          .child(div().h(1).my(4).bg(t.border))
          .child(metric("Rata-rata durasi tugas", seconds(m.avg_task_seconds)))
          .when(!m.inbox, el => el.child(metric("Tunggu keputusan", seconds(m.avg_decision_seconds))))
          .when(!!m.inbox, el => el
            .child(div().h(1).my(4).bg(t.border))
            .child(metric("Pertanyaan Inbox", m.inbox.total))
            .child(metric("Masih terbuka", m.inbox.open))
            .child(metric("Teknis", m.inbox.by_category.technical ?? 0))
            .child(metric("Bisnis atau produk", m.inbox.by_category.business ?? 0))
            .child(metric("Tanpa kategori", m.inbox.by_category.unclassified ?? 0))
            .child(metric("Rata-rata tunggu jawaban", seconds(m.inbox.avg_answer_seconds))
              .tooltip("Dari " + m.inbox.timed_answers + " pertanyaan dengan waktu tercatat")))
          .when(!!m.code_review, el => el
            .child(div().h(1).my(4).bg(t.border))
            .child(metric("Putaran review kode", m.code_review.rounds))
            .child(metric("Dengan temuan", m.code_review.issues))
            .child(metric("Lulus review", m.code_review.passed)))
          .child(metric("Token Ork tercatat", tokens(this.usage?.total_tokens ?? m.tokens)).tooltip("Detail di Monitor"))))))
      .child(fold(this, t, "history-events", "Aktivitas terbaru", f.history.length, box => box
        .children(f.history.slice(0, this.limit).map((e, i) => this.event(t, e, i)))
        .when(f.history.length > this.limit, el => el.child(this.more(t, f.history.length, "history")))
        .when(!f.history.length, el => el.child(empty(t, "Belum ada aktivitas")))));
  }

  activity(t, task) {
    const active = this.timeline === task.request_id;
    const ready = !this.busy && !this.error;
    const box = col(6).child(button(t, "timeline", active ? "Tutup linimasa" : "Linimasa · " + task.request_id,
      ready && (cx => {
        if (this.detail?.id !== task.id) return;
        this.timeline = active ? null : task.request_id;
        this.timelineLimit = 40;
        if (!active) this.sync(cx);
      })));
    if (!active) return box;
    const events = (this.data.timeline || []).filter(e => e.request_id === task.request_id);
    box.child(section(t, "Aktivitas semua proyek · " + task.request_id, events.length));
    for (const e of [...events].reverse()) {
      const item = card(t)
        .child(body("#" + e.id + " · " + stamp(e.at) + " · " + e.worker, t.accent))
        .child(body([e.project, e.task_id || e.target_task || "Seluruh permintaan", e.phase || label(e.kind)].filter(Boolean).join(" · "), t.muted))
        .child(body(e.summary, t.foreground));
      if (e.attempt_id) item.child(body("Sesi · " + e.attempt_id, t.muted));
      if (e.message) item.child(body(e.message, t.foreground));
      if (e.files?.length) item.child(body("File · " + e.files.join(", "), t.foreground));
      if (e.checks?.length) item.child(body("Tes · " + e.checks.join("\n"), t.foreground));
      box.child(item);
    }
    if (events.length >= this.timelineLimit) {
      if (this.timelineLimit < 200) box.child(button(t,"older-events","Aktivitas sebelumnya",ready && (cx => {
        this.timelineLimit += 40;
        this.sync(cx);
      })));
      else box.child(body("Baca dari awal dengan ork timeline " + task.request_id + ". Lanjutkan dengan --after ID_EVENT.", t.muted));
    }
    return box;
  }

  setDetailSection(next) {
    const current = this.detailSection || "all";
    const target = current === next && next !== "all" ? "all" : next;
    this.detailSection = target;
    this.limit = 40;
    if (target !== "all" && target !== "activity") this.workerUpgrade = null;
  }

  detailNav(t, sections) {
    const active = this.detailSection || "all";
    const dense = this.width < 365;
    return row(3).flex_none().flex_wrap().role("tab_list").p(3).rounded(8).bg(t.chrome).border_1().border_color(t.border)
      .children(sections.map(([key, title, count, highlight]) => {
        const on = active === key;
        const hint = key === "all" ? "Tampilkan semua bagian detail" : "Fokus pada " + title;
        const item = row(dense ? 3 : 4).h(26).px(dense ? 6 : 8).rounded(6).justify_center().flex_grow(1)
          .border_1().border_color(on ? tint(highlight ? t.blocked : t.accent, "55") : "#00000000")
          .when(on, el => el.bg(highlight ? tint(t.blocked, "1e") : t.selected))
          .when(highlight && !on, el => el.child(dot(t.blocked)))
          .child(line(title, on ? (highlight ? t.blocked : t.foreground) : (highlight ? t.foreground : t.muted), 11)
            .font_medium().when(on, el => el.font_semibold()))
          .when(count != null, el => el.child(monoLine(t, count, on ? (highlight ? t.blocked : t.accent) : t.muted, 10)
            .font_semibold().flex_none()));
        return click(item, t, "detail-section-" + key, () => this.setDetailSection(key))
          .role("tab").aria_selected(on).tooltip(hint)
          .accessibility_label(title + (count == null ? "" : ", " + count));
      }));
  }

  integrationCard(t, task) {
    const id = task.id;
    const info = this.data.integrations?.[task.request_id];
    const run = info ? info.run : this.runEvidence?.request_id === task.request_id ? this.runEvidence : null;
    const raw = this.checks.value();
    const value = raw.trim();
    const problem = ideaProblem(value);
    const revision = this.data.revision;
    const ready = !this.busy && !this.error;
    const group = task.integration_group || [];
    const stripe = run?.state === "PASS" || info?.state === "CONFIRMED" ? t.done : t.blocked;

    return accentCard(t, stripe, box => {
      box.gap(9);
      // 1. Header
      box.child(col(4)
        .child(row(6)
          .child(line("Tes gabungan · " + task.request_id, t.foreground, 13).font_semibold().flex_1().tooltip(task.request_id))
          .child(pill(t, run ? run.state : group.length + " salinan",
            run ? (run.state === "PASS" ? t.done : t.blocked) : t.blocked,
            tint(run ? (run.state === "PASS" ? t.done : t.blocked) : t.blocked, "1e"),
            !!run)))
        .child(body(integrationHint(info), t.muted).text_size(12)));
      if (info?.state === "CONFIRMED" || info?.runner) return;

      // 2. Structured list of checkouts in the integration group
      const list = col(0).rounded(7).bg(t.surface).border_1().border_color(t.border).overflow_hidden();
      for (const [i, r] of group.entries()) {
        const checkoutName = folderName(r.checkout);
        const peer = (r.task_id && this.data.byId.get(r.task_id)) ||
          (checkoutName && this.data.byId.get(checkoutName)) ||
          this.data.tasks.find(entry => entry.checkout && entry.checkout === r.checkout);
        const isCurrent = peer?.id === task.id || (!!task.checkout && r.checkout === task.checkout);
        const peerState = r.state || peer?.state;
        const entry = col(3).px(9).py(7).when(i > 0, el => el.border_t(1).border_color(t.border))
          .child(row(5)
            .child(icon("folder", isCurrent ? t.accent : t.muted, 12))
            .child(line(r.project, t.foreground, 11.5).font_semibold())
            .when(!!peer?.agent, el => el.child(agentLine(t, peer.agent).flex_1()))
            .when(!peer?.agent, el => el.child(div().flex_1()))
            .when(isCurrent, el => el.child(pill(t, "Tugas ini", t.accent, tint(t.accent, "1c"), false, tint(t.accent, "44"))))
            .when(!!peerState, el => el.child(status(t, peerState)))
            .when(!!peer && !isCurrent, el => el.child(icon("chevron-right", t.muted, 11))))
          .child(row(6)
            .child(monoLine(t, checkoutName || r.checkout, isCurrent ? t.accent : t.foreground, 11).font_medium().tooltip(r.checkout))
            .when(!!checkoutName && checkoutName !== r.checkout, el => el.child(monoLine(t, r.checkout, t.muted, 10.5).flex_1().tooltip(r.checkout))));
        if (peer && !isCurrent) {
          list.child(click(entry, t, "integration-peer-" + peer.id,
            () => this.select(this.tab, { id: peer.id }))
            .role("button").tooltip("Buka detail " + (peer.agent || peer.id) + " · " + r.checkout)
            .accessibility_label(["Buka tugas", r.project, peer.agent || peer.id, checkoutName].filter(Boolean).join(", ")));
        } else {
          list.child(entry);
        }
      }
      box.child(col(4)
        .child(line("Salinan dalam permintaan ini (" + group.length + ")", t.muted, 11).font_medium())
        .child(list));

      // 3. Automated integration run path
      const autoBox = col(6).p(9).rounded(7).bg(t.surface).border_1().border_color(t.border)
        .child(row(6)
          .child(line("1. Hasil tes otomatis", t.foreground, 12).font_semibold().flex_1())
          .child(button(t, "show-runs", "Lihat hasil otomatis", ready && (cx => {
            if (info) return this.sync(cx);
            this.sync(cx, {args:["integration","status",task.request_id], result:data => {
              this.runEvidence = data.runs.at(-1);
              if (!this.runEvidence) this.message = "Belum ada tes otomatis untuk permintaan ini.";
            }});
          }))));
      if (!run && (!info || info.state === "UNCONFIGURED")) {
        autoBox.child(body("Alternatif dari terminal kontrol", t.muted).text_size(11.5))
          .child(col(0).px(7).py(5).rounded(6).bg(t.background).border_1().border_color(t.border)
            .child(monoLine(t, "ork integration run " + task.request_id + " tes.json", t.accent, 11)
              .tooltip("ork integration run " + task.request_id + " tes.json")));
      } else if (run) {
        const pass = run.state === "PASS";
        const fail = run.state === "FAIL" || run.state === "ERROR";
        const stateColor = pass ? t.done : fail ? t.ansi1 : t.blocked;
        autoBox.child(row(6)
          .child(monoLine(t, run.id + " · " + run.state, stateColor, 11.5).font_semibold().flex_1())
          .child(pill(t, run.state, stateColor, tint(stateColor, "1e"), true)));
        if (run.tasks?.length) {
          const taskList = col(0).rounded(6).bg(t.background).border_1().border_color(t.border).overflow_hidden();
          for (const [i, item] of run.tasks.entries()) {
            const sha = typeof item.base_sha === "string" ? item.base_sha : "";
            taskList.child(row(6).px(8).py(5).when(i > 0, el => el.border_t(1).border_color(t.border))
              .child(monoLine(t, item.task_id, t.foreground, 11).font_medium())
              .child(monoLine(t, "revisi " + item.revision, t.muted, 10.5))
              .child(monoLine(t, sha.slice(0, 12), t.muted, 10.5).flex_1().text_right().tooltip(sha)));
          }
          autoBox.child(taskList);
        }
        for (const check of run.checks || []) {
          const checkOk = check.state === "PASS";
          const checkFail = check.state === "FAIL" || check.state === "ERROR";
          const checkColor = checkOk ? t.done : checkFail ? t.ansi1 : t.blocked;
          const cmd = Array.isArray(check.argv) ? check.argv.join(" ") : String(check.argv ?? "");
          autoBox.child(col(4).p(8).rounded(6).bg(t.background).border_1().border_color(t.border)
            .child(row(6)
              .child(pill(t, check.project, t.foreground, t.surface, true, t.border))
              .child(div().flex_1())
              .child(pill(t, check.state, checkColor, tint(checkColor, "1e"), true)))
            .child(mono(body(cmd, t.foreground).text_size(11), t))
            .when(!!check.output, el => el.child(col(0).p(6).rounded(5).bg(t.surface).border_1().border_color(t.border)
              .child(mono(body(check.output, t.muted).text_size(11).line_height("16px"), t)))));
        }
        if (run.repair_diagnosis)
          autoBox.child(body("Diagnosis Claudia · " + run.repair_diagnosis, t.foreground).text_size(11.5));
        if (info?.state === "FAIL" && run.automatic && run.repairs_left === 0 && !run.repair) {
          autoBox.child(body("Jatah tambahan berlaku untuk satu perbaikan dan tes ulang. Izin file tetap sama.", t.muted).text_size(11.5))
            .child(button(t, "allow-repair", "Izinkan satu perbaikan lagi", ready && (cx => {
              if (this.detail?.id === id && this.data.revision === revision &&
                  this.data.integrations?.[task.request_id]?.run === run)
                this.sync(cx, {args:["integration","allow",task.request_id,run.id],
                  result:() => { this.message = "Satu perbaikan tambahan diizinkan. Claudia akan memeriksa hasilnya."; }});
            })));
        }
        for (const reader of info?.reviewers || []) {
          autoBox.child(body("Reviewer " + reader.project + " · " + reader.task_id + " · " +
            (reader.queue_error || (reader.report_id && !reader.passed ? "Periksa laporan" : label(reader.state))), t.muted).text_size(11.5));
        }
        if (pass && !info?.reviewers) {
          autoBox.child(button(t, "accept-run", "Konfirmasi hasil ini", ready && (cx => {
            if (this.detail?.id === id && this.data.revision === revision &&
                (info ? this.data.integrations?.[task.request_id]?.run : this.runEvidence) === run)
              this.sync(cx, {args:["confirm-integration",task.request_id,"--revision",String(revision),"--run-id",run.id]});
          }), true));
        }
      }
      box.child(autoBox);

      if (info && (run?.automatic || ["REPAIRING", "RUNNING", "WAITING"].includes(info.state))) return;
      // 4. Manual evidence path
      box.child(col(6).p(9).rounded(7).bg(t.surface).border_1().border_color(t.border)
        .child(row(6)
          .child(line("2. Bukti manual dari tes terpisah", t.foreground, 12).font_semibold().flex_1())
          .child(monoLine(t, "1 konfirmasi · " + group.length + " salinan", t.muted, 10.5)))
        .child(body("Jika tes gabungan sudah lulus di luar perintah di atas, catat ringkasan nama tes dan buktinya dalam satu baris.", t.muted).text_size(11.5))
        .child(row().child(this.input(t, this.checks)))
        .when(!!problem, el => el.child(callout(t, t.ansi1, "Gunakan satu baris singkat tanpa kredensial.")))
        .child(row(6)
          .child(monoLine(t, [...raw].length + "/1000", t.muted, 10.5).flex_1())
          .child(button(t, "confirm-integration", "Catat tes lulus", value && !problem && ready && (cx => {
            if (this.detail?.id === id && this.checks.value().trim() === value && this.data.revision === revision) {
              this.sync(cx, {args:["confirm-integration", "--revision", String(revision), "--", task.request_id, value]});
            }
          }), true))));
    });
  }

  details(t) {
    const { id, terminal } = this.detail;
    const d = this.data, task = d.byId.get(id);
    const workers = d.workers.filter(w => w.task_id === id && (!terminal || w.terminal === terminal));
    const view = scroll("detail").gap(10);
    if (!task) {
      view.child(empty(t, "Tugas tidak tersedia", String(id ?? "")));
      view.child(fold(this, t, "detail-agents", "Agen", workers.length, box => {
        if (!workers.length) box.child(body([terminal, "Tidak ada agen terhubung."].filter(Boolean).join(" · "), t.muted));
      }, () => { this.workerUpgrade = null; }));
      return view;
    }

    const openDecisions = d.open.filter(q => q.task_id === id);
    const needsIntegration = task.integration_group?.length > 1;
    const hasWorkspaceMeta = ["automatic", "manual", "needs_scope"].includes(task.approval) ||
      !!task.paths?.length || !!task.checkout;
    const hasReview = !!(task.code_review || (task.mode === "write" && ["queued","starting","running","needs_decision"].includes(task.state)));
    const hasChanges = hasWorkspaceMeta || hasReview || !!task.checkout;
    const history = d.history.filter(e => e.task_id === id);

    const sections = [["all", "Semua", null, false]];
    if (needsIntegration) sections.push(["integration", "Tes gabungan", task.integration_group.length, true]);
    if (hasChanges) sections.push(["changes", "Perubahan", task.paths?.length || null, false]);
    sections.push(["report", "Laporan", task.report ? (task.report.evidence.length + task.report.checks.length) : null, false]);
    sections.push(["activity", "Aktivitas", workers.length + history.length || null, false]);
    const validKeys = new Set(sections.map(([k]) => k));
    const activeSection = validKeys.has(this.detailSection) ? this.detailSection : "all";
    const show = key => activeSection === "all" || activeSection === key;

    // Compact Task Header Card
    const longTitle = task.title.length > 220;
    const shownTitle = longTitle && !this.detailExpandedTitle
      ? task.title.slice(0, 210).trim() + "…" : task.title;
    const modeTag = task.mode ? (task.mode === "write" ? "Tulis" : "Baca") : "";
    view.child(card(t).gap(6)
      .child(row(5)
        .child(pill(t, task.project, t.foreground, t.surface, true, t.border).tooltip(task.project))
        .when(!!modeTag, el => el.child(pill(t, modeTag, task.mode === "write" ? t.accent : t.muted,
          task.mode === "write" ? tint(t.accent, "18") : t.surface, false,
          task.mode === "write" ? tint(t.accent, "40") : t.border)))
        .child(div().flex_1())
        .child(status(t, task.state)))
      .child(body(shownTitle, t.foreground).text_size(14.5).line_height("20px").font_semibold().tooltip(task.title))
      .when(longTitle, el => el.child(row().child(button(t, "toggle-detail-title",
        this.detailExpandedTitle ? "Ringkas instruksi" : "Lihat instruksi lengkap",
        () => { this.detailExpandedTitle = !this.detailExpandedTitle; }).h(24).px(8).text_size(11))))
      .child(col(3).pt(6).border_t(1).border_color(t.border)
        .when(!!task.agent, el => el.child(row(5).child(agentIcon(t.accent, 13)).child(agentLine(t, task.agent).flex_1())))
        .child(mono(body([task.id, phaseLabel(task.phase), stamp(task.updated_at)].filter(Boolean).join("  ·  "), t.muted).text_size(11), t))
        .when(!!task.attempt_id, el => el.child(mono(body("Percobaan · " + task.attempt_id, t.muted).text_size(11), t)))
        .when(!!task.profile, el => el.child(row().child(pill(t, "Profil · " + task.profile, t.accent, tint(t.accent, "1c"), true))))
        .when(showSummary(task), el => el.child(body(task.summary, t.foreground).text_size(12)))));

    // Submenu navigation bar
    view.child(this.detailNav(t, sections));

    // Urgent items always visible in "Semua" (and conflicts always visible)
    for (const msg of (this.data.conflicts || []).filter(m => m.includes(task.id))) {
      view.child(callout(t, t.blocked, msg));
    }
    if (activeSection === "all") {
      for (const q of openDecisions) view.child(this.decision(t, q));
      if (task.state === "blocked" || !!task.handoff_from) {
        view.child(handoffView(t, this, task, d.workers.some(w => w.task_id === id)));
      }
    }

    // Priority #1 Action: Tes gabungan (placed right near the top!)
    if (needsIntegration && show("integration")) {
      view.child(this.integrationCard(t, task));
    }

    // Contextual queue / dependency / model cards in "Semua"
    if (activeSection === "all") {
      if (task.state === "queued" && !d.workers.some(w => w.task_id === id)) view.child(modelSettings(t, this, task));
      if (task.models?.length) view.child(modelHistory(t, task));
      if (task.state === "queued") view.child(queueDetails(t, task, d));
      if (task.state === "review" && task.dependency_review) {
        view.child(card(t)
          .child(body("Review dependensi · " + task.dependency_review.report_id, t.foreground).font_semibold())
          .child(body(task.dependency_review.verdict, t.foreground))
          .child(body("Review akhir masih diperlukan.", t.muted)));
      }
    }

    // Changes section: workspace permissions, file list (collapsible when > 5), code review, diff
    if (show("changes")) {
      if (hasWorkspaceMeta) {
        const paths = task.paths || [];
        const longPaths = paths.length > 5;
        const shownPaths = longPaths && !this.detailExpandedPaths ? paths.slice(0, 5) : paths;
        view.child(card(t).gap(6)
          .when(task.approval === "automatic", m => m.child(row(6)
            .child(body("Izin tulis otomatis · " + paths.length + " file", t.done).font_medium().flex_1())
            .when(longPaths, el => el.child(button(t, "toggle-detail-paths",
              this.detailExpandedPaths ? "Ringkas daftar" : "Lihat semua " + paths.length,
              () => { this.detailExpandedPaths = !this.detailExpandedPaths; }).h(24).px(8).text_size(11)))))
          .when(task.approval === "manual", m => m.child(body("Izin tulis manual", t.muted).font_medium()))
          .when(task.approval === "needs_scope", m => m.child(body("Claudia perlu menentukan file untuk tugas ini.", t.blocked)))
          .when(!!shownPaths.length, m => m.child(col(0).p(8).rounded(7).bg(t.surface).border_1().border_color(t.border)
            .child(mono(body(shownPaths.join("\n"), t.foreground).text_size(11.5), t))))
          .when(longPaths && !this.detailExpandedPaths, m => m.child(monoLine(t, "+ " + (paths.length - 5) + " file lainnya disembunyikan", t.muted, 10.5)))
          .when(!!task.checkout, m => m.child(monoLine(t, "Folder kerja · " + folderName(task.checkout), t.accent, 11).tooltip(task.checkout))));
      }
      if (hasReview) view.child(reviewView(t, this, task));
      if (task.checkout) view.child(diffView(t, this, task));
    }

    // Activity & Agents section
    if (show("activity")) {
      const renderAgents = box => {
        if (!workers.length) box.child(body([terminal || task.terminal, "Tidak ada agen terhubung."].filter(Boolean).join(" · "), t.muted));
        for (const w of workers) {
          const name = agentName(w, task);
          const proj = this.projectMeta(w.project);
          const kind = proj ? (proj.kind === "folder" ? "Folder" : "Git") : "";
          const modeLabel = task.mode === "write"
            ? (task.paths?.length ? "Tulis · " + task.paths.length + " file" : "Tulis")
            : task.mode === "read" ? "Baca" : "";
          const checkoutName = task.checkout ? folderName(task.checkout) : "";
          const projectBox = col(4).p(8).rounded(7).bg(t.surface).border_1().border_color(t.border)
            .child(row(6)
              .child(icon("folder", t.accent, 13))
              .child(line(w.project, t.foreground, 12).font_semibold().flex_1().tooltip(proj?.root || w.project))
              .when(!!kind, el => el.child(pill(t, kind, t.muted, t.background, false, t.border)))
              .when(!!modeLabel, el => el.child(pill(t, modeLabel,
                task.mode === "write" ? t.accent : t.muted,
                task.mode === "write" ? tint(t.accent, "18") : t.background, false,
                task.mode === "write" ? tint(t.accent, "44") : t.border))))
            .when(!!proj?.root, el => el.child(monoLine(t, proj.root, t.muted, 11).tooltip(proj.root)))
            .when(!!checkoutName, el => el.child(monoLine(t, "Folder kerja · " + checkoutName, t.accent, 11).tooltip(task.checkout)))
            .when(!!w.provider, el => el.child(body(launchSummary(w), t.muted).text_size(11.5)));
          box.child(card(t).gap(7)
            .child(row(6)
              .child(agentIcon(verified(w) ? t.accent : t.muted, 14))
              .child(name && name !== task.agent ? agentLine(t, name).flex_1()
                : line(name || "Agen aktif", t.foreground, 12.5).font_semibold().flex_1())
              .child(status(t, w.status)))
            .child(projectBox)
            .child(this.terminal(t, w))
            .when(w.runtime_current === false || w.refresh_pending || w.awaiting_registration, el => el.child(this.workerUpgradeNotice(t, w))));
        }
      };
      if (activeSection === "activity") {
        const box = col(8).child(section(t, "Agen", workers.length));
        renderAgents(box);
        view.child(box);
      } else {
        view.child(fold(this, t, "detail-agents", "Agen", workers.length, renderAgents, () => { this.workerUpgrade = null; }));
      }
      if (task.request_id) view.child(this.activity(t, task));
      if (history.length) {
        if (activeSection === "activity") {
          const box = col(6).child(section(t, "Aktivitas tugas", history.length))
            .children(history.slice(0, this.limit).map((e, i) => this.event(t, e, i)))
            .when(history.length > this.limit, el => el.child(this.more(t, history.length, "task")));
          view.child(box);
        } else {
          view.child(fold(this, t, "detail-history", "Aktivitas tugas", history.length, box => box
            .children(history.slice(0, this.limit).map((e, i) => this.event(t, e, i)))
            .when(history.length > this.limit, el => el.child(this.more(t, history.length, "task")))));
        }
      }
    }

    // Report & Verification section
    if (show("report")) {
      view.child(verificationView(t, this, task));
      view.child(reportView(t, task.report, this));
    }

    return view;
  }

  content(t) {
    if (!this.data) return this.error ? empty(t, "Data belum bisa dimuat", this.error) : empty(t, "Memuat data Ork…");
    if (this.book) return notesView(t,this);
    if (this.flow) return workflowView(t,this);
    if (this.detail) return this.details(t);
    if (this.picking) return this.projects(t);
    if (this.tab === "Monitor") return monitorView(t, this);
    const f = filterData(this.data, this.project, this.search.value(), this.inboxSource);
    if (this.tab === "Inbox") return inboxView(this, t, f);
    if (this.tab === "Kanban") return this.kanban(t, f);
    if (this.tab === "History") return this.history(t, f);
    return this.board(t, f);
  }

  render(cx) {
    const t = { ...theme(), mono: cx?.theme?.()?.typography?.mono || settings().terminal_font || "Menlo" };
    if (this.toggleOnly) return sidebarButton(t);
    if (this.explorer) return explorerView(this,t);
    return v_flex().id("ork-root").size_full().min_h(0).min_w(0).overflow_hidden()
      .bg(t.canvas).text_color(t.foreground).text_size(12.5)
      .on_size_change((size, cx) => {
        this.width = Math.max(300, size.width / (settings().zoom || 1));
        cx.notify();
      })
      .child(this.header(t))
      .child(div().flex_1().min_h(0).min_w(0).overflow_hidden().child(this.content(t)));
  }
}
