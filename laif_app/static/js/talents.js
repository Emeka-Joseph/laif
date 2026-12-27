/* LAIF Community — Skills & Talents: the list narrows as you type.

   Each letter asks the server for the list again (/skills/results), a moment
   after the typing pauses; an answer overtaken by the next letter is thrown
   away. The address keeps the search, so coming back from a profile returns
   to the same results. */

(() => {
  const form = document.querySelector("[data-talent-search]");
  if (!form) return;
  const input = form.querySelector("input[type=search]");
  const results = document.getElementById("talent-results");
  let shown = new URLSearchParams(window.location.search).get("q") || "";
  let timer = null;
  let asking = null;

  form.classList.add("live");      // the Search button is only for no-JavaScript

  const load = async () => {
    clearTimeout(timer);
    const wanted = input.value.trim();
    if (asking) asking.abort();
    asking = null;
    if (wanted === shown.trim()) { results.removeAttribute("aria-busy"); return; }
    const mine = new AbortController();
    asking = mine;
    results.setAttribute("aria-busy", "true");
    const search = wanted ? `?q=${encodeURIComponent(wanted)}` : "";
    try {
      const response = await fetch(form.dataset.talentSearch + search, { signal: mine.signal });
      if (!response.ok) throw new Error(response.status);
      const html = await response.text();
      if (asking !== mine) return;
      results.innerHTML = html;
      shown = wanted;
      window.history.replaceState(null, "", window.location.pathname + search);
    } catch (e) {
      if (asking !== mine) return;
      const count = results.querySelector(".talent-count");
      if (count) count.textContent = "The search did not get through. Please check your connection and type again.";
      shown = "\u0000";            // whatever is typed next is asked again
    }
    asking = null;
    results.removeAttribute("aria-busy");
  };

  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(load, 200); });
  form.addEventListener("submit", (event) => { event.preventDefault(); load(); });
  results.addEventListener("click", (event) => {
    const choice = event.target.closest("[data-skill]");
    if (!choice || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    input.value = choice.dataset.skill;
    load();
  });
  // A browser may put back what was typed when the page is returned to.
  window.addEventListener("pageshow", load);
})();
