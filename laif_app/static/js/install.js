/* LAIF Community — "Install" button.

   Where the browser can install the site itself (Chrome, Edge, Samsung
   Internet and Opera on Android, Windows, Mac, Linux and Chromebooks), the
   button opens the browser's own install window. Where it cannot be asked to
   (iPhone and iPad, Safari on a Mac, Firefox), the button shows the two or
   three taps that do the same thing on that device. Inside the installed app
   the button is hidden. */

(() => {
  const button = document.querySelector("[data-install]");

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    });
  }

  const installed = () =>
    window.matchMedia("(display-mode: standalone)").matches ||
    window.matchMedia("(display-mode: minimal-ui)").matches ||
    window.navigator.standalone === true;

  if (!button) return;
  if (installed()) { button.hidden = true; return; }
  button.hidden = false;

  // Chrome and its relatives offer this event once the site can be installed.
  let offer = null;
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    offer = event;
  });
  window.addEventListener("appinstalled", () => {
    offer = null;
    button.hidden = true;
  });

  const ua = navigator.userAgent;
  const ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
  const android = /Android/.test(ua);
  const inAppBrowser = /FBAN|FBAV|FB_IAB|Instagram|WhatsApp|Line\/|Snapchat|TikTok/i.test(ua);
  const firefox = /Firefox|FxiOS/.test(ua);
  const samsung = /SamsungBrowser/.test(ua);
  const edge = /Edg\//.test(ua);
  const macSafari = !ios && /Macintosh/.test(ua) && /Safari\//.test(ua) && !/Chrome|Chromium|Edg|OPR|Firefox/.test(ua);

  // Apple's Share icon: a square open at the top, with an arrow rising out of it.
  const SHARE_ICON =
    '<svg class="install-glyph" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" ' +
    'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M8 10H6v11h12V10h-2"/><path d="M12 15V3"/><path d="M8 7l4-4 4 4"/></svg>';

  // The steps for this device: [heading, [step, step, ...], note]
  const steps = () => {
    if (inAppBrowser) {
      return ["Open the site in your browser first", [
        "Tap the menu (<b>⋯</b> or <b>⋮</b>) at the top of this screen.",
        "Choose <b>Open in browser</b> (Safari on iPhone, Chrome on Android).",
        "Tap <b>Install</b> again there.",
      ], "Apps such as WhatsApp, Facebook and Instagram open links in a small built-in viewer that cannot install websites."];
    }
    if (ios) {
      return ["Add LAIF to your Home Screen", [
        "Tap the <b>Share</b> button " + SHARE_ICON + " (a square with an arrow pointing up). On iPhone it is at the bottom of Safari; on iPad, at the top. On newer iPhones, tap <b>⋯</b> first.",
        "Scroll down and tap <b>Add to Home Screen</b>.",
        "Tap <b>Add</b>. The LAIF icon appears on your Home Screen.",
      ], "Apple lets only you add websites to the Home Screen, so these taps do it in place of the button."];
    }
    if (android && firefox) {
      return ["Install LAIF on this phone", [
        "Tap the menu <b>⋮</b> beside the address bar.",
        "Tap <b>Install</b> (or <b>Add to Home screen</b>).",
        "Tap <b>Add</b>.",
      ], ""];
    }
    if (android && samsung) {
      return ["Install LAIF on this phone", [
        "Tap the menu <b>☰</b> at the bottom of the screen.",
        "Tap <b>Add page to</b>, then <b>Home screen</b>.",
        "Tap <b>Add</b>.",
      ], ""];
    }
    if (android) {
      return ["Install LAIF on this phone", [
        "Tap the menu <b>⋮</b> at the top right of the browser.",
        "Tap <b>Install app</b> (or <b>Add to Home screen</b>).",
        "Tap <b>Install</b>.",
      ], "If LAIF is already installed, open it from your Home screen or app list."];
    }
    if (macSafari) {
      return ["Add LAIF to your Dock", [
        "In the menu bar, click <b>File</b>.",
        "Click <b>Add to Dock</b>, then <b>Add</b>.",
      ], "This needs macOS Sonoma or later. On older Macs, open the site in Chrome or Microsoft Edge and click Install there."];
    }
    if (firefox) {
      return ["Open the site in Chrome or Edge", [
        "Firefox on a computer cannot install websites.",
        "Open <b>laifchurchglobal.org</b> in Google Chrome or Microsoft Edge.",
        "Click <b>Install</b> there.",
      ], ""];
    }
    if (edge) {
      return ["Install LAIF on this computer", [
        "Click the menu <b>⋯</b> at the top right of Edge.",
        "Choose <b>Apps</b>, then <b>Install this site as an app</b>.",
        "Click <b>Install</b>.",
      ], "If LAIF is already installed, open it from your Start menu, desktop or Launchpad."];
    }
    return ["Install LAIF on this device", [
      "Click the install icon at the right end of the address bar, or open the browser menu <b>⋮</b>.",
      "Choose <b>Cast, save and share</b>, then <b>Install page as app</b> (in some versions simply <b>Install LAIF Community</b>).",
      "Click <b>Install</b>.",
    ], "If LAIF is already installed, open it from your Start menu, desktop, Launchpad or app list."];
  };

  let dialog = null;
  const showSteps = () => {
    const [heading, list, note] = steps();
    if (!dialog) {
      dialog = document.createElement("dialog");
      dialog.className = "install-help";
      dialog.setAttribute("aria-labelledby", "install-help-title");
      document.body.appendChild(dialog);
      dialog.addEventListener("click", (event) => {
        if (event.target === dialog || event.target.closest("[data-install-close]")) dialog.close();
      });
    }
    dialog.innerHTML =
      '<div class="install-help-card">' +
      '<img src="/static/icons/icon-192.png" alt="" width="64" height="64">' +
      '<h2 id="install-help-title">' + heading + "</h2>" +
      "<ol>" + list.map((s) => "<li>" + s + "</li>").join("") + "</ol>" +
      (note ? '<p class="install-note">' + note + "</p>" : "") +
      '<button type="button" class="btn" data-install-close>Got it</button>' +
      "</div>";
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "");
  };

  button.addEventListener("click", async () => {
    if (offer) {
      const event = offer;
      offer = null;               // the browser lets each offer be used once
      event.prompt();
      const choice = await event.userChoice.catch(() => null);
      if (choice && choice.outcome === "accepted") button.hidden = true;
      return;
    }
    showSteps();
  });
})();
