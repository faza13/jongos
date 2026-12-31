// One dashboard revision is the source for every screen and for action targets.
const queue = { key: "queue", label: "Antrean", tone: "muted" };
const attention = { key: "attention", label: "Perlu dijawab", tone: "blocked" };
const active = { key: "active", label: "Dikerjakan", tone: "working" };
const done = { key: "done", label: "Selesai", tone: "done" };
export const lanes = [queue, attention, active, done];

export const needsReply = q => q.status === "open" && q.phase !== "waiting_agent";
export const qaTarget = q => q.qa_recheck_task_id ? "Cek ulang QA · " + q.qa_recheck_task_id : "";
const states = {
  attention: "blocked waiting waiting_user waiting_decision needs_input needs_decision awaiting_decision paused failed error issues stuck",
  active: "running active working assigned dispatched starting in_progress review reviewing verifying testing implementing",
  queue: "queued pending ready backlog planned new draft todo idle open",
  done: "done complete completed closed success passed pass merged shipped resolved answered cancelled canceled",
};
const tags = {
  auto_grant: "Izin tulis otomatis", grant: "Izin tulis manual", registry: "Daftar proyek",
  handoff:"Serah terima", recurring:"Jadwal berkala", recurring_skipped:"Periode dilewati", model:"Model agen",
  scheduled: "Dijadwalkan", unscheduled: "Jadwal dilepas", queue_error: "Kendala antrean",
  dependency_review: "Review dependensi", browser_qa:"QA browser", message:"Pesan",
  decision_ask: "Pertanyaan lanjutan", decision_reply: "Balasan agen",
  decision_confirm: "Keputusan untuk Claudia", decision_ack: "Dilanjutkan",
  answer: "Jawaban pengguna", follow_up: "Keputusan untuk worker",
  waiting_agent: "Menunggu agen", discussing: "Berdiskusi", decided: "Diputuskan", resumed: "Dilanjutkan",
  integration:"Konfirmasi tes gabungan", integration_start:"Tes dimulai", integration_result:"Hasil tes",
  integration_review:"Review tes gabungan", integration_policy:"Izin konfirmasi tes gabungan",
  integration_budget:"Izin perbaikan tambahan", integration_repair:"Perbaikan", budget:"Anggaran", profile:"Profil worker", workflow_plan:"Draf alur",
  delivery_ready:"Siap untuk PR/MR", delivery_draft:"Draf Git", delivery_committed:"Commit lokal", delivery_pushing:"Mengirim branch",
  delivery_pushed:"Branch terkirim", delivery_publishing:"Menerbitkan", delivery_published:"Terbit",
  delivery_uncertain:"Periksa publikasi",
  blocked: "Terhambat", waiting: "Menunggu", failed: "Gagal", issues: "Kendala", paused: "Dijeda",
  running: "Berjalan", working: "Bekerja", active: "Aktif", assigned: "Ditugaskan", starting: "Memulai",
  review: "Ditinjau", reviewing: "Meninjau", verifying: "Verifikasi", testing: "Pengujian",
  pending: "Menunggu", ready: "Siap", queued: "Antrean", idle: "Siaga", draft: "Draf",
  waiting_decision: "Menunggu keputusan", awaiting_decision: "Menunggu keputusan",
  needs_input: "Butuh masukan", needs_decision: "Butuh keputusan", waiting_user: "Menunggu jawaban",
  in_progress: "Berjalan", implementing: "Dikerjakan", dispatched: "Ditugaskan", stuck: "Tersendat",
  planned: "Terencana", backlog: "Antrean", new: "Baru", todo: "Belum dimulai", error: "Gagal",
  complete: "Selesai", success: "Berhasil", passed: "Lulus", merged: "Digabung", resolved: "Tuntas",
  done: "Selesai", completed: "Selesai", closed: "Ditutup", answered: "Dijawab", open: "Terbuka",
  cancelled: "Dibatalkan", canceled: "Dibatalkan", accepted: "Diterima", rejected: "Ditolak",
};
export const phaseLabels = {verification:"Verifikasi", report:"Laporan", testing:"Pengujian", implementation:"Implementasi"};
export const phaseLabel = value => Object.hasOwn(phaseLabels, value) ? phaseLabels[value] : value || "";
const key = value => String(value ?? "").toLowerCase().replace(/[- ]/g, "_");
export const label = value => Object.hasOwn(tags, key(value)) ? tags[key(value)] : String(value || "Belum diketahui");

const text = value => typeof value === "string" ? value.trim() : "";

