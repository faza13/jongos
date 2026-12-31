import { row, line, body, card, scroll, button, section } from "./ui.js";

const kinds = {architecture:"Arsitektur",business:"Aturan bisnis",api:"Kontrak API"};

export function openNotes(view, cx, project) {
  const book = view.book = {project,kind:"architecture"};
  view.note.set_value("");
  view.sync(cx,{args:["memory","list",project],result:notes => {
    if (Array.isArray(notes)) book.notes = notes;
  }});
}

function save(view, cx, book, action, note, text) {
  if (view.book !== book) return;
  const args = ["memory", action, "--", book.project];
  if (note) args.push(note.id, String(note.revision));
  else args.push(book.kind);
  if (text) args.push(text);
  view.sync(cx,{args,result:reply => {
    if (view.book !== book) return;
    if (note) book.notes = book.notes.filter(n => n.id !== note.id);
    if (!reply.deleted) book.notes.unshift(reply);
    book.confirm = book.editing = null;
    if (text) view.note.set_value("");
    view.message = action === "approve" ? "Catatan disetujui." :
      action === "delete" ? "Catatan dihapus." : "Draf tersimpan. Tinjau sebelum menyetujui.";
  }});
}

export function notesView(t,view) {
  const book = view.book;
  const ready = !view.busy && !view.error;
  const box = scroll("notes").child(row()
    .child(button(t,"close-notes","‹ Board",() => {view.book = null;}))
    .child(line("Memori proyek",t.foreground,14).font_semibold().flex_1()));
  if (!book.project) {
    box.child(section(t,"Pilih proyek"));
    for (const p of view.data.projects) box.child(button(t,"notes-" + p.alias,p.alias,
      ready && (cx => openNotes(view,cx,p.alias))));
    return box;
  }
  box.child(row().child(line(book.project,t.accent,13).flex_1())
    .child(button(t,"reload-notes","Muat ulang",ready && !book.editing &&
      (cx => openNotes(view,cx,book.project)))));
  if (!book.notes) return box.child(body(view.busy ? "Memuat catatan…" : "Periksa proyek lalu muat ulang.",t.muted));
  const editing = book.editing, text = view.note.value().trim();
  const form = card(t);
  if (editing) form.child(row()
    .child(line("Edit · " + kinds[editing.kind], t.foreground).flex_1())
    .child(button(t,"cancel-note","Batal",ready && (() => {book.editing = null; view.note.set_value("");}))));
  else {
    const pick = row(3);
    for (const [kind,name] of Object.entries(kinds)) pick.child(button(t,"kind-" + kind,name,
      ready && (() => {book.kind = kind;}),book.kind === kind));
    form.child(pick);
  }
  form.child(row().child(view.input(t,view.note)))
    .child(body("Hanya catatan yang disetujui yang dibaca worker proyek ini. Setelah diedit, catatan kembali menjadi draf.", t.muted))
    .child(button(t,"save-note","Simpan draf",ready && text && text !== editing?.text && (cx => {
      if (view.note.value().trim() === text) save(view,cx,book,editing ? "edit" : "add",editing,text);
    }),true));
  box.child(form).child(section(t,"Catatan",book.notes.length));
  for (const note of book.notes) {
    const item = card(t).child(row()
      .child(line(kinds[note.kind], t.foreground).font_semibold().flex_1())
      .child(line((note.approved ? "Disetujui" : "Draf") + " · r" + note.revision,note.approved ? t.done : t.muted)))
      .child(body(note.text,t.foreground));
    const actions = row().justify_end();
    if (book.confirm === note) actions
      .child(button(t,"cancel-deletion","Batal",() => {book.confirm = null;}))
      .child(button(t,"delete-note","Ya, hapus",ready && (cx => {
        if (book.confirm === note) save(view,cx,book,"delete",note);
      }),"danger-solid"));
    else if (!editing) actions
      .child(button(t,"remove-note-" + note.id,"Hapus",ready && (() => {book.confirm = note;}),"danger"))
      .child(button(t,"edit-note-" + note.id,"Edit",ready && (() => {
        book.confirm = null;
        book.editing = note;
        view.note.set_value(note.text);
      })))
      .when(!note.approved, el => el.child(button(t,"approve-note-" + note.id,"Setujui",
        ready && (cx => save(view,cx,book,"approve",note)),true)));
    box.child(item.child(actions));
  }
  return box;
}
