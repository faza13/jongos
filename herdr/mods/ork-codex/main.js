import { decisionView, closeComposer, reconcileThreads } from "./threads.js";
import { verificationView } from "./verification.js";
import { View, div, svg } from "gpui-kit";
import { InputState, Input, ScrollHandle, h_flex, v_flex } from "gpui-base";
import { checking, exec, home, layout, props, run, settings, theme, watchFolder, window } from "herdr";
import { dashboard, filterData, verified, verifiedTarget, workerRefreshKey, ideaProblem, lanes, label, agentName,
  inboxSources, referenceLabel, syncSummary, referenceLink } from "./model.js";
import { row, col, line, agentLine, body, card, icon, dot, scroll, click, button, section, empty, folderHint,
  status, stamp, reportView, fold, foldHeader } from "./ui.js";

import { automationFields, handoffView, modelHistory } from "./automation.js";
import { openNotes, notesView } from "./memory.js";
import { openWorkflow, workflowFields, workflowView } from "./workflow.js";
import { diffView, reviewView } from "./changes.js";
import { explorerSnapshot, explorerView } from "./explorer.js";
import { hostState, monitorView, pollHost, pollUsage, tokens, warnings } from "./monitor.js";

const tabs = ["Board", "Inbox", "Kanban", "History", "Monitor"];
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
  return row(0).size_full().justify_center().pr(8).child(
    click(row(6).h(28).px(9).rounded(7).bg(panel.hidden ? t.hover : t.selected),
      t, "ork-toggle", () => run("layout.toggle", sidebar))
      .tooltip(hint).accessibility_label(hint)
      .child(icon("panel-right", color, 15))
      .child(line("Ork", color, 12).font_medium()));
}

