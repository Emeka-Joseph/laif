/* "View progress" on a project: pictures of the work in a window
   over the page. Swipe, press the arrows or use the arrow keys to move, and
   close to be back where you were. Without this script (or on a browser with
   no <dialog>) the button is an ordinary link to the project's own page. */
(() => {
  const view = document.getElementById("progress-view");
  if (!view || typeof view.showModal !== "function") return;

  const track = view.querySelector("[data-slides]");
  const title = view.querySelector("#progress-title");
  const count = view.querySelector("[data-slides-count]");
  const caption = view.querySelector("[data-slides-caption]");
  const steps = [...view.querySelectorAll("[data-slide]")];
  const calm = window.matchMedia("(prefers-reduced-motion: reduce)");
  let shown = 0;
  let photos = [];

  const total = () => track.children.length;
  const mark = (index) => {
    shown = index;
    caption.textContent = photos[index] ? photos[index].caption : "";
    count.textContent = total() > 1 ? `Picture ${index + 1} of ${total()}` : "";
    steps.forEach((step) => {
      const target = index + Number(step.dataset.slide);
      step.hidden = total() < 2;
      step.disabled = target < 0 || target >= total();
    });
  };
  const go = (index, behavior) => {
    const target = Math.max(0, Math.min(total() - 1, index));
    track.scrollTo({ left: target * track.clientWidth, behavior: behavior || (calm.matches ? "auto" : "smooth") });
    mark(target);
  };

  // Swiping moves the strip by itself; read back where it came to rest.
  let resting;
  track.addEventListener("scroll", () => {
    clearTimeout(resting);
    resting = setTimeout(() => {
      if (track.clientWidth) mark(Math.round(track.scrollLeft / track.clientWidth));
    }, 90);
  }, { passive: true });

  steps.forEach((step) => step.addEventListener("click", () => go(shown + Number(step.dataset.slide))));
  view.addEventListener("keydown", (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    go(shown + (e.key === "ArrowLeft" ? -1 : 1));
  });
  window.addEventListener("resize", () => { if (view.open) go(shown, "auto"); });

  document.querySelectorAll("[data-progress]").forEach((button) => {
    button.setAttribute("role", "button");
    button.setAttribute("aria-haspopup", "dialog");
    button.addEventListener("click", (e) => {
      if (e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      const name = button.dataset.title;
      title.textContent = name;
      photos = JSON.parse(button.dataset.photos);
      caption.hidden = !photos.some((photo) => photo.caption);
      track.replaceChildren(...photos.map((photo, i) => {
        const slide = document.createElement("figure");
        const img = document.createElement("img");
        // The first two at once; the rest as they are reached.
        if (i > 1) img.loading = "lazy";
        img.decoding = "async";
        img.alt = photo.caption || `${name}, picture ${i + 1} of ${photos.length}`;
        img.src = photo.src;
        slide.append(img);
        return slide;
      }));
      view.showModal();
      document.body.classList.add("donate-open");
      // Room for the longest caption from the start, so the window and its
      // arrows stay put from one picture to the next.
      caption.style.minHeight = "";
      caption.style.minHeight = `${Math.max(...photos.map((photo) => {
        caption.textContent = photo.caption;
        return caption.offsetHeight;
      }))}px`;
      go(0, "auto");
    });
    // A link opens on Enter only; a button on Space as well.
    button.addEventListener("keydown", (e) => {
      if (e.key === " ") { e.preventDefault(); button.click(); }
    });
  });

  view.querySelector("[data-progress-close]").addEventListener("click", () => view.close());
  view.addEventListener("close", () => {
    document.body.classList.remove("donate-open");
    track.replaceChildren();
  });
  view.addEventListener("click", (e) => {
    if (e.target !== view) return;
    const box = view.getBoundingClientRect();
    if (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom) view.close();
  });
})();
