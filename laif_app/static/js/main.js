/* LAIF Community — interface behaviour
   Everything here is progressive enhancement: with JS disabled the page
   still renders complete and readable. */

document.addEventListener("DOMContentLoaded", () => {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---- The visitor's clock ----
     The devotional and the reading open at midnight where the reader is, so
     the server is told how far this device is from UTC. On the first visit
     (or after travelling) a page showing another day is loaded once more. */
  const clock = String(-new Date().getTimezoneOffset());
  const clockSaved = () => (document.cookie.match(/(?:^|; )laif_clock=([^;]*)/) || [])[1] === clock;
  if (!clockSaved()) {
    document.cookie = `laif_clock=${clock}; path=/; max-age=31536000; SameSite=Lax`;
    const shown = document.querySelector("[data-today]");
    const now = new Date();
    const here = [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
    if (shown && shown.dataset.today !== here && clockSaved()) window.location.reload();
  }

  /* ---- Sticky nav state ---- */
  const nav = document.querySelector(".nav");
  if (nav) {
    const onScroll = () => nav.classList.toggle("scrolled", window.scrollY > 12);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  /* ---- Mobile menu ---- */
  const menu = document.querySelector(".menu");
  const links = document.querySelector(".nav-links");
  if (menu && links) {
    menu.setAttribute("aria-label", "Toggle navigation");
    menu.setAttribute("aria-expanded", "false");
    const setOpen = (open) => {
      links.classList.toggle("mobile-open", open);
      menu.textContent = open ? "✕" : "☰";
      menu.setAttribute("aria-expanded", String(open));
    };
    menu.addEventListener("click", () => setOpen(!links.classList.contains("mobile-open")));
    links.querySelectorAll("a").forEach((a) => a.addEventListener("click", () => setOpen(false)));
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") setOpen(false);
    });
  }

  /* ---- Crossfading carousels ----
     The home page has two: the opening pictures and "Life at LAIF". Each
     [data-carousel] runs on its own clock with its own dots, which are
     either inside it or named by data-dots. */
  document.querySelectorAll("[data-carousel]").forEach((carousel) => {
    const slides = [...carousel.querySelectorAll(".slide")];
    if (slides.length < 2) return;

    const dotHost = carousel.dataset.dots
      ? document.getElementById(carousel.dataset.dots)
      : carousel.querySelector(".dots");
    const dots = dotHost ? [...dotHost.querySelectorAll(".dot")] : [];
    const interval = parseInt(carousel.dataset.interval, 10) || 5200;
    let index = Math.max(0, slides.findIndex((slide) => slide.classList.contains("active")));
    let timer;

    const show = (next) => {
      slides[index].classList.remove("active");
      if (dots[index]) dots[index].classList.remove("active");
      index = (next + slides.length) % slides.length;
      slides[index].classList.add("active");
      if (dots[index]) dots[index].classList.add("active");
    };

    const stop = () => clearInterval(timer);
    const start = () => {
      if (reduceMotion) return;
      stop();
      timer = setInterval(() => show(index + 1), interval);
    };

    dots.forEach((dot, i) => {
      dot.style.cursor = "pointer";
      dot.setAttribute("role", "button");
      dot.setAttribute("tabindex", "0");
      dot.setAttribute("aria-label", `Show photo ${i + 1}`);
      const go = () => {
        show(i);
        start();
      };
      dot.addEventListener("click", go);
      dot.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          go();
        }
      });
    });

    carousel.addEventListener("mouseenter", stop);
    carousel.addEventListener("mouseleave", start);

    // A swipe moves one picture along, as a thumb expects.
    let touchX = null;
    carousel.addEventListener("touchstart", (e) => { touchX = e.touches[0].clientX; }, { passive: true });
    carousel.addEventListener("touchend", (e) => {
      if (touchX === null) return;
      const moved = e.changedTouches[0].clientX - touchX;
      touchX = null;
      if (Math.abs(moved) < 40) return;
      show(index + (moved < 0 ? 1 : -1));
      start();
    }, { passive: true });

    // No point turning pictures over in a tab nobody is looking at.
    document.addEventListener("visibilitychange", () => (document.hidden ? stop() : start()));
    start();
  });

  /* ---- Scroll reveal ----
     Classes are added by JS so that content is never hidden when JS or
     IntersectionObserver is unavailable. */
  if (!reduceMotion && "IntersectionObserver" in window) {
    const targets = document.querySelectorAll(
      ".section-head, .card, .post-card, .photo-stack, .slider, .split > div, .hero-strip .cell, .live-box, .form-wrap, .table, .notice"
    );
    if (targets.length) {
      const observer = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            entry.target.classList.add("in");
            observer.unobserve(entry.target);
          });
        },
        { rootMargin: "0px 0px -8% 0px", threshold: 0.06 }
      );

      targets.forEach((el, i) => {
        el.classList.add("reveal");
        // Stagger siblings slightly for a softer cascade.
        const delay = Math.min(i % 4, 3) * 70;
        if (delay) el.style.transitionDelay = `${delay}ms`;
        observer.observe(el);
      });
    }
  }

  /* ---- Profile picture preview ----
     Shows the chosen file straight away so the member can see what they
     picked before committing to the passcode step. */
  document.querySelectorAll('input[type="file"][data-preview]').forEach((input) => {
    const target = document.getElementById(input.dataset.preview);
    if (!target) return;
    input.addEventListener("change", () => {
      const file = input.files && input.files[0];
      if (!file || !file.type.startsWith("image/")) return;
      target.src = URL.createObjectURL(file);
      target.hidden = false;
      // On the site-pictures screen, flag the tile as changed but unsaved.
      if (input.hasAttribute("data-mark-changed")) {
        const tile = input.closest(".admin-photo");
        if (tile) tile.classList.add("changed");
      }
      const initials = document.getElementById("avatar-initials");
      if (initials) initials.hidden = true;
    });
  });

  /* ---- Repeatable field rows ----
     A piece of work can point at several websites or social media handles,
     so the link row clones itself on demand. The button is hidden in the
     markup and revealed here: with JS off the single row still submits. */
  document.querySelectorAll("[data-repeat]").forEach((group) => {
    const add = group.querySelector("[data-repeat-add]");
    const first = group.querySelector(".repeat-row");
    if (!add || !first) return;

    const limit = parseInt(group.dataset.repeat, 10) || 1;
    if (limit < 2) return;
    add.hidden = false;

    const clear = (row) => {
      row.querySelectorAll("input, textarea").forEach((input) => {
        input.value = "";
        input.removeAttribute("required");
      });
      row.querySelectorAll("select").forEach((select) => { select.selectedIndex = 0; });
    };

    add.addEventListener("click", () => {
      const rows = group.querySelectorAll(".repeat-row");
      if (rows.length >= limit) return;
      const row = first.cloneNode(true);
      clear(row);
      rows[rows.length - 1].after(row);
      if (rows.length + 1 >= limit) add.hidden = true;
      const focusTarget = row.querySelector("input");
      if (focusTarget) focusTarget.focus();
    });

    // A row's own remove button takes it out; the last row is emptied
    // instead, so there is always one to type into. With JS off the
    // buttons stay hidden and an emptied row is simply ignored on save.
    group.querySelectorAll("[data-repeat-remove]").forEach((button) => { button.hidden = false; });
    group.addEventListener("click", (event) => {
      const button = event.target.closest("[data-repeat-remove]");
      if (!button) return;
      const row = button.closest(".repeat-row");
      if (group.querySelectorAll(".repeat-row").length > 1) row.remove();
      else clear(row);
      add.hidden = false;
    });
  });

  /* ---- Portfolio lightbox ----
     Any [data-lightbox] grid becomes browsable: click a tile to open it
     full size, arrow keys or the chevrons to move, Escape or a click on the
     backdrop to close again. Built on demand so pages without a gallery
     carry no extra markup. */
  const galleries = [...document.querySelectorAll("[data-lightbox]")];
  if (galleries.length) {
    const tiles = [];
    galleries.forEach((gallery) => {
      gallery.querySelectorAll(".tile-open").forEach((button) => tiles.push(button));
    });

    if (tiles.length) {
      const box = document.createElement("div");
      box.className = "lightbox";
      box.setAttribute("role", "dialog");
      box.setAttribute("aria-modal", "true");
      box.setAttribute("aria-label", "Portfolio viewer");
      box.innerHTML =
        '<div class="lightbox-stage">' +
        '<button class="lightbox-close" type="button" aria-label="Close">&times;</button>' +
        '<button class="lightbox-prev" type="button" aria-label="Previous">&#8249;</button>' +
        '<button class="lightbox-next" type="button" aria-label="Next">&#8250;</button>' +
        '<div class="lightbox-media"></div>' +
        '<div class="lightbox-copy"></div>' +
        '<div class="lightbox-count"></div>' +
        "</div>";
      document.body.appendChild(box);

      const media = box.querySelector(".lightbox-media");
      const copy = box.querySelector(".lightbox-copy");
      const count = box.querySelector(".lightbox-count");
      const prevBtn = box.querySelector(".lightbox-prev");
      const nextBtn = box.querySelector(".lightbox-next");
      const single = tiles.length < 2;
      prevBtn.hidden = single;
      nextBtn.hidden = single;

      let index = 0;
      let opener = null;

      const render = (i) => {
        index = (i + tiles.length) % tiles.length;
        const tile = tiles[index];
        const { kind, src, title, caption } = tile.dataset;

        // Replacing the node stops a video that was already playing.
        media.innerHTML = "";
        if (kind === "video") {
          const video = document.createElement("video");
          video.src = src;
          video.controls = true;
          video.autoplay = true;
          video.playsInline = true;
          media.appendChild(video);
        } else {
          const img = document.createElement("img");
          img.src = src;
          img.alt = title || "Portfolio item";
          // Clicking the enlarged photo shrinks it back. Videos are left
          // alone so a click reaches their own play/pause controls.
          img.addEventListener("click", () => close());
          media.appendChild(img);
        }

        copy.innerHTML = "";
        if (title) {
          const strong = document.createElement("strong");
          strong.textContent = title;
          copy.appendChild(strong);
        }
        if (caption) {
          const span = document.createElement("span");
          span.textContent = caption;
          copy.appendChild(span);
        }
        count.textContent = single ? "" : `${index + 1} / ${tiles.length}`;
      };

      const open = (i, source) => {
        opener = source || null;
        render(i);
        box.classList.add("open");
        document.body.classList.add("lightbox-open");
        box.querySelector(".lightbox-close").focus();
      };

      const close = () => {
        box.classList.remove("open");
        document.body.classList.remove("lightbox-open");
        media.innerHTML = "";
        if (opener) opener.focus();
      };

      tiles.forEach((tile, i) => tile.addEventListener("click", () => open(i, tile)));
      box.querySelector(".lightbox-close").addEventListener("click", close);
      prevBtn.addEventListener("click", () => render(index - 1));
      nextBtn.addEventListener("click", () => render(index + 1));

      // A click on the backdrop closes; one on the artwork itself does not.
      box.addEventListener("click", (e) => {
        if (e.target === box) close();
      });

      document.addEventListener("keydown", (e) => {
        if (!box.classList.contains("open")) return;
        if (e.key === "Escape") close();
        if (single) return;
        if (e.key === "ArrowLeft") render(index - 1);
        if (e.key === "ArrowRight") render(index + 1);
      });
    }
  }
  /* ---- Donate dialog ----
     Any [data-donate] button opens it. The giver fills in the small form,
     which is sent without leaving the page, and then sees the account for the
     currency they chose. Giving quietly skips the form: they pick a currency
     instead, or go straight to the accounts when there is only one. */
  const donate = document.getElementById("donate");
  if (donate) {
    const steps = [...donate.querySelectorAll("[data-donate-step]")];
    const choices = donate.querySelectorAll("[data-currency]");
    const single = choices.length === 1;
    const donor = donate.querySelector("[data-donor-form]");
    const problem = donate.querySelector("[data-donor-problem]");
    const thanks = donate.querySelector("[data-donate-thanks]");

    const show = (name) => {
      steps.forEach((step) => { step.hidden = step.dataset.donateStep !== name; });
      const current = steps.find((step) => !step.hidden);
      // The form's only button is at its foot, so nothing there is focused.
      const target = name !== "tell" && current && current.querySelector("button");
      if (target) target.focus();
      donate.scrollTop = 0;
    };
    const accounts = () => show(single ? choices[0].dataset.currency : "pick");

    donate.querySelector("[data-donate-quiet]").addEventListener("click", accounts);
    donor.addEventListener("submit", async (e) => {
      e.preventDefault();
      const button = donor.querySelector('[type="submit"]');
      if (button.disabled) return;
      button.disabled = true;
      problem.hidden = true;
      let answer = null;
      try {
        const reply = await fetch(donor.getAttribute("action"), {
          method: "POST", body: new FormData(donor), headers: { "X-Requested-With": "fetch" },
        });
        answer = await reply.json();
      } catch (_) { /* no connection, or not the answer expected */ }
      button.disabled = false;
      if (!answer || answer.error) {
        problem.textContent = answer ? answer.error
          : "This could not be sent. Please check your connection and try again, or go straight to the account details below.";
        problem.hidden = false;
        const field = answer && donor.elements[answer.field];
        if (field && field.focus) field.focus();
        else problem.scrollIntoView({ block: "nearest" });
        return;
      }
      donor.reset();
      thanks.textContent = answer.thanks;
      thanks.hidden = false;
      show(steps.some((step) => step.dataset.donateStep === answer.show) ? answer.show : "done");
    });

    donate.querySelectorAll("[data-donate-back]").forEach((btn) => {
      if (single) btn.hidden = true;
      btn.addEventListener("click", () => show("pick"));
    });
    choices.forEach((btn) => btn.addEventListener("click", () => show(btn.dataset.currency)));

    const open = () => {
      thanks.hidden = true;
      problem.hidden = true;
      show("tell");
      if (typeof donate.showModal === "function") donate.showModal();
      else donate.setAttribute("open", "");
      document.body.classList.add("donate-open");
    };
    const close = () => {
      if (typeof donate.close === "function") donate.close();
      else donate.removeAttribute("open");
    };

    document.querySelectorAll("[data-donate]").forEach((btn) => btn.addEventListener("click", open));
    donate.querySelectorAll("[data-donate-close]").forEach((btn) => btn.addEventListener("click", close));
    donate.addEventListener("close", () => document.body.classList.remove("donate-open"));
    // A click on the backdrop lands on the dialog element itself — but so
    // does one on its padding, so only close when it is outside the box.
    donate.addEventListener("click", (e) => {
      if (e.target !== donate) return;
      const box = donate.getBoundingClientRect();
      const outside = e.clientX < box.left || e.clientX > box.right ||
                      e.clientY < box.top || e.clientY > box.bottom;
      if (outside) close();
    });
  }

  /* ---- Chosen files ----
     A multi-file input only says "12 files". Listing the names lets the
     admin see what is about to go up before pressing the button. */
  document.querySelectorAll('input[type="file"][data-file-list]').forEach((input) => {
    const list = document.getElementById(input.dataset.fileList);
    if (!list) return;
    const size = (bytes) => (bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)}MB` : `${Math.max(1, Math.round(bytes / 1024))}KB`);
    input.addEventListener("change", () => {
      const files = [...(input.files || [])];
      list.innerHTML = "";
      list.hidden = files.length === 0;
      files.slice(0, 12).forEach((file) => {
        const item = document.createElement("li");
        item.textContent = `${file.name} · ${size(file.size)}`;
        list.appendChild(item);
      });
      if (files.length > 12) {
        const more = document.createElement("li");
        more.className = "more";
        more.textContent = `+ ${files.length - 12} more`;
        list.appendChild(more);
      }
    });
  });

  /* ---- Copy to clipboard ---- */
  document.querySelectorAll("[data-copy-text]").forEach((btn) => {
    const label = btn.textContent;
    btn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(btn.dataset.copyText);
      } catch (err) {
        return; // No clipboard access: the text is on the page to select by hand.
      }
      btn.textContent = "Copied";
      btn.classList.add("done");
      setTimeout(() => { btn.textContent = label; btn.classList.remove("done"); }, 1800);
    });
  });

  /* ---- A select that takes you somewhere ---- */
  document.querySelectorAll("select[data-go]").forEach((select) => {
    select.addEventListener("change", () => {
      if (select.value) window.location.href = select.value;
    });
  });

  /* ---- Bible reading plan: ticking days off ----
     Two ways of remembering. Someone who has joined the plan (or is signed
     in as a member) has each tick sent to the server, so it is there on
     every device they use. Anyone else has their ticks kept in this
     browser's own storage. Each plan has its own record, so next year's
     plan starts clean. */
  const plan = document.querySelector("[data-plan]");
  if (plan) {
    const key = `laif-bible-plan-${plan.dataset.planId}`;
    const total = parseInt(plan.dataset.planTotal, 10) || 365;
    const synced = plan.hasAttribute("data-plan-synced");

    const stored = () => {
      try {
        return new Set(JSON.parse(localStorage.getItem(key) || "[]"));
      } catch (err) {
        return new Set();
      }
    };

    let read = stored();
    if (synced) {
      try {
        read = new Set(JSON.parse(plan.dataset.planRead || "[]"));
      } catch (err) {
        read = new Set();
      }
    }

    const boxes = [...plan.querySelectorAll("[data-plan-day]")];
    const count = plan.querySelector("[data-plan-count]");
    const bar = plan.querySelector("[data-plan-bar]");
    const status = plan.querySelector("[data-plan-status]");

    const paint = () => {
      boxes.forEach((box) => {
        const done = read.has(box.dataset.planDay);
        box.checked = done;
        const row = box.closest(".plan-row");
        if (row) row.classList.toggle("read", done);
      });
      if (count) count.textContent = read.size;
      if (bar) bar.style.width = `${Math.min(100, (read.size / total) * 100)}%`;
    };

    let statusTimer;
    const say = (text, bad) => {
      if (!status) return;
      status.textContent = text;
      status.classList.toggle("bad", Boolean(bad));
      clearTimeout(statusTimer);
      if (!bad) statusTimer = setTimeout(() => { status.textContent = ""; }, 2600);
    };

    const send = (days, isRead) =>
      fetch(plan.dataset.planTick, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ days, read: isRead }),
      }).then((response) => {
        if (!response.ok) throw new Error(String(response.status));
        return response.json();
      });

    // Ticks made on this device before joining are carried into the record,
    // then the local copy is cleared so there is one source of truth.
    if (synced) {
      const earlier = [...stored()].filter((day) => !read.has(day));
      const forget = () => {
        try {
          localStorage.removeItem(key);
        } catch (err) {
          /* nothing to clear */
        }
      };
      if (earlier.length) {
        earlier.forEach((day) => read.add(day));
        send(earlier, true)
          .then((data) => {
            read = new Set(data.read);
            forget();
            paint();
          })
          .catch(() => { /* kept locally; tried again on the next visit */ });
      } else {
        forget();
      }
    }

    boxes.forEach((box) => {
      box.addEventListener("change", () => {
        const day = box.dataset.planDay;
        const nowRead = box.checked;
        if (nowRead) read.add(day);
        else read.delete(day);
        paint();

        if (!synced) {
          try {
            localStorage.setItem(key, JSON.stringify([...read]));
          } catch (err) {
            /* Private browsing: the ticks last until the page is closed. */
          }
          return;
        }

        send([day], nowRead)
          .then((data) => {
            read = new Set(data.read);
            paint();
            say(nowRead ? "Saved to your record." : "Removed from your record.");
          })
          .catch(() => {
            // Put the box back as it was: better than showing a tick that
            // has not actually been recorded.
            if (nowRead) read.delete(day);
            else read.add(day);
            paint();
            say("That could not be saved. Check your connection and try again.", true);
          });
      });
    });
    paint();
  }

  /* ---- Chapters in a reading ----
     The row of chapter buttons stays pinned under the menu (that part is
     CSS). This lights up the chapter being read and keeps its button in
     view when the row is wider than a phone. */
  const chapterBar = document.querySelector("[data-chapter-bar]");
  if (chapterBar) {
    const links = [...chapterBar.querySelectorAll("[data-chapter]")];
    const chapters = links
      .map((link) => document.getElementById(link.dataset.chapter))
      .filter(Boolean);
    let lit = null;

    const light = (id) => {
      if (id === lit) return;
      lit = id;
      let current = null;
      links.forEach((link) => {
        const on = link.dataset.chapter === id;
        link.classList.toggle("on", on);
        if (on) {
          link.setAttribute("aria-current", "true");
          current = link;
        } else {
          link.removeAttribute("aria-current");
        }
      });
      if (!current) return;
      const left = current.offsetLeft - (chapterBar.clientWidth - current.offsetWidth) / 2;
      chapterBar.scrollTo({ left: Math.max(0, left), behavior: reduceMotion ? "auto" : "smooth" });
    };

    // The chapter being read is the last one whose start has passed up
    // under the pinned row.
    const update = () => {
      const line = chapterBar.getBoundingClientRect().bottom + 28;
      let current = chapters[0];
      chapters.forEach((chapter) => {
        if (chapter.getBoundingClientRect().top <= line) current = chapter;
      });
      if (current) light(current.id);
    };

    // Run straight from the scroll event: it is a handful of measurements,
    // and browsers already deliver scroll events once per frame.
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("resize", update);
    update();
  }
});

/* ---- Show / hide password ----
   Every password box gets an eye button: tap to see what was typed, tap
   again to hide it. Added here rather than in each form, so sign-in,
   sign-up, password reset and the admin's own pages all have it. */
(() => {
  const EYE = '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  const EYE_OFF = '<svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10.6 5.1A10.8 10.8 0 0 1 12 5c6.4 0 10 7 10 7a17.6 17.6 0 0 1-2.8 3.8"/><path d="M6.6 6.6A17.3 17.3 0 0 0 2 12s3.6 7 10 7a10.4 10.4 0 0 0 5.4-1.6"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/><path d="M3 3l18 18"/></svg>';
  document.querySelectorAll('input[type="password"]').forEach((input) => {
    const wrap = document.createElement("span");
    wrap.className = "password-field";
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "password-toggle";
    const show = (visible) => {
      input.type = visible ? "text" : "password";
      toggle.innerHTML = visible ? EYE_OFF : EYE;
      toggle.setAttribute("aria-label", visible ? "Hide password" : "Show password");
      toggle.setAttribute("aria-pressed", String(visible));
    };
    show(false);
    toggle.addEventListener("click", () => {
      show(input.type === "password");
      input.focus();
    });
    wrap.appendChild(toggle);
    // Never leave a password showing when the form is sent.
    if (input.form) input.form.addEventListener("submit", () => show(false));
  });
})();
