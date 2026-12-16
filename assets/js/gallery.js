// Gallery viewer: click a thumbnail to see the full photo; arrows / swipe to browse
// within its panel, Esc or click outside to close. Without JS the links open the image.
(function () {
  const box = document.getElementById("lightbox");
  if (!box) return;
  const img = box.querySelector(".lb-img");
  const locBox = box.querySelector(".lb-location");
  const place = box.querySelector(".lb-place");
  const count = box.querySelector(".lb-count");
  let items = [], idx = 0, title = "", lastFocus = null;

  function show(i) {
    idx = (i + items.length) % items.length;
    const a = items[idx];
    img.classList.add("loading");
    img.onload = () => img.classList.remove("loading");
    img.src = a.href;
    img.alt = a.querySelector("img").alt;
    const loc = a.dataset.location || "";
    place.textContent = loc;
    locBox.hidden = !loc;
    count.textContent = `${title} · ${idx + 1} / ${items.length}`;
    // warm the cache for the neighbours
    [idx - 1, idx + 1].forEach((j) => { new Image().src = items[(j + items.length) % items.length].href; });
  }

  function open(panel, i) {
    items = Array.from(panel.querySelectorAll(".gallery-item"));
    title = panel.querySelector("h2").textContent;
    lastFocus = document.activeElement;
    box.hidden = false;
    document.body.classList.add("lb-lock");
    requestAnimationFrame(() => box.classList.add("open"));
    show(i);
    box.querySelector(".lb-close").focus();
  }

  function close() {
    box.classList.remove("open");
    document.body.classList.remove("lb-lock");
    setTimeout(() => { box.hidden = true; img.removeAttribute("src"); }, 200);
    if (lastFocus) lastFocus.focus();
  }

  document.querySelectorAll(".gallery-panel").forEach((panel) => {
    panel.querySelectorAll(".gallery-item").forEach((a, i) => {
      a.addEventListener("click", (e) => { e.preventDefault(); open(panel, i); });
    });
  });

  box.querySelector(".lb-close").addEventListener("click", close);
  box.querySelector(".lb-prev").addEventListener("click", () => show(idx - 1));
  box.querySelector(".lb-next").addEventListener("click", () => show(idx + 1));
  box.addEventListener("click", (e) => { if (e.target === box || e.target.classList.contains("lb-figure")) close(); });

  document.addEventListener("keydown", (e) => {
    if (box.hidden) return;
    if (e.key === "Escape") close();
    else if (e.key === "ArrowLeft") show(idx - 1);
    else if (e.key === "ArrowRight") show(idx + 1);
  });

  let x0 = null;
  box.addEventListener("touchstart", (e) => { x0 = e.touches[0].clientX; }, { passive: true });
  box.addEventListener("touchend", (e) => {
    if (x0 === null) return;
    const dx = e.changedTouches[0].clientX - x0;
    if (Math.abs(dx) > 40) show(idx + (dx < 0 ? 1 : -1));
    x0 = null;
  });
})();
