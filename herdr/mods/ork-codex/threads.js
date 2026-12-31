// A discussion never implies consent. Only an explicit final selection sends "answer".
import { div } from "gpui-kit";
import { Textarea, TextareaState } from "gpui-base";
import { canAnswer, decisionKey, filterData, label, needsReply, qaTarget, referenceLink, threadProblem } from "./model.js";
import { row, col, body, line, monoLine, card, click, button, agentLine, stamp, pill, tint } from "./ui.js";

function optionDetails(t, box, option, indent = false) {
  if (option?.explanation) box.child(body("Penjelasan · " + option.explanation, t.foreground).when(indent, el => el.pl(17)));
  if (option?.example) {
    const example = col(0).px(8).py(5).rounded(6).bg(t.background).border_1().border_color(t.border)
      .child(body("Contoh · " + option.example, t.muted).text_size(12));
    box.child(indent ? div().pl(17).child(example) : example);
  }
  return box;
}

function recommendationDetails(t, box, q, wide = false) {
  const items = [];
  if (q.recommendation_reason) {
    items.push(col(3).p(9).rounded(8).bg(t.surface).border_1().border_color(t.border)
      .child(body("Alasan rekomendasi · " + q.recommendation_reason, t.foreground)));
  }
  if (q.impact) {
    items.push(col(3).p(9).rounded(8).bg(t.surface).border_1().border_color(t.border)
      .child(body("Dampak · " + q.impact, t.foreground)));
  }
  if (wide && items.length === 2) {
    box.child(row(8).items_stretch().child(items[0].flex_1()).child(items[1].flex_1()));
  } else {
    for (const item of items) box.child(item);
  }
  return box;
}

// Keep separate drafts for questions and decisions. A refresh invalidates a
// confirmation, but the user can reopen the same editor to review their text.
export function closeComposer(view, discard = false) {
  const c = view.choice;
  view.choice = null;
  if (!c?.field) return;
  const drafts = view.threadDrafts ??= new Map();
  if (discard || !c.field.value()) drafts.delete(c.draft);
  else drafts.set(c.draft, {id:c.id, text:c.field.value()});
  if (view.typing === c.field) view.typing = null;
  c.field.blur();
  c.field.release();
}

export function reconcileThreads(view) {
  const c = view.choice;
  if (c && !view.data.open.some(q => q.id === c.id && decisionKey(q) === c.key)) closeComposer(view);
  for (const [key, draft] of view.threadDrafts || []) {
    if (!view.data.open.some(q => q.id === draft.id)) view.threadDrafts.delete(key);
  }
}

function choose(view, q, mode, option) {
  closeComposer(view);
  if (!view.detail && view.mail) view.mail.id = q.id;
  const c = view.choice = {id:q.id, key:decisionKey(q), mode, option};
  if (mode === "option") return;
  // Native text state must be created from an event, never during rendering.
  c.draft = JSON.stringify([q.id, q.task_id, q.qa_recheck_task_id, q.owner_role, mode]);
  c.field = TextareaState.new({
    placeholder:mode === "ask" ? "Apa yang ingin kamu tanyakan?" : "Tulis keputusanmu untuk agen",
    value:view.threadDrafts?.get(c.draft)?.text || "", rows:3,
  });
  c.field.on("change", (_, cx) => cx.notify());
  c.field.on("focus", (_, cx) => {view.typing = c.field; cx.notify();});
  c.field.on("blur", (_, cx) => {if (view.typing === c.field) view.typing = null; cx.notify();});
  c.field.focus();
}

