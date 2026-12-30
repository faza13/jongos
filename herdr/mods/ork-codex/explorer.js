// A small, read-only roster. Ork owns membership and task state. Herdr owns
// the current focus and activity of each terminal between Ork events.
import { svg } from "gpui-kit";
import { v_flex } from "gpui-base";
import { agents, focused, settings } from "herdr";
import { agentName, label, time, verified } from "./model.js";
import { row, col, line, body, icon, dot, click, fold, foldHeader } from "./ui.js";

const record = v => v && typeof v === "object" && !Array.isArray(v);
const entries = list => Array.isArray(list) && list.every(record);
const id = v => typeof v === "string" && !!v && !/[\x00-\x1f]/.test(v);
const session = a => record(a) && id(a.session_id) && typeof a.verified === "boolean";
const phaseLabels = {verification:"Verifikasi", implementation:"Implementasi", testing:"Pengujian"};
const agentApps = {codex:["codex"], claude:["claude-code","claude"], agy:["antigravity","agy"]};
const oneLine = v => String(v || "").replace(/\s+/g, " ").trim();

export function explorerSnapshot(json, revision = 0) {
  const d = JSON.parse(json);
  if (!record(d) || !Number.isSafeInteger(d.revision) || d.revision < revision ||
      !(d.coordinator === null || session(d.coordinator)) ||
      !entries(d.workers) || !d.workers.every(w => session(w) && id(w.task_id) && id(w.project)) ||
      !entries(d.tasks) || !d.tasks.every(t => id(t.id)) || !entries(d.decisions)) {
    throw new Error("Invalid agent list");
  }
  d.byId = new Map(d.tasks.map(t => [t.id, t]));
  return d;
}

export function elapsed(since, now = Date.now()) {
  const start = time(since);
  if (!start || start > now) return "";
  const minutes = Math.floor((now - start) / 60000);
  if (minutes < 1) return "<1m";
  if (minutes < 60) return minutes + "m";
  if (minutes < 1440) return Math.floor(minutes / 60) + "j";
  return Math.floor(minutes / 1440) + "h";
}

function badgeState(state, activity, decision, linked, discussing) {
  if (!linked) return ["BELUM TERVERIFIKASI", "muted"];
  if (decision) return ["PUTUSAN", "attention"];
  if (activity === "blocked") return ["INPUT", "attention"];
  if (state === "done") return ["SELESAI", "complete"];
  if (state === "cancelled") return ["DIBATALKAN", "muted"];
  if (state === "failed" || state === "blocked") return [label(state).toUpperCase(), "attention"];
  if (state === "review") return ["TINJAU", "attention"];
  if (activity === "working") return ["KERJA", "busy"];
  if (discussing) return ["DISKUSI", "muted"];
  if (activity === "idle" || activity === "done") return ["SIAGA", "muted"];
  return ["MENUNGGU", "muted"];
}

export function roster(data, live, focus) {
  const terminals = new Map(live.map(a => [a.address, a]));
  const open = data.decisions.filter(q => q.status === "open");
  // A worker may still be in needs_decision until it acknowledges the final answer.
  // Count threads, not sessions: Claudia can have several open at the same time.
  const waiting = open.filter(q => q.phase !== "waiting_agent");
  const questions = new Set(waiting.map(q => q.task_id));
  const replies = new Set(open.filter(q => q.phase === "waiting_agent").map(q => q.task_id));
  const groups = new Map();
  let inputs = 0;
  function describe(a, task) {
    const agent = terminals.get(a.terminal);
    const provider = a.provider ?? "codex";
    const linked = verified(a) && Object.hasOwn(agentApps,provider) && agentApps[provider].includes(agent?.app) &&
      (!task || (a.session_id === task.attempt_id && a.project === task.project));
    const isOpen = linked && (focus ? focus === a.terminal : agent.focused);
    const discussing = replies.has(task?.id ?? null);
    const decision = questions.has(task?.id ?? null);
    if (linked && agent.status === "blocked") inputs++;
    const [badge, tone] = badgeState(task?.state, agent?.status, decision, linked, discussing);
    const name = agentName(a, task) || (task ? "Worker" : "Claudia");
    const title = task ? oneLine(task.title) || task.id : "Koordinator · " + ({claude:"Claude Code", agy:"AGY"}[provider] || "Codex");
    const phase = oneLine(task?.phase);
    const stage = Object.hasOwn(phaseLabels, phase) ? phaseLabels[phase] : phase;
    let progress = oneLine(task?.summary).replace(/^Worker menerima tugas$/, "");
    if (progress.startsWith(name + " ")) {
      const text = progress.slice(name.length + 1);
      progress = text.charAt(0).toUpperCase() + text.slice(1);
    }
    const age = elapsed((linked && agent.since) || task?.updated_at || a.created_ms);
    const target = { ...a, coordinator: !task, attempt_id: task?.attempt_id };
    return { name, title, phase:stage, progress, linked, isOpen, badge, tone, age, target };
  }
  const lead = data.coordinator && describe(data.coordinator, null);
  for (const worker of data.workers) {
    const task = data.byId.get(worker.task_id);
    if (!task || task.attempt_id !== worker.session_id || task.project !== worker.project) continue;
    if (!groups.has(worker.project)) groups.set(worker.project, {alias:worker.project, name:worker.project_name, rows:[]});
    groups.get(worker.project).rows.push(describe(worker, task));
  }
  return {lead, groups:[...groups.values()], inputs, decisions:waiting.length};
}

