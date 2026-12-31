import { div } from "gpui-kit";
import { v_flex } from "gpui-base";
import { agentName, filterData, ideaProblem, inboxSources, needsReply, qaTarget, referenceLabel, referenceLink } from "./model.js";
import { closeComposer, decisionView } from "./threads.js";
import { body, button, click, col, empty, icon, line, monoLine, row, scroll, stamp, status } from "./ui.js";

const folders = [
  ["open", "Perlu dijawab", "square-pen"],
  ["waiting", "Menunggu agen", "clock"],
  ["answered", "Sudah dijawab", "circle-check"],
  ["cancelled", "Dibatalkan", "archive"],
  ["ideas", "Ide", "file-text"],
  ["items", "Referensi", "files"],
];

const folderOf = q => q.status === "open" ? (needsReply(q) ? "open" : "waiting")
  : q.status === "cancelled" ? "cancelled" : "answered";
const identity = (folder, item) => folder === "items" ? JSON.stringify([item.source, item.url]) : item.id;

function firstMail(data) {
  const first = data.open.find(needsReply) || data.open[0] || data.decisions[0];
  if (first) return {folder:folderOf(first), id:first.id};
  return {folder:data.items.length ? "items" : data.ideas.length ? "ideas" : "open"};
}

function mailGroups(f) {
  return {...f, open:f.open.filter(needsReply), waiting:f.open.filter(q => !needsReply(q))};
}

// Keep refreshes following the visible thread when a filter hides the old selection.
export function filterMail(view) {
  const mail = view.mail;
  if (!mail || mail.folder === "items" || mail.folder === "ideas") return;
  const items = mailGroups(filterData(view.data, view.project, view.search.value()))[mail.folder];
  const selected = items.find(q => q.id === mail.id) || items[0];
  view.mail = {folder:mail.folder, id:selected?.id};
}

// Follow the same discussion after a reply, including when it changes folders.
export function reconcileMail(view) {
  const mail = view.mail ??= firstMail(view.data);
  if (mail.folder === "items" || mail.folder === "ideas" || mail.id == null) return;
  const q = view.data.decisions.find(item => item.id === mail.id);
  if (q) mail.folder = folderOf(q);
  else view.mail = {folder:mail.folder};
}

function pick(view, folder, id, source = "") {
  closeComposer(view);
  view.mail = {folder, id};
  view.inboxSource = source;
  view.listOnly = id == null;
  if (id == null) view.limit = 40;
  view.search.blur();
  view.idea.blur();
}

function syncStatus(view, t) {
  const box = col(8);
  for (const s of view.data.syncs || []) {
    if (s.complete) continue;
    const source = inboxSources.find(x => x.key === s.source)?.label || "Sumber";
    const cache = s.last_success ? s.open + " tersimpan · " + stamp(s.last_success) : "Belum ada data tersimpan";
    const disabled = s.status === "disabled";
    const retry = s.reason === "daily_limit" && Date.parse(s.retry_at) > Date.now();
    box.child(col(2).child(body(source + " · " + (disabled ? "Sinkronisasi nonaktif" : cache),
      disabled ? t.muted : t.blocked).text_size(11.5).font_medium())
      .child(body(disabled ? cache + ". Kelola dengan ork tools." : retry
        ? "Kuota harian habis. Coba lagi setelah " + stamp(s.retry_at) + "."
        : "Coba sinkronkan lagi saat koneksi tersedia.", t.muted).text_size(11.5)));
  }
  return box;
}

