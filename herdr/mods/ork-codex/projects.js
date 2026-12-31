import { checking, pickFolder } from "herdr";
import { row, col, line, body, mono, icon, scroll, click, button, tint } from "./ui.js";

export function closeProjectForm(view) {
  view.projectAlias?.blur();
  view.projectForm = null;
  view.addedProject = "";
}

export function addProjectButton(view, t) {
  return click(row(8).h(36).flex_none().rounded(8).justify_center().bg(tint(t.accent, "20")),
    t, "add-project", () => {
      view.search.blur();
      view.picking = true;
      view.addedProject = "";
      view.projectForm = {};
    }).role("button").accessibility_label("Tambah proyek")
    .child(icon("plus", t.accent, 16))
    .child(line("Tambah proyek", t.accent, 13).font_semibold());
}

function inspect(view, cx, ork, form, path) {
  if (checking() || view.closed || form !== view.projectForm || form.loading || view.savingProject) return;
  form.loading = true;
  cx.spawn(async cx => {
    try {
      const chosen = path || await pickFolder({prompt:"Pilih folder"});
      if (!chosen || view.closed || form !== view.projectForm) return;
      const root = chosen.replace(/\/+$/, "") || "/";
      form.error = "";
      form.root = root;
      form.preview = null;
      cx.notify();
      const reply = await ork(["project", "inspect", "--", root]);
      if (view.closed || form !== view.projectForm) return;
      if (reply.code !== 0) {
        form.error = reply.stderr?.trim().slice(0, 400) || "Folder tidak bisa diperiksa.";
        return;
      }
      const data = JSON.parse(reply.stdout);
      if (typeof data?.parent === "string" && data.parent.startsWith("/")) {
        form.preview = {parent:data.parent};
      } else if (data?.root === root && ["git","folder"].includes(data.kind) && typeof data.alias === "string") {
        view.projectAlias.set_value(data.alias);
        form.preview = data;
        if (!view.data.projects.some(p => p.root === root)) {
          view.projectAlias.set_selected_range({start:0, end:data.alias.length});
          view.projectAlias.focus();
        }
      } else {
        form.error = "Hasil pemeriksaan tidak sesuai. Pilih ulang folder.";
      }
    } catch {
      form.error = "Tidak bisa memilih atau memeriksa folder. Coba lagi.";
    } finally {
      form.loading = false;
      if (!view.closed && view.projectForm === form) cx.notify();
    }
  });
}

function aliasProblem(view, alias) {
  if (!/^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}$/.test(alias))
    return "Awali dengan huruf atau angka. Gunakan huruf, angka, titik, garis bawah atau tanda hubung (maks. 80 karakter).";
  if (view.data.projects.some(p => p.alias === alias)) return "Alias ini sudah dipakai. Pilih alias lain.";
  return "";
}

export function projectFormView(view, t, ork) {
  const form = view.projectForm, preview = form.preview;
  const saving = view.savingProject === form;
  const ready = !view.busy && !view.error && !form.loading;
  const folder = preview?.kind === "folder";
  const existing = view.data.projects.find(p => p.root === form.root);
  const alias = view.projectAlias.value();
  const problem = aliasProblem(view, alias);
  const cancel = !saving && (() => {
    if (view.projectForm === form && !view.savingProject) closeProjectForm(view);
  });
  const pathLine = path => mono(body(path, t.foreground), t).tooltip(path);
  const box = scroll("project-form").gap(12)
    .child(row(8).child(button(t, "back-project", "‹ Pilih proyek", cancel))
      .child(line("Tambah proyek", t.foreground, 14).font_semibold()))
    .child(col(8)
      .child(line("Folder proyek", t.foreground, 13).font_medium())
      .child(button(t, "pick-folder", form.loading ? "Memeriksa…" : form.root ? "Ganti folder" : "Pilih folder",
        !form.loading && !saving && (cx => inspect(view, cx, ork, form))).h(36))
      .when(!!form.root, el => el.child(pathLine(form.root))));
  if (form.error) box.child(body(form.error, t.ansi1));
  if (existing) box.child(body("Folder ini sudah terdaftar sebagai " + existing.alias + ".", t.blocked));
  else if (preview?.parent) {
    box.child(body("Pilih folder utama repo Git.", t.blocked))
      .child(pathLine(preview.parent))
      .child(button(t, "use-parent", "Gunakan folder utama", !form.loading &&
        (cx => inspect(view, cx, ork, form, preview.parent))));
  } else if (preview?.kind) {
    box.child(line(folder ? "Folder biasa" : "Repo Git" + (preview.branch ? " · " + preview.branch : ""), t.muted))
      .child(col(8)
        .child(line("Alias proyek", t.foreground, 13).font_medium())
        .child(saving ? line(alias, t.foreground) :
          row().child(view.input(t, view.projectAlias).h(36).accessibility_label("Alias proyek")))
        .child(body(problem || "Gunakan nama ini saat memberi tugas kepada Claudia.", problem ? t.ansi1 : t.muted)))
      .child(body("Pilih folder tepercaya. Claudia dan worker memakai Full Access." +
        (folder ? " Untuk tugas tulis, Ork menyalin seluruh isi folder, termasuk file tersembunyi." : ""), t.muted));
  }
  const save = cx => {
    if (view.busy || view.closed || view.projectForm !== form || form.preview !== preview || form.loading ||
        view.projectAlias.value() !== alias || aliasProblem(view, alias) ||
        view.data.projects.some(p => p.root === preview.root)) return;
    const args = ["project", "add"];
    if (folder) args.push("--no-git");
    args.push("--", alias, preview.root);
    view.projectAlias.blur();
    view.sync(cx, {args, projectForm:form, result:project => {
      if (view.closed || view.projectForm !== form) return;
      if (project?.alias !== alias || project.root !== preview.root || project.kind !== preview.kind) {
        view.message = "Hasil belum terkonfirmasi. Periksa daftar proyek.";
        return;
      }
      closeProjectForm(view);
      view.addedProject = alias;
    }});
  };
  return box.child(row(8).justify_end()
    .child(button(t, "cancel-project", "Batal", cancel).h(32))
    .child(button(t, "save-project", saving ? "Menyimpan…" : "Simpan proyek",
      ready && preview?.kind && !existing && !problem && save, true).h(32)));
}