function ink(t) {
  const hex = t.chrome || "#151619";
  const light = [1, 3, 5].reduce((v,i) => v + parseInt(hex.slice(i, i+2),16), 0) > 405;
  return light ? {
    selected:"#e8f2cc", active:"#3f5e14", inverse:"#ffffff", muted:"#566149",
    bot:"#ae4b2d", folder:"#a66b0c", busy:"#424ca7", complete:"#147345", attention:"#924613",
  } : {
    selected:"#303923", active:"#d8fa83", inverse:"#22310d", muted:"#c4ceb1",
    bot:"#ff9d79", folder:"#f6c95e", busy:"#b4bafa", complete:"#6ddda7", attention:"#ffb477",
  };
}

const bot = color => svg("mods/ork-codex/agent.svg").size(17).flex_none().text_color(color);

function badge(text, color, fill) {
  const el = row(0).h(17).flex_none().px(4).rounded(3).border_1().border_color(fill || color);
  if (fill) el.bg(fill);
  return el.child(line(text, color, 10).font_semibold());
}

function agentRow(view, t, p, a, rail) {
  const { name, title, phase, progress, linked, isOpen, badge:state, tone, age, target } = a;
  const fg = isOpen ? p.active : t.foreground;
  const secondary = isOpen ? p.muted : t.muted;
  const color = tone === "muted" ? secondary : p[tone];
  const hint = [name, title, target.project, state, phase, progress, target.terminal].filter(Boolean).join("\n");
  const box = row(7).flex_none().rounded(6).px(8).py(8);
  if (isOpen) box.bg(p.selected).border_l(1).border_color(p.active);
  if (rail) {
    box.justify_center().gap(3).px(1).child(bot(linked ? p.bot : t.muted)).child(dot(color));
  } else {
    const meta = row(5).flex_none().child(line(name, fg, 13).font_semibold().flex_1());
    if (isOpen && view.width >= 234) meta.child(badge("DIBUKA", p.inverse, p.active));
    if (age && view.width >= 206) meta.child(line(age, secondary, 11).flex_none());
    meta.child(dot(color));
    const tags = row(6).flex_none().child(badge(!linked && view.width < 230 ? "PERIKSA" : state, color));
    if (phase && view.width >= 216) tags.child(line(phase, secondary, 11).flex_1());
    const firstSentence = title.match(/^.*?[.!?](?=\s)/)?.[0] || title;
    const description = target.coordinator || view.width < 216
      ? line(title, t.foreground, 12)
      : body(firstSentence, t.foreground).text_size(12).line_height("16px").max_h(32).overflow_hidden();
    const info = col(4).flex_1().child(meta).child(description.tooltip(title)).child(tags);
    if (progress && view.width >= 192) {
      info.child(row(4).child(icon("chevron-right", secondary, 11))
        .child(line(progress, secondary, 11.5).flex_1().tooltip(progress)));
    }
    box.items_start().child(col(0).pt(1).child(bot(linked ? p.bot : t.muted))).child(info);
  }
  box.tooltip(hint).accessibility_label([name, state, title, progress].filter(Boolean).join(", "));
  if (!linked || view.error) return box;
  return click(box, isOpen ? {...t, hover:p.selected} : t, "agent-" + target.session_id,
    cx => { view.message = ""; view.sync(cx, {target}); });
}