function navigation(view, t, mail, groups, wide) {
  const menu = wide ? scroll("folders").px(9).py(14).gap(3) : row(4).flex_none().flex_wrap().p(8);
  for (const [key, title, symbol] of folders) {
    const selected = mail.folder === key;
    const color = selected ? t.accent : t.foreground;
    const count = groups[key].length;
    if (wide && key === "ideas") menu.child(div().h(1).my(9).mx(6).bg(t.border));
    const entry = row(8).h(32).px(8).rounded(6).flex_none().when(selected, el => el.bg(t.selected))
      .when(wide, el => el.child(icon(symbol, selected ? color : t.muted)))
      .child(line(title, color, 12).font_medium().when(wide, el => el.flex_1()))
      .when(!!count, el => el.child(line(count, key === "open" ? t.blocked : t.muted, 11).font_medium()));
    menu.child(click(entry, t, "mail-" + key, () => pick(view, key))
      .accessibility_label(title + ", " + count));
  }
  const sync = button(t, "sync-mine", view.syncingMine ? "Menyinkronkan…" : "Sinkronkan",
    !view.busy && !view.error && (cx => view.sync(cx, {mine:true})));
  if (!wide) return menu.child(sync).bg(t.surface).border_b(1).border_color(t.border);
  return v_flex().w(185).h_full().flex_none().bg(t.surface).border_r(1).border_color(t.border)
    .child(div().flex_1().min_h(0).child(menu))
    .child(col(6).p(12).child(sync).child(body("GitLab, GitHub dan ClickUp", t.muted).text_size(11)));
}

function preview(view, folder, item) {
  if (folder === "items") return [referenceLabel(item), item.title, "", item.updated_at];
  if (folder === "ideas") return ["Ide untuk " + (agentName(view.data.coordinator) || "Claudia"), item.text, item.id];
  const task = view.data.byId.get(item.task_id);
  const last = item.messages?.at(-1);
  return [item.owner_name || task?.agent || (item.owner_role === "coordinator" ? "Claudia" : item.project || "Agen"),
    item.question, last?.body || task?.title || item.context || item.task_id, last?.at || task?.updated_at];
}

function listView(view, t, folder, items, selected) {
  const global = folder === "ideas" || folder === "items";
  const title = folders.find(([key]) => key === folder)[1];
  const list = scroll("list-" + folder + "-" + view.inboxSource).p(0).gap(0);
  if (folder === "items") {
    list.child(col(6).p(10).child(row(4).flex_wrap().children(inboxSources.map(source =>
      button(t, "source-" + (source.key || "all"), source.label,
        () => pick(view, folder, null, source.key), view.inboxSource === source.key))))
      .child(syncStatus(view,t)));
  }
  if (global && view.project) {
    list.child(col().p(12).child(body("Ide dan referensi berlaku untuk semua proyek.", t.muted))
      .child(button(t, "show-global", "Tampilkan semua proyek", () => { view.project = ""; })));
  } else if (!items.length) {
    const filtered = view.inboxSource || view.search.value().trim() || view.project;
    const hint = filtered ? "Ubah filter atau kata pencarian." : folder === "items"
      ? "Pilih Sinkronkan untuk memuat referensi." : folder === "open" ? "Semua pertanyaan sudah ditangani." : "";
    list.child(empty(t, folder === "items" ? (filtered ? "Tidak ada referensi yang cocok" : "Belum ada referensi")
      : filtered ? "Tidak ada hasil" : "Belum ada pesan", hint));
  }
  for (const [i,item] of items.slice(0,view.limit).entries()) {
    const id = identity(folder, item);
    const [sender, subject, snippet, when] = preview(view, folder, item);
    const on = selected === item;
    list.child(click(col(4).p(12).border_b(1).border_color(t.border).when(on, el => el.bg(t.selected)),
      t, "mail-row-" + i, () => pick(view, folder, id, view.inboxSource))
      .accessibility_label([sender, subject, qaTarget(item)].filter(Boolean).join(", ")).tooltip(subject)
      .child(row().child(line(sender, on ? t.accent : t.foreground, 12).font_semibold().flex_1())
        .child(monoLine(t, stamp(when), t.muted, 10.5)))
      .child(line(subject, t.foreground, 12.5).font_medium())
      .when(!!item.qa_recheck_task_id, el => el.child(monoLine(t, qaTarget(item), t.accent, 11).tooltip(qaTarget(item))))
      .when(!!snippet, el => el.child(line(snippet, t.muted, 11.5))));
  }
  if (items.length > view.limit) list.child(view.more(t, items.length, "inbox"));
  const box = v_flex().min_w(0).min_h(0).h_full().bg(t.canvas);
  box.child(row().flex_none().px(12).h(42).border_b(1).border_color(t.border)
    .child(line(title, t.foreground, 13).font_semibold().flex_1()).child(line(items.length, t.muted)));
  if (folder === "ideas" && !view.project) {
    const raw = view.idea.value(), problem = ideaProblem(raw);
    box.child(col(6).p(12).border_b(1).border_color(t.border)
      .child(row().child(view.input(t,view.idea)).child(button(t,"send-idea","Kirim",
        raw.trim() && !problem && !view.busy && !view.error && (cx => view.sendIdea(cx)), true)))
      .child(row().child(body(problem || "Tanpa data rahasia.", problem ? t.ansi1 : t.muted).flex_1())
        .child(line([...raw].length + "/1000", t.muted, 11))));
  }
  return box.child(div().flex_1().min_h(0).child(list));
}

