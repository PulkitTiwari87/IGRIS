// The opening scene: the name IGRIS in blocks, one of your own agents (blue) and a visitor (white).
// Someone drops a decoy, one of them takes the fake credential, its steps become evidence, and the floor around it falls away.
// Plain WebGL2 with no library. The floor never changes on the CPU: the graphics chip works out every block's height by itself.
(() => {
  "use strict";
  const cv = document.getElementById("scene"), hero = document.getElementById("top");
  const tagOf = name => hero.querySelector(`[data-tag="${name}"]`), stages = [...hero.querySelectorAll("#stages li")];
  const dropButton = document.getElementById("drop"), pauseButton = document.getElementById("pause");
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, narrow = matchMedia("(max-width: 760px)");

  // ---- the word: rectangles of blocks, [x, z, width, depth], 30 blocks deep; "cut" takes a corner off, as on the buttons ----
  const LETTERS = [
    { w: 12, cut: "", r: [[0, 0, 12, 6], [3, 6, 6, 18], [0, 24, 12, 6]] },
    { w: 18, cut: "ac", r: [[0, 0, 18, 6], [0, 6, 6, 18], [0, 24, 18, 6], [9, 12, 9, 6], [12, 18, 6, 6]] },
    { w: 18, cut: "b", r: [[0, 0, 6, 30], [6, 0, 12, 6], [12, 6, 6, 6], [6, 12, 9, 6], [9, 18, 6, 4], [12, 22, 6, 8]] },
    { w: 12, cut: "", r: [[0, 0, 12, 6], [3, 6, 6, 18], [0, 24, 12, 6]] },
    { w: 18, cut: "ad", r: [[0, 0, 18, 6], [0, 6, 6, 6], [0, 12, 18, 6], [12, 18, 6, 6], [0, 24, 18, 6]] },
  ];
  const WIDE = 90, DEEP = 30, word = new Set(), key = (x, z) => x + "," + z;
  let left = -WIDE / 2;
  for (const { w, cut, r } of LETTERS) {
    for (const [x, z, a, b] of r) for (let i = x; i < x + a; i++) for (let j = z; j < z + b; j++) {
      const corner = { a: i + j, b: w - 1 - i + j, c: i + DEEP - 1 - j, d: w - 1 - i + DEEP - 1 - j };
      if (![...cut].some(c => corner[c] < 3)) word.add(key(left + i, j - DEEP / 2));
    }
    left += w + 3;
  }

  const gl = cv.getContext("webgl2", { antialias: true, alpha: false, powerPreference: "high-performance" });
  if (!gl) return flat();

  // ---- small maths ----
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a, b, k) => a + (b - a) * k, soft = x => (x = clamp(x), x * x * (3 - 2 * x));
  const blend = (a, b, k) => a.map((v, i) => mix(v, b[i], k)), sub = (a, b) => a.map((v, i) => v - b[i]);
  const dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0), unit = a => a.map(v => v / Math.hypot(...a));
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const times = (a, b) => Float32Array.from({ length: 16 }, (_, i) => [0, 1, 2, 3].reduce((s, k) => s + a[k * 4 + i % 4] * b[(i >> 2) * 4 + k], 0));
  const look = (eye, at) => { const f = unit(sub(at, eye)), s = unit(cross(f, [0, 1, 0])), u = cross(s, f); return { f, s, u, m: [s[0], u[0], -f[0], 0, s[1], u[1], -f[1], 0, s[2], u[2], -f[2], 0, -dot(s, eye), -dot(u, eye), dot(f, eye), 1] }; };
  const turn = (axis, a) => [...axis.map(v => v * Math.sin(a / 2)), Math.cos(a / 2)];
  const spin = (a, b) => { const v = cross(a, b); return [0, 1, 2].map(i => a[3] * b[i] + b[3] * a[i] + v[i]).concat(a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]); };
  const turned = (q, v) => { const t = cross(q, v).map(x => 2 * x), w = cross(q, t); return v.map((x, i) => x + q[3] * t[i] + w[i]); };
  const scatter = (x, z) => { const s = Math.sin(x * 127.1 + z * 311.7) * 43758.5453; return s - Math.floor(s); };
  const cloud = (x, z) => { const i = Math.floor(x), j = Math.floor(z), u = soft(x - i), v = soft(z - j); return mix(mix(scatter(i, j), scatter(i + 1, j), u), mix(scatter(i, j + 1), scatter(i + 1, j + 1), u), v); };
  const paint = h => [1, 3, 5].map(i => (parseInt(h.slice(i, i + 2), 16) / 255) ** 2.2);
  const INK = paint("#05070D"), OURS = paint("#3B82F6"), WHITE = paint("#F8FAFC"), AMBER = paint("#FBBF24"), ICE = paint("#BFDBFE");

  // ---- shaders ----
  const LIGHT = `
    precision highp float; precision highp sampler2DShadow;
    in vec3 P, N; in vec4 C; in float down; out vec4 o;
    uniform sampler2DShadow shade; uniform mat4 sun; uniform vec3 eye, moon; uniform vec2 fade; uniform vec4 lamp[3]; uniform vec3 tint[3];
    void main(){
      vec3 n = normalize(N), v = normalize(eye - P);
      vec3 s = (sun*vec4(P + n*.12, 1.)).xyz*.5 + .5; float lit = 0.;
      for (int i = 0; i < 4; i++) lit += texture(shade, vec3(s.xy + vec2(i & 1, i >> 1)*.0009 - .00045, s.z - .0015))*.25;
      float foot = n.y > .5 ? 1. : mix(.12, 1., exp(-down*.9));
      vec3 l = vec3(.55, .74, 1.25)*max(dot(n, moon), 0.)*lit*foot + vec3(.07, .12, .34)*(.65 + .35*n.y)*foot;
      vec3 shine = vec3(.5, .7, 1.1)*pow(max(dot(n, normalize(moon + v)), 0.), 60.)*lit*.18;
      for (int i = 0; i < 3; i++) { vec3 d = lamp[i].xyz - P; float q = dot(d, d); l += tint[i]*(max(dot(n, d*inversesqrt(q + .01)), 0.)*.85 + .15)/(1. + q*lamp[i].w); }
      float deep = mix(exp(-max(down - 2.6, 0.)*2.), 1., smoothstep(.6, .9, C.a)); // the gaps between blocks end in the dark
      vec3 c = (C.rgb*(l + C.a*mix(.3, 1., foot)) + shine)*deep;
      c = pow(1. - exp(-c*1.25), vec3(1./2.2));
      o = vec4(mix(vec3(.0196, .0275, .051), c, smoothstep(fade.x, fade.y, P.z)), 1.);
    }`;
  const FLOOR = `
    layout(location=0) in vec3 p; layout(location=1) in vec3 n; layout(location=2) in vec2 cell; layout(location=3) in vec4 k;
    uniform mat4 view; uniform float age, clock; uniform vec3 eye, finger; uniform vec4 wave[3], pit;
    out vec3 P, N; out vec4 C; out float down;
    float up(float x){ x = clamp(x, 0., 1.) - 1.; return 1. + 2.4*x*x*x + 1.4*x*x; }
    void main(){
      float rise = up((age - .1 - (cell.x + 45.)/90.*.8 - k.y*.15)/.65), y, glow;
      vec3 c;
      if (k.x > .5) { y = 2.7*rise; glow = .55*clamp(rise, 0., 1.); c = mix(vec3(.52, .71, .99), vec3(.94, .96, .98), k.y*.85); }
      else { y = (k.y - .5)*.2; glow = k.z*1.3*clamp(rise, 0., 1.); c = mix(vec3(.004, .007, .02), vec3(.0035, .014, .1), .4 + .6*k.y); c = mix(c, vec3(.013, .051, .43), smoothstep(.0, .12, k.w + .05*sin(clock*.35 + cell.x*.05 + cell.y*.08) - .54)); }
      vec2 d = cell - finger.xy; float near = exp(-dot(d, d)/14.)*finger.z; y += near*1.1; glow += near*.6;
      for (int i = 0; i < 3; i++) { vec2 e = abs(cell - wave[i].xy); float r = max(e.x, e.y) - wave[i].z*26., w = exp(-r*r/2.5)*wave[i].w; y += w*1.2; glow += w*1.3; }
      vec2 e = abs(cell - pit.xy); float ring = max(e.x, e.y);
      if (k.x > .5) {} // the name always stays whole
      else if (ring > 1.7 && ring < 4.7) { y -= 7.4*pit.z; c = mix(c, vec3(.02, .1, .7), pit.z); glow += .5*pit.z; }
      else if (ring <= 1.7) y -= 7.4*pit.w;
      else if (ring < 5.7) { glow += .9*pit.z; c = mix(c, vec3(.12, .36, .95), pit.z*.8); }
      float edge = cell.x + p.x, gap = mix(-.004, k.x > .5 ? .01 : .03, clamp((abs(edge - eye.x) - 2.)/10., 0., 1.)); // gaps close towards the camera's own column, or it would look straight down one: a dark line
      down = (.5 - p.y)*(y + 8.); P = vec3(edge - sign(p.x)*gap, mix(-8., y, p.y + .5), cell.y + p.z*.94);
      N = n; C = vec4(c, glow); gl_Position = view*vec4(P, 1.);
    }`;
  const THING = `
    layout(location=0) in vec3 p; layout(location=1) in vec3 n; layout(location=2) in vec3 at; layout(location=3) in vec3 size; layout(location=4) in vec4 q; layout(location=5) in vec4 col;
    uniform mat4 view; out vec3 P, N; out vec4 C; out float down;
    vec3 t(vec3 v){ return v + 2.*cross(q.xyz, cross(q.xyz, v) + q.w*v); }
    void main(){ P = at + t(p*size); N = t(n); C = col; down = 0.; gl_Position = view*vec4(P, 1.); }`;
  const program = (vert, frag) => {
    const p = gl.createProgram();
    for (const [kind, text] of [[gl.VERTEX_SHADER, vert], [gl.FRAGMENT_SHADER, frag]]) { const s = gl.createShader(kind); gl.shaderSource(s, "#version 300 es\n" + text); gl.compileShader(s); gl.attachShader(p, s); }
    gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p) || "shader");
    const at = {}; for (let i = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i--;) { const name = gl.getActiveUniform(p, i).name; at[name.replace("[0]", "")] = gl.getUniformLocation(p, name); }
    return { p, at };
  };

  const STEP = 3, PITCH = .9, HALF = Math.tan(.27), THINGS = 220, EACH = 14, things = new Float32Array(THINGS * EACH), SHADOW = 2048;
  let programs, floorArray, floorBuffer, thingArray, thingBuffer, shadowTexture, shadowFrame, cells = 0, count = 0;
  const NOTHING = "precision lowp float; void main(){}";
  const setup = () => {
    programs = { floor: program(FLOOR, LIGHT), thing: program(THING, LIGHT), floorDark: program(FLOOR, NOTHING), thingDark: program(THING, NOTHING) };
    const cube = [];
    for (const [axis, side] of [[1, 1], [0, 1], [0, -1], [2, 1], [2, -1], [1, -1]]) { // the underside comes last, so the floor can leave it out
      const a = (axis + 1) % 3, b = (axis + 2) % 3, round = [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]];
      for (const [i, j] of side > 0 ? round : round.reverse()) { const p = [0, 0, 0], n = [0, 0, 0]; p[axis] = side / 2; p[a] = i / 2; p[b] = j / 2; n[axis] = side; cube.push(...p, ...n); }
    }
    const shape = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, shape); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(cube), gl.STATIC_DRAW);
    const array = (buffer, stride, parts) => {
      const v = gl.createVertexArray(); gl.bindVertexArray(v); gl.bindBuffer(gl.ARRAY_BUFFER, shape);
      for (const i of [0, 1]) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 3, gl.FLOAT, false, 24, i * 12); }
      gl.bindBuffer(gl.ARRAY_BUFFER, buffer); let from = 0;
      parts.forEach((n, i) => { gl.enableVertexAttribArray(i + 2); gl.vertexAttribPointer(i + 2, n, gl.FLOAT, false, stride * 4, from * 4); gl.vertexAttribDivisor(i + 2, 1); from += n; });
      return v;
    };
    floorBuffer = gl.createBuffer(); floorArray = array(floorBuffer, 6, [2, 4]);
    thingBuffer = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, thingBuffer); gl.bufferData(gl.ARRAY_BUFFER, things.byteLength, gl.DYNAMIC_DRAW); thingArray = array(thingBuffer, EACH, [3, 3, 4, 4]);
    shadowTexture = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, shadowTexture); gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, SHADOW, SHADOW);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    shadowFrame = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, shadowFrame); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, shadowTexture, 0);
    gl.enable(gl.DEPTH_TEST); gl.enable(gl.CULL_FACE);
  };

  // ---- the stage ----
  const MOON = unit([-.5, 1, -.62]);
  let W = 0, H = 0, lowest = 0, far = 0, near = 0, side = 0, reach = 0, sun, sharp = 1, lean = 0, aim = 0, eye, camera, seen;
  const aimCamera = () => {
    reach = (narrow.matches ? 100 : 114) / 2 / HALF; const middle = narrow.matches ? 13 : 6;
    eye = [lean * 4, Math.sin(PITCH) * reach, middle + Math.cos(PITCH) * reach]; seen = look(eye, [lean, 0, middle]);
    const a = reach * .4, b = reach * 2.2; camera = times([1 / HALF, 0, 0, 0, 0, W / H / HALF, 0, 0, 0, 0, (b + a) / (a - b), -1, 0, 0, 2 * a * b / (a - b), 0], seen.m);
  };
  const ground = (px, py) => { const a = (px / W * 2 - 1) * HALF, b = (1 - py / H * 2) * HALF * H / W, d = seen.f.map((f, i) => f + seen.s[i] * a + seen.u[i] * b), k = -eye[1] / d[1]; return [eye[0] + d[0] * k, eye[2] + d[2] * k]; };
  const onScreen = p => { const [x, y, w] = [0, 1, 3].map(r => camera[r] * p[0] + camera[4 + r] * p[1] + camera[8 + r] * p[2] + camera[12 + r]); return [(x / w + 1) / 2 * W, (1 - y / w) / 2 * H]; };
  const size = () => { const d = Math.min(devicePixelRatio || 1, 1.75) * sharp; cv.width = Math.round(W * d); cv.height = Math.round(H * d); };
  const fit = () => {
    W = cv.clientWidth; H = cv.clientHeight; lean = 0; size(); aimCamera();
    const top = ground(0, 0), low = ground(0, H); far = Math.max(-60, Math.floor(top[1])); near = Math.ceil(low[1]) + 4; side = Math.min(110, Math.ceil(-ground(0, H * .1)[0]) + 4);
    const out = [];
    for (let z = far; z < near; z++) for (let x = -side; x < side; x++) {
      let light = 0; if (!word.has(key(x, z)) && Math.abs(x) < 52 && Math.abs(z) < 22) for (let a = -3; a <= 3; a++) for (let b = -3; b <= 3; b++) if (word.has(key(x + a, z + b))) light += Math.exp(-(a * a + b * b) / 5) / 15;
      out.push(x + .5, z + .5, word.has(key(x, z)) ? 1 : 0, scatter(x, z), Math.min(1, light), cloud(x / 15, z / 11) * .62 + cloud(x / 6 + 40, z / 5) * .28 + scatter(z, x) * .1);
    }
    lowest = hero.querySelector(".controls").offsetTop - 8; cells = out.length / 6; gl.bindBuffer(gl.ARRAY_BUFFER, floorBuffer); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(out), gl.STATIC_DRAW);
    const l = 1 / Math.max(side, 62), moonView = look(MOON.map(v => v * 80), [0, 0, 0]).m; sun = times([l, 0, 0, 0, 0, l * 1.2, 0, 0, 0, 0, -1 / 90, 0, 0, 0, -80 / 90, 1], moonView);
  };

  // ---- walking: tiles of 3 by 3 blocks. A tile with any part of a letter on it is closed ----
  const middleOf = i => i * STEP + STEP / 2, tileAt = x => Math.floor(x / STEP);
  const closed = (i, j) => { for (let a = 0; a < STEP; a++) for (let b = 0; b < STEP; b++) if (word.has(key(i * STEP + a, j * STEP + b))) return true; return false; };
  const inside = (i, j) => { const x = middleOf(i), z = middleOf(j), edge = HALF * (reach - z * Math.cos(PITCH)) - 5; return Math.abs(x) < edge && z > Math.max(far + 16, -27) && onScreen([x, 0, z + 2])[1] < lowest; };
  const open = (i, j) => inside(i, j) && !closed(i, j);
  const wayTo = (from, to, shut) => {
    const came = new Map([[key(...from), null]]), line = [from];
    for (let n = 0; n < line.length; n++) {
      const [i, j] = line[n];
      if (i === to[0] && j === to[1]) { const way = []; for (let at = line[n]; came.get(key(...at)); at = came.get(key(...at))) way.unshift(at); return way; }
      for (const [a, b] of [[1, 0], [0, 1], [-1, 0], [0, -1]]) if (!came.has(key(i + a, j + b)) && open(i + a, j + b) && !(shut && shut[0] === i + a && shut[1] === j + b)) { came.set(key(i + a, j + b), [i, j]); line.push([i + a, j + b]); }
    }
    return null;
  };
  const anyTile = test => { for (let n = 0; n < 400; n++) { const t = [tileAt(mix(-side, side, Math.random())), tileAt(mix(-26, near, Math.random()))]; if (open(...t) && (!test || test(t))) return t; } return null; };
  const apart = (a, b) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]);

  // ---- the story ----
  const agent = (name, color, label) => ({ name, color, label, tile: [0, 0], next: null, way: [], k: 0, q: [0, 0, 0, 1], wait: 1, bad: 0, sunk: 0 });
  const ours = agent("ours", OURS, "Your agent"), visitor = agent("visitor", WHITE, "Visitor"), both = [ours, visitor];
  let now = 0, age = -1, decoy = null, thief = null, trail = [], stage = 0, since = 0, pit = [0, 0, 0, 0], waves = [], finger = null, quiet = 1.6, turnOf = 0, asked = null;
  const say = i => { stage = i; since = now; stages.forEach((li, n) => li.toggleAttribute("data-on", n === i)); };
  const nearestOpen = t => { let best = null, d = 1e9; for (let a = -9; a <= 9; a++) for (let b = -9; b <= 9; b++) { const u = [t[0] + a, t[1] + b], e = apart(t, u); if (e < d && open(...u) && both.every(g => apart(g.tile, u) > 1)) { d = e; best = u; } } return best; };
  const drop = (at, who) => {
    if (stage > 0) { asked = at; return true; } // the current one finishes first
    const t = at && nearestOpen(at); if (!t) return false;
    const ways = both.map(g => [g, wayTo(g.next || g.tile, t)]).filter(([, w]) => w && w.length);
    const pick = ways.find(([g]) => g === who) || ways.sort((a, b) => a[1].length - b[1].length)[0]; if (!pick) return false;
    if (thief && !thief.next) thief.wait = .4; decoy = { tile: t, t: now }; [thief] = pick; thief.way = pick[1]; thief.wait = 0; trail = [];
    waves = [[middleOf(t[0]), middleOf(t[1]), now], ...waves].slice(0, 3); say(0); return true;
  };
  const dropAnywhere = who => { for (let n = 0; n < 8; n++) if (drop(anyTile(t => middleOf(t[1]) > 15 || Math.random() < .25), who)) return true; return false; };
  const walk = (g, dt) => {
    const other = g === ours ? visitor : ours;
    if (!g.next) {
      if (g.wait > 0) { g.wait -= dt; return; }
      const to = g.way[0]; if (!to) return;
      if ([other.tile, other.next].some(t => t && apart(t, to) === 0)) { // someone is in the way: wait a moment, then go around, or pass if there is no way around
        if ((g.stuck = (g.stuck || 0) + dt) < .4) return;
        const goal = g.way[g.way.length - 1], around = wayTo(g.tile, goal, other.tile);
        if (around && around.length < g.way.length + 8) { g.way = around; g.stuck = 0; return; }
        if (g !== thief || stage > 0) { g.way = []; g.stuck = 0; return; }
      }
      g.stuck = 0;
      g.next = g.way.shift(); g.k = 0;
    }
    g.k += dt * (g === thief ? 4.6 : 3.2);
    if (g.k >= 1) { const d = [g.next[0] - g.tile[0], g.next[1] - g.tile[1]]; g.q = spin(turn([d[1], 0, -d[0]], Math.PI / 2), g.q); g.tile = g.next; g.next = null; if (g === thief && stage === 1) trail.push(g.tile); if (!g.way.length) g.wait = .7 + Math.random(); }
  };
  const story = dt => {
    both.forEach(g => { walk(g, dt); if (g !== thief && !g.way.length && !g.next && g.wait <= 0) { const t = anyTile(t => apart(t, g.tile) < 12 && apart(t, g.tile) > 2 && (!decoy || apart(t, decoy.tile) > 2)); g.way = t && wayTo(g.tile, t) || []; if (g.way.length > 16) g.way = []; } });
    if (!thief) { quiet -= dt; if (quiet < 0 && !dropAnywhere(both[turnOf++ % 2])) quiet = 1; return; }
    if (stage === 0 && !thief.next && !thief.way.length && apart(thief.tile, decoy.tile) === 0) { // it takes the fake credential and walks off with it
      say(1); trail = [thief.tile]; thief.wait = .55; decoy.taken = now;
      const t = anyTile(u => { const w = apart(u, thief.tile); return w >= 5 && w <= 8 && open(...u); }), w = t && wayTo(thief.tile, t); thief.way = (w || []).slice(0, 8);
    }
    if (stage === 1) { thief.bad = clamp((now - since) / .4); if (now - since > .7 && !thief.next && !thief.way.length) say(2); }
    if (stage === 2 && now - since > 1.7) { say(3); pit = [middleOf(thief.tile[0]), middleOf(thief.tile[1]), 0, 0]; waves = [[pit[0], pit[1], now], ...waves].slice(0, 3); }
    if (stage === 3) {
      const t = now - since; pit[2] = soft(t / .35) * (1 - soft((t - 3.5) / .5)); pit[3] = soft((t - 2.7) / .5) * (1 - soft((t - 3.5) / .5)); thief.sunk = pit[3];
      if (t > 3.3 && !thief.gone) { thief.gone = true; trail = []; }
      if (t > 4.1) { const g = thief; Object.assign(g, { gone: false, bad: 0, sunk: 0, q: [0, 0, 0, 1], wait: .8, way: [], born: now, tile: anyTile(u => apart(u, g.tile) > 8) || g.tile }); thief = decoy = null; pit = [0, 0, 0, 0]; quiet = 2.2; say(0); if (asked) { drop(asked); asked = null; } }
    }
  };

  // ---- drawing ----
  const box = (x, y, z, a, b, c, color, glow = 0, q = [0, 0, 0, 1]) => { if (count < THINGS) things.set([x, y, z, a, b, c, ...q, ...color, glow], count++ * EACH); };
  const place = g => {
    const h = 1.35; let [x, z] = g.tile.map(middleOf), y = h, q = g.q;
    if (g.next) { const d = [g.next[0] - g.tile[0], g.next[1] - g.tile[1]], k = clamp(g.k), a = k * k * (2 - k) * Math.PI / 2, along = h + h * Math.sin(a) - h * Math.cos(a) + .3 * k; x += d[0] * along; z += d[1] * along; y = h * (Math.sin(a) + Math.cos(a)); q = spin(turn([d[1], 0, -d[0]], a), g.q); }
    const s = g.born ? soft((now - g.born) / .4) : 1; return { x, y: y + .1 - 7.4 * g.sunk, z, q, s };
  };
  const drawAgent = g => {
    const p = place(g), c = blend(g.color, AMBER, g.bad), part = (v, a, b, d, color, glow) => { const o = turned(p.q, v.map(n => n * p.s)); box(p.x + o[0], p.y + o[1], p.z + o[2], a * p.s, b * p.s, d * p.s, color, glow, p.q); };
    if (g.gone) return p;
    part([0, 0, 0], 2.3, 2.3, 2.3, INK, 0);
    for (const a of [-1, 1]) for (const b of [-1, 1]) for (const d of [-1, 1]) part([a * .92, b * .92, d * .92], .86, .86, .86, c, .35);
    const wink = 1.5 + .5 * Math.sin(now * 5); part([0, 0, 0], 2.5, .74, .74, c, wink); part([0, 0, 0], .74, 2.5, .74, c, wink); part([0, 0, 0], .74, .74, 2.5, c, wink);
    return p;
  };
  const drawDecoy = () => { // a key of blocks, turning above a lit tile
    if (!decoy) return 0;
    const x = middleOf(decoy.tile[0]), z = middleOf(decoy.tile[1]), out = decoy.taken ? soft((now - decoy.taken) / .35) : 0, s = soft((now - decoy.t) / .4) * (1 - out);
    if (stage < 3 || !thief.gone) box(x, .16, z, 2.8, .16, 2.8, AMBER, .9);
    if (s <= 0) return 0;
    const q = turn([0, 1, 0], now * 1.5), y = 4.4 + Math.sin(now * 2.4) * .3 + (1 - s) * 2, part = (a, b, w, h) => { const o = turned(q, [a * s, 0, 0]); box(x + o[0], y + b * s, z + o[2], w * s, h * s, .75 * s, AMBER, 1.1, q); };
    part(0, 2.35, 2.4, .7); part(0, .75, 2.4, .7); part(-.85, 1.55, .7, 1); part(.85, 1.55, .7, 1); part(0, -.95, .7, 2.8); part(.65, -1.2, .7, .6); part(.65, -2.05, .7, .6);
    return s;
  };
  const label = (name, p, text, bad, show) => {
    const n = tagOf(name); n.style.opacity = show ? 1 : 0; if (!show) return;
    if (n.textContent !== text) n.textContent = text; n.toggleAttribute("data-bad", !!bad);
    const [x, y] = onScreen(p), half = n.offsetWidth / 2 + 8; n.style.transform = `translate(${clamp(x, half, W - half).toFixed(1)}px,${(y + cv.offsetTop).toFixed(1)}px) translate(-50%,-100%)`;
  };
  const uniforms = ({ p, at }, view) => {
    gl.useProgram(p); gl.uniformMatrix4fv(at.view, false, view);
    if (at.eye) gl.uniform3f(at.eye, ...eye);
    if (at.age) { gl.uniform1f(at.age, calm && !moving ? 9 : age); gl.uniform1f(at.clock, now); gl.uniform3f(at.finger, ...(finger || [0, 0, 0])); gl.uniform4f(at.pit, ...pit); gl.uniform4fv(at.wave, [0, 1, 2].flatMap(i => { const w = waves[i], t = w ? now - w[2] : 9; return w && t < 1.5 ? [w[0], w[1], t, (1 - t / 1.5) ** 2] : [0, 0, 0, 0]; })); }
  };
  const draw = () => {
    count = 0; aimCamera();
    const key1 = drawDecoy(), spots = both.map(drawAgent), beat = stage === 2 ? (now - since) * 9 : -9;
    trail.forEach(([i, j], n) => box(middleOf(i), .2, middleOf(j), 1.5, .16, 1.5, blend(AMBER, WHITE, clamp(1 - Math.abs(beat - n) * .6)), 1.1 + 2 * clamp(1 - Math.abs(beat - n) * .5)));
    for (let n = 1; n < trail.length; n++) { const [a, b] = [trail[n - 1], trail[n]].map(t => t.map(middleOf)); if (stage > 1 && beat > n) box((a[0] + b[0]) / 2, .22, (a[1] + b[1]) / 2, a[0] === b[0] ? .35 : 3, .16, a[1] === b[1] ? .35 : 3, WHITE, 1.4); } // the evidence, joined up
    gl.bindBuffer(gl.ARRAY_BUFFER, thingBuffer); gl.bufferSubData(gl.ARRAY_BUFFER, 0, things, 0, count * EACH);
    const pass = (floor, thing, view) => { uniforms(floor, view); gl.bindVertexArray(floorArray); gl.drawArraysInstanced(gl.TRIANGLES, 0, 30, cells); uniforms(thing, view); gl.bindVertexArray(thingArray); gl.drawArraysInstanced(gl.TRIANGLES, 0, 36, count); };
    gl.bindTexture(gl.TEXTURE_2D, null); gl.bindFramebuffer(gl.FRAMEBUFFER, shadowFrame); gl.viewport(0, 0, SHADOW, SHADOW); gl.clear(gl.DEPTH_BUFFER_BIT); pass(programs.floorDark, programs.thingDark, sun);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.bindTexture(gl.TEXTURE_2D, shadowTexture); gl.viewport(0, 0, cv.width, cv.height); gl.clearColor(...[5, 7, 13].map(v => v / 255), 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const lamps = [...spots.flatMap(s => [s.x, s.y + 2.5, s.z, .05]), ...(decoy ? [middleOf(decoy.tile[0]), 4, middleOf(decoy.tile[1]), .035] : [0, 0, 0, 1])], tints = [...both.flatMap(g => blend(g.color, AMBER, g.bad).map(v => v * (g.gone ? 0 : 2.6 * (1 - g.sunk)))), ...AMBER.map(v => v * 4 * key1)];
    for (const { p, at } of [programs.floor, programs.thing]) { gl.useProgram(p); gl.uniformMatrix4fv(at.sun, false, sun); gl.uniform3f(at.moon, ...MOON); gl.uniform2f(at.fade, far + 1, far + (near - far) * .3); gl.uniform4fv(at.lamp, lamps); gl.uniform3fv(at.tint, tints); }
    pass(programs.floor, programs.thing, camera);
    both.forEach((g, i) => { const s = spots[i]; label(g.name, [s.x, s.y + 3, s.z], g === thief && stage === 3 ? "Access cut" : g === thief && stage > 0 ? "Has a fake credential" : g.label, g.bad > 0, !g.gone && g.sunk < .5 && (age > 1 || calm) && (g === thief || !thief || Math.abs(onScreen([s.x, 0, s.z])[0] - onScreen([spots[1 - i].x, 0, spots[1 - i].z])[0]) > 150)); });
    label("decoy", decoy ? [middleOf(decoy.tile[0]), 8.4, middleOf(decoy.tile[1])] : [0, 0, 0], "Decoy", true, decoy && !decoy.taken);
  };

  // ---- running it: only while it is on screen, and never by itself for people who asked for less motion ----
  let frame = 0, last = 0, pace = .016, visible = false, moving = !calm;
  const loop = t => {
    const real = (t - last) / 1000, dt = clamp(real, 0, .05); last = t; if (real < .4) pace += (real - pace) * .05;
    if (pace > .032 && sharp > .45) { sharp *= .75; pace = .016; size(); } // a slow graphics chip draws fewer pixels
    now += dt; age += dt; lean += (aim - lean) * Math.min(1, dt * 2.5); if (finger) finger[2] = Math.min(1, finger[2] + dt * 5);
    if (age > .9) story(dt); draw(); frame = requestAnimationFrame(loop);
  };
  const run = () => { cancelAnimationFrame(frame); frame = 0; if (visible && moving) { last = performance.now(); frame = requestAnimationFrame(loop); } };
  const move = on => { moving = on; pauseButton.textContent = on ? "Pause" : "Play"; run(); };
  const still = () => { // one picture: the moment access is cut
    const t = [7, 6].concat(), at = nearestOpen(t) || visitor.tile, from = nearestOpen([at[0] - 5, at[1]]) || at; age = 9; now = 5; thief = visitor; visitor.tile = at; visitor.bad = 1; decoy = { tile: from, t: 0, taken: 1 };
    trail = [from, ...(wayTo(from, at) || [])]; pit = [middleOf(at[0]), middleOf(at[1]), 1, 0]; say(3); draw();
  };
  const start = () => { fit(); ours.tile = nearestOpen([-6, 7]) || [0, 7]; visitor.tile = nearestOpen([narrow.matches ? 8 : 13, 6]) || [8, 7]; age = 0; if (calm) still(); else draw(); };
  const awake = () => { if (!moving) { if (calm && stage === 3) { Object.assign(visitor, { bad: 0 }); thief = decoy = null; trail = []; pit = [0, 0, 0, 0]; stage = 0; } move(true); } };

  try { setup(); start(); } catch (error) { console.error(error); hero.classList.add("no-scene"); return; }
  pauseButton.textContent = moving ? "Pause" : "Play";
  hero.classList.add("live");
  cv.addEventListener("pointermove", e => { if (e.pointerType === "touch" || !moving) return; const r = cv.getBoundingClientRect(), p = ground(e.clientX - r.left, e.clientY - r.top); finger = [...p, finger ? finger[2] : 0]; aim = (e.clientX / W - .5) * 2; });
  cv.addEventListener("pointerleave", () => { finger = null; aim = 0; });
  cv.addEventListener("click", e => { awake(); const r = cv.getBoundingClientRect(); drop(ground(e.clientX - r.left, e.clientY - r.top).map(tileAt)); });
  dropButton.addEventListener("click", () => { awake(); dropAnywhere(); });
  pauseButton.addEventListener("click", () => moving ? move(false) : (awake(), 0));
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; run(); }, { threshold: .05 }).observe(cv);
  new ResizeObserver(() => { if (cv.clientWidth === W && cv.clientHeight === H) return; fit(); draw(); }).observe(cv);
  cv.addEventListener("webglcontextlost", e => { e.preventDefault(); cancelAnimationFrame(frame); });
  cv.addEventListener("webglcontextrestored", () => { setup(); fit(); run(); });

  // Without WebGL2 the name is still there, as flat blocks
  function flat() {
    hero.classList.add("no-scene"); const c = cv.getContext("2d");
    const show = () => { const w = cv.width = cv.clientWidth, h = cv.height = cv.clientHeight, s = Math.min(w / 100, h / 36); c.fillStyle = "#BFDBFE"; for (const k of word) { const [x, z] = k.split(",").map(Number); c.fillRect(w / 2 + x * s, h / 2 + z * s, s * .9, s * .9); } };
    show(); addEventListener("resize", show);
  }
})();
