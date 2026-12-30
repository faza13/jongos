import { div, svg } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { time, label, lane } from "./model.js";

export const row = (gap = 6) => h_flex().items_center().min_w(0).gap(gap);
export const col = (gap = 6) => v_flex().min_w(0).gap(gap).flex_none();
export const line = (text, color, size = 12) => div().min_w(0).truncate().text_color(color).text_size(size).child(String(text ?? ""));
export const agentLine = (t, name) => line(name, t.accent, 12).font_medium().tooltip(name);
export const body = (text, color) => div().whitespace_normal().text_color(color).text_size(12.5).line_height("18px").child(String(text ?? ""));
export const icon = (name, color, size = 14) => svg("mods/workspace-chrome/" + name + ".svg").size(size).flex_none().text_color(color);
export const dot = color => div().size(6).rounded(3).flex_none().bg(color);
export const card = t => col(6).p(10).rounded(9).bg(t.raised).border_1().border_color(t.border);
export const scroll = id => v_flex().id(id).size_full().min_h(0).gap(7).p(12).overflow_y_scrollbar();

export function click(el, t, id, action) {
  return el.id(id).cursor_pointer().hover(s => s.bg(t.hover))
    .on_click((_event, cx) => { action(cx); cx.notify(); });
}

export function button(t, id, text, action, primary = false) {
  const b = row().h(26).flex_none().px(9).rounded(6).justify_center()
    .bg(primary ? t.solid : t.hover).text_color(primary ? t.solid_foreground : t.foreground)
    .font_medium().text_size(11.5).child(text).id(id).accessibility_label(text);
  if (!action) return b.opacity(0.45);
  return b.cursor_pointer().hover(s => s.opacity(0.78)).on_click((_e, cx) => { action(cx); cx.notify(); });
}

export function section(t, title, count) {
  return row(7).pt(7).pb(2).flex_none()
    .child(line(title, t.foreground, 12).font_semibold())
    .when(count != null, el => el.child(line(count, t.muted, 11)))
    .child(div().h(1).flex_1().bg(t.border));
}

// Collapse only the body. The heading (including live counts) survives dashboard refreshes.
export function foldHeader(view, t, key, title, count, onClose) {
  const folded = view.folded ??= new Set();
  const closed = folded.has(key);
  const hint = (closed ? "Buka " : "Lipat ") + title;
  const heading = row(6).h(28).flex_none().px(4).rounded(6).role("button")
    .child(icon(closed ? "chevron-right" : "chevron-down", t.muted, 12))
    .child(line(title, t.foreground, view.overlay ? 12 : 13).font_semibold().flex_1())
    .when(count != null, el => el.child(line(count, t.muted, 11).flex_none()))
    .tooltip(hint).accessibility_label(hint + (count == null ? "" : ", " + count));
  return click(heading, t, "fold-" + key, () => {
    if (view.closed || folded.has(key) !== closed) return;
    if (closed) folded.delete(key);
    else {
      folded.add(key);
      onClose?.();
    }
  });
}

export function fold(view, t, key, title, count, render, onClose) {
  const group = col(4).child(foldHeader(view, t, key, title, count, onClose));
  if (!view.folded.has(key)) {
    const content = col(view.explorer ? 4 : 8);
    render(content);
    group.child(content);
  }
  return group;
}

export function empty(t, title, hint = "") {
  return col(4).px(10).py(15).items_center()
    .child(line(title, t.muted).font_medium())
    .when(!!hint, el => el.child(body(hint, t.muted).text_center()));
}

export function folderHint(t) {
  return col(2)
    .child(body("Untuk folder biasa tanpa Git, gunakan perintah berikut.", t.muted))
    .child(body("ork project add alias /path/folder --no-git", t.accent));
}

export function status(t, value) {
  const color = t[lane(value).tone];
  return row(5).flex_none().child(dot(color)).child(line(label(value), color, 11).max_w(112).font_medium());
}

export function stamp(value) {
  const ms = time(value);
  if (!ms) return "";
  const d = new Date(ms);
  const two = n => String(n).padStart(2, "0");
  const clock = two(d.getHours()) + "." + two(d.getMinutes());
  if (d.toDateString() === new Date().toDateString()) return clock;
  return two(d.getDate()) + "/" + two(d.getMonth() + 1) + "/" + String(d.getFullYear()).slice(-2) + "  " + clock;
}

export function reportView(t, report) {
  if (!report) return empty(t, "Laporan belum tersedia", "Bukti dan hasil pemeriksaan akan muncul di sini.");
  const base = typeof report.base_sha === "string" ? report.base_sha : "";
  const folder = base.startsWith("folder:");
  const fingerprint = folder ? base.slice("folder:".length) : base;
  return col(7)
    .when(!!report.summary, el => el.child(section(t, "Laporan")).child(body(report.summary, t.foreground)))
    .when(!!fingerprint, el => el.child(line((folder ? "Snapshot · " : "SHA · ") + fingerprint.slice(0, 12), t.accent, 11).tooltip(base)))
    .when(!!report.changed_files?.length, el => el.child(section(t, "File berubah", report.changed_files.length))
      .children(report.changed_files.map(path => body(path, t.foreground))))
    .child(section(t, "Bukti", report.evidence.length))
    .children(report.evidence.map(e => card(t)
      .child(body(String(e.path) + (e.line != null ? ":" + e.line : ""), t.accent).font_medium())
      .child(body(e.finding, t.foreground))))
    .when(!report.evidence.length, el => el.child(line("Belum ada bukti.", t.muted)))
    .child(section(t, "Pemeriksaan", report.checks.length))
    .children(report.checks.map(c => {
      const color = /^(pass(ed)?|ok|success)$/i.test(c.result) ? t.done : /^(fail(ed)?|error)$/i.test(c.result) ? t.ansi1 : t.muted;
      return row(8).items_start().child(body(c.name, t.foreground).flex_1()).child(body(c.result, color).flex_1());
    }))
    .when(!report.checks.length, el => el.child(line("Belum ada hasil.", t.muted)))
    .child(section(t, "Belum terverifikasi", report.gaps.length))
    .children(report.gaps.map(g => body(g, t.foreground).pl(8).border_l(2).border_color(t.blocked)))
    .when(!report.gaps.length, el => el.child(line("Tidak ada catatan tambahan.", t.muted)));
}
