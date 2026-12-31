// The CLI resolves inheritance and validates provider-specific choices. The
// editor only stages changes and binds each write to the exact choice it read.
import { row, col, line, body, card, section, button } from "./ui.js";

const roles = {planner:"Claudia", worker:"Pelaksana", reviewer:"Reviewer", qa:"QA"};
const providers = {codex:"Codex", claude:"Claude Code", agy:"AGY"};
const profile = ({provider, model, effort}) =>
  [providers[provider] || "Codex", model || "Model bawaan", effort || "Reasoning bawaan"].join(" · ");
export const launchSummary = session => "Saat diluncurkan · " + profile({...session, model:session.requested});
export const providerTag = session =>
  [providers[session?.provider] || "Codex", session?.requested].filter(Boolean).join(" · ");

export function modelHistory(t, task) {
  const box = col(5).child(section(t, "Model per peran"));
  for (const item of task.models) {
    box.child(col(2)
      .child(body(roles[item.role] + " · " + (item.actual || "Belum terverifikasi"),
        item.actual ? t.foreground : t.muted).font_medium())
      .child(body(launchSummary(item), t.muted))
      .child(line(item.session_id, t.muted, 11)));
  }
  return box;
}

const validProfile = p => p && Object.hasOwn(providers,p.provider) &&
  [p.model,p.effort].every(v => v === null || typeof v === "string" && v.length > 0);
const validSetting = s => s && typeof s.token === "string" && s.token &&
  (s.override === null || validProfile(s.override)) && validProfile(s.effective);
function validResponse(data, task) {
  return Object.keys(providers).every(id => {
    const item = data?.providers?.[id];
    return typeof item?.installed === "boolean" && Array.isArray(item.models) &&
      item.models.every(m => typeof m?.id === "string" && m.id && Array.isArray(m.efforts) &&
        m.efforts.every(e => typeof e === "string" && e));
  }) && Object.keys(roles).every(role => validSetting(data.settings?.[role])) &&
    (!task || validSetting(data.task) && data.task.id === task.id && data.task.revision === task.revision &&
      data.task.state === "queued" && Object.hasOwn(roles, data.task.role) && data.task.role !== "planner");
}

function roleSummary(setting, role, task) {
  if (setting.override) return task ? "Khusus tugas ini" : "Pilihan khusus";
  if (task) return "Ikuti peran " + roles[role];
  if (role === "planner") return "Bawaan Codex";
  return setting.source === "planner" ? "Ikuti Claudia" : "Bawaan provider";
}

function begin(role, setting, task = false) {
  if (!task && role !== "planner" && !setting.override) {
    const mode = setting.source === "planner" ? "follow" : "reset";
    return {role, mode, provider:setting.effective.provider, model:null, effort:null};
  }
  // Keep an explicit "Bawaan" choice editable, even when the resolved profile
  // has concrete values from the local CLI configuration.
  return {role,mode:"set",...(setting.override ?? setting.effective)};
}

