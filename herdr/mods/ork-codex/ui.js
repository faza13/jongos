import { div, svg } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { time, label, lane } from "./model.js";

export const row = (gap = 6) => h_flex().items_center().min_w(0).gap(gap);
export const col = (gap = 6) => v_flex().min_w(0).gap(gap).flex_none();
export const mono = (el, t) => t?.mono ? el.font_family(t.mono) : el;
export const line = (text, color, size = 12) => div().min_w(0).truncate().text_color(color).text_size(size).child(String(text ?? ""));
export const monoLine = (t, text, color, size = 11) => mono(line(text, color, size), t);
export const agentLine = (t, name) => line(name, t.accent, 12).font_medium().tooltip(name);
export const body = (text, color) => div().whitespace_normal().text_color(color).text_size(12.5).line_height("18px").child(String(text ?? ""));
export const icon = (name, color, size = 14) => svg("mods/workspace-chrome/" + name + ".svg").size(size).flex_none().text_color(color);
export const agentIcon = (color, size = 14) => svg("mods/ork-codex/agent.svg").size(size).flex_none().text_color(color);
export const dot = color => div().size(6).rounded(3).flex_none().bg(color);
export const folderName = path => typeof path === "string" ? path.replace(/\/+$/, "").split("/").pop() || path : "";
export const card = t => col(6).p(10).rounded(9).bg(t.raised).border_1().border_color(t.border);
export const scroll = id => v_flex().id(id).size_full().min_h(0).gap(7).p(12).overflow_y_scrollbar();

export function tint(color, alpha = "22") {
  if (typeof color !== "string") return color;
  const hex = color.startsWith("#") ? color.slice(1) : "";
  if (hex.length === 6) return "#" + hex + alpha;
  if (hex.length === 8) return "#" + hex.slice(0, 6) + alpha;
  if (hex.length === 3) return "#" + hex[0] + hex[0] + hex[1] + hex[1] + hex[2] + hex[2] + alpha;
  return color;
}

