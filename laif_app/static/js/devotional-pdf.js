/* Admin → Daily devotional → "Fill a month from the devotional PDF".

   The browser does the drawing: PDF.js (static/vendor/pdfjs, loaded only when
   a PDF is chosen) opens the file here, reads the words at the top of each
   page and draws a small preview. The server is asked where every page should
   go, and the admin sees the answer before anything is saved. "Fill" then
   draws each page full size and uploads it as that day's picture, one day at
   a time, so a slow connection or a long book never meets a request timeout.
   Nothing here is needed for the rest of the admin to work. */

document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector("[data-devotional-pdf]");
  if (!form) return;

  const input = form.querySelector('input[type="file"]');
  const monthSelect = form.querySelector('select[name="month"]');
  const replaceBox = form.querySelector('input[name="replace"]');
  const status = form.querySelector("[data-pdf-status]");
  const list = form.querySelector("[data-pdf-days]");
  const fill = form.querySelector("[data-pdf-fill]");
  const progress = form.querySelector("[data-pdf-progress]");
  const bar = progress.querySelector("span");
  const maxPages = Number(form.dataset.maxPages) || 400;

  // Wide enough that the page reads clearly when a visitor enlarges it.
  const PAGE_WIDTH = 1400;
  const THUMB_WIDTH = 220;
  const TOP_LINES = 14;

  let doc = null;
  let fileName = "";
  let texts = [];
  let spoken = [];          // every line of each page, for the Listen button
  let thumbs = [];
  let plan = null;
  let ready = false;        // every page read, so the plan can be asked for
  let busy = false;
  let reading = 0;          // which file read is current, so a newer choice wins

  /* ---------- small helpers ---------- */

  const say = (html, isError) => {
    status.innerHTML = html;
    status.classList.toggle("error", Boolean(isError));
  };
  const escape = (text) => String(text == null ? "" : text).replace(/[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const setProgress = (done, total) => {
    progress.hidden = false;
    bar.style.width = `${total ? Math.round((done / total) * 100) : 0}%`;
  };

  const loadLibrary = () => {
    if (window.pdfjsLib) return Promise.resolve(window.pdfjsLib);
    return new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = form.dataset.library;
      script.onload = () => {
        window.pdfjsLib.GlobalWorkerOptions.workerSrc = form.dataset.worker;
        resolve(window.pdfjsLib);
      };
      script.onerror = () => reject(new Error("library"));
      document.head.appendChild(script);
    });
  };

  // An admin whose session has run out is sent to the sign-in page, which
  // arrives here as HTML rather than an answer.
  const askServer = async (url, options) => {
    const response = await fetch(url, Object.assign({ credentials: "same-origin" }, options));
    const type = response.headers.get("Content-Type") || "";
    if (!type.includes("application/json")) throw new Error("signed-out");
    return response.json();
  };

  /* ---------- reading the PDF ---------- */

  // The page's lines, top to bottom; parts of a line in reading order.
  const linesOf = (content) => {
    const rows = [];
    content.items.forEach((item) => {
      if (!item.str || !item.str.trim()) return;
      const x = item.transform[4];
      const y = item.transform[5];
      const near = Math.max(2, (item.height || 10) * 0.4);
      let row = rows.find((r) => Math.abs(r.y - y) < near);
      if (!row) {
        row = { y, parts: [] };
        rows.push(row);
      }
      row.parts.push({ x, str: item.str });
    });
    rows.sort((a, b) => b.y - a.y);
    return rows
      .map((r) => r.parts.sort((a, b) => a.x - b.x).map((p) => p.str).join(" ").replace(/\s+/g, " ").trim())
      .filter(Boolean);
  };

  // Every line in the order the PDF was written, which is normally the order
  // it is read, column by column; with each line's text size and height on
  // the page, so the server can put the lines back into paragraphs.
  const streamLines = (content) => {
    const lines = [];
    let current = null;
    const finish = () => {
      if (current && current.t.trim()) {
        lines.push({ t: current.t.replace(/\s+/g, " ").trim(), s: Math.round(current.s * 10) / 10, y: Math.round(current.y) });
      }
      current = null;
    };
    content.items.forEach((item) => {
      if (item.str) {
        const y = item.transform[5];
        const near = Math.max(2, (item.height || 10) * 0.6);
        if (current && current.t.trim() && Math.abs(y - current.y) > near) finish();
        if (!current) current = { t: "", s: 0, y };
        current.t += item.str;
        current.s = Math.max(current.s, item.height || 0);
      }
      if (item.hasEOL) {
        if (current) current.t += " ";
        if (current && current.t.trim()) finish();
      }
    });
    finish();
    return lines;
  };

  const draw = async (page, width, quality) => {
    const natural = page.getViewport({ scale: 1 });
    let scale = width / natural.width;
    // A very long page would make an enormous canvas; browsers refuse those.
    if (natural.height * scale > 8000) scale = 8000 / natural.height;
    const viewport = page.getViewport({ scale });
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(viewport.width);
    canvas.height = Math.round(viewport.height);
    const context = canvas.getContext("2d");
    // A PDF page with no background of its own would come out black as a JPEG.
    context.fillStyle = "#ffffff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    await page.render({ canvasContext: context, viewport }).promise;
    return { canvas, quality };
  };

  const toBlob = ({ canvas, quality }) => new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      canvas.width = canvas.height = 0;         // let the memory go straight away
      if (blob) resolve(blob); else reject(new Error("draw"));
    }, "image/jpeg", quality);
  });

  const reset = () => {
    plan = null;
    ready = false;
    texts = [];
    spoken = [];
    thumbs = [];
    list.hidden = true;
    list.innerHTML = "";
    progress.hidden = true;
    fill.disabled = true;
    fill.textContent = "Fill the days";
  };

  const readFile = async (file) => {
    const ticket = ++reading;
    reset();
    if (doc) {
      doc.destroy();
      doc = null;
    }
    if (!file) {
      say("");
      return;
    }
    if (!/\.pdf$/i.test(file.name) && file.type !== "application/pdf") {
      say("That is not a PDF. Choose the devotional's PDF file.", true);
      return;
    }
    fileName = file.name.replace(/\.pdf$/i, "");
    say("Opening the PDF…");

    let opened;
    try {
      const pdfjs = await loadLibrary();
      opened = await pdfjs.getDocument({ data: new Uint8Array(await file.arrayBuffer()) }).promise;
    } catch (error) {
      if (ticket !== reading) return;
      if (error && error.message === "library") {
        say("The PDF reader could not be loaded. Check the internet connection and choose the file again.", true);
      } else if (error && error.name === "PasswordException") {
        say("This PDF is locked with a password. Save an unlocked copy and choose that instead.", true);
      } else {
        say("That PDF could not be opened. It may be damaged — try saving it again.", true);
      }
      return;
    }
    if (ticket !== reading) {
      opened.destroy();
      return;
    }
    doc = opened;
    if (opened.numPages > maxPages) {
      say(`That PDF has ${opened.numPages} pages. Please upload up to ${maxPages} at a time.`, true);
      return;
    }

    try {
      for (let number = 1; number <= opened.numPages; number += 1) {
        say(`Reading page ${number} of ${opened.numPages}…`);
        setProgress(number - 1, opened.numPages);
        const page = await opened.getPage(number);
        const content = await page.getTextContent();
        const lines = linesOf(content);
        const drawn = await draw(page, THUMB_WIDTH, 0.72);
        page.cleanup();
        if (ticket !== reading) return;
        texts.push(lines.slice(0, TOP_LINES).join("\n"));
        spoken.push(streamLines(content));
        thumbs.push({ src: drawn.canvas.toDataURL("image/jpeg", 0.72), width: drawn.canvas.width, height: drawn.canvas.height });
        drawn.canvas.width = drawn.canvas.height = 0;
      }
    } catch (error) {
      // A newer file chosen half-way closes this one; that is not an error.
      if (ticket === reading) say("Something went wrong while reading that PDF. Choose it again.", true);
      return;
    }
    progress.hidden = true;
    ready = true;
    await askForPlan();
  };

  /* ---------- where each page goes ---------- */

  const askForPlan = async () => {
    if (!doc || !ready) return;
    const ticket = reading;
    say("Working out the day for each page…");
    fill.disabled = true;
    let answer;
    try {
      answer = await askServer(form.dataset.plan, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pages: texts, month: Number(monthSelect.value), replace: replaceBox.checked }),
      });
    } catch (error) {
      say(error.message === "signed-out"
        ? "You have been signed out. Sign in again in another tab, then choose the PDF again."
        : "The site could not be reached. Check the connection and choose the PDF again.", true);
      return;
    }
    if (ticket !== reading) return;
    if (!answer.ok) {
      plan = null;
      list.hidden = true;
      say(escape(answer.error), true);
      return;
    }
    plan = answer;
    showPlan();
  };

  const showPlan = () => {
    const days = plan.days;
    const adding = days.filter((d) => d.action === "add").length;
    const replacing = days.filter((d) => d.action === "replace").length;
    const keeping = days.filter((d) => d.action === "keep").length;
    const sending = adding + replacing;
    const monthName = monthSelect.value !== "0" ? monthSelect.options[monthSelect.selectedIndex].text : "";

    const parts = [];
    if (adding) parts.push(`${adding} new`);
    if (replacing) parts.push(`${replacing} replacing what is there`);
    let summary = `<strong>${plural(texts.length, "page")} read.</strong> `;
    summary += sending
      ? `${plural(sending, "day")} will be filled${monthName ? ` in ${escape(monthName)}` : ""} (${parts.join(", ")}).`
      : "There is nothing new to fill.";
    if (keeping) summary += ` ${plural(keeping, "day")} already ${keeping === 1 ? "has" : "have"} a page and will be kept — tick “replace” to overwrite.`;
    if (plan.left_out.length) summary += ` ${plural(plan.left_out.length, "page")} left out — see why below.`;
    if (plan.note) summary += `<small>${escape(plan.note)}</small>`;
    summary += "<small>Check the days below, then click Fill. Nothing has been saved yet.</small>";
    say(summary);

    const tags = { add: "New", replace: "Replaces", keep: "Kept as is" };
    const cards = days.map((d) => ({ first: d.pages[0], html: `
      <li class="pdf-day ${d.action}" data-day="${d.month}-${d.day}">
        ${thumbImage(d.pages[0], `Page for ${d.label}`)}
        <strong>${escape(d.label)}</strong>
        <span class="pill ${d.action}" data-state>${tags[d.action]}</span>
        ${d.title ? `<span class="pdf-title">${escape(d.title)}</span>` : ""}
        <span class="pdf-meta">${escape(d.where)}${d.printed && d.printed !== d.label ? ` · dated ${escape(d.printed)}` : ""}${d.scripture ? ` · ${escape(d.scripture)}` : ""}</span>
      </li>` }));
    plan.left_out.forEach((item) => cards.push({ first: item.pages[0], html: `
      <li class="pdf-day out">
        ${thumbImage(item.pages[0], `${item.where}, left out`)}
        <strong>Left out</strong>
        <span class="pill out">${escape(item.where)}</span>
        <span class="pdf-meta">${escape(item.reason)}</span>
      </li>` }));
    cards.sort((a, b) => a.first - b.first);
    list.innerHTML = cards.map((c) => c.html).join("");
    list.hidden = false;

    fill.disabled = !sending;
    fill.textContent = sending ? `Fill ${plural(sending, "day")}` : "Nothing to fill";
  };

  const thumbImage = (index, alt) => {
    const thumb = thumbs[index];
    if (!thumb) return "";
    return `<img src="${thumb.src}" width="${thumb.width}" height="${thumb.height}" alt="${escape(alt)}">`;
  };

  /* ---------- saving ---------- */

  const sendDay = async (day) => {
    const body = new FormData();
    body.append("month", day.month);
    body.append("day", day.day);
    body.append("title", day.title || "");
    body.append("scripture", day.scripture || "");
    body.append("source", fileName);
    body.append("pages", day.where);
    body.append("spoken_lines", JSON.stringify(day.pages.map((index) => spoken[index] || [])));
    if (replaceBox.checked) body.append("replace", "1");
    for (const index of day.pages) {
      const page = await doc.getPage(index + 1);
      const blob = await toBlob(await draw(page, PAGE_WIDTH, 0.86));
      page.cleanup();
      body.append("page", blob, `page-${index + 1}.jpg`);
    }
    // One retry: a dropped connection should not cost the whole month.
    for (let attempt = 1; ; attempt += 1) {
      try {
        return await askServer(form.dataset.day, { method: "POST", body });
      } catch (error) {
        if (error.message === "signed-out" || attempt >= 2) throw error;
      }
    }
  };

  const warnBeforeLeaving = (event) => {
    event.preventDefault();
    event.returnValue = "";
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (busy || !plan || !doc) return;
    const sending = plan.days.filter((d) => d.action !== "keep");
    if (!sending.length) return;

    busy = true;
    window.addEventListener("beforeunload", warnBeforeLeaving);
    [input, monthSelect, replaceBox, fill].forEach((el) => { el.disabled = true; });
    const tally = { added: 0, replaced: 0, kept: plan.days.length - sending.length, failed: 0 };
    const saved = [];
    let signedOut = false;

    for (let i = 0; i < sending.length; i += 1) {
      const day = sending[i];
      say(`Saving ${escape(day.label)} — ${i + 1} of ${sending.length}. Please keep this page open.`);
      setProgress(i, sending.length);
      const card = list.querySelector(`[data-day="${day.month}-${day.day}"] [data-state]`);
      try {
        const answer = await sendDay(day);
        if (!answer.ok) throw new Error(answer.error || "refused");
        tally[answer.status] = (tally[answer.status] || 0) + 1;
        if (answer.status !== "kept") saved.push(day);
        if (card) {
          card.className = "pill done";
          card.textContent = answer.status === "kept" ? "Kept as is" : "Saved ✓";
        }
      } catch (error) {
        tally.failed += 1;
        if (card) {
          card.className = "pill failed";
          card.textContent = "Not saved";
        }
        if (error.message === "signed-out") {
          signedOut = true;
          tally.failed += sending.length - i - 1;
          break;
        }
      }
    }
    setProgress(1, 1);
    window.removeEventListener("beforeunload", warnBeforeLeaving);
    busy = false;

    if (signedOut) {
      say("You were signed out part-way through. Sign in again in another tab, then choose the PDF again — the days already saved will be kept.", true);
      [input, monthSelect, replaceBox].forEach((el) => { el.disabled = false; });
      return;
    }

    const span = saved.length
      ? (saved.length === 1 ? saved[0].label : `${saved[0].label} to ${saved[saved.length - 1].label}`)
      : "";
    say("Done. Taking you to the calendar…");
    try {
      const answer = await askServer(form.dataset.done, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.assign({ span, source: input.files[0] ? input.files[0].name : fileName,
          month: saved.length ? saved[0].month : 0 }, tally)),
      });
      const target = new URL(answer.redirect, window.location.href);
      if (target.pathname === window.location.pathname && target.search === window.location.search) {
        // Only the #month differs, which a browser treats as a scroll, not a
        // visit; reload so the calendar and the "filled" message appear.
        window.location.hash = target.hash;
        window.location.reload();
      } else {
        window.location.href = target.href;
      }
    } catch (error) {
      window.location.reload();
    }
  });

  input.addEventListener("change", () => {
    if (busy) return;
    readFile(input.files[0]).catch(() => {});
  });
  monthSelect.addEventListener("change", () => { if (!busy) askForPlan(); });
  replaceBox.addEventListener("change", () => { if (!busy) askForPlan(); });
});
