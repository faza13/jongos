import { planView } from "./verification.js";
import { InputState } from "gpui-base";
import { row, col, line, monoLine, body, card, accentCard, scroll, button, section, status, tint } from "./ui.js";

const labels = {
  test_plan: "Rencana tes", request: "ID permintaan", project: "Alias proyek", job: "Kode worker",
  profile: "Profil opsional, misalnya go@1", brief: "Instruksi", depends_on: "Tahap sebelumnya, pisahkan dengan koma",
  scenarios: "ID skenario opsional, pisahkan dengan koma. Kosong untuk semua, [] untuk wajib saja.",
  qa_for: "Tahap penulis untuk QA terpisah",
  paths: "File tulis, pisahkan dengan koma atau gunakan larik JSON", priority: "Prioritas 0–100"
};

export function workflowFields(view) {
  const fields = {};
  for (const [key, placeholder] of Object.entries(labels)) {
    const field = fields[key] = InputState.new({placeholder});
    field.on("change", (_, cx) => cx.notify());
    field.on("focus", (_, cx) => {view.typing = field; cx.notify();});
    field.on("blur", (_, cx) => {if (view.typing === field) view.typing = null; cx.notify();});
  }
  return fields;
}

function run(view, cx, args, receive) {
  const flow = view.flow;
  view.sync(cx, {args:["workflow", ...args], result:data => {
    if (flow === view.flow) receive(data);
  }});
}

export function openWorkflow(view, cx) {
  view.flow = {};
  view.flowFields.request.set_value("");
  run(view, cx, ["templates"], data => {view.flow.templates = data.templates; view.flow.profiles = data.profiles;});
}

function edit(view, stage) {
  const flow = view.flow;
  flow.editing = stage;
  for (const [key, field] of Object.entries(view.flowFields)) {
    if (key === "request" || key === "test_plan") continue;
    const value = stage[key] ?? (key === "priority" ? 50 : "");
    const exact = Array.isArray(value) && ((key === "scenarios" && !value.length) ||
      (key === "paths" && value.some(v => v.includes(",") || v.trim() !== v || v.startsWith("["))));
    field.set_value(exact ? JSON.stringify(value) : Array.isArray(value) ? value.join(", ") : String(value));
  }
}

function editor(t, view, flow) {
  const stage = flow.editing, fields = view.flowFields;
  const box = card(t).child(line("Tahap " + stage.id, t.foreground, 14).font_semibold());
  for (const key of Object.keys(fields)) {
    if (key === "request" || key === "test_plan") continue;
    box.child(line(labels[key], t.muted, 11)).child(row().child(view.input(t,fields[key])));
    if (key === "profile") {
      for (const p of flow.profiles || []) {
        box.child(button(t,"pick-" + p.ref,p.ref,() => {fields.profile.set_value(p.ref);}));
      }
      const selected = flow.profiles?.find(p => p.ref === fields.profile.value().trim());
      if (selected) box.child(body(selected.instructions,t.foreground))
        .child(body("Skill · " + (selected.skills.join(", ") || "Tanpa tambahan"),t.muted));
    }
  }
  const value = key => fields[key].value().trim();
  const list = key => value(key).split(",").map(v => v.trim()).filter(Boolean);
  let paths = list("paths");
  if (value("paths").startsWith("[")) {
    try { paths = JSON.parse(value("paths")); } catch { paths = null; }
  }
  const fileList = Array.isArray(paths) && paths.every(v => typeof v === "string" && v.trim());
  if (!fileList) box.child(body("Gunakan larik JSON berisi nama file.",t.blocked));
  const valid = fileList && value("project") && value("job") && value("brief") &&
    /^\d{1,3}$/.test(value("priority")) && Number(value("priority")) <= 100;
  return box.child(body("Kosongkan file untuk tugas baca. Setiap file yang diisi akan mendapat izin tulis.", t.muted))
    .child(row().justify_end()
      .child(button(t, "cancel-edit", "Batal", () => {flow.editing = null;}))
      .child(button(t, "save-stage", "Simpan tahap", valid && (() => {
        const revised = {id:stage.id, project:value("project"), job:value("job"),
          brief:value("brief"), priority:Number(value("priority")), depends_on:list("depends_on")};
        if (value("profile")) revised.profile = value("profile");
        if (paths.length) revised.paths = paths;
        if (fields.scenarios && value("scenarios")) revised.scenarios = value("scenarios") === "[]" ? [] : list("scenarios");
        if (fields.qa_for && value("qa_for")) revised.qa_for = value("qa_for");
        const stages = flow.draft.stages, index = stages.indexOf(stage);
        if (index === -1) stages.push(revised);
        else stages[index] = revised;
        flow.editing = null;
      }), true)));
}

