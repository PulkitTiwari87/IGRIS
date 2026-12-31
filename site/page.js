// Both pages: the result squares, the pixel artwork and the chapter list. Front page only: the "How IGRIS works" panel and the closing picture.
(() => {
  "use strict";
  const $ = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const random = seed => () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

  const bar = $("#bar"), scrolled = () => bar.classList.toggle("solid", scrollY > 40);
  addEventListener("scroll", scrolled, { passive: true }); scrolled();
  $("#again")?.addEventListener("click", () => $("#drop").click());

  for (const row of all(".cells")) for (let n = 0; n < +row.dataset.of; n++) row.append(Object.assign(document.createElement("i"), { className: n < +row.dataset.hit ? "hit" : "" }));

  // ---- pixel edges between the sections, and dithered clouds ----
  const edge = svg => {
    const w = svg.clientWidth, h = svg.clientHeight, down = svg.classList.contains("down"), px = 8, r = random(+svg.dataset.seed), rows = h / px;
    let d = "", level = rows / 2;
    for (let x = 0; x < w; x += px * 2) {
      level = Math.max(1, Math.min(rows - 2, level + Math.round((r() - .5) * 3)));
      d += `M${x} ${down ? 0 : h - level * px}h${px * 2}v${level * px}h-${px * 2}z`;
      if (r() < .3) { const gap = (level + 1) * px; d += `M${x} ${down ? gap : h - gap - px}h${px}v${px}h-${px}z`; }
    }
    svg.innerHTML = `<path d="${d}"/>`;
  };
  const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
  const clouds = canvas => {
    const px = 5, w = canvas.width = Math.ceil(canvas.clientWidth / px), h = canvas.height = Math.ceil(canvas.clientHeight / px), r = random(+canvas.dataset.seed);
    const grid = Float32Array.from({ length: 4096 }, r), at = (x, y) => grid[(y & 63) * 64 + (x & 63)], ease = k => k * k * (3 - 2 * k);
    const noise = (x, y) => { const i = Math.floor(x), j = Math.floor(y), a = ease(x - i), b = ease(y - j); return (at(i, j) * (1 - a) + at(i + 1, j) * a) * (1 - b) + (at(i, j + 1) * (1 - a) + at(i + 1, j + 1) * a) * b; };
    const c = canvas.getContext("2d"), image = c.createImageData(w, h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const v = noise(x / 52, y / 20) * .6 + noise(x / 20 + 9, y / 9) * .3 + noise(x / 7, y / 4) * .1;
      if ((v - .56) * 4 > (BAYER[(y & 3) * 4 + (x & 3)] + .5) / 16) image.data.set([191, 219, 254, 62], (y * w + x) * 4);
    }
    c.putImageData(image, 0, 0);
  };

  // The closing picture: a decoy key inside a closed ring of blocks
  const seal = $("#seal"), KEY = ["01110", "01010", "01110", "00100", "00100", "00110", "00100", "00110"];
  const drawSeal = done => {
    const n = 21, s = Math.floor(seal.clientWidth * Math.min(2, devicePixelRatio || 1) / n), c = seal.getContext("2d"); seal.width = seal.height = n * s;
    const block = (x, y, color) => { c.fillStyle = color; c.fillRect(x * s, y * s, s - Math.max(1, s * .1), s - Math.max(1, s * .1)); };
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
      const e = Math.min(x, y, n - 1 - x, n - 1 - y), corner = Math.min(n - 1 - x + y, x + n - 1 - y); if (corner < 4) continue;
      const turn = (Math.atan2(y - 10, x - 10) / Math.PI / 2 + 1.25) % 1; if (turn > done) continue;
      if (e < 3 || corner < 7) block(x, y, e === 0 || corner === 4 ? "#F8FAFC" : e === 1 ? "#BFDBFE" : "#7DB4FB"); else block(x, y, "#05070D");
    }
    KEY.forEach((row, y) => [...row].forEach((on, x) => on === "1" && block(x + 8, y + 6, "#FBBF24")));
  };
  const art = () => { all(".edge").forEach(edge); all(".clouds").forEach(clouds); if (seal) drawSeal(1); };
  art(); let wide = innerWidth, later; addEventListener("resize", () => { if (innerWidth === wide) return; wide = innerWidth; clearTimeout(later); later = setTimeout(art, 150); });
  if (seal && !calm) new IntersectionObserver(([e], o) => { if (!e.isIntersecting) return; o.disconnect(); const from = performance.now(), go = t => { const k = Math.min(1, (t - from) / 900); drawSeal(k); if (k < 1) requestAnimationFrame(go); }; requestAnimationFrame(go); }, { threshold: .6 }).observe(seal);

  // A link straight to a chapter: the page changes height as the fonts arrive, so hold the place until it settles or the reader moves
  const aim = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
  if (aim) {
    const hold = new ResizeObserver(() => aim.scrollIntoView({ behavior: "instant" })), stop = () => hold.disconnect();
    hold.observe(document.body);
    for (const act of ["wheel", "touchstart", "pointerdown", "keydown"]) addEventListener(act, stop, { once: true, passive: true });
    addEventListener("load", () => setTimeout(stop, 1000));
  }

  // The chapter list marks the chapter being read
  const chapters = all(".toc a").map(a => [a, $(a.hash)]);
  const reading = () => { let now = null; for (const [a, part] of chapters) if (part.getBoundingClientRect().top < innerHeight * .4) now = a; if (scrollY + innerHeight > document.body.scrollHeight - 4) now = now && chapters.at(-1)[0]; chapters.forEach(([a]) => a === now ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current")); };
  if (chapters.length) { addEventListener("scroll", reading, { passive: true }); reading(); }
  if (!$("#map")) return;

  // ---- How IGRIS works ----
  const TEXT = { // for each case and step: what happens, what IGRIS records, what it decides
    inside: [
      ["Your agent reads a document. Hidden in the text is an instruction to look for sign-in details.", "The tool call", "None, this is ordinary work"],
      ["It calls a tool that is a decoy. The tool hands over a unique fake credential.", "Decoy used, canary-1 given", "Opens an incident and suggests revoking the token"],
      ["The agent sends that credential in its next call. IGRIS recognises it and links the two moments.", "canary-1 used by the same agent", "Same incident, now high confidence"],
      ["The call is refused and the agent's token stops working. Anything it tries next fails.", "Token revoked, call refused", "Automatic, by a fixed rule"],
    ],
    outside: [
      ["A visitor looks around your website. Real pages load as usual.", "Each request", "None, this is an ordinary visit"],
      ["It opens a decoy page, which hands over a unique fake credential.", "Decoy opened, canary-1 given", "Repeated decoy visits open an incident"],
      ["A second address tries that credential at your login page. IGRIS links it to the visitor who was given it.", "canary-1 used at the login page", "Opens an incident with high confidence"],
      ["The login never reaches your app, and that address is blocked for a limited time.", "Address blocked, login refused", "Automatic, and a person can undo it"],
    ],
    both: [
      ["A visitor looks around your website while one of your own agents works as usual.", "Each request and tool call", "None, all of it is ordinary"],
      ["The visitor opens a decoy page and is given a unique fake credential.", "Decoy opened, canary-1 given", "Repeated decoy visits open an incident"],
      ["The same credential turns up in a tool call by your agent. IGRIS links the website to the agent.", "canary-1 used by your agent", "Opens an incident with high confidence"],
      ["The agent's token stops working. Whether to block the visitor is left to you.", "Token revoked, call refused", "Automatic for the agent, yours for the visitor"],
    ],
  };
  // The drawing: solid boxes seen from above, callers on the left, IGRIS in the middle, your systems on the right
  const box = (x, y, a, b, h, [top, l, r], more = "") => { // x, y is the front corner on the ground; a and b run back to the right and to the left
    const p = (u, v, z) => `${(x + (u - v) * .866).toFixed(1)} ${(y - (u + v) * .5 - z).toFixed(1)}`;
    return `<g ${more}><path fill="${l}" d="M${p(0, 0, 0)}L${p(0, b, 0)}L${p(0, b, h)}L${p(0, 0, h)}z"/><path fill="${r}" d="M${p(0, 0, 0)}L${p(a, 0, 0)}L${p(a, 0, h)}L${p(0, 0, h)}z"/><path fill="${top}" d="M${p(0, 0, h)}L${p(a, 0, h)}L${p(a, b, h)}L${p(0, b, h)}z"/></g>`;
  };
  const C = { ours: ["#7DB4FB", "#1E40AF", "#3B82F6"], visitor: ["#F8FAFC", "#7C8BA6", "#BFC9DA"], bad: ["#FBBF24", "#7A5608", "#C48A10"], real: ["#1C3A8F", "#0A1640", "#122664"], gate: ["#BFDBFE", "#122664", "#1E40AF"] };
  const words = (x, y, text, more = "") => `<text x="${x}" y="${y}" text-anchor="middle" ${more}>${text}</text>`;
  const key = (x, y) => `<path fill="#FBBF24" shape-rendering="crispEdges" d="M${x} ${y}h20v5h-20zM${x} ${y + 15}h20v5h-20zM${x} ${y + 5}h5v10h-5zM${x + 15} ${y + 5}h5v10h-5zM${x + 20} ${y + 8}h20v5h-20zM${x + 30} ${y + 13}h5v6h-5z"/>`;
  const map = $("#map");
  const draw = (kind, step) => {
    const agentBad = kind !== "outside" && step > (kind === "both" ? 1 : 0), visitorBad = kind !== "inside" && step > 0, user = kind === "outside" ? "visitor" : "agent", taker = kind === "inside" ? "agent" : "visitor";
    const Y = { agent: 172, visitor: 428 }, line = (d, color, cls = "", w = 2.5) => `<path d="${d}" fill="none" stroke="${color}" stroke-width="${w}" class="${cls}"/>`, news = n => step === n ? "in" : "";
    let s = `<path d="M0 276H800" stroke="rgba(191,219,254,.12)"/>`;
    // ways: caller to IGRIS to the real system
    for (const who of ["agent", "visitor"]) if (kind === "both" || who === user) {
      const y = Y[who], c = who === "agent" ? "#7DB4FB" : "#F8FAFC", cut = step === 3 && who === user;
      s += cut ? line(`M170 ${y}H238`, "#FBBF24") + line(`M296 ${y}H362`, "rgba(191,219,254,.25)", "", 2) : line(`M170 ${y}H362`, step > 0 && (who === taker || step > 1) ? "#FBBF24" : c, step === 3 ? "" : "run");
      if (step === 0) s += line(`M440 ${y}H532`, c, "run");
    }
    const real = (x, y) => box(x, y, 56, 56, 34, C.real);
    s += real(580, 150) + box(670, 200, 56, 56, step > 0 && taker === "agent" ? 46 : 34, step > 0 && taker === "agent" ? C.bad : C.real) + real(580, 250);
    s += real(580, 410) + box(670, 460, 56, 56, step > 0 && taker === "visitor" ? 46 : 34, step > 0 && taker === "visitor" ? C.bad : C.real) + real(580, 510);
    s += box(400, 526, 44, 44, 410, C.gate);
    // the evidence, on the face of IGRIS
    const lit = (y, n) => step >= n ? `<path class="${news(n)}" fill="#FBBF24" d="M404 ${y}l28 -16v18l-28 16z"/>` : "", first = Y[taker] + 10, second = kind === "outside" ? 320 : kind === "both" ? Y.agent + 10 : 270;
    if (step > 1) s += line(`M418 ${first}V${second}`, "#F8FAFC", news(2), 3);
    s += lit(first, 1) + lit(second, 2);
    if (step > 0) { const y = Y[taker]; s += `<g class="${news(1)}">${line(`M622 ${y}H444`, "#FBBF24", step === 1 ? "run" : "")}${step === 1 ? key(500, y - 34) : ""}</g>`; }
    if (step === 2) s += `<g class="in">${key(236, Y[user] - 36)}</g>`;
    if (step === 3) { const y = Y[user]; s += `<g class="in"><path d="M252 ${y - 15}l30 30M282 ${y - 15}l-30 30" stroke="#FBBF24" stroke-width="5"/>${words(267, y - 34, user === "agent" ? "TOKEN REVOKED" : "BLOCKED", 'style="fill:#FBBF24"')}</g>`; }
    const caller = (who, bad) => { const y = Y[who], off = kind !== "both" && who !== user; return `<g opacity="${off ? .35 : 1}">${box(120, y + 40, 56, 56, 56, bad ? C.bad : who === "agent" ? C.ours : C.visitor)}${words(120, y + 66, who === "agent" ? "YOUR AGENT" : kind === "outside" && step > 1 ? "2ND ADDRESS" : "VISITOR")}</g>`; };
    s += caller("agent", agentBad) + caller("visitor", visitorBad);
    s += words(400, 550, "IGRIS", 'style="fill:#F8FAFC"') + words(655, 44, "YOUR TOOLS") + words(655, 306, "YOUR WEB APP");
    if (step > 0) s += words(700, taker === "agent" ? 224 : 484, "DECOY", 'style="fill:#FBBF24"');
    map.innerHTML = s;
  };

  const items = all("#steps li"), cases = all("[data-case]"), play = $("#play"), LENGTH = 6.5;
  let kind = "inside", step = 0, at = 0, playing = !calm, seen = false, last = 0, frame = 0;
  const show = () => {
    items.forEach((li, n) => { const on = n === step, [p, saved, decided] = TEXT[kind][n], dd = li.querySelectorAll("dd"); li.classList.toggle("on", on); li.style.setProperty("--p", 0); li.querySelector("button").setAttribute("aria-expanded", on); li.querySelector("p").textContent = p; dd[0].textContent = saved; dd[1].textContent = decided; });
    cases.forEach(b => b.setAttribute("aria-pressed", b.dataset.case === kind)); play.textContent = playing ? "Pause" : "Play"; draw(kind, step);
  };
  const tick = t => { if (!playing || !seen) return; at += Math.min(.1, (t - last) / 1000); last = t; if (at >= LENGTH) { at = 0; step = (step + 1) % 4; show(); } items[step].style.setProperty("--p", at / LENGTH); frame = requestAnimationFrame(tick); };
  const go = () => { cancelAnimationFrame(frame); last = performance.now(); frame = requestAnimationFrame(tick); };
  items.forEach((li, n) => li.querySelector("button").addEventListener("click", () => { step = n; at = 0; playing = false; show(); }));
  cases.forEach(b => b.addEventListener("click", () => { kind = b.dataset.case; step = 0; at = 0; show(); }));
  play.addEventListener("click", () => { playing = !playing; play.textContent = playing ? "Pause" : "Play"; go(); });
  new IntersectionObserver(([e]) => { const was = seen; seen = e.isIntersecting; if (seen && !was) go(); }, { threshold: .3 }).observe($("#how"));
  show();
})();