export function agentName(row, fallback) {
  const name = text(row?.display_name) || text(fallback?.display_name);
  const job = text(row?.job) || text(fallback?.job);
  if (!job || /\[[^\]]+\]$/.test(name)) return name;
  return [name, "[" + job + "]"].filter(Boolean).join(" ");
}

export function lane(state) {
  const name = key(state);
  return lanes.find(l => states[l.key]?.split(" ").includes(name)) ?? active;
}

const record = v => v && typeof v === "object" && !Array.isArray(v);
const records = v => Array.isArray(v) && v.every(record);
const validId = v => Number.isSafeInteger(v) || (typeof v === "string" && v.trim() && !/[\x00-\x1f\x7f]/.test(v));
const validReport = r => !r || (records(r.evidence) && records(r.checks) && Array.isArray(r.gaps));
const optionalText = value => value == null || typeof value === "string";
const validDecision = q => validId(q.id) && Number.isSafeInteger(q.revision) && text(q.question) &&
  (q.blocked_report_id == null || typeof q.blocked_report_id === "string" && validId(q.blocked_report_id) &&
    Array.isArray(q.resume_options) && q.resume_options.every(id => typeof id === "string" && validId(id))) &&
  (q.recovery_state == null || ["queued", "acked", "held"].includes(q.recovery_state)) &&
  (q.qa_recheck_task_id == null || typeof q.qa_recheck_task_id === "string" && validId(q.qa_recheck_task_id)) &&
  [q.context, q.recommendation, q.recommendation_reason, q.impact,
    q.owner_name, q.project, q.custom_answer].every(optionalText) &&
  (q.owner_role == null || ["coordinator", "worker"].includes(q.owner_role)) &&
  (q.phase == null || ["waiting_user", "waiting_agent", "discussing", "decided", "resumed", "cancelled"].includes(q.phase)) &&
  (q.messages == null || records(q.messages) && q.messages.every(m =>
    validId(m.id) && ["user", "agent"].includes(m.role) && text(m.body) && optionalText(m.at))) &&
  records(q.options) && q.options.every(o => validId(o.id) && text(o.label) &&
    optionalText(o.explanation) && optionalText(o.example));
export const verified = w => w?.verified === true && typeof w.terminal === "string" && !!validId(w.terminal);

export function time(value) {
  if (!value) return 0;
  if (Number.isFinite(+value)) return +value * (+value < 1e11 ? 1000 : 1);
  return Date.parse(value) || 0;
}

export function dashboard(json, minimumRevision = 0) {
  const d = JSON.parse(json);
  if (!record(d) || !Number.isSafeInteger(d.revision) || d.revision < minimumRevision ||
      !["projects", "workers", "tasks", "decisions", "history", "items", "ideas"].every(k => records(d[k])) ||
      !(d.coordinator == null || record(d.coordinator)) ||
      !(d.notification_target == null || record(d.notification_target) &&
        /^c[a-f0-9]{16}$/.test(d.notification_target.token) && validId(d.notification_target.task_id)) ||
      !(d.notifications == null || record(d.notifications) && typeof d.notifications.enabled === "boolean") ||
      !(d.recurring == null || records(d.recurring) && d.recurring.every(r => validId(r.name) &&
        validId(r.project) && typeof r.paused === "boolean" && Number.isInteger(r.every_minutes))) ||
      !(d.timeline == null || records(d.timeline) && d.timeline.every(e => validId(e.request_id) &&
        Number.isSafeInteger(e.id) && text(e.worker) && Array.isArray(e.files) && e.files.every(text) &&
        Array.isArray(e.checks) && e.checks.every(text))) ||
      !d.tasks.every(t => validId(t.id) && validReport(t.report) &&
        (t.models == null || records(t.models) && t.models.every(m =>
          ["planner","worker","reviewer","qa"].includes(m.role) && validId(m.session_id))) &&
        (t.depends == null || Array.isArray(t.depends) && t.depends.every(validId)) &&
        (t.auto_dispatch == null || typeof t.auto_dispatch === "boolean") &&
        (!(t.auto_dispatch || t.queue_error) || Number.isInteger(t.priority) && t.priority >= 0 && t.priority <= 100) &&
        (t.dependency_review == null || validId(t.dependency_review.report_id) && text(t.dependency_review.verdict)) &&
        (t.paths == null ? t.approval !== "automatic" : Array.isArray(t.paths) && t.paths.every(p => typeof p === "string"))) ||
      !d.decisions.every(validDecision)) {
    throw new Error("Invalid dashboard");
  }
  d.byId = new Map(d.tasks.map(t => [t.id, t]));
  d.projectByAlias = new Map(d.projects.map(p => [p.alias, p]));
  d.open = d.decisions.filter(q => q.status === "open");
  const pending = new Set(), waiting = new Set();
  for (const q of d.open) {
    const task = d.byId.get(q.task_id);
    if (!task || (task.attempt_id && q.attempt_id && task.attempt_id !== q.attempt_id)) continue;
    (needsReply(q) ? pending : waiting).add(task.id);
  }
  const workers = new Map(d.workers.map(w => [w.task_id, w]));
  for (const t of d.tasks) {
    const w = workers.get(t.id);
    const linked = w && w.project === t.project && (!t.terminal || w.terminal === t.terminal);
    t.agent = agentName(t, linked ? w : null);
    // Only an open question awaiting the user belongs in Perlu dijawab.
    // needs_decision can persist until the agent acknowledges the final answer.
    const state = lane(t.state);
    if (state === done || ["failed", "error"].includes(t.state)) t.lane = done;
    else if (pending.has(t.id)) t.lane = attention;
    else t.lane = state === queue ? queue : active;
    if (t.lane === active && waiting.has(t.id)) t.threadStatus = "Menunggu agen";
    else if (t.lane === active && t.state === "needs_decision") t.threadStatus = "Menunggu konfirmasi agen";
    t.stamp = time(t.updated_at);
  }
  d.tasks.sort((a, b) => b.stamp - a.stamp);
  d.history.sort((a, b) => time(b.at) - time(a.at));
  return d;
}