function draftView(t, view, flow, ready) {
  const draft = flow.draft;
  const box = col(7).child(section(t, "Draf · " + draft.request_id, draft.stages.length));
  if (flow.editing) return box.child(editor(t, view, flow));
  if (draft.test_plan) box.child(line("Rencana tes", t.muted))
    .child(row().child(view.input(t,view.flowFields.test_plan)));
  for (const stage of draft.stages) {
    const required = draft.stages.some(s => s.depends_on.includes(stage.id));
    box.child(card(t)
      .child(row().child(line(stage.id + " · " + stage.job, t.accent).font_semibold().flex_1())
        .child(button(t,"edit-" + stage.id,"Edit",ready && (() => edit(view,stage))))
        .child(button(t,"remove-" + stage.id,"Hapus",ready && !required && (() => {
          draft.stages = draft.stages.filter(s => s !== stage);
        }))))
      .child(body(stage.brief,t.foreground))
      .when(!!stage.profile, el => el.child(body("Profil · " + stage.profile, t.accent)))
      .child(body(stage.project + " · " + (stage.paths ? "Tulis " + stage.paths.join(", ") : "Baca"),t.muted))
      .child(body(stage.depends_on.length ? "Setelah " + stage.depends_on.join(", ") : "Tahap awal",t.muted)));
  }
  return box.child(row()
    .child(button(t,"add-stage","Tambah tahap",ready && (() => {
      let i = 1;
      while (draft.stages.some(s => s.id === "step" + i)) i++;
      edit(view,{id:"step" + i, project:view.project || view.data.projects[0]?.alias, job:"DEV",depends_on:[]});
    })))
    .child(button(t,"preview-flow","Pratinjau",ready && draft.stages.length && (cx => {
      const json = JSON.stringify(draft.test_plan ? {...draft,test_plan:view.flowFields.test_plan.value().trim()} : draft);
      run(view,cx,["preview","--draft-json",json], data => {
        flow.preview = data;
        const pinned = JSON.parse(json);
        for (const stage of pinned.stages) {
          const plan = data.stages.find(row => row.id === stage.id)?.verification;
          if (plan?.hash && !stage.qa_for) stage.plan_hash = plan.hash;
        }
        flow.json = JSON.stringify(pinned);
      });
    }),true)));
}

function levels(t, data) {
  const rows = new Map(data.stages.map(s => [s.id,s]));
  const box = col(8);
  if (data.slot_estimate) box.child(body("Perkiraan slot per tingkat · " + data.slot_estimate.by_level.join(" → ") +
    " · Puncak " + data.slot_estimate.peak, t.accent));
  if (data.test_plan) box.child(body("Rencana tes · " + data.test_plan,t.foreground));
  for (const [index, ids] of data.levels.entries()) {
    const title = (index ? "↓  " : "") + "Tahap " + (index + 1);
    box.child(section(t, title, ids.length > 1 ? ids.length + " cabang paralel" : null));
    for (const id of ids) {
      const stage = rows.get(id);
      box.child(accentCard(t, stage.blocked_by.length ? t.blocked : t.accent, node => {
        node.child(row().child(line(id + " · " + stage.job + " · " + stage.project, t.foreground).flex_1().font_semibold())
          .child(status(t, stage.state)))
          .child(body(stage.brief, t.foreground))
          .when(!!stage.profile, el => el.child(body("Profil · " + stage.profile, t.accent)))
          .child(body((stage.paths ? "Tulis " + stage.paths.join(", ") : "Baca") + " · Prioritas " + stage.priority, t.muted));
        if (stage.depends_on.length) node.child(body("Setelah " + stage.depends_on.join(", "), t.accent));
        if (stage.qa_for) node.child(body("QA sebelum review · " + stage.qa_for, t.accent));
        if (stage.verification) node.child(planView(t, stage.verification));
        if (stage.task_id) node.child(monoLine(t, stage.task_id, t.muted, 11));
        if (stage.blockers.length) {
          const blockers = col(3).p(8).rounded(7).bg(tint(t.blocked, "1a")).border_1().border_color(tint(t.blocked, "44"));
          for (const reason of stage.blockers) blockers.child(body(reason, t.blocked));
          node.child(blockers);
        }
      }));
    }
  }
  return box;
}

