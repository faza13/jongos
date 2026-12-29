import { InputState } from "gpui-base";
import { ideaProblem, label } from "./model.js";
import { row, col, line, body, card, section, button, stamp } from "./ui.js";

const roles = {planner:"Perencana", worker:"Pelaksana", reviewer:"Reviewer", qa:"QA"};
const ready = view => !view.busy && !view.error;

export function automationFields(view) {
  const fields = {};
  for (const [key, placeholder] of Object.entries({
    next:"Langkah yang masih perlu dikerjakan",
    name:"Nama jadwal, misalnya audit",
    project:"Alias proyek",
    minutes:"Interval dalam menit, misalnya 10080",
    start:"Opsional, misalnya 2027-01-04T08:00+07:00",
    brief:"Instruksi untuk worker baca"
  })) {
    const field = fields[key] = InputState.new({placeholder});
    field.on("change", (_,cx) => cx.notify());
    field.on("focus", (_,cx) => {view.typing = field; cx.notify();});
    field.on("blur", (_,cx) => {if (view.typing === field) view.typing = null; cx.notify();});
  }
  return fields;
}

export function handoffView(t, view, task, active) {
  const box = col(5);
  if (task.handoff_from) box.child(body("Dilanjutkan dari " + task.handoff_from, t.accent))
    .child(body(task.handoff_next, t.foreground));
  if (task.state !== "blocked" || !task.attempt_id) return box;
  box.child(section(t, "Serah terima"));
  if (active) return box.child(body("Sesi lama masih aktif. Periksa ork recover --preview. Jika sudah siaga dan aman ditutup, gunakan ork release " + task.attempt_id + ".", t.muted));
  const field = view.automation.next;
  const steps = field.value().trim();
  const {id, attempt_id, revision} = task;
  const current = () => view.detail?.id === id && view.data.byId.get(id)?.attempt_id === attempt_id &&
    view.data.byId.get(id)?.revision === revision && field.value().trim() === steps &&
    !view.data.workers.some(w => w.task_id === id);
  const args = ["handoff", task.id, "--next=" + steps];
  const preview = view.handoff;
  const valid = preview && preview.previous_id === task.attempt_id && preview.task_id === task.id &&
    preview.revision === task.revision && preview.next_steps === steps;
  const form = card(t).child(body("Worker baru akan memakai folder dan izin file yang sama.",t.muted))
    .child(row().child(view.input(t,field)));
  if (ideaProblem(steps)) form.child(body(ideaProblem(steps),t.blocked));
  form.child(button(t,"handoff-preview","Tinjau serah terima", ready(view) && steps && !ideaProblem(steps) && (cx => {
    if (!current()) return;
    view.handoff = null;
    view.sync(cx,{args,result:plan => {if (current()) view.handoff = plan;}});
  })));
  if (valid) {
    form.child(body(preview.brief,t.foreground))
      .child(body("Sesi lama · " + preview.previous_id,t.muted))
      .child(body("Basis · " + preview.base_sha,t.muted))
      .child(body(preview.paths.length ? "Izin tulis · " + preview.paths.join(", ") : "Hanya baca", t.accent));
    if (preview.changed_files.length) form.child(body("Sudah berubah · " + preview.changed_files.join(", "),t.foreground));
    for (const entry of preview.progress) {
      form.child(body(entry.phase + " · " + entry.summary,t.foreground));
      if (entry.files?.length) form.child(body("File · " + entry.files.join(", "),t.muted));
      if (entry.checks?.length) form.child(body("Tes · " + entry.checks.join(", "),t.muted));
    }
    for (const q of preview.decisions) form.child(body(q.question + " · " + (q.answer ?? "Belum dijawab"),t.muted));
    for (const f of preview.findings) form.child(body(f.path + ":" + f.line + " · " + f.finding,t.blocked));
    if (preview.last_report) {
      form.child(body(preview.last_report.summary,t.foreground));
      for (const gap of preview.last_report.gaps) form.child(body(gap,t.blocked));
    }
    form.child(body("Berikutnya · " + steps,t.foreground))
      .child(button(t,"handoff-confirm","Jalankan pengganti",ready(view) && (cx => {
        if (!current() || preview !== view.handoff) return;
        view.handoff = null;
        view.sync(cx,{args:[...args,"--confirm",preview.fingerprint],result:reply => {
          if (reply.task_id === task.id && view.detail?.id === task.id) {
            view.detail = {id:task.id};
            field.set_value("");
            view.message = "Worker pengganti diluncurkan. Periksa konfirmasi penugasan.";
          }
        }});
      }),true));
  }
  return box.child(form);
}