// Never take the current occupant of an old terminal address on trust.
export function verifiedTarget(d, target) {
  if (!verified(target)) return false;
  const matches = w => verified(w) && w.terminal === target.terminal &&
    w.session_id === target.session_id && (w.provider ?? "codex") === (target.provider ?? "codex");
  if (target.coordinator) return matches(d.coordinator);
  return d.workers.some(w => matches(w) &&
    w.task_id === target.task_id && w.project === target.project) &&
    d.byId.get(target.task_id)?.attempt_id === target.attempt_id;
}

// A pending replacement can be between terminals. Only the backend can issue
// a recovery target for that state. Never reuse an earlier confirmation.
export function workerRefreshKey(d, w) {
  if (w.provider && w.provider !== "codex") return null;
  const {session_id, task_id, project, terminal, refresh_target} = w;
  const pending = w.refresh_pending === true;
  const task = d.byId.get(task_id);
  if (typeof session_id !== "string" || !/^a[0-9a-f]{16}$/.test(session_id) || !validId(task_id) ||
      !text(refresh_target) || !validId(refresh_target) ||
      (task && (task.attempt_id !== session_id || task.project !== project)) ||
      (!pending && (w.runtime_current !== false || !verified(w) || !["idle", "done"].includes(w.status) ||
        (task?.terminal && task.terminal !== terminal)))) return null;
  return JSON.stringify([session_id, task_id, project, terminal, refresh_target, pending]);
}

export function decisionKey(q) {
  return JSON.stringify([q.id, q.revision, q.status, q.task_id, q.attempt_id, q.owner_role,
    q.owner_name, q.project, q.qa_recheck_task_id, q.blocked_report_id, q.resume_options, q.phase, q.context, q.question, q.recommendation,
    q.recommendation_reason, q.impact, q.options, q.messages]);
}

export function canAnswer(d, question, option) {
  return d.open.some(q => q.id === question.id && decisionKey(q) === decisionKey(question) &&
    q.options.some(o => o.id === option.id && o.label === option.label &&
      o.explanation === option.explanation && o.example === option.example));
}

const credential = /-----BEGIN [^-]*PRIVATE KEY|(?:password|kata sandi|token|secret|api[_ -]?key)\s*[:=]|bearer\s+\S+|(?:sk-|gh[pousr]_|github_pat_|glpat-|xox[baprs]-)\S{8,}|AKIA[A-Z0-9]{16}/i;

export function threadProblem(raw) {
  if ([...raw].length > 2000) return "Maksimal 2.000 karakter.";
  if (/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/.test(raw)) return "Gunakan teks biasa.";
  if (credential.test(raw)) return "Hapus kredensial atau token dari pesan.";
  return "";
}

