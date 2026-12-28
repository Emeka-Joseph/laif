/* LAIF Community — the daily devotional notification, turned on and off.

   Each [data-push] card (on the devotional page and under Today's Reading on
   the home page) shows the state of this device:
     off      "Turn on"  — asks the device's permission, then subscribes
     on       "Turn off" — it arrives as each new day opens on this device's clock
     denied   notifications are blocked for the site in the device settings
     ios      an iPhone or iPad in Safari: Apple sends notifications only to
              the installed app, so the button installs it first
   Where none of that is possible, or the server cannot send yet, the card
   stays hidden. */

(() => {
  const cards = [...document.querySelectorAll("[data-push]")];
  if (!cards.length) return;

  const ua = navigator.userAgent;
  const ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
  const standalone = window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
  const supported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  const when = cards[0].dataset.when || "12 midnight";

  // What the member last chose on this device, so a subscription the browser
  // has lost is made again, but never after they turned it off.
  const remember = (choice) => { try { localStorage.setItem("laif-push", choice); } catch (e) { /* private mode */ } };
  const chosen = () => { try { return localStorage.getItem("laif-push"); } catch (e) { return null; } };

  const set = (state, text) => cards.forEach((card) => {
    const on = card.querySelector("[data-push-on]");
    card.hidden = false;
    card.dataset.state = state;
    card.querySelector("[data-push-status]").textContent = text;
    on.hidden = !(state === "off" || state === "ios");
    on.textContent = state === "ios" ? "Install the app" : "Turn on";
    card.querySelector("[data-push-off]").hidden = state !== "on";
  });

  if (!supported) {
    if (ios && !standalone) {
      set("ios", "On iPhone and iPad, add LAIF to your Home Screen first, open it from there, then turn this on.");
      cards.forEach((card) => card.querySelector("[data-push-on]").addEventListener("click", () => {
        const install = document.querySelector("[data-install]");
        if (install) install.click();
      }));
    }
    return;
  }

  const keyBytes = (base64) => {
    const padded = (base64 + "=".repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
    return Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
  };
  const zone = () => {
    try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) { return ""; }
  };
  const post = async (url, body) => {
    const response = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    return { ...data, ok: response.ok && data.ok === true };
  };
  const save = (subscription, welcome) => post("/push/subscribe", {
    ...subscription.toJSON(),
    timezone: zone(),
    offset: -new Date().getTimezoneOffset(),   // minutes ahead of UTC
    welcome,
  });

  const OFF = `Get today's devotional as a notification every day at ${when}, as the new day opens.`;
  const ON = `On. Today's devotional arrives on this device every day at ${when}, as the new day opens.`;
  let publicKey = null;

  const sameKey = (subscription) => {
    const used = subscription.options && subscription.options.applicationServerKey;
    if (!used) return true;                // the browser does not say: assume so
    const mine = keyBytes(publicKey), theirs = new Uint8Array(used);
    return mine.length === theirs.length && mine.every((byte, i) => byte === theirs[i]);
  };
  // This device's subscription, made (or, if it belongs to an old key of the
  // site's, made again) when `create` is true.
  const subscriptionFor = async (create) => {
    const registration = await navigator.serviceWorker.ready;
    let subscription = await registration.pushManager.getSubscription();
    if (subscription && !sameKey(subscription)) {
      await subscription.unsubscribe().catch(() => {});
      subscription = null;
      create = true;
    }
    if (!subscription && create) {
      subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true, applicationServerKey: keyBytes(publicKey) });
    }
    return subscription;
  };

  const refresh = async () => {
    try {
      const response = await fetch("/push/key", { credentials: "same-origin" });
      if (!response.ok) return;            // the server cannot send yet: stay hidden
      publicKey = (await response.json()).publicKey;
    } catch (e) { return; }
    if (Notification.permission === "denied") {
      set("denied", "Notifications are blocked for this site. Allow them for LAIF in your browser or phone settings, then reload this page.");
      return;
    }
    const granted = Notification.permission === "granted";
    const subscription = granted ? await subscriptionFor(chosen() === "on").catch(() => null) : null;
    if (subscription) {
      set("on", ON);
      remember("on");
      save(subscription, false).catch(() => {});   // keeps the time zone current
    } else {
      set("off", OFF);
    }
  };

  const turnOn = async (button) => {
    button.disabled = true;
    try {
      // Asked first, straight from the tap: Safari allows it only then.
      const permission = await Notification.requestPermission();
      if (permission !== "granted") { await refresh(); return; }
      const result = await save(await subscriptionFor(true), true);
      if (!result.ok) throw new Error(result.error || "not saved");
      remember("on");
      set("on", ON + " A welcome message is on its way now.");
    } catch (e) {
      set("off", "That did not work this time. Please check your connection and try again.");
    } finally {
      button.disabled = false;
    }
  };

  const turnOff = async (button) => {
    button.disabled = true;
    remember("off");
    try {
      const registration = await navigator.serviceWorker.ready;
      const subscription = await registration.pushManager.getSubscription();
      if (subscription) {
        await post("/push/unsubscribe", { endpoint: subscription.endpoint }).catch(() => {});
        await subscription.unsubscribe().catch(() => {});
      }
      set("off", "Off. You can turn it on again any time.");
    } finally {
      button.disabled = false;
    }
  };

  cards.forEach((card) => {
    const on = card.querySelector("[data-push-on]");
    const off = card.querySelector("[data-push-off]");
    on.addEventListener("click", () => turnOn(on));
    off.addEventListener("click", () => turnOff(off));
  });
  refresh();
})();