function controls(view, t, box, q, choice, current) {
  const asking = choice?.mode === "ask";
  const ready = !view.busy && !view.error;
  const raw = choice?.field?.value() || "";
  const problem = threadProblem(raw);
  const canSend = ready && choice && (choice.option || (raw.trim() && !problem));
  const submit = cx => {
    if (!current() || view.choice !== choice || (choice.field && choice.field.value() !== raw)) return;
    if (choice.option && !canAnswer(view.data, q, choice.option)) return;
    if (asking && q.phase === "waiting_agent") return;
    const args = [asking ? "ask" : "answer", String(q.id), String(q.revision)];
    if (asking) args.push("--", raw.trim());
    else args.push(choice.option ? String(choice.option.id) : "--text=" + raw.trim());
    if (!view.detail && view.mail) view.mail.id = q.id;
    view.sync(cx, {args, result:data => {
      if (data.id !== q.id) {
        view.message = "Hasil belum terkonfirmasi. Segarkan Inbox untuk memeriksa percakapan.";
        return;
      }
      if (view.choice === choice) closeComposer(view, !asking || choice.field.value() === raw);
      else if (asking && view.threadDrafts?.get(choice.draft)?.text === raw) view.threadDrafts.delete(choice.draft);
      view.message = data.notice || (asking ? "Pertanyaan terkirim. Keputusan masih terbuka." : "Keputusan tersimpan.");
    }});
  };

  if (choice?.field) {
    box.child(body(asking ? "Tanya lagi · Pekerjaan tetap menunggu keputusan."
      : "Jawaban sendiri · Agen akan melanjutkan pekerjaan setelah kamu mengonfirmasi.", t.foreground))
      .child(div().min_w(0).p(7).rounded(7).bg(t.background).border_1()
        .border_color(view.typing === choice.field ? t.accent : t.input).cursor_text()
        .child(Textarea.new(choice.field).w_full().text_size(12).text_color(t.foreground)))
      .child(row().child(body(problem || "Hindari data rahasia.", problem ? t.ansi1 : t.muted).flex_1())
        .child(line([...raw].length + "/2000", t.muted, 11)));
  } else {
    box.child(row(5).flex_wrap()
      .child(button(t, "ask-" + q.id, "Tanya lagi", ready && q.phase !== "waiting_agent" &&
        (() => { if (current()) choose(view, q, "ask"); })))
      .child(button(t, "custom-" + q.id, "Jawaban sendiri", ready &&
        (() => { if (current()) choose(view, q, "custom"); }))));
  }
  if (choice) box.child(row(5).flex_wrap().justify_end()
    .child(button(t, "cancel-decision-" + q.id, "Batal", ready &&
      (() => { if (view.choice === choice) closeComposer(view, true); })))
    .child(button(t, (asking ? "send-ask-" : "answer-") + q.id,
      asking ? "Kirim pertanyaan" : "Konfirmasi & lanjutkan", canSend && submit, true)));
  return box;
}

// Match complete links against the same provider allowlist used for references.
function references(q) {
  const links = [];
  const urls = [q.question, q.context].join(" ").split(/[\s<>()]+/).filter(word => word.startsWith("https://"));
  for (const url of new Set(urls)) {
    const source = ["github","gitlab","clickup"].find(source => referenceLink({source,url}));
    if (source) links.push({source,url});
  }
  return links;
}

