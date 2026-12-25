/* Listen: reads the devotional or the day's Bible reading aloud.

   Uses the voices already on the visitor's phone or computer (the browser's
   speechSynthesis), so it costs nothing, needs no account and sends nothing
   anywhere. Made for someone driving: one tap starts it, big buttons pause
   it or step back a sentence, and the screen is kept awake while it reads.

   The words come from the page's #listen-script (laif_app/listen.py): a list
   of parts, each a sentence or a verse, some naming an element on the page
   that lights up while it is read. On the devotional page the day's Bible
   reading can follow straight on. */

document.addEventListener("DOMContentLoaded", () => {
  const source = document.getElementById("listen-script");
  const bar = document.querySelector("[data-listen-bar]");
  const starters = document.querySelectorAll("[data-listen-start]");
  if (!source || !bar || !starters.length) return;

  const synth = window.speechSynthesis;
  if (!synth || typeof window.SpeechSynthesisUtterance === "undefined") {
    document.querySelectorAll("[data-listen-unsupported]").forEach((el) => { el.hidden = false; });
    return;
  }
  starters.forEach((el) => { el.hidden = false; });
  document.querySelectorAll("[data-listen-then-option]").forEach((el) => { el.hidden = false; });

  const toggle = bar.querySelector("[data-listen-toggle]");
  const label = bar.querySelector("[data-listen-label]");
  const textOut = bar.querySelector("[data-listen-text]");
  const progress = bar.querySelector("[data-listen-progress]");
  const speedButton = bar.querySelector("[data-listen-speed]");
  const voiceSelect = bar.querySelector("[data-listen-voice]");
  const thenBox = document.querySelector("[data-listen-then]");

  const script = JSON.parse(source.textContent);
  const SPEEDS = [1, 1.15, 1.3, 0.85];
  const store = {
    get(key) { try { return localStorage.getItem(key); } catch (e) { return null; } },
    set(key, value) { try { localStorage.setItem(key, value); } catch (e) { /* private mode */ } },
  };

  let rate = Number(store.get("laif-listen-rate")) || 1;
  if (!SPEEDS.includes(rate)) rate = 1;
  let voice = null;
  let chunks = [];          // { text, part, el, title }
  let partStarts = [];      // the first chunk of every part, for back and skip
  let index = 0;
  let playing = false;
  let generation = 0;       // bumps on every restart, so a cancelled sentence's events are ignored
  let held = [];            // utterances kept alive until spoken (some browsers drop them otherwise)
  let lit = null;
  let wakeLock = null;
  let thenParts = null;
  let thenTitle = "";

  /* ---------- the words ---------- */

  // Short pieces: some voices stop by themselves partway through a long one.
  const split = (text) => {
    const pieces = text.match(/[^.!?;:]+[.!?;:]+["”’)]*\s*|[^.!?;:]+$/g) || [text];
    const out = [];
    pieces.forEach((piece) => {
      let rest = piece.trim();
      while (rest.length > 190) {
        let cut = rest.lastIndexOf(", ", 190);
        if (cut < 60) cut = rest.lastIndexOf(" ", 190);
        if (cut < 60) cut = 190;
        out.push(rest.slice(0, cut + 1).trim());
        rest = rest.slice(cut + 1).trim();
      }
      if (rest) out.push(rest);
    });
    return out;
  };

  const build = () => {
    chunks = [];
    partStarts = [];
    const add = (parts, title) => {
      parts.forEach((part) => {
        partStarts.push(chunks.length);
        split(part.text).forEach((text) => chunks.push({ text, el: part.el, title }));
      });
    };
    add(script.parts, script.title);
    if (thenParts && (!thenBox || thenBox.checked)) add(thenParts, thenTitle);
  };

  if (bar.dataset.then) {
    fetch(bar.dataset.then, { credentials: "same-origin" })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (!data || !data.ok) return;
        thenParts = data.parts;
        thenTitle = data.title;
        // Already reading the devotional? Queue the reading on behind it.
        if (playing && (!thenBox || thenBox.checked)) {
          const from = chunks.length;
          build();
          speakFrom(from, true);
        }
      })
      .catch(() => {});
  }

  /* ---------- voices ---------- */

  const score = (v) => {
    let s = 0;
    if (/^en[-_](GB|NG|IE|ZA|KE|GH)/i.test(v.lang)) s += 3;
    else if (/^en[-_]US/i.test(v.lang)) s += 2;
    else if (/^en/i.test(v.lang)) s += 1;
    if (/natural|neural|online|premium|enhanced|siri/i.test(v.name)) s += 6;
    if (/google/i.test(v.name)) s += 4;
    if (v.default) s += 1;
    return s;
  };

  const loadVoices = () => {
    const english = synth.getVoices().filter((v) => /^en/i.test(v.lang));
    if (!english.length) return;
    english.sort((a, b) => score(b) - score(a));
    const saved = store.get("laif-listen-voice");
    voice = english.find((v) => v.name === saved) || english[0];
    voiceSelect.innerHTML = "";
    english.forEach((v) => {
      const option = document.createElement("option");
      option.value = v.name;
      option.textContent = v.name.replace(/^(Microsoft|Google)\s+/, "").replace(/\s*-\s*English.*$/, "") + ` (${v.lang})`;
      if (v === voice) option.selected = true;
      voiceSelect.appendChild(option);
    });
    voiceSelect.hidden = english.length < 2;
  };
  loadVoices();
  if (typeof synth.addEventListener === "function") synth.addEventListener("voiceschanged", loadVoices);
  else synth.onvoiceschanged = loadVoices;

  /* ---------- the screen stays on while it reads ---------- */

  const holdScreen = async () => {
    if (!("wakeLock" in navigator) || wakeLock) return;
    try {
      wakeLock = await navigator.wakeLock.request("screen");
      wakeLock.addEventListener("release", () => { wakeLock = null; });
    } catch (e) { wakeLock = null; }
  };
  const releaseScreen = () => { if (wakeLock) { wakeLock.release().catch(() => {}); wakeLock = null; } };
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && playing) holdScreen();
  });

  /* ---------- showing where it is ---------- */

  const light = (chunk) => {
    const el = chunk && chunk.el ? document.getElementById(chunk.el) : null;
    if (lit && lit !== el) lit.classList.remove("listening");
    lit = el;
    if (!el) return;
    el.classList.add("listening");
    const box = el.getBoundingClientRect();
    if (box.top < 90 || box.bottom > window.innerHeight - bar.offsetHeight - 20) {
      el.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  };

  const show = () => {
    const chunk = chunks[index];
    bar.classList.toggle("is-playing", playing);
    toggle.setAttribute("aria-label", playing ? "Pause" : "Play");
    label.textContent = chunk ? chunk.title : "Reading aloud";
    textOut.textContent = chunk ? chunk.text : "";
    progress.style.width = chunks.length ? `${Math.round(((index + 1) / chunks.length) * 100)}%` : "0";
    speedButton.textContent = `${rate}×`;
  };

  /* ---------- speaking ---------- */

  const speakFrom = (from, append) => {
    if (!append) {
      generation += 1;
      synth.cancel();
      held = [];
    }
    const mine = generation;
    for (let i = from; i < chunks.length; i += 1) {
      const utterance = new SpeechSynthesisUtterance(chunks[i].text);
      if (voice) { utterance.voice = voice; utterance.lang = voice.lang; } else { utterance.lang = "en-GB"; }
      utterance.rate = rate;
      utterance.onstart = () => {
        if (mine !== generation) return;
        index = i;
        light(chunks[i]);
        show();
      };
      utterance.onend = () => {
        if (mine !== generation) return;
        if (i === chunks.length - 1) finish();
      };
      utterance.onerror = (event) => {
        if (mine !== generation || event.error === "interrupted" || event.error === "canceled") return;
        if (i === chunks.length - 1) finish();
      };
      held.push(utterance);
      synth.speak(utterance);
    }
    if (synth.paused) synth.resume();
  };

  const play = (from) => {
    if (!chunks.length) build();
    index = Math.max(0, Math.min(from, chunks.length - 1));
    playing = true;
    bar.hidden = false;
    document.body.classList.add("listen-open");
    show();
    holdScreen();
    speakFrom(index);
  };

  // Pausing is a stop that remembers its place: Android's voices cannot pause.
  const pause = () => {
    playing = false;
    generation += 1;
    synth.cancel();
    releaseScreen();
    show();
  };

  const finish = () => {
    playing = false;
    releaseScreen();
    if (lit) { lit.classList.remove("listening"); lit = null; }
    label.textContent = "Finished";
    textOut.textContent = "Tap play to hear it again.";
    index = 0;
    bar.classList.remove("is-playing");
    toggle.setAttribute("aria-label", "Play");
  };

  const stop = () => {
    pause();
    if (lit) { lit.classList.remove("listening"); lit = null; }
    bar.hidden = true;
    document.body.classList.remove("listen-open");
  };

  const partOf = (i) => {
    let part = 0;
    while (part + 1 < partStarts.length && partStarts[part + 1] <= i) part += 1;
    return part;
  };

  /* ---------- buttons ---------- */

  starters.forEach((button) => button.addEventListener("click", () => {
    build();
    play(0);
  }));
  toggle.addEventListener("click", () => (playing ? pause() : play(index)));
  bar.querySelector("[data-listen-stop]").addEventListener("click", stop);
  bar.querySelector("[data-listen-prev]").addEventListener("click", () => {
    // Back to the start of this part, or the one before if it has only just begun.
    const part = partOf(index);
    const target = index > partStarts[part] ? partStarts[part] : partStarts[Math.max(0, part - 1)];
    play(target);
  });
  bar.querySelector("[data-listen-next]").addEventListener("click", () => {
    const part = partOf(index);
    if (part + 1 < partStarts.length) play(partStarts[part + 1]);
  });
  speedButton.addEventListener("click", () => {
    rate = SPEEDS[(SPEEDS.indexOf(rate) + 1) % SPEEDS.length];
    store.set("laif-listen-rate", String(rate));
    if (playing) play(index); else show();
  });
  voiceSelect.addEventListener("change", () => {
    voice = synth.getVoices().find((v) => v.name === voiceSelect.value) || voice;
    store.set("laif-listen-voice", voice ? voice.name : "");
    if (playing) play(index);
  });
  if (thenBox) thenBox.addEventListener("change", () => { if (!playing) build(); });

  // Leaving the page stops the voice; it would otherwise carry on reading.
  window.addEventListener("pagehide", () => synth.cancel());
  window.__listen = { play, pause, stop, state: () => ({ playing, index, total: chunks.length, rate, voice: voice && voice.name }) };
});