function inkOn(hex, fallback) {
  if (typeof hex !== "string" || !/^#[0-9a-f]{6}/i.test(hex)) return fallback;
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  return 0.299 * r + 0.587 * g + 0.114 * b > 165 ? "#14161a" : "#ffffff";
}

export function pill(t, text, color, bg = tint(color, "20"), code = false, borderColor = tint(color, "44")) {
  const labelEl = code ? monoLine(t, text, color, 11) : line(text, color, 11);
  return row(0).flex_none().px(6).py(2).rounded(6).bg(bg)
    .border_1().border_color(borderColor)
    .child(labelEl.font_medium());
}

export function callout(t, color, text) {
  return col(3).p(8).rounded(8).bg(tint(color, "1c")).border_1().border_color(tint(color, "48"))
    .child(body(text, color));
}

export function accentCard(t, stripeColor, build) {
  const inner = col(6).flex_1().min_w(0).p(10);
  build(inner);
  return h_flex().min_w(0).items_stretch().rounded(9).bg(t.raised)
    .border_1().border_color(t.border).overflow_hidden()
    .child(div().w(3).flex_none().self_stretch().bg(stripeColor))
    .child(inner);
}

export function click(el, t, id, action) {
  return el.id(id).cursor_pointer().hover(s => s.bg(t.hover))
    .on_click((_event, cx) => { action(cx); cx.notify(); });
}

export function button(t, id, text, action, variant = false) {
  const primary = variant === true || variant === "primary";
  const danger = variant === "danger";
  const dangerSolid = variant === "danger-solid";
  const b = row().h(26).flex_none().px(9).rounded(6).justify_center()
    .bg(dangerSolid ? t.ansi1 : danger ? tint(t.ansi1, "1f") : primary ? t.solid : t.hover)
    .text_color(dangerSolid ? inkOn(t.ansi1, t.solid_foreground) : danger ? t.ansi1 : primary ? t.solid_foreground : t.foreground)
    .when(danger, el => el.border_1().border_color(tint(t.ansi1, "4d")))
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
  const countText = count == null ? "" : String(count);
  const compactCount = count != null && countText.length <= 7 && !countText.includes("·");
  const heading = row(6).h(28).flex_none().px(4).rounded(6).role("button")
    .child(icon(closed ? "chevron-right" : "chevron-down", t.muted, 12))
    .child(line(title, t.foreground, view.overlay ? 12 : 13).font_semibold().flex_1())
    .when(count != null && compactCount, el => el.child(row(0).flex_none().px(6).py(1).rounded(5)
      .bg(t.surface).border_1().border_color(t.border).child(monoLine(t, countText, t.muted, 10.5).font_medium())))
    .when(count != null && !compactCount, el => el.child(line(countText, t.muted, 11).flex_none()))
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

export function reportView(t, report, view = null) {
  if (!report) return empty(t, "Laporan belum tersedia", "Bukti dan hasil pemeriksaan akan muncul di sini.");
  const base = typeof report.base_sha === "string" ? report.base_sha : "";
  const folder = base.startsWith("folder:");
  const fingerprint = folder ? base.slice("folder:".length) : base;
  const group = (key, title, count, render) => view
    ? fold(view, t, key, title, count, render)
    : (() => {
        const box = col(6).child(section(t, title, count));
        render(box);
        return box;
      })();
  const counts = [
    report.changed_files?.length ? report.changed_files.length + " file" : null,
    report.evidence.length + " bukti",
    report.checks.length + " cek",
    report.gaps.length ? report.gaps.length + " catatan" : null,
  ].filter(Boolean).join(" · ");
  const out = col(8);
  if (report.summary || fingerprint) {
    out.child(card(t).gap(6)
      .child(row(6)
        .child(line("Laporan", t.foreground, 13).font_semibold().flex_1())
        .when(!!fingerprint, el => el.child(pill(t, (folder ? "Snapshot · " : "SHA · ") + fingerprint.slice(0, 12), t.accent, tint(t.accent, "1c"), true).tooltip(base))))
      .when(!!report.summary, el => el.child(body(report.summary, t.foreground)))
      .child(monoLine(t, counts, t.muted, 10.5)));
  }
  if (report.changed_files?.length) {
    out.child(group("report-files", "File berubah", report.changed_files.length, box => {
      const list = col(3).p(8).rounded(8).bg(t.surface).border_1().border_color(t.border);
      for (const path of report.changed_files) list.child(mono(body(path, t.foreground).text_size(11.5), t));
      box.child(list);
    }));
  }
  out.child(group("report-evidence", "Bukti", report.evidence.length, box => {
    if (!report.evidence.length) { box.child(line("Belum ada bukti.", t.muted)); return; }
    for (const e of report.evidence) {
      box.child(card(t).gap(4)
        .child(mono(body(String(e.path) + (e.line != null ? ":" + e.line : ""), t.accent).text_size(11.5).font_medium(), t))
        .child(body(e.finding, t.foreground)));
    }
  }));
  out.child(group("report-checks", "Pemeriksaan", report.checks.length, box => {
    if (!report.checks.length) { box.child(line("Belum ada hasil.", t.muted)); return; }
    const table = col(0).rounded(8).bg(t.surface).border_1().border_color(t.border).overflow_hidden();
    for (const [i, c] of report.checks.entries()) {
      const result = String(c.result ?? "");
      const ok = /^(pass(ed)?|ok|success)$/i.test(result);
      const fail = /^(fail(ed)?|error)$/i.test(result);
      const color = ok ? t.done : fail ? t.ansi1 : t.muted;
      const short = result.length <= 14;
      const entry = row(8).items_start().px(9).py(7).when(i > 0, el => el.border_t(1).border_color(t.border))
        .child(body(c.name, t.foreground).text_size(12).flex_1().min_w(0));
      if (short) entry.child(pill(t, result, color, ok || fail ? tint(color, "1e") : t.background, false, ok || fail ? tint(color, "44") : t.border));
      else entry.child(body(result, color).text_size(11.5).flex_1().min_w(0));
      table.child(entry);
    }
    box.child(table);
  }));
  out.child(group("report-gaps", "Belum terverifikasi", report.gaps.length, box => {
    if (!report.gaps.length) { box.child(line("Tidak ada catatan tambahan.", t.muted)); return; }
    for (const g of report.gaps) {
      box.child(callout(t, t.blocked, g));
    }
  }));
  return out;
}