function choices(t, draft, data, setting, task, action, request) {
  const {provider, model, effort, role, mode} = draft;
  const entry = data.providers[provider];
  const needsConnection = provider === "agy" && entry.connected === false;
  const selected = entry.models.find(m => m.id === model);
  const workerRole = !task && role !== "planner";
  const inherit = task ? "Ikuti peran" : workerRole ? "Bawaan provider" : "Bawaan Codex";
  const change = values => action(() => ({...draft, mode:"set", picked:true, ...values}));
  const form = col(6).pt(4);
  const following = workerRole && setting.source === "planner";
  if (workerRole) {
    form.child(row(4).flex_wrap()
      .child(button(t,"reset-model",inherit,change({mode:"reset"}),mode === "reset"))
      .child(button(t,"follow-model","Ikuti Claudia",change({mode:"follow"}),mode === "follow")));
  }
  const group = row(4).flex_wrap();
  for (const [id, name] of Object.entries(providers)) {
    const active = mode === "set" && provider === id;
    group.child(button(t,"provider-" + id,name,
      change(id === provider ? {} : {provider:id,model:null,effort:null,page:0}),active));
  }
  form.child(line(workerRole ? "Provider khusus" : "Provider",t.foreground).font_medium()).child(group);
  if (mode === "follow") {
    form.child(body("Pakai provider, model dan reasoning Claudia saat diluncurkan.",t.accent));
  } else if (mode === "reset" && workerRole) {
    form.child(body("Ikuti provider Claudia dan gunakan bawaan subagen jika tersedia.",t.accent));
  } else if (mode === "reset") {
    form.child(body(inherit + " untuk sesi berikutnya. Pilihan khusus akan dihapus.",t.accent));
  } else if (!entry.installed) {
    form.child(body("CLI " + providers[provider] + " tidak ditemukan. Pasang CLI lalu buka kembali pengaturan.",t.blocked));
  } else {
    if (needsConnection) {
      form.child(body("Daftarkan server MCP Ork sekali di konfigurasi global AGY. Server hanya melayani sesi Ork.",t.muted))
        .child(body("~/.gemini/config/mcp_config.json",t.foreground))
        .child(button(t,"connect-agy","Hubungkan MCP AGY",request("connect"),true));
    } else if (provider === "agy" && entry.connected === true) {
      form.child(body("MCP AGY terhubung",t.done));
    }
    const title = row().child(line("Model",t.foreground).font_medium().flex_1());
    if (provider === "agy") title.child(button(t,"discover-agy",
      entry.models.length ? "Segarkan model AGY" : "Muat model AGY",request("discover")));
    form.child(title);
    const size = 10, pages = Math.ceil(entry.models.length / size);
    const page = Math.min(Math.max(0,pages - 1),draft.page ?? Math.floor(Math.max(0,entry.models.indexOf(selected)) / size));
    const models = row(4).flex_wrap().child(button(t,"default-model","Bawaan",change({model:null,effort:null}),!model));
    for (const item of entry.models.slice(page*size,(page+1)*size)) {
      models.child(button(t,"model-" + item.id,item.id,
        change({model:item.id,effort:item.id === model ? effort : null}),model === item.id));
    }
    form.child(models);
    if (pages > 1) form.child(row().justify_center()
      .child(button(t,"models-prev","‹ Sebelumnya",page > 0 && action(() => ({...draft,page:page-1}))))
      .child(line((page+1) + " / " + pages,t.muted,11))
      .child(button(t,"models-next","Berikutnya ›",page+1 < pages && action(() => ({...draft,page:page+1})))));
    if (!entry.models.length && provider === "codex") form.child(body("Katalog kosong. Buka Codex lalu muat ulang.",t.blocked));
    if (model && !selected) form.child(body("Model " + model + " tidak tersedia di katalog. Pilih model lain.",t.blocked));
    if (selected?.efforts.length) {
      const efforts = row(4).flex_wrap().child(button(t,"default-effort","Bawaan",change({effort:null}),!effort));
      for (const id of selected.efforts) efforts.child(button(t,"effort-" + id,id,change({effort:id}),effort === id));
      form.child(line("Reasoning",t.foreground).font_medium()).child(efforts);
    } else if (!model) form.child(body("Pilih model untuk mengatur reasoning.",t.muted));
    else if (selected) form.child(body("Model ini memakai reasoning bawaan.",t.muted));
    if (effort && !selected?.efforts.includes(effort))
      form.child(body("Reasoning " + effort + " tidak tersedia untuk model ini.",t.blocked));
  }
  const changed = draft.picked && ["provider","model","effort"].some(k => setting.override?.[k] !== draft[k]);
  const canSave = mode === "reset" ? !!setting.override || following :
    mode === "follow" ? !following : changed && entry.installed && !needsConnection &&
      (!model || selected) && (!effort || selected?.efforts.includes(effort));
  if (mode === "set" && canSave) form.child(body("Pilihan baru · " + profile(draft),t.foreground));
  if (!workerRole && setting.override) form.child(button(t,"reset-model",inherit,change({mode:"reset"}),mode === "reset"));
  return form.child(row().justify_end()
    .child(button(t,"cancel-model","Batal",action(() => null)))
    .child(button(t,"save-model","Simpan",canSave && request(mode),true)));
}