export function modelHistory(t, task) {
  const box = col(5).child(section(t, "Model per peran"));
  for (const item of task.models) {
    const actual = item.actual || "Belum terverifikasi";
    const selected = item.requested || "Bawaan Codex";
    box.child(col(2)
      .child(body(roles[item.role] + " · " + actual,item.actual ? t.foreground : t.muted).font_medium())
      .child(body("Pilihan · " + selected + " · " + item.session_id, t.muted)));
  }
  return box;
}

function models(t, view) {
  const settings = view.modelSettings;
  const box = card(t).child(row().child(line("Model Codex", t.foreground,13).font_semibold().flex_1())
    .child(button(t,"edit-models",settings ? "Tutup" : "Atur model",ready(view) && (cx => {
      if (settings) {view.modelSettings = view.modelRole = null; return;}
      view.sync(cx,{args:["models"],result:data => {view.modelSettings = data;}});
    }))));
  if (!settings) return box;
  box.child(body("Pilihan berlaku mulai sesi baru. Sesi aktif tetap memakai model sebelumnya.",t.muted));
  if (!settings.available.length) box.child(body("Katalog lokal kosong. Buka Codex lalu muat ulang.",t.blocked));
  for (const [role, name] of Object.entries(roles)) {
    const chosen = settings.roles[role];
    const editing = view.modelRole === role;
    box.child(row().child(body(name + " · " + (chosen || "Bawaan Codex"),t.foreground).flex_1())
      .child(button(t,"role-" + role,editing ? "Tutup pilihan" : "Pilih",ready(view) && (() => {
        view.modelRole = editing ? null : role;
      }))));
    if (!editing) continue;
    const choose = model => ready(view) && model !== chosen && (cx => {
      if (view.modelSettings !== settings || view.modelRole !== role || view.tab !== "Monitor") return;
      const args = model ? ["models","set",role,model] : ["models","reset",role];
      view.sync(cx,{args:[...args,"--expected",chosen || "default"],result:data => {
        view.modelSettings = data;
        view.message = "Pilihan " + name + " disimpan untuk sesi berikutnya.";
      }});
    });
    const group = row(4).flex_wrap().child(button(t,"default-" + role,"Bawaan",choose(null),!chosen));
    for (const model of settings.available) group.child(button(t,"model-" + role + "-" + model,model,choose(model),model === chosen));
    box.child(group);
  }
  return box;
}

function createSchedule(t, view) {
  const box = card(t);
  const keys = ["name","project","minutes","start","brief"];
  const values = () => keys.map(k => view.automation[k].value().trim());
  const [name, project, minutes, start, brief] = values();
  for (const k of keys) box.child(row().child(view.input(t,view.automation[k])));
  const valid = /^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}$/.test(name) &&
    view.data.projects.some(p => p.alias === project) && /^\d+$/.test(minutes) &&
    +minutes > 0 && +minutes <= 525600 && brief && !ideaProblem(brief);
  box.child(body("Tugas baca memakai Full Access. Isi alias terdaftar, interval 1–525600 menit dan instruksi tanpa rahasia. Tanpa jam awal, tugas pertama dijadwalkan satu interval lagi.", t.muted));
  if (name && !/^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}$/.test(name))
    box.child(body("Awali nama dengan huruf atau angka. Gunakan maksimal 80 karakter tanpa spasi.",t.blocked));
  if (project && !view.data.projects.some(p => p.alias === project)) box.child(body("Alias proyek belum terdaftar.",t.blocked));
  if (minutes && (!/^\d+$/.test(minutes) || +minutes < 1 || +minutes > 525600)) box.child(body("Masukkan interval bulat antara 1 dan 525600 menit.",t.blocked));
  if (ideaProblem(brief)) box.child(body(ideaProblem(brief),t.blocked));
  return box.child(button(t,"create-schedule","Simpan jadwal",ready(view) && valid && (cx => {
    if (view.tab !== "Monitor" || !view.addSchedule ||
        values().some((v,i) => v !== [name,project,minutes,start,brief][i])) return;
    const args = ["recurring","add","--every-minutes",minutes];
    if (start) args.push("--start=" + start);
    args.push("--",name,project,brief);
    view.sync(cx,{args,result:data => {
      if (data.name !== name) return;
      view.message = "Jadwal tersimpan. Berikutnya · " + stamp(data.next_at);
      view.addSchedule = false;
      for (const k of keys) view.automation[k].set_value("");
    }});
  }),true));
}

