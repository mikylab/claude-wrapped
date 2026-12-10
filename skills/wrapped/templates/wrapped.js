// Story deck navigation: scroll-snap does the moving; this keeps progress, buttons and keys in sync.
(() => {
  const deck = document.querySelector(".deck");
  const cards = deck ? [...deck.querySelectorAll(".card")] : [];
  const [back, next] = document.querySelectorAll(".nav button");
  // every card was skipped: nothing to show or step through
  if (!cards.length) { [back, next].forEach((b) => b && (b.disabled = true)); return; }
  const bars = [...document.querySelectorAll(".progress button")];
  const count = document.querySelector(".nav output");
  const root = document.documentElement;
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  let current = 0;   // the card shown as active
  let target = 0;    // where navigation is heading; keys and buttons step from here, never from a stale reading

  const clamp = (i) => Math.max(0, Math.min(cards.length - 1, i));
  const leftFor = (i) => cards[i].offsetLeft - (deck.clientWidth - cards[i].offsetWidth) / 2;

  const setActive = (i) => {
    current = i;
    cards.forEach((c, n) => c.classList.toggle("is-active", n === i));
    bars.forEach((b, n) => {
      b.classList.toggle("done", n < i);
      b.setAttribute("aria-current", n === i ? "true" : "false");
    });
    back.disabled = i === 0;
    next.disabled = i === cards.length - 1;
    count.textContent = `${i + 1} of ${cards.length}`;
  };

  const go = (i, instant) => {
    target = clamp(i);
    setActive(target);
    // asked for less motion: jump, never glide
    deck.scrollTo({ left: leftFor(target), behavior: instant || calm.matches ? "instant" : "smooth" });
  };

  // The active card is the one nearest the centre. On a wide screen several cards are visible at once,
  // so "is it visible" is not enough.
  const nearest = () => {
    const mid = deck.scrollLeft + deck.clientWidth / 2;
    let best = 0, gap = Infinity;
    cards.forEach((c, i) => {
      const d = Math.abs(c.offsetLeft + c.offsetWidth / 2 - mid);
      if (d < gap) { gap = d; best = i; }
    });
    return best;
  };
  let settle;
  deck.addEventListener("scroll", () => {
    clearTimeout(settle);
    // once scrolling stops (a swipe, a drag, or our own move), sync to wherever the deck actually is
    settle = setTimeout(() => {
      const i = nearest();
      target = i;
      if (i !== current) setActive(i);
    }, 120);
  }, { passive: true });

  back.addEventListener("click", () => go(target - 1));
  next.addEventListener("click", () => go(target + 1));
  bars.forEach((b, i) => b.addEventListener("click", () => go(i)));
  cards.forEach((c, i) => c.addEventListener("click", (e) => {
    // a drag that selected some text is not a tap: leave the selection be
    const sel = window.getSelection ? window.getSelection() : null;
    if (sel && !sel.isCollapsed && c.contains(sel.anchorNode)) return;
    if (i !== target) return go(i);
    const r = c.getBoundingClientRect();
    go(target + (e.clientX - r.left < r.width / 3 ? -1 : 1));
  }));
  document.addEventListener("keydown", (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    // a focused field keeps all its keys; a focused button or link keeps Space (that presses it), while the
    // arrows still move the deck, so clicking Next and then using the keyboard goes on working
    const own = e.target.closest ? e.target.closest("button, a, input, textarea, select") : null;
    if (own && (e.key === " " || !own.matches("button, a"))) return;
    // Shift+Space steps back, as it scrolls back on any page
    const step = e.key === " " && e.shiftKey ? -1
      : { ArrowRight: 1, " ": 1, PageDown: 1, ArrowLeft: -1, PageUp: -1 }[e.key];
    if (step) { e.preventDefault(); if (!e.repeat) go(target + step); }
    if (e.key === "Home") { e.preventDefault(); go(0); }
    if (e.key === "End") { e.preventDefault(); go(cards.length - 1); }
  });

  // one-line names: shrink until they fit, whatever font the device has
  const fitNames = () => document.querySelectorAll(".fit").forEach((el) => {
    el.style.fontSize = el.dataset.size || (el.dataset.size = el.style.fontSize);
    for (let i = 0; i < 30 && el.scrollWidth > el.clientWidth + 1; i++) {
      el.style.fontSize = parseFloat(getComputedStyle(el).fontSize) * 0.95 + "px";
    }
  });
  // the cover and the Nerd stats card: if this device's fonts make them taller than their panel, scale their
  // contents down a step at a time until they fit, so nothing is ever cut off at the bottom (not below 60%)
  const fitCards = () => document.querySelectorAll('.card[data-card="intro"] .card-body, .card[data-card="nerd"] .card-body')
    .forEach((body) => {
      let fit = 1;
      body.style.setProperty("--fit", fit);
      while (fit > 0.6 && body.scrollHeight > body.clientHeight + 1) {
        fit = Math.round((fit - 0.02) * 100) / 100;
        body.style.setProperty("--fit", fit);
      }
    });
  const fitAll = () => { fitNames(); fitCards(); };
  // Film mode (wrapped.html?film=1): one full-bleed card, no chrome, and time set from outside.
  //   &cards=a,b   only these cards, in this order      &per=3   seconds each card is shown
  //   &t=1.5       open at this time                    &square=1  lay the card out for a square frame
  //                                                      (the persona and teammate images for posting)
  // __film(t) puts the page in its exact state at second t. Entrances are scrubbed, never played,
  // so the same t always gives the same picture: that is what the video and the card images are made from.
  const params = new URLSearchParams(location.search);
  if (params.has("film")) {
    root.classList.add("film");
    if (params.has("square")) root.classList.add("square");
    const want = (params.get("cards") || "").split(",").filter(Boolean);
    const reel = want.length ? want.map((k) => cards.find((c) => c.dataset.card === k)).filter(Boolean) : cards;
    cards.forEach((c) => { if (!reel.includes(c)) c.remove(); });
    const per = Math.max(0.1, parseFloat(params.get("per")) || 3);
    window.__film = (t) => {
      t = Math.max(0, Number(t) || 0);
      const i = Math.min(reel.length - 1, Math.floor(t / per + 1e-9));
      // by element, not position: a card listed twice must not switch itself off
      reel.forEach((c) => c.classList.toggle("is-active", c === reel[i]));
      root.style.setProperty("--film-t", (t - i * per).toFixed(4) + "s");
      return reel[i] ? reel[i].dataset.card : null;
    };
    fitAll();
    window.__film(params.get("t"));
    window.__filmReady = true;
    return;
  }

  fitAll();
  addEventListener("resize", () => { fitAll(); go(target, true); });

  // wrapped.html#5 opens on card 5 (handy for sharing one card), and changing the #number later moves there too
  const fromHash = () => clamp((parseInt(location.hash.slice(1), 10) || 1) - 1);
  go(fromHash(), true);
  addEventListener("hashchange", () => go(fromHash()));
})();