async function ork(args) {
  if (checking()) return null;
  const timeout = args[0] === "sync" || args[0] === "notifications" && args[1] === "enable" ? 240000
    : ["start","handoff","refresh-worker"].includes(args[0]) ? 180000 : 30000;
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
    this.tab = "Board";
    this.project = "";
    this.inboxSource = "";
    this.limit = 40;
    this.width = 402;
    this.lanes = ScrollHandle.new();
    this.flowFields = workflowFields(this);
    this.automation = automationFields(this);
    this.search = InputState.new({ placeholder: "Cari tugas, nama, peran, atau ID" });
    this.note = InputState.new({ placeholder: "Isi catatan tanpa kredensial" });
    this.idea = InputState.new({ placeholder: "Tulis ide untuk koordinator" });
    this.checks = InputState.new({ placeholder: "Nama tes dan bukti hasil" });
    for (const field of [this.search, this.idea, this.checks, this.note]) {
      field.on("change", (_e, cx) => { this.limit = 40; cx.notify(); });
      field.on("focus", (_e, cx) => { this.typing = field; cx.notify(); });
      field.on("blur", (_e, cx) => { if (this.typing === field) this.typing = null; cx.notify(); });
    }
    this.search.on("submit", () => this.search.blur());
    if (checking()) return;
    this.sync(cx);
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
          const target = !this.explorer && this.data.notification_target;
          if (target && !this.closed && this.data.byId.has(target.task_id)) {
            // A click only identifies a task. Never route it to a terminal, or
            // consume a newer click that arrived during this dashboard read.
            const ack = await ork(["notifications","ack",target.token]);
            if (!this.closed && !ack.code && JSON.parse(ack.stdout).acknowledged) {
              this.pinnedTask = target.task_id;
              if (this.flow || this.book || this.choice?.field || this.checks?.value().trim() || this.automation?.next.value().trim()) {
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
          if (this.project && !this.data.projects.some(p => p.alias === this.project)) {
            this.project = "";
            this.limit = 40;
          }
          if (!this.explorer) reconcileThreads(this);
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
          this.message = "Batas tersimpan. Sesi yang aktif tetap berjalan.";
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
    closeComposer(this);
    this.upgrade = null;
    this.workerUpgrade = null;
    this.releaseChoice = null;
    if (this.detail?.id !== detail?.id) {
      this.handoff = null;
      this.automation?.next.set_value("");
    }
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
    return row(5).flex_none().py(2)
      .child(icon("terminal", t.muted))
      .child(line(worker.terminal, t.foreground).flex_1().font_medium().tooltip(worker.terminal || ""))
      .when(!verified(worker), el => el.child(line("Belum terverifikasi", t.blocked, 11)))
      .when(verified(worker), el => el
        .child(button(t, "peek-" + worker.terminal, "Intip", ready && (cx => this.sync(cx, { target, peek: true }))))
        .child(button(t, "focus-" + worker.terminal, "Fokus", ready && (cx => this.sync(cx, { target })), true)));
  }

  header(t) {
    const revision = this.data ? "r" + this.data.revision + "  ·  " + stamp(this.updated) : "Lokal";
    const count = this.data?.open.filter(q => q.phase !== "waiting_agent").length || 0;
    const alerts = warnings(hostState());
    return col(9).pt(12).px(12).pb(10).bg(t.surface).border_b(1).border_color(t.border)
      .child(row(8)
        .child(row(0).size(26).rounded(7).justify_center().bg(t.accent).child(icon("layers", t.accent_foreground, 16)))
        .child(line("Ork · Codex", t.foreground, 15).font_semibold())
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
          .child(click(row(0).size(26).rounded(6).justify_center(),
            t, "ork-hide", () => run("layout.hide", sidebar)).accessibility_label(hideLabel).tooltip(hideLabel)
            .child(icon("chevron-right", t.foreground, 16)))))
      .child(row(3).p(3).rounded(8).bg(t.chrome)
        .children(tabs.map(tab => {
          const on = this.tab === tab;
          return click(row(3).flex_1().h(26).rounded(6).justify_center(), t, "tab-" + tab, cx => {
            this.select(tab);
            if (tab === "Monitor") pollUsage(this, cx, ork);
          })
            .when(on, el => el.bg(t.selected).font_semibold())
            .child(line(tab, on ? t.foreground : t.muted, 11.8))
            .when(tab === "Inbox" && count > 0, el => el.child(line(count > 99 ? "99+" : count, t.blocked, 11).font_semibold()));
        })))
      .when(!!alerts.length, el => el.child(click(row().rounded(6).px(8).py(5).bg(t.hover),
        t, "host-warning", () => this.select("Monitor"))
        .child(dot(t.blocked)).child(line(alerts.map(a => a.text).join(" · "), t.blocked, 11.5).flex_1().font_medium())
        .child(icon("chevron-right", t.blocked, 12))))
      .when(!!this.detail, el => el.child(row()
        .child(button(t, "back", "‹  " + this.tab, () => this.select(this.tab)))
        .child(line("Detail tugas", t.muted))))
      .when(!this.detail && !this.flow && !this.book && !!this.data && this.tab !== "Monitor", el => el.child(row()
        .child(this.input(t, this.search))
        .when(!!this.search.value(), e => e.child(click(row().size(20).justify_center().rounded(6), t, "clear", () => this.search.set_value(""))
          .accessibility_label("Hapus pencarian").child(icon("x", t.muted))))
        .child(click(row().px(8).h(29).rounded(6).bg(this.project ? t.selected : t.hover), t, "projects", () => { this.picking = !this.picking; })
          .child(line(this.project || "Semua proyek", t.foreground, 11.5).max_w(110)).child(icon("chevron-down", t.muted, 11)))))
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

  projects(t) {
    const choose = name => { this.project = name; this.picking = false; this.limit = 40; };
    return scroll("projects-list").child(section(t, "Pilih proyek", this.data.projects.length + " alias aktif"))
      .child(button(t, "all-projects", "Semua proyek", () => choose(""), !this.project))
      .children(this.data.projects.map((p, i) => click(card(t), t, "project-" + i, () => choose(p.alias))
        .child(row().child(line(p.alias, t.foreground, 13).flex_1().font_semibold().tooltip(p.alias))
          .child(line(p.kind === "folder" ? "Folder" : "Git", t.muted, 11))
          .when(p.alias === this.project, el => el.child(icon("check", t.done))))
        .child(line(p.root, t.muted, 11)).tooltip(String(p.root))))
      .child(folderHint(t));
  }

  more(t, count, id) {
    return button(t, "more-" + id, "Lihat lagi  ·  " + (count - this.limit) + " tersisa", () => { this.limit += 40; });
  }

  taskCard(t, task, compact = false) {
    return click(card(t).gap(5), t, "task-" + task.id, () => this.select(this.tab, { id: task.id }))
      .child(row().child(dot(t[task.lane.tone]))
        .child(line(task.project, t.muted, 11).flex_1().font_medium().tooltip(task.project))
        .child(line(task.request_id || task.id, t.muted, 10.5).max_w(compact ? 66 : 115)))
      .child(body(task.title.length > 94 ? task.title.slice(0, 91).trim() + "…" : task.title, t.foreground).font_semibold().tooltip(task.title))
      .when(!!task.agent, el => el.child(agentLine(t, task.agent)))
      .when(task.state === "queued" && task.auto_dispatch, el => el.child(line(queueLabel(task), t.accent, 11)))
      .when(task.state === "queued" && !!task.queue_error, el => el.child(line("Kendala antrean", t.blocked, 11)))
      .when(!compact && showSummary(task), el => el.child(line(task.summary, t.muted, 11.5)))
      .child(row().child(line([label(task.state), task.phase].filter(Boolean).join(" · "), t[task.lane.tone], 11).flex_1())
        .child(line(stamp(task.updated_at), t.muted, 10.5)));
  }

  upgradeNotice(t, coord) {
    const target = coord.refresh_target;
    const box = card(t).child(body("Claudia masih memakai versi lama. Perbarui saat siaga untuk diskusi dan konfirmasi di Inbox, revisi saat ditinjau, verifikasi tugas dan panduan PStack terbaru.", t.blocked));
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
          if (this.upgrade !== target || this.data.coordinator?.refresh_target !== target ||
              this.tab !== "Board" || this.detail || this.folded?.has("board-lead") || this.closed || this.busy || this.error) return;
          this.upgrade = null;
          this.sync(cx, {args: ["start", "--refresh", "--refresh-target", target]});
        }), true)));
  }

  workerUpgradeNotice(t, worker) {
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
    const valid = () => !this.folded?.has(group) && !this.closed && !this.busy && !this.error && this.tab === tab && this.detail === detail &&
      this.data.workers.some(w => workerRefreshKey(this.data, w) === key);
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

  board(t, f) {
    const coord = this.data.coordinator;
    const coordinatorName = agentName(coord);
    const tasks = f.tasks.filter(task => !this.stage || task.lane.key === this.stage);
    const filtered = this.project || this.search.value() || this.stage;
    const board = scroll("board");
    const waiting = f.open.filter(q => q.phase !== "waiting_agent").length;
    if (waiting) {
      board.child(click(row(9).flex_none().rounded(8).p(10).bg(t.selected), t, "review", () => this.select("Inbox"))
        .child(dot(t.blocked)).child(line(waiting + " keputusan menunggu jawaban", t.foreground).font_medium().flex_1())
        .child(icon("chevron-right", t.muted)));
    }
    const count = this.data.projects.length;
    board.child(fold(this, t, "board-lead", "Koordinator global", count + " alias aktif", box => {
      if (coord) box.when(!!coordinatorName, el => el.child(agentLine(t, coordinatorName)))
        .child(this.terminal(t, coord, true))
        .when(coord.runtime_current === false, el => el.child(this.upgradeNotice(t, coord)))
        .when(!!coord.root, el => el.child(line(coord.root, t.muted, 11).tooltip(coord.root)));
      if (!coord || !count) box.child(card(t)
        .when(!coord, el => el
          .child(body("Jalankan perintah ini di terminal dari folder mana pun.", t.foreground))
          .child(line("ork start", t.accent, 12)))
        .when(!count, el => el
          .child(body("Daftarkan tiap proyek sekali saja. Untuk repositori Git, gunakan perintah berikut.", t.foreground))
          .child(line("ork project add alias /path/repo", t.accent, 12))
          .child(folderHint(t))
          .child(body("Ganti alias dan lokasi contoh dengan nama dan lokasi proyek Anda.", t.muted)))
        .when(!coord, el => el.child(body("Ketik permintaan di tab Codex.", t.muted))));
      const capacity = this.data.limits;
      if (capacity) box.child(click(row().flex_none().py(6).px(8).rounded(7).bg(t.hover),
        t, "worker-slots", () => this.select("Monitor"))
        .child(dot(capacity.available_workers ? t.done : t.blocked))
        .child(line("Slot worker · semua proyek", t.foreground, 11.5).flex_1())
        .child(line(capacity.active_workers + " / " + capacity.max_workers, t.foreground).font_semibold())
        .child(icon("chevron-right", t.muted, 12)));
      if (count) box.child(row(4)
        .child(button(t, "open-flow", "Alur kerja dan templat", !this.busy && !this.error && (cx => openWorkflow(this,cx))))
        .child(button(t, "open-notes", "Memori proyek", !this.busy && !this.error && (cx => {
          if (this.project) openNotes(this,cx,this.project);
          else this.book = {};
        }))));
    }, () => { this.upgrade = null; }));
    board.child(fold(this, t, "board-agents", "Agen", f.workers.length, box => {
      if (!f.workers.length) box.child(line("Belum ada agen" + (this.project || this.search.value() ? " yang cocok." : "."), t.muted));
      for (const [i, w] of f.workers.entries()) {
        const task = this.data.byId.get(w.task_id);
        const name = agentName(w, task);
        const title = task?.title || w.task_id || "Tanpa tugas";
        const info = [w.project, w.terminal, verified(w) ? "" : "Belum terverifikasi"].filter(Boolean).join(" · ");
        box.child(click(row(8).flex_none().py(6).px(5).rounded(7), t, "worker-" + i,
          () => this.select(this.tab, { id: w.task_id, terminal: w.terminal }))
          .child(row().size(29).justify_center().rounded(7).bg(t.hover)
            .child(icon("terminal", verified(w) ? t.accent : t.muted, 15)))
          .child(col(2).flex_1()
            .when(!!name, el => el.child(agentLine(t, name)))
            .child(line(title, t.foreground).font_medium().tooltip(String(title)))
            .child(line(info, t.muted, 11).tooltip(info)))
          .child(status(t, w.status)).child(icon("chevron-right", t.muted, 12)));
        if (w.runtime_current === false || w.refresh_pending || w.awaiting_registration) box.child(this.workerUpgradeNotice(t, w));
      }
    }, () => { this.workerUpgrade = null; }));
    const pending = this.data.deliveries || [];
    if (pending.length) board.child(body(pending.length + " pesan menunggu konfirmasi" + (pending.some(d => ["uncertain", "sending"].includes(d.state)) ? " · Periksa terminal" : ""), t.blocked));
    board.child(fold(this, t, "board-tasks", "Tugas", tasks.length, box => {
      const groups = lanes.filter(l => f.tasks.some(task => task.lane === l) || this.stage === l.key);
      if (groups.length) {
        box.child(h_flex().flex_none().gap(5).flex_wrap().pb(2)
          .children(groups.map(l => {
            const on = this.stage === l.key;
            return click(row(5).h(24).rounded(6).px(7).bg(on ? t.selected : t.hover), t, "stage-" + l.key,
              () => { this.stage = on ? null : l.key; this.limit = 40; })
              .child(dot(t[l.tone])).child(line(l.label, on ? t.foreground : t.muted, 11))
              .child(line(f.tasks.filter(task => task.lane === l).length, t.foreground, 11))
              .when(on, e => e.child(icon("x", t.foreground, 10)));
          })));
      }
      if (!tasks.length) box.child(empty(t, filtered ? "Tidak ada tugas yang cocok" : "Belum ada tugas",
        filtered ? "Ubah filter atau kata pencarian." : "Tugas dari koordinator akan muncul di sini."));
      box.children(tasks.slice(0, this.limit).map(task => this.taskCard(t, task)));
      if (tasks.length > this.limit) box.child(this.more(t, tasks.length, "board"));
    }));
    return board;
  }

  kanban(t, f) {
    if (!f.tasks.length) return empty(t, "Tidak ada tugas untuk ditampilkan", "Coba pilih proyek atau pencarian lain.");
    const groups = lanes.filter(l => f.tasks.some(task => task.lane === l));
    const visible = Math.min(groups.length, Math.max(1, Math.floor((this.width - 16) / 178)));
    const width = (this.width - 16) / visible - 8;
    const panel = v_flex().size_full().min_h(0);
    if (groups.length > visible) {
      panel.child(row(4).flex_none().px(12).pt(9).children(groups.map((l, i) =>
        click(row(4).flex_1().px(5).h(24).bg(t.hover).rounded(6).justify_center(), t, "jump-" + l.key,
          () => this.lanes.scroll_to_item(i)).tooltip(l.label)
          .child(dot(t[l.tone])).child(line(l.key === "attention" ? "Perhatian" : l.label, t.foreground, 10.5)))));
    }
    return panel.child(div().flex_1().min_h(0).child(h_flex().id("kanban-scroll").size_full().items_start()
      .overflow_x_scrollbar().track_scroll(this.lanes).p(12).gap(8).children(groups.map(l => {
        const tasks = f.tasks.filter(task => task.lane === l);
        const key = "lane-" + l.key;
        const lane = v_flex().w(width).flex_none().min_h(0).rounded(9).bg(t.chrome)
          .child(row(4).px(6).h(35).flex_none().child(dot(t[l.tone]))
            .child(foldHeader(this, t, key, l.label, tasks.length).flex_1()));
        if (this.folded.has(key)) return lane;
        return lane.h_full()
          .child(div().flex_1().min_h(0).child(scroll("lane-" + l.key).p(5)
            .children(tasks.slice(0, this.limit).map(task => this.taskCard(t, task, true)))
            .when(tasks.length > this.limit, el => el.child(this.more(t, tasks.length, l.key)))));
      }))));
  }

  decision(t, q) {
    return decisionView(this, t, q);
  }

  inbox(t, f) {
    const raw = this.idea.value();
    const problem = ideaProblem(raw);
    const coordinatorName = agentName(this.data.coordinator);
    const view = scroll("inbox")
      .child(fold(this, t, "inbox-open", "Menunggu jawaban", f.open.length, el => el
        .children(f.open.map(q => this.decision(t, q)))
        .when(!f.open.length, group => group.child(empty(t, this.data.open.length ?
          "Tidak ada keputusan yang cocok" : "Tidak ada keputusan terbuka"))), () => closeComposer(this)));
    for (const [key, title, entries] of [
      ["inbox-answered", "Sudah dijawab", f.answered],
      ["inbox-cancelled", "Dibatalkan", f.cancelled],
    ]) {
      if (entries.length) view.child(fold(this, t, key, title, entries.length, el =>
        el.children(entries.slice(0, this.limit).map(q => this.decision(t, q)))));
    }
    view.child(fold(this, t, "inbox-idea", "Ide untuk koordinator", coordinatorName || null, el => el
      .child(row().flex_none().child(this.input(t, this.idea)).child(button(t, "send-idea", "Kirim",
        raw.trim() && !problem && !this.busy && !this.error && (cx => this.sendIdea(cx)), true)))
      .child(row().flex_none().child(body(problem || "Teks biasa tanpa data rahasia.", problem ? t.ansi1 : t.muted).flex_1())
        .child(line([...raw].length + "/1000", t.muted, 11)))));
    if (this.project) view.child(body("Ide dan referensi berlaku untuk semua proyek.", t.muted))
      .child(button(t, "show-global", "Tampilkan semua proyek", () => { this.project = ""; }));
    if (f.ideas.length) view.child(fold(this, t, "inbox-ideas", "Ide masuk", f.ideas.length, el => el
      .children(f.ideas.slice(0, this.limit).map(idea => card(t)
        .child(row().child(line(idea.id, t.muted, 11).flex_1()).child(status(t, idea.status))).child(body(idea.text, t.foreground))))));
    view.child(fold(this, t, "inbox-sync", "Sinkronisasi", null, el => el
      .child(row(8).flex_none()
        .child(body("Permintaan tinjauan dan tugas saya", t.foreground).flex_1().font_medium())
        .child(button(t, "sync-mine", this.syncingMine ? "Menyinkronkan…" : "Sinkronkan",
          !this.busy && !this.error && (cx => this.sync(cx, { mine: true })), true)))
      .children((this.data.syncs || []).filter(s => !s.complete).map(s => {
        const provider = inboxSources.find(x => x.key === s.source)?.label || "Sumber";
        const cache = s.last_success ? s.open + " referensi tersimpan · " + stamp(s.last_success) : "Belum ada data tersimpan";
        if (s.status === "disabled") return card(t).gap(3)
          .child(line(provider + " · Sinkronisasi nonaktif", t.muted, 11.5).font_medium())
          .child(body(cache + ". Kelola dengan ork tools.", t.muted));
        const quota = s.reason === "daily_limit" && s.retry_at;
        const hint = quota && Date.parse(s.retry_at) > Date.now()
          ? "Kuota harian habis. Coba lagi setelah " + stamp(s.retry_at) + "."
          : "Coba sinkronkan lagi saat koneksi tersedia.";
        return card(t).gap(3).child(line(provider + " · " + cache, t.blocked, 11.5).font_medium())
          .child(body(hint, t.muted));
      }))));
    if (!this.project) {
      const filtered = this.inboxSource || this.search.value().trim();
      view.child(fold(this, t, "inbox-refs", "Referensi", f.items.length, el => el
        .child(row(4).flex_none().flex_wrap().children(inboxSources.map(source =>
          button(t, "source-" + (source.key || "all"), source.label,
            () => { this.inboxSource = source.key; }, this.inboxSource === source.key))))
        .when(!f.items.length && !this.syncingMine, el => el.child(empty(t,
          filtered ? "Tidak ada referensi yang cocok" : "Belum ada referensi",
          filtered ? "Ubah sumber atau kata pencarian." : "Pilih Sinkronkan untuk memuat referensi Anda.")))
        .children(f.items.slice(0, this.limit).map((item, i) => {
          const ref = referenceLabel(item);
          return card(t).gap(4)
            .child(row().child(line(ref, t.accent, 11).font_medium().flex_1().tooltip(ref))
              .child(line(stamp(item.updated_at), t.muted, 10.5)))
            .child(body(item.title, t.foreground).font_medium())
            .when(!!referenceLink(item), el => el.child(row().flex_none()
              .child(line(item.url, t.muted, 11).flex_1().tooltip(item.url))
              .child(button(t, "open-ref-" + i, "Buka", cx => this.openReference(cx, item)))));
        }))));
    }
    const count = Math.max(f.items.length, f.ideas.length, f.answered.length, f.cancelled.length);
    if (count > this.limit) view.child(this.more(t, count, "inbox"));
    return view;
  }

  event(t, e, i) {
    const task = this.data.byId.get(e.task_id);
    const name = agentName(e) || task?.agent;
    const item = col(4).px(8).py(7).rounded(7)
      .child(row().child(dot(t.accent)).child(line(label(e.kind), t.muted, 11).flex_1().font_medium()).child(line(stamp(e.at), t.muted, 11)))
      .when(!!name, el => el.child(agentLine(t, name).pl(12)))
      .child(body(e.summary, t.foreground).pl(12));
    if (!task || this.detail) return item;
    return click(item, t, "event-" + i, () => this.select(this.tab, { id: task.id }))
      .child(row().pl(12).child(line(task.title || task.id, t.muted, 11).flex_1().tooltip(String(task.title || task.id)))
        .child(line(task.project, t.muted, 11).tooltip(task.project)).child(icon("chevron-right", t.muted, 11)));
  }

  history(t, f) {
    const m = this.data.metrics;
    const seconds = v => v == null ? "—" : v + " dtk";
    return scroll("history")
      .when(!!m, el => el.child(fold(this, t, "history-summary", "Ringkasan lokal", null, box => box.child(card(t)
        .child(line("Tugas selesai   " + (m.tasks.done ?? 0) + "    ·    Gagal   " + (m.tasks.failed ?? 0) + "    ·    Terhambat   " + (m.tasks.blocked ?? 0), t.muted))
        .child(body("Rata-rata durasi tugas " + seconds(m.avg_task_seconds) + " · Tunggu keputusan " + seconds(m.avg_decision_seconds), t.foreground))
        .child(line("Token Ork tercatat  " + tokens(this.usage?.total_tokens ?? m.tokens) + "  ·  Detail di Monitor", t.muted, 11))))))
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

  details(t) {
    const { id, terminal } = this.detail;
    const d = this.data, task = d.byId.get(id);
    const workers = d.workers.filter(w => w.task_id === id && (!terminal || w.terminal === terminal));
    const view = scroll("detail");
    if (task) {
      view.child(row().flex_none().child(line(task.project, t.muted, 11).flex_1().tooltip(task.project)).child(status(t, task.state)))
        .child(body(task.title, t.foreground).text_size(15).font_semibold())
        .when(!!task.agent, el => el.child(agentLine(t, task.agent)))
        .child(body([task.id, task.phase, stamp(task.updated_at)].filter(Boolean).join("  ·  "), t.muted))
        .when(!!task.attempt_id, el => el.child(body("Percobaan · " + task.attempt_id, t.muted)))
        .when(!!task.profile, el => el.child(body("Profil · " + task.profile, t.accent)))
        .when(!!task.models?.length, el => el.child(modelHistory(t, task)))
        .when(task.state === "blocked" || !!task.handoff_from, el => el.child(handoffView(t,this,task,
          d.workers.some(w => w.task_id === id))))
        .when(!!task.request_id, el => el.child(this.activity(t, task)))
        .when(task.approval === "automatic", el => el.child(body("Izin tulis otomatis · " + task.paths.length + " file", t.done)))
        .when(task.approval === "manual", el => el.child(body("Izin tulis manual", t.muted)))
        .when(task.approval === "needs_scope", el => el.child(body("Claudia perlu menentukan file untuk tugas ini.", t.blocked)))
        .children((this.data.conflicts || []).filter(msg => msg.includes(task.id)).map(msg => body(msg,t.blocked)))
        .when(!!task.paths?.length, el => el.child(body(task.paths.join("\n"), t.foreground)))
        .when(!!task.checkout, el => el.child(line("Folder kerja · " + task.checkout.split("/").pop(), t.accent, 11).tooltip(task.checkout)))
        .when(showSummary(task), el => el.child(body(task.summary, t.foreground)))
        .when(task.state === "queued", el => el.child(queueDetails(t, task, d)))
        .when(task.state === "review" && !!task.dependency_review, el => el.child(card(t)
          .child(body("Review dependensi · " + task.dependency_review.report_id, t.foreground).font_semibold())
          .child(body(task.dependency_review.verdict, t.foreground))
          .child(body("Review akhir masih diperlukan.", t.muted))));
    } else view.child(empty(t, "Tugas tidak tersedia", String(id ?? "")));
    view.child(fold(this, t, "detail-agents", "Agen", workers.length, box => {
      if (!workers.length) box.child(body([terminal || task?.terminal, "Tidak ada agen terhubung."].filter(Boolean).join(" · "), t.muted));
      for (const w of workers) {
        const name = agentName(w, task);
        box.child(card(t)
          .when(!!name && name !== task?.agent, el => el.child(agentLine(t, name)))
          .child(row().child(line(w.project, t.muted, 11).flex_1().tooltip(w.project)).child(status(t, w.status)))
          .child(this.terminal(t, w))
          .when(w.runtime_current === false || w.refresh_pending || w.awaiting_registration, el => el.child(this.workerUpgradeNotice(t, w))));
      }
    }, () => { this.workerUpgrade = null; }));
    if (!task) return view;
    for (const q of d.open.filter(q => q.task_id === id)) view.child(this.decision(t, q));
    if (task.code_review || (task.mode === "write" && ["queued","starting","running","needs_decision"].includes(task.state))) {
      view.child(reviewView(t,this,task));
    }
    if (task.checkout) view.child(diffView(t, this, task));
    view.child(verificationView(t, this, task));
    view.child(reportView(t, task.report));
    if (task.state === "review" && task.integration_group?.length > 1) {
      const run = this.runEvidence?.request_id === task.request_id ? this.runEvidence : null;
      const value = this.checks.value().trim();
      const problem = ideaProblem(value);
      const revision = this.data.revision;
      view.child(card(t)
        .child(line("Tes gabungan · " + task.request_id, t.foreground, 13).font_semibold())
        .child(body("Jalankan tes pada seluruh salinan berikut. Catat hasil hanya jika tes lulus.", t.muted))
        .children(task.integration_group.map(r => body(r.project + " · " + r.checkout, t.muted)))
        .child(button(t,"show-runs","Lihat hasil otomatis",!this.busy && !this.error && (cx => {
          this.sync(cx,{args:["integration","status",task.request_id],result:data => {
            this.runEvidence = data.runs.at(-1);
            if (!this.runEvidence) this.message = "Belum ada tes otomatis untuk permintaan ini.";
          }});
        })))
        .when(!!run, el => {
          el.child(body(run.id + " · " + run.state,run.state === "PASS" ? t.done : t.blocked));
          for (const item of run.tasks) el.child(body(item.task_id + " · revisi " + item.revision + " · " + item.base_sha,t.muted));
          for (const check of run.checks) {
            el.child(body(check.project + " · " + JSON.stringify(check.argv) + " · " + check.state, t.foreground));
            if (check.output) el.child(body(check.output, t.muted));
          }
          if (run.state === "PASS") el.child(button(t,"accept-run","Konfirmasi hasil ini",!this.busy && !this.error && (cx => {
            if (this.detail?.id === id && this.data.revision === revision && this.runEvidence === run)
              this.sync(cx,{args:["confirm-integration",task.request_id,"--revision",String(revision),"--run-id",run.id]});
          })));
          return el;
        })
        .child(body("Bukti manual dari tes terpisah",t.muted))
        .child(row().child(this.input(t, this.checks)))
        .when(!!problem, el => el.child(body("Gunakan satu baris singkat tanpa kredensial.", t.ansi1)))
        .child(button(t, "confirm-integration", "Catat tes lulus", value && !problem && !this.busy && !this.error &&
          (cx => {
            if (this.detail?.id === id && this.checks.value().trim() === value && this.data.revision === revision) {
              this.sync(cx, {args:["confirm-integration", "--revision", String(revision), "--", task.request_id, value]});
            }
          }), true)));
    }
    const history = d.history.filter(e => e.task_id === id);
    if (history.length) view.child(fold(this, t, "detail-history", "Aktivitas tugas", history.length, box => box
      .children(history.slice(0, this.limit).map((e, i) => this.event(t, e, i)))
      .when(history.length > this.limit, el => el.child(this.more(t, history.length, "task")))));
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
    if (this.tab === "Inbox") return this.inbox(t, f);
    if (this.tab === "Kanban") return this.kanban(t, f);
    if (this.tab === "History") return this.history(t, f);
    return this.board(t, f);
  }

  render() {
    const t = theme();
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