function schedules(t, view) {
  const data = view.data.recurring;
  const box = col(5).child(row()
    .child(line("Jadwal berkala",t.foreground,13).font_semibold().flex_1())
    .child(button(t,"new-schedule",view.addSchedule ? "Batal" : "Tambah jadwal",ready(view) && (() => {
      view.addSchedule = !view.addSchedule;
    }))));
  if (view.addSchedule) box.child(createSchedule(t,view));
  if (!data.length && !view.addSchedule) box.child(body("Belum ada jadwal. Claudia memeriksa jadwal saat aktif.", t.muted));
  for (const entry of data) {
    const name = entry.name;
    const open = view.runHistory?.name === name;
    const item = card(t)
      .child(body(name + " · " + entry.project,t.foreground).font_medium())
      .child(body(entry.brief,t.muted))
      .child(body("Setiap " + entry.every_minutes + " menit · " + (entry.paused ? "Dijeda" : "Berikutnya " + stamp(entry.next_at)), entry.paused ? t.blocked : t.accent));
    item.child(row()
      .child(button(t,"pause-" + name,entry.paused ? "Lanjutkan" : "Jeda",ready(view) && (cx => {
        if (view.tab !== "Monitor" || !view.data.recurring.includes(entry)) return;
        view.sync(cx,{args:["recurring",entry.paused ? "resume" : "pause",name],result:data => {
          view.message = data.paused ? "Jadwal dijeda. Tugas yang sudah dibuat tetap ada." : "Jadwal dilanjutkan.";
        }});
      })))
      .child(button(t,"history-" + name,open ? "Tutup riwayat" : "Riwayat",ready(view) && (cx => {
        if (open) {view.runHistory = null; return;}
        view.sync(cx,{args:["recurring","history",name],result:runs => {view.runHistory = {name,runs};}});
      }))));
    if (open) {
      if (!view.runHistory.runs.length) item.child(body("Belum ada pelaksanaan.",t.muted));
      for (const run of view.runHistory.runs) {
        item.child(body(stamp(run.scheduled_at) + " · " + (run.skipped || label(run.state)), t.foreground));
        if (run.task_id) item.child(row().child(line(run.task_id,t.muted,11).flex_1())
          .child(button(t,"run-task-" + run.task_id,"Lihat tugas",ready(view) && (cx => {
            if (view.tab !== "Monitor" || view.runHistory?.name !== name) return;
            view.pinnedTask = run.task_id;
            view.select("Board",{id:run.task_id});
            view.sync(cx);
          }))));
        const summary = run.queue_error || run.report?.summary || run.summary;
        if (summary) item.child(body(summary,t.muted));
      }
    }
    box.child(item);
  }
  return box;
}

export function automationView(t, view) {
  const box = col(8);
  const state = view.data.notifications;
  if (state) {
    const cardView = card(t).child(row()
      .child(line("Notifikasi macOS",t.foreground,13).font_semibold().flex_1())
      .child(button(t,"desktop-alerts",state.enabled ? "Nonaktifkan" : "Aktifkan",ready(view) && (cx => {
        if (view.tab !== "Monitor" || state !== view.data.notifications) return;
        view.sync(cx,{args:["notifications",state.enabled ? "disable" : "enable"],result:data => {
          view.message = data.enabled ? "Notifikasi tugas aktif." : "Notifikasi tugas dinonaktifkan.";
        }});
      }))))
      .child(body(state.last_error || "Saat aktif, alias proyek dan ID tugas bisa tampil di layar terkunci.",state.last_error ? t.blocked : t.muted));
    box.child(cardView);
  }
  if (view.data.recurring) box.child(schedules(t,view));
  return box.child(models(t,view));
}
