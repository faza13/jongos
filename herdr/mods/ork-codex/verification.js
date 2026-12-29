import { body, button, card, col, line, row, section } from "./ui.js";

const modes = {manual:"Manual", direct:"Langsung", simulation:"Simulasi"};

export function planView(t, plan) {
  const box = col(4);
  if (plan.limitation) box.child(body(plan.limitation, t.muted));
  if (plan.scenarios?.length) box.child(line("Rencana tes · v" + plan.version, t.accent).tooltip(plan.hash));
  for (const item of plan.scenarios || []) {
    const method = item.kind === "manual" ? "Manual" : "Otomatis";
    box.child(body([item.id, item.required ? "Wajib" : "Opsional", method].join(" · "), t.foreground))
      .child(body("Harapan · " + item.expected, t.foreground))
      .child(body(item.reason, t.muted));
  }
  if (plan.excluded?.length) box.child(body("Tidak dipilih · " + plan.excluded.join(", "), t.muted));
  return box;
}

function evidence(t, run) {
  const counts = run.counts;
  const item = card(t).child(body(run.run_id + " · " + run.state, run.state === "PASS" ? t.done : t.blocked))
    .child(body([run.scenario_id, modes[run.mode], run.duration_ms != null ? run.duration_ms + " ms" : null].filter(Boolean).join(" · "), t.muted))
    .child(body("Harapan · " + (run.expected || "Bukti tidak tersedia"), t.foreground))
    .child(body("Aktual · " + (run.actual || "Menunggu hasil"), t.foreground));
  if (run.reason) item.child(body("Alasan · " + run.reason, t.muted));
  if (run.problem) item.child(body(run.problem, t.blocked));
  if (counts) item.child(body("Lulus " + counts.PASS + " · Gagal " + counts.FAIL + " · Dilewati " + counts.SKIP, t.muted));
  if (run.command) item.child(body(run.command + " · kode " + (run.exit_code ?? "belum ada"), t.muted));
  if (run.content_hash) item.child(body("Isi · " + run.content_hash, t.muted));
  if (run.build_id) item.child(body("Build · " + run.build_id, t.muted));
  if (run.parent) item.child(body("Perbaikan · " + run.parent, t.muted));
  for (const step of run.steps || []) {
    item.child(body([step.action || step.path, step.state, step.expected && "Harapan " + step.expected, step.actual].filter(Boolean).join(" · "), t.foreground));
  }
  for (const path of [run.report_path, run.trace_uri, ...(run.screenshots || [])].filter(Boolean)) item.child(body(path, t.accent));
  return item;
}

export function verificationView(t, view, task) {
  const detail = view.detail;
  const ready = !view.busy && !view.error;
  const box = col(6);
  const data = detail.verification;
  box.child(row().child(button(t,"verify-history",data ? "Muat ulang bukti" : "Riwayat verifikasi", ready && (cx => {
    if (view.detail !== detail) return;
    view.sync(cx,{args:["verify","status",task.id],result:result => {
      if (view.detail !== detail) return;
      detail.verification = result;
      detail.selected = result.runs.slice(0,1);
    }});
  }))).when(!!data, el => el.child(button(t,"verify-close","Tutup",() => {
    detail.verification = null;
    detail.selected = [];
  }))));
  if (!data) return box;
  box.child(section(t, "Verifikasi · " + data.task_id)).child(planView(t,data.plan));
  for (const check of data.criteria) {
    const state = check.state === "PENDING" ? "Belum diuji" : check.state;
    box.child(body(check.id + " · " + state, check.state === "PASS" ? t.done : t.blocked));
    if (check.manual) box.child(body("Manual · " + check.manual.state + " · " + check.manual.actual, t.muted));
    if (check.automatic) box.child(body("Otomatis · " + check.automatic.state, t.muted));
    if (check.state !== "PASS") box.child(body(check.retry,t.accent));
  }
  if (data.input_problem) box.child(body(data.input_problem,t.blocked));
  if (data.repairs?.limit) box.child(body("Sisa perbaikan · " + data.repairs.remaining + " dari " + data.repairs.limit,t.muted));
  if (data.runs.length > 1) box.child(body("Pilih dua hasil untuk membandingkan.",t.muted));
  for (const run of data.runs) {
    const active = detail.selected.includes(run);
    box.child(button(t,"verify-" + run.run_id,(active ? "✓ " : "") + run.run_id + " · " + run.state, () => {
      detail.selected = active ? detail.selected.filter(r => r !== run) : [...detail.selected.slice(-1),run];
    }));
  }
  for (const run of detail.selected) box.child(evidence(t,run));
  return box;
}