export function ideaProblem(raw) {
  if ([...raw].length > 1000) return "Maksimal 1.000 karakter.";
  if (/[\x00-\x1f\x7f-\x9f\u2028\u2029]/.test(raw)) return "Gunakan satu baris teks biasa.";
  if (credential.test(raw)) {
    return "Hapus kredensial atau token dari ide.";
  }
  return "";
}

export const inboxSources = [
  { key: "", label: "Semua" },
  { key: "github", label: "GitHub" },
  { key: "gitlab", label: "GitLab" },
  { key: "clickup", label: "ClickUp" },
];

export function referenceLabel(item) {
  const source = inboxSources.find(s => s.key && s.key === key(item.source));
  return [source?.label || item.source, item.scope, item.external_id]
    .filter(v => v != null && v !== "").join(" · ");
}

export function syncSummary(json) {
  const result = JSON.parse(json);
  const validCounts = row => [row.open, row.changed, row.removed].every(n => Number.isSafeInteger(n) && n >= 0);
  if (!record(result) || !validCounts(result) || !records(result.sources) ||
      !result.sources.every(s => validCounts(s) && typeof s.source === "string" &&
        (typeof s.scope === "string" || Number.isSafeInteger(s.scope)))) {
    throw new Error("Invalid sync result");
  }
  if (result.complete === false) {
    const live = result.sources.filter(s => s.complete).length;
    return live ? "Sebagian diperbarui. " + live + " dari " + result.sources.length + " sumber berhasil."
      : "Belum ada pembaruan. Periksa status sumber.";
  }
  // Only validated counts may reach the notification, never connector output.
  return `Sinkronisasi selesai. ${result.open} terbuka, ${result.changed} berubah, ${result.removed} dihapus.`;
}

export function filterData(d, project, query, source = "") {
  const needle = query.trim().toLowerCase();
  const match = (...fields) => !needle || fields.join(" ").toLowerCase().includes(needle);
  const taskMatch = (t, ...fields) => (!project || t?.project === project) &&
    match(t?.id, t?.request_id, t?.title, t?.summary, t?.project, t?.phase, t?.state, t && label(t.state),
      t?.terminal, t?.agent, t?.job, ...fields);
  const decisionMatch = q => {
    const task = d.byId.get(q.task_id);
    const fields = [q.id, q.task_id, q.qa_recheck_task_id, q.question, q.answer, q.custom_answer, q.owner_name, q.project,
      q.phase && label(q.phase), q.context, q.recommendation, q.recommendation_reason, q.impact,
      q.recommendation_reason && q.options.find(o => o.id === q.recommendation)?.label,
      ...(q.messages || []).map(m => m.body),
      ...q.options.filter(o => q.status === "open" || o.id === q.answer)
        .flatMap(o => [o.label, o.explanation, o.example])];
    if (!task && !q.project && q.owner_role === "coordinator") return match("Koordinator global", ...fields);
    return taskMatch(task ?? {project:q.project}, ...fields);
  };
  const global = (list, sourceKey) => project ? [] : list.filter(entry =>
    (!sourceKey || key(entry.source) === sourceKey) && match(...Object.values(entry)));
  return {
    tasks: d.tasks.filter(t => taskMatch(t)),
    workers: d.workers.filter(w => {
      const task = d.byId.get(w.task_id);
      return (!project || w.project === project) &&
        match(w.task_id, w.project, w.terminal, w.status, label(w.status), task?.title, agentName(w, task), task?.job);
    }),
    open: d.open.filter(decisionMatch),
    answered: d.decisions.filter(q => ["answered", "forwarded"].includes(q.status) && decisionMatch(q)),
    cancelled: d.decisions.filter(q => q.status === "cancelled" && decisionMatch(q)),
    history: d.history.filter(e => taskMatch(d.byId.get(e.task_id), e.task_id, e.kind, e.summary, agentName(e))),
    ideas: global(d.ideas),
    items: global(d.items, source),
  };
}

// Only a deliberate click may open a validated provider link. Titles never become arguments.
export function referenceLink({source, url}) {
  const patterns = {
    github: /^https:\/\/github\.com\/[a-zA-Z0-9-]+\/[\w.-]+\/pull\/[1-9]\d*$/,
    gitlab: /^https:\/\/gitlab\.com\/(?:[\w-][\w.-]*\/){2,}-\/merge_requests\/[1-9]\d*$/,
    clickup: /^https:\/\/app\.clickup\.com\/t\/[\w-]+$/,
  };
  if (!Object.hasOwn(patterns, source) || typeof url !== "string" || /\s|\/\.{1,2}\//.test(url)) return null;
  return patterns[source].test(url) ? url : null;
}