function groupHeader(view, t, p, group) {
  const collapsed = view.collapsed.has(group.alias);
  const title = group.alias + (group.name && group.name !== group.alias ? " · " + group.name : "");
  return click(row(6).h(29).flex_none().rounded(5).px(7).bg(t.hover), t, "project-" + group.alias, () => {
    if (collapsed) view.collapsed.delete(group.alias);
    else view.collapsed.add(group.alias);
  }).accessibility_label((collapsed ? "Buka " : "Tutup ") + title).tooltip(title)
    .child(icon(collapsed ? "chevron-right" : "chevron-down", t.muted, 12))
    .child(icon("folder", p.folder, 14))
    .child(line(title, t.foreground, 12).font_semibold().flex_1())
    .child(line(group.rows.length, t.muted, 11).flex_none());
}

export function explorerView(view, t) {
  const p = ink(t), rail = view.width < 160;
  const root = v_flex().id("ork-explorer").size_full().min_h(0).min_w(0).overflow_hidden()
    .border_t(1).border_color(t.border).bg(t.chrome)
    .on_size_change((size,cx) => {
      const width = Math.round(size.width / (settings().zoom || 1));
      if (width !== view.width) { view.width = width; cx.notify(); }
    });
  const focus = focused();
  const list = view.data && roster(view.data, agents(), focus?.shown || focus?.terminal || focus?.agent);
  const header = row(6).flex_none().h(33).px(rail ? 0 : 10);
  if (rail) header.justify_center();
  else {
    header.child(foldHeader(view, t, "explorer", "EXPLORER").flex_1().px(0));
    if (list && view.width >= 234) {
      header.child(line("INPUT " + list.inputs, list.inputs ? p.attention : t.muted, 10.5).font_medium())
        .child(line("PUTUSAN " + list.decisions, list.decisions ? p.attention : t.muted, 10.5).font_medium());
    }
  }
  const refresh = row(0).size(23).justify_center().rounded(5).tooltip("Segarkan agen").accessibility_label("Segarkan agen")
    .child(svg("mods/ork-codex/refresh.svg").size(14).text_color(t.muted));
  header.child(view.busy ? refresh.opacity(0.5) : click(refresh, t, "refresh-agents", cx => {
    view.message = ""; view.sync(cx);
  }));
  root.child(header);
  const content = v_flex().id("ork-agent-list").flex_1().min_h(0).min_w(0)
    .px(rail ? 4 : 8).pb(8).gap(4).overflow_y_scrollbar().mode("hover");
  const message = view.error || view.message || (view.watchError && "Pemantauan terputus. Segarkan agen.");
  if (message) content.child(rail ? dot(p.attention).tooltip(message) : body(message, p.attention).px(5));
  if (rail) {
    // Narrow rails have no room for group controls. Keep all terminal icons reachable.
    if (list?.lead) content.child(agentRow(view,t,p,list.lead,true));
    for (const group of list?.groups || []) {
      for (const a of group.rows) content.child(agentRow(view,t,p,a,true));
    }
    return root.child(content);
  }
  if (view.folded.has("explorer")) return root.child(content);
  if (list?.lead) content.child(fold(view, t, "explorer-lead", "Koordinator", null,
    el => el.child(agentRow(view,t,p,list.lead,false))));
  if (list?.groups.length) content.child(fold(view, t, "explorer-projects", "Proyek", list.groups.length, el => {
    for (const group of list.groups) {
      el.child(groupHeader(view,t,p,group));
      if (view.collapsed.has(group.alias)) continue;
      for (const a of group.rows) el.child(agentRow(view,t,p,a,false));
    }
  }));
  if (!view.error && !list?.groups.length) {
    content.child(line(!list ? "Memuat agen…" : list.lead ? "Belum ada worker aktif" : "Mulai Claudia dengan ork start", t.muted, 12).px(6).py(8));
  }
  return root.child(content);
}
