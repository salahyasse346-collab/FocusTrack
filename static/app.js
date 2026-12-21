(() => {
  const csrf = () => document.querySelector('meta[name="csrf-token"]')?.content || "";
  const $ = (id) => document.getElementById(id);

  // Re-fetch the current page and swap in the sections that depend on the data,
  // so stats / streaks / chart update without a full reload or losing scroll.
  async function refreshSections() {
    const response = await fetch(window.location.href, {headers: {"X-Requested-With": "fetch"}});
    if (!response.ok) throw new Error("Could not refresh the page.");
    const doc = new DOMParser().parseFromString(await response.text(), "text/html");
    for (const id of ["stats", "tracker-body", "insight"]) {
      const fresh = doc.getElementById(id);
      const old = $(id);
      if (!fresh || !old) continue;
      const left = old.querySelector(".table-scroll")?.scrollLeft || 0;
      old.replaceWith(fresh);
      const scroller = fresh.querySelector?.(".table-scroll");
      if (scroller) scroller.scrollLeft = left;
    }
  }

  // Congratulation banner. Verses live in static/verses.json.
  let bannerTimer;
  async function celebrate(taskTitle) {
    let verse = "";
    try {
      const response = await fetch("/static/verses.json", {cache: "no-store"});
      const verses = await response.json();
      verse = verses[Math.floor(Math.random() * verses.length)] || "";
    } catch (error) {
      console.warn("Could not load verses.json", error);
    }
    document.querySelector(".celebrate")?.remove();
    clearTimeout(bannerTimer);
    const banner = document.createElement("div");
    banner.className = "celebrate";
    banner.setAttribute("role", "status");
    const title = document.createElement("strong");
    title.textContent = `🎉 مبروك خلّصت "${taskTitle}"`;
    const close = document.createElement("button");
    close.type = "button";
    close.textContent = "×";
    close.setAttribute("aria-label", "إغلاق");
    close.onclick = () => banner.remove();
    banner.append(title, close);
    if (verse) {
      const line = document.createElement("p");
      line.textContent = verse;
      banner.append(line);
    }
    const salawat = document.createElement("p");
    salawat.className = "salawat";
    salawat.textContent = "صَلِّ عَلَى النَّبِيِّ ❤️";
    banner.append(salawat);
    document.body.append(banner);
    bannerTimer = setTimeout(() => banner.remove(), 12000);
  }

  // Draft notes: auto-save shortly after typing stops.
  const draft = $("draft-text");
  if (draft) {
    const status = $("draft-status");
    let timer;
    let saved = draft.value;
    let queue = Promise.resolve();
    const save = () => {
      clearTimeout(timer);
      // Saves run one after another, so an older one never overwrites a newer one.
      queue = queue.then(async () => {
        const text = draft.value;
        if (text === saved) return;
        try {
          const response = await fetch("/notes", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf()},
            body: JSON.stringify({text}),
          });
          if (!response.ok) throw new Error("save failed");
          saved = text;
          status.textContent = draft.value === saved ? "اتحفظ ✓" : "";
        } catch (error) {
          status.textContent = "ماتحفظش، اعمل Refresh بعد ما تنسخ كلامك";
        }
      });
    };
    draft.addEventListener("input", () => {
      status.textContent = "بيكتب...";
      clearTimeout(timer);
      timer = setTimeout(save, 600);
    });
    draft.addEventListener("blur", save);
    window.addEventListener("beforeunload", (event) => {
      if (draft.value !== saved) { event.preventDefault(); event.returnValue = ""; }
    });
  }

  let busy = false;
  document.addEventListener("click", async (event) => {
    const toggle = event.target.closest("[data-toggle-form]");
    if (toggle) {
      const form = $(toggle.dataset.toggleForm);
      form.hidden = !form.hidden;
      if (!form.hidden) form.querySelector('input[name="name"]').focus();
      return;
    }

    const box = event.target.closest(".check-box");
    if (box && !box.disabled) {
      if (busy) return;
      busy = true;
      box.disabled = true;
      try {
        const response = await fetch("/toggle", {
          method: "POST",
          headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf()},
          body: JSON.stringify({task_id: box.dataset.task, date: box.dataset.date}),
        });
        const result = await response.json();
        if (!response.ok || !result.ok) throw new Error(result.error || "Could not update task");
        box.classList.toggle("checked", result.completed);
        box.textContent = result.completed ? "✓" : "";
        if (result.completed) celebrate(result.task_title);
        await refreshSections();
      } catch (error) {
        alert(error.message);
        box.disabled = false;
      } finally {
        busy = false;
      }
      return;
    }

    const editTask = event.target.closest(".edit-task");
    if (editTask) {
      $("cat-panel").hidden = true;
      $("edit-panel").hidden = false;
      $("edit-form").action = `/tasks/${editTask.dataset.id}/edit`;
      $("edit-title").value = editTask.dataset.title;
      $("edit-category").value = editTask.dataset.categoryId;
      $("edit-panel").scrollIntoView({behavior: "smooth", block: "center"});
      $("edit-title").focus();
      return;
    }

    const editCat = event.target.closest(".edit-category");
    if (editCat) {
      $("edit-panel").hidden = true;
      $("cat-panel").hidden = false;
      $("cat-form").action = `/categories/${editCat.dataset.id}/edit`;
      $("delete-cat").formAction = `/categories/${editCat.dataset.id}/delete`;
      $("cat-edit-name").value = editCat.dataset.name;
      $("cat-edit-color").value = editCat.dataset.color;
      $("cat-panel").scrollIntoView({behavior: "smooth", block: "center"});
      $("cat-edit-name").focus();
      return;
    }

    const quick = event.target.closest(".quick-add");
    if (quick) {
      $("task-category").value = quick.dataset.catId;
      $("task-title").scrollIntoView({behavior: "smooth", block: "center"});
      $("task-title").focus();
      return;
    }

    const notionForm = $("notion-form");
    if (notionForm) {
      const openForm = () => { notionForm.hidden = false; $("notion-url").focus(); };
      if (event.target.closest("#notion-edit")) { notionForm.hidden ? openForm() : (notionForm.hidden = true); return; }
      const setup = event.target.closest("#notion-link[data-setup]");
      if (setup) { openForm(); return; }
      if (event.target.closest("#notion-cancel")) { notionForm.hidden = true; return; }
    }

    if (event.target.closest("#cancel-edit")) $("edit-panel").hidden = true;
    if (event.target.closest("#cancel-cat")) $("cat-panel").hidden = true;
  });
})();