export function workflowView(t, view) {
  const flow = view.flow, ready = !view.busy && !view.error;
  const box = scroll("workflow").child(row()
    .child(button(t,"close-flow","‹ Board",() => {view.flow = null;}))
    .child(line("Alur kerja",t.foreground,14).font_semibold().flex_1())
    .when(!!flow.live || !!flow.draft, el => el.child(button(t,"reset-flow","Daftar",ready && (cx => openWorkflow(view,cx))))));
  if (flow.live) {
    const data = flow.live;
    box.child(row().child(line(data.request_id,t.accent).flex_1())
      .child(button(t,"reload-flow","Segarkan alur",ready && (cx =>
        run(view,cx,["status",data.request_id], fresh => {flow.live = fresh;})))));
    if (data.stages.some(s => s.state === "queued" && s.revision === 1 && !s.auto_dispatch)) {
      box.child(button(t,"start-flow","Jadwalkan tahap baru",ready && (cx =>
        run(view,cx,["start",data.request_id,"--expected",data.snapshot], fresh => {flow.live = fresh;})),true));
    }
    return box.child(levels(t,data));
  }
  if (flow.preview) return box.child(section(t, "Pratinjau · " + flow.preview.request_id))
    .children((flow.preview.conflicts || []).map(message => body(message,t.blocked)))
    .child(levels(t,flow.preview))
    .child(body("Buat tugas dan salinan kerja sesuai daftar file. Worker menunggu penjadwalan.",t.muted))
    .child(row().justify_end()
      .child(button(t,"edit-flow","Edit draf",ready && (() => {flow.preview = null;})))
      .child(button(t,"create-flow","Buat tugas",ready && !flow.preview.conflicts?.length && (cx =>
        run(view,cx,["create","--draft-json",flow.json], data => {flow.live = data;})),true)));
  if (flow.draft) return box.child(draftView(t,view,flow,ready));
  const project = view.project || view.data.projects[0]?.alias;
  const request = view.flowFields.request.value().trim();
  const plans = view.data.plans || [];
  if (plans.length) box.child(section(t,"Draf Claudia",plans.length));
  for (const id of plans) box.child(button(t,"plan-" + id,id,ready && (cx =>
    run(view,cx,["plan",id], data => {
      view.flowFields.test_plan.set_value(data.test_plan);
      flow.draft = data;
    }))));
  box.child(section(t,"Mulai dari templat"))
    .child(body(project ? "Proyek awal " + project + ". Ubah proyek dan worker per tahap sebelum membuat tugas." :
      "Daftarkan proyek dahulu.",t.muted))
    .child(row().child(view.input(t,view.flowFields.request)));
  for (const tpl of flow.templates || []) box.child(button(t,"template-" + tpl.id,tpl.name,
    ready && project && request && (cx => run(view,cx,["template",tpl.id,request,project], data => {flow.draft = data;}))));
  const saved = view.data.workflows || [];
  if (saved.length) box.child(section(t,"Alur tersimpan",saved.length));
  for (const id of saved) box.child(button(t,"workflow-" + id,id,ready && (cx =>
    run(view,cx,["status",id], data => {flow.live = data;}))));
  return box;
}