export function modelSettings(t, view, task = null) {
  const {tab, detail, modelEditor:editor} = view;
  const {data, draft} = editor || {};
  const {id, revision, attempt_id} = task || {};
  const sameTask = () => {
    const latest = view.data.byId.get(id);
    return detail?.id === id && latest?.state === "queued" && latest.revision === revision &&
      latest.attempt_id === attempt_id && !view.data.workers.some(w => w.task_id === id);
  };
  const current = () => !view.closed && view.tab === tab && view.detail === detail && view.modelEditor === editor &&
    (task ? sameTask() : tab === "Monitor" && !view.folded?.has("monitor-settings"));
  const ready = () => current() && !view.busy && !view.error;
  const action = next => ready() && (() => {
    if (!ready()) return;
    const updated = next();
    view.modelEditor = task && !updated ? null : {data, draft:updated};
  });
  const request = kind => ready() && (cx => {
    if (!ready()) return;
    const args = ["models"];
    const save = kind === "set" || kind === "reset" || kind === "follow";
    const agy = kind === "discover" || kind === "connect";
    const target = task ? data?.task : data?.settings[draft?.role];
    if (save) {
      args.push(kind, draft.role);
      if (kind === "set") args.push(draft.model || "default","--provider",draft.provider,"--effort",draft.effort || "default");
      args.push("--token",target.token);
    } else if (agy) args.push(kind,"agy");
    else if (task) args.push("list");
    if (task) {
      args.push("--task", id);
      if (save) args.push("--revision",String(revision));
    }
    view.sync(cx,{args,result:result => {
      if (!current()) return;
      if (!validResponse(result, task)) {
        view.modelEditor = null;
        view.message = "Periksa status tugas dan versi Ork, lalu buka kembali pengaturan model.";
        return;
      }
      let next = null;
      if (agy) {
        // AGY setup must never replace a stale write token with a fresh one.
        const latest = task ? result.task : result.settings[draft.role];
        if (latest.token === target.token) next = draft;
        else view.message = "Pilihan berubah. Periksa pengaturan terbaru sebelum menyimpan.";
      } else if (save) {
        view.message = task ? "Pilihan model tugas tersimpan." :
          "Pilihan " + roles[draft.role] + " tersimpan untuk sesi baru.";
      }
      if (task && !next) next = begin(result.task.role,result.task,true);
      view.modelEditor = {data:result, draft:next};
    }});
  });
  const close = ready() && (() => { if (ready()) view.modelEditor = null; });
  const box = card(t).child(row()
    .child(line(task ? "Model tugas" : "Model agen",t.foreground,13).font_semibold().flex_1())
    .child(button(t,"edit-models",data ? "Tutup" : "Atur model",data ? close : request("list"))));
  if (!data) return box;
  if (task && data.task?.revision !== task.revision)
    return box.child(body("Tugas berubah. Tutup dan buka kembali pengaturan model.",t.blocked));
  if (!task) {
    box.child(body("Pilihan berlaku untuk sesi baru di semua proyek. Sesi aktif tetap berjalan.",t.muted));
    box.child(body("Worker mengikuti provider Claudia. Untuk Codex, Ork mengutamakan model dan reasoning di [agents] dalam config.toml.",t.muted));
    const lead = view.data.coordinator;
    if (lead?.provider) {
      box.child(body("Claudia · " + launchSummary(lead),t.accent));
      if (lead.runtime_current === false) box.child(body(
        "Claudia memakai versi lama. Periksa pembaruan di Board sebelum menugaskan worker.",t.blocked));
    }
  } else if (task.auto_dispatch) {
    box.child(body("Tugas tetap terjadwal. Simpan sebelum worker mulai.",t.muted));
  }
  for (const role of task ? [data.task.role] : Object.keys(roles)) {
    const setting = task ? data.task : data.settings[role];
    const editing = draft?.role === role;
    const title = row().child(line(roles[role],t.foreground).font_semibold())
      .child(line(roleSummary(setting,role,task),t.muted,11).flex_1());
    const start = action(() => begin(role,setting));
    if (!editing) title.child(button(t,"role-" + role,"Pilih",start));
    box.child(col(3).pt(7).border_t(1).border_color(t.border)
      .child(title).child(body(profile(setting.effective),t.accent)));
    if (editing) box.child(choices(t,draft,data,setting,task,action,request));
  }
  return box;
}
