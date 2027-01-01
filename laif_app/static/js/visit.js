/* LAIF Community — counting visits, for the admin's Visitors page.

   Tells the site which page was opened and where the visitor came from
   (laif_app/user/visits.py says what is kept, and what is not). It is not on
   the page for an administrator. Nothing waits for it and nothing shows. */

(() => {
  // ?via= marks a link as sent by WhatsApp or the daily notification. It comes
  // off the address, so it is not copied along when the page is shared again.
  const here = new URL(window.location.href);
  const via = here.searchParams.get("via") || "";
  if (via) {
    here.searchParams.delete("via");
    window.history.replaceState(window.history.state, "", here.pathname + here.search + here.hash);
  }

  const send = () => {
    // A page refreshed at once is still one page opened.
    try {
      const [page, at] = (sessionStorage.getItem("laif_visit") || "").split("|");
      if (page === here.pathname && Date.now() - at < 30000) return;
      sessionStorage.setItem("laif_visit", `${here.pathname}|${Date.now()}`);
    } catch (e) { /* storage is blocked: count it */ }
    let zone = "";
    try { zone = Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch (e) { /* not known */ }
    fetch("/visit", {
      method: "POST",
      keepalive: true,
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        path: here.pathname,
        referrer: document.referrer,
        via,
        zone,
        app: window.matchMedia("(display-mode: standalone)").matches || navigator.standalone === true,
        touch: navigator.maxTouchPoints > 1,
      }),
    }).catch(() => {});
  };

  // A page the browser readies in advance counts once it is really looked at.
  if (document.prerendering) document.addEventListener("prerenderingchange", send, { once: true });
  else send();
})();