export function decisionView(view, t, q, footer = null) {
  const task = view.data.byId.get(q.task_id);
  const coordinator = q.owner_role === "coordinator";
  const name = q.owner_name || (coordinator ? "Claudia" : task?.agent);
  const title = task?.title || q.task_id || (coordinator ? "Koordinator global" : q.id);
  const project = q.project || task?.project;
  const recommended = q.options.find(o => o.id === q.recommendation ||
    (q.context == null && o.label === q.recommendation));
  const recovery = {held: "Tetap terhambat", queued: "Menunggu konfirmasi worker", acked: "Worker menerima arahan"};
  const phase = recovery[q.recovery_state] ||
    (q.phase === "waiting_user" ? "Menunggu jawabanmu" : label(q.phase || q.status));
  const wide = !view.detail && view.width >= 760;
  const phaseColor = q.status === "open" ? t.blocked : q.status === "cancelled" ? t.muted : t.done;
  const header = col(5).pb(8).border_b(1).border_color(t.border)
    .child(row().child(line(title, t.muted, 11).flex_1().tooltip(String(title)))
      .child(monoLine(t, "r" + q.revision, t.muted, 11)))
    .child(row(6).flex_wrap()
      .when(!!name && (!view.detail || name !== task?.agent), el => el.child(agentLine(t, name)))
      .when(!!project && (!view.detail || name !== task?.agent), el => el.child(line(project, t.muted, 11).tooltip(project)))
      .child(pill(t, phase, phaseColor)))
    .when(!!q.qa_recheck_task_id, el => el.child(row().child(pill(t, qaTarget(q), t.accent, tint(t.accent, "1c"), true))));
  const box = (view.detail ? card(t) : col().max_w(730)).gap(10)
    .child(header)
    .child(body(q.question, t.foreground).text_size(view.detail ? 13.5 : 14.5).line_height("20px").font_semibold())
    .when(!!q.context, el => el.child(col(3).p(9).rounded(8).bg(t.surface).border_1().border_color(t.border)
      .child(body("Konteks · " + q.context, t.foreground))));
  if (footer) {
    for (const [i, link] of references(q).entries()) {
      box.child(row().child(monoLine(t, link.url, t.accent, 11.5).flex_1().tooltip(link.url))
        .child(button(t, "decision-link-" + i, "Buka", cx => view.openReference(cx,link))));
    }
  }
  for (const m of q.messages || []) {
    const mine = m.role === "user";
    box.child(col(3).p(9).rounded(8).bg(mine ? tint(t.accent, "1c") : t.surface).border_1()
      .border_color(mine ? tint(t.accent, "44") : t.border)
      .child(row().child(line(mine ? "Kamu" : name || "Agen", t.accent, 11).font_medium().flex_1())
        .child(monoLine(t, stamp(m.at), t.muted, 10.5)))
      .child(body(m.body, t.foreground)));
  }
  if (q.status !== "open") {
    if (q.status === "cancelled") return box;
    const answer = q.options.find(o => o.id === q.answer);
    const chosen = col(5).p(9).rounded(8).bg(tint(t.done, "18")).border_1().border_color(tint(t.done, "48"))
      .child(body("Jawaban · " + (q.custom_answer ?? answer?.label ?? q.answer ?? "Tercatat"), t.done).font_medium());
    box.child(optionDetails(t, chosen, answer));
    if (q.recommendation_reason && recommended) box.child(body("Saran · " + recommended.label, t.accent));
    return recommendationDetails(t, box, q, wide);
  }

  const {tab, detail, mail} = view;
  const key = decisionKey(q);
  const choice = view.choice?.key === key ? view.choice : null;
  const current = () => {
    if (view.closed || view.error || view.busy || view.tab !== tab || view.detail !== detail || view.picking || view.flow || view.book) return false;
    if (!detail && (view.mail !== mail || (view.width < 640 && view.listOnly))) return false;
    if (detail) return view.data.open.some(item => item.id === q.id && decisionKey(item) === key);
    const {open} = filterData(view.data, view.project, view.search.value());
    const waiting = mail ? mail.folder === "waiting" : !open.some(needsReply);
    const visible = open.filter(item => needsReply(item) !== waiting);
    const selected = visible.find(item => item.id === mail?.id) || visible[0];
    return selected?.id === q.id && decisionKey(selected) === key;
  };
  if (q.recommendation != null && !recommended && q.recommendation !== "") {
    box.child(body("Saran · " + q.recommendation, t.muted));
  }
  box.child(row().child(line("Pilih jawaban", t.foreground).font_semibold().flex_1())
    .when(!!task && !detail, el => el.child(button(t, "related-" + q.id, "Lihat tugas",
      () => view.select(tab, { id: task.id })))));
  for (const [i, option] of q.options.entries()) {
    const on = choice?.option?.id === option.id;
    const heading = row(7)
      .child(div().size(10).rounded(5).flex_none().border_1().border_color(on ? t.accent : t.muted)
        .when(on, e => e.bg(t.accent)))
      .child(body(option.label, t.foreground).flex_1().min_w(0).font_semibold())
      .when(recommended === option, e => e.child(pill(t, "Saran", t.accent)));
    const item = col(5).py(8).px(9).rounded(8).bg(on ? tint(t.accent, "1e") : t.surface).border_1()
      .border_color(on ? t.accent : t.border).child(heading);
    box.child(click(optionDetails(t, item, option, true), t, "option-" + q.id + "-" + i, () => {
      if (!current()) return;
      if (on) closeComposer(view);
      else choose(view, q, "option", option);
    }));
  }
  recommendationDetails(t, box, q, wide);
  if (!footer) return controls(view, t, box, q, choice, current);
  footer.child(line("Balas ke " + (name || "agen"), t.accent, 11.5).font_semibold());
  controls(view, t, footer, q, choice, current);
  return box;
}