function readingPane(view, t, folder, item, compact) {
  const pane = scroll("reader-" + folder + "-" + (item?.id || item?.external_id || "")).p(16);
  if (compact) pane.child(row().flex_none().child(button(t,"mail-back","Kembali ke daftar", () => {
    closeComposer(view);
    view.listOnly = true;
  })));
  if (!item) {
    if (folder === "open" && !view.data.decisions.length) {
      return pane.child(empty(t, "Belum ada percakapan", "Pertanyaan dari agen akan muncul di sini. Pilih Ide untuk mengirim usulan."));
    }
    return pane.child(empty(t, "Tidak ada pesan dipilih", "Pilih folder atau ubah pencarian."));
  }
  if (folder === "ideas") return pane.child(row().flex_none()
    .child(line("Ide untuk koordinator", t.accent).flex_1()).child(status(t,item.status)))
    .child(body(item.text, t.foreground).text_size(14)).child(line(item.id, t.muted));
  if (folder === "items") {
    pane.child(line(referenceLabel(item), t.accent).font_medium())
      .child(body(item.title, t.foreground).text_size(17).line_height("23px").font_semibold())
      .child(line(stamp(item.updated_at), t.muted));
    if (referenceLink(item)) pane.child(body(item.url,t.muted)).child(row().flex_none()
      .child(button(t, "open-ref", "Buka", cx => view.openReference(cx,item), true)));
    return pane;
  }
  const footer = col(6).px(16).py(10).bg(t.canvas).border_t(1).border_color(t.border);
  pane.child(decisionView(view,t,item,footer));
  return v_flex().size_full().min_h(0)
    .child(div().flex_1().min_h(0).child(pane))
    .when(item.status === "open", el => el.child(footer));
}

export function inboxView(view, t, f) {
  const groups = mailGroups(f);
  const mail = view.mail || firstMail(view.data);
  const folder = mail.folder;
  const items = groups[folder];
  const item = items.find(entry => identity(folder, entry) === mail.id) || items[0];
  const wide = view.width >= 870, compact = view.width < 640;
  const showList = !compact || view.listOnly || !item;
  const showReader = !compact || (!view.listOnly && item);
  const content = row(0).flex_1().min_h(0).items_start();
  const box = v_flex().size_full().min_h(0).min_w(0);
  const nav = navigation(view, t, mail, groups, wide);
  if (wide) content.child(nav);
  else box.child(nav);
  if (showList) content.child(listView(view, t, folder, items, item)
    .when(compact, el => el.flex_1())
    .when(!compact, el => el.w(Math.min(330, Math.floor(view.width * (wide ? 0.29 : 0.4))))
      .flex_none().border_r(1).border_color(t.border)));
  if (showReader) content.child(div().flex_1().min_w(0).h_full().bg(t.background)
    .child(readingPane(view,t,folder,item,compact)));
  return box.child(content);
}
