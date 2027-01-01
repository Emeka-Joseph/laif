/* LAIF Community — sharing the devotional or the Bible reading on Instagram
   and TikTok.

   Neither lets a website post a link: both want a picture. So the day's page
   (or, for a day written out in text, a card drawn here) is made into
   a picture that fits both. On a phone it goes to the phone's own share menu,
   where Instagram and TikTok are; on a computer a box offers the picture to
   save, the words to copy and the site to open. */

(() => {
  const row = document.querySelector("[data-share-row]");
  const box = document.getElementById("share-box");
  if (!row || !box) return;
  const { words, link, title, scripture, body, when, picture, kind, file: name } = row.dataset;
  const note = document.querySelector("[data-share-note]");
  const caption = `${words}\n${link}`;
  const fileName = `laif-${name}-${when.toLowerCase().replace(/[^a-z0-9]+/g, "-")}.jpg`;

  const loadImage = (src) => new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = reject;
    image.src = src;
  });
  const canvasOf = (width, height, colour) => {
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const pen = canvas.getContext("2d");
    pen.fillStyle = colour;
    pen.fillRect(0, 0, width, height);
    return [canvas, pen];
  };

  // The whole page inside a 4:5 frame, the tallest Instagram shows uncut.
  const pagePicture = async () => {
    const page = await loadImage(picture);
    const height = Math.round(Math.min(1800, Math.max(1350, page.naturalHeight)));
    const width = Math.round(height * 0.8);
    const [canvas, pen] = canvasOf(width, height, "#f3ecdf");
    const scale = Math.min(width / page.naturalWidth, height / page.naturalHeight);
    const w = page.naturalWidth * scale, h = page.naturalHeight * scale;
    pen.imageSmoothingQuality = "high";
    pen.drawImage(page, (width - w) / 2, (height - h) / 2, w, h);
    return canvas;
  };

  // A devotional without a picture: its title, scripture and opening words.
  const cardPicture = async () => {
    const [canvas, pen] = canvasOf(1080, 1350, "#10304f");
    if (document.fonts) {
      await Promise.all(['600 80px "Fraunces"', 'italic 400 40px "Fraunces"', '400 34px "Inter"', '600 28px "Inter"']
        .map((font) => document.fonts.load(font).catch(() => {})));
    }
    const lines = (text, width) => {
      const out = [];
      let line = "";
      text.split(/\s+/).filter(Boolean).forEach((word) => {
        if (line && pen.measureText(`${line} ${word}`).width > width) { out.push(line); line = word; }
        else line = line ? `${line} ${word}` : word;
      });
      return line ? [...out, line] : out;
    };
    const write = (text, font, colour, y, step, most) => {
      pen.font = font;
      pen.fillStyle = colour;
      const all = lines(text, 900);
      all.slice(0, most).forEach((line, i) => {
        pen.fillText(i === most - 1 && all.length > most ? `${line.replace(/[\s.,;:…]+$/, "")}…` : line, 90, y);
        y += step;
      });
      return y;
    };
    pen.fillStyle = "#a81f2d";
    pen.fillRect(0, 0, 1080, 18);
    try {
      const crest = await loadImage("/images/laif_logo.jpeg");
      pen.save();
      pen.beginPath();
      pen.arc(150, 170, 60, 0, Math.PI * 2);
      pen.clip();
      pen.drawImage(crest, 90, 110, 120, 120);
      pen.restore();
    } catch (e) { /* the card is complete without the crest */ }
    pen.font = '600 28px "Inter", sans-serif';
    pen.fillStyle = "#fff";
    pen.fillText("LAIF COMMUNITY", 236, 180);
    let y = write(`${kind.toUpperCase()} · ${when.toUpperCase()}`, '600 28px "Inter", sans-serif', "#f0c3c8", 370, 40, 1) + 66;
    y = write(title, '600 80px "Fraunces", Georgia, serif', "#fff", y, 92, 4) + 6;
    if (scripture) y = write(scripture, 'italic 400 40px "Fraunces", Georgia, serif', "#f4d9a8", y, 54, 2) + 26;
    write(body, '400 34px "Inter", sans-serif', "#d5e0eb", y + 10, 54, Math.max(1, Math.floor((1180 - y) / 54)));
    pen.font = '600 30px "Inter", sans-serif';
    pen.fillStyle = "#fff";
    pen.fillText(window.location.host, 90, 1270);
    return canvas;
  };

  let making = null;
  const makeFile = () => {
    if (!making) {
      making = (picture ? pagePicture().catch(cardPicture) : cardPicture())
        .then((canvas) => new Promise((resolve, reject) => canvas.toBlob(
          (blob) => (blob ? resolve(new File([blob], fileName, { type: "image/jpeg" })) : reject(new Error("no picture"))),
          "image/jpeg", 0.92)));
      making.then((file) => { made = file; }, () => { making = null; });
    }
    return making;
  };
  let made = null;

  const say = (text) => { note.textContent = text; note.hidden = !text; };
  const copy = () => (navigator.clipboard ? navigator.clipboard.writeText(caption).then(() => true, () => false) : Promise.resolve(false));

  const openBox = async (button) => {
    const name = button.dataset.shareTo;
    const save = box.querySelector("[data-share-save]");
    const preview = box.querySelector("[data-share-preview]");
    box.querySelectorAll("[data-share-name]").forEach((spot) => { spot.textContent = name; });
    box.querySelector("[data-share-open]").href = button.dataset.open;
    if (typeof box.showModal === "function") box.showModal();
    else box.setAttribute("open", "");
    try {
      const file = await makeFile();
      if (!save.href) {
        save.href = URL.createObjectURL(file);
        save.download = fileName;
        preview.src = save.href;
        preview.hidden = false;
      }
    } catch (e) {
      say("The picture could not be made just now. Please try again.");
      if (box.open) closeBox();
    }
  };
  const closeBox = () => (typeof box.close === "function" ? box.close() : box.removeAttribute("open"));

  // A phone or tablet whose share menu takes pictures.
  const handsOver = (file) => window.matchMedia("(pointer: coarse)").matches &&
    navigator.canShare && navigator.canShare({ files: [file] });

  row.querySelectorAll("[data-share-to]").forEach((button) => {
    button.hidden = false;
    button.addEventListener("click", async () => {
      say("");
      // The share menu opens only straight from the tap, so the picture was
      // made beforehand (below); if it is not ready yet, the box waits for it.
      if (!made || !handsOver(made)) { openBox(button); return; }
      const copied = copy();
      const sharing = navigator.share({ files: [made] });
      copied.then((done) => say(`Choose ${button.dataset.shareTo} in the menu.${done ? " The words are copied, ready to paste under the picture." : ""}`));
      try {
        await sharing;
      } catch (e) {
        if (e.name === "AbortError") say("");       // they closed the menu
        else openBox(button);
      }
    });
  });

  box.querySelector("[data-share-close]").addEventListener("click", closeBox);
  box.addEventListener("click", (event) => { if (event.target === box) closeBox(); });
  const copyButton = box.querySelector("[data-share-copy]");
  copyButton.addEventListener("click", async () => {
    copyButton.textContent = (await copy()) ? "Copied" : "Copying is blocked in this browser";
    setTimeout(() => { copyButton.textContent = "Copy the words"; }, 2200);
  });

  // Ready the picture as the row comes near, so a tap has it at once.
  if ("IntersectionObserver" in window) {
    const watch = new IntersectionObserver((seen) => {
      if (seen.some((entry) => entry.isIntersecting)) { watch.disconnect(); makeFile().catch(() => {}); }
    }, { rootMargin: "600px" });
    watch.observe(row);
  }
})();
