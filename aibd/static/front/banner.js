// Built by scripts/build_banner.py from aibd/paintings. Change the sources, never this file.
// The band at the head of the front page. The page draws the painting itself: the painting of
// the whole Database first, and the painting of a domain or a unit once a reader chooses one.
// Without a script, or without WebGL, the band keeps its still picture.
(function () {
  "use strict";
  var P = window.AIBD_PAINTINGS;
  var art = document.querySelector("[data-art]");
  if (!P || !art) return;
  var canvas = art.querySelector("[data-live]");
  var veil = art.querySelector("[data-veil]");
  if (!canvas || !veil) return;
  var gl = canvas.getContext("webgl", { antialias: false, alpha: false, preserveDrawingBuffer: true });
  if (!gl) return;
  gl.getExtension("OES_standard_derivatives");
  var FULL = P.domains;

// ---- color: sRGB hex to OKLCH and back, so that mixes and tints stay clean ----
const lin = c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
const gam = c => c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055;
function toLab(hex) {
  const [r, g, b] = [1, 3, 5].map(i => lin(parseInt(hex.slice(i, i + 2), 16) / 255));
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b), m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b), s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s];
}
function toRgb([L, a, b]) {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s].map(v => Math.min(1, Math.max(0, gam(Math.min(1, Math.max(0, v))))));
}
const chroma = lab => Math.hypot(lab[1], lab[2]), hue = lab => Math.atan2(lab[2], lab[1]);
const lch = (L, C, h) => [L, C * Math.cos(h), C * Math.sin(h)];
const away = (a, b) => Math.abs(Math.atan2(Math.sin(a - b), Math.cos(a - b)));
function seedOf(key) { let x = 2166136261; for (const ch of String(key)) { x ^= ch.charCodeAt(0); x = Math.imul(x, 16777619); } return ((x >>> 0) % 9973) / 9.973; }
function strip(steps) {
  const ramp = new Uint8Array(256 * 4);
  for (let i = 0; i < 256; i++) { const [r, g, b] = toRgb(steps[Math.floor(i / 256 * steps.length)]); ramp.set([Math.round(r * 255), Math.round(g * 255), Math.round(b * 255), 255], i * 4); }
  return ramp;
}
const linear = lab => toRgb(lab).map(lin);

// The paints of a picture that shows its subject: the part's own color in many tones and its
// near neighbors on the color wheel fill 21 of 24 steps. One color from elsewhere has 3.
function tonesOf(node, accentSteps = 3) {
  const own = [...new Set(node.colors)].map(toLab), main = own[0];
  const pool = [];
  for (const l of own) {
    const L = Math.min(0.78, Math.max(l[0], 0.5)), C = Math.max(chroma(l), 0.1), h = hue(l);
    pool.push(lch(L, C, h), lch(Math.min(0.9, L + 0.2), C * 0.5, h), lch(0.37, C * 0.85, h), lch(L, C, h + 0.3), lch(Math.min(0.84, L + 0.07), C * 0.9, h - 0.3), lch(0.46, C, h - 0.18), lch(Math.min(0.88, L + 0.13), C * 0.7, h + 0.15));
  }
  const steps = [];
  for (let i = 0; i < 24 - accentSteps; i++) steps.push(pool[(i * 5) % pool.length]);
  const far = FULL.map(d => toLab(d.color)).filter(l => away(hue(l), hue(main)) > 1.5 && chroma(l) > 0.08).sort((p, q) => chroma(q) - chroma(p));
  const named = node.other && toLab(FULL.find(d => d.number === node.other).color);
  const other = named || far[Math.floor(seedOf(node.number + "other")) % Math.max(1, Math.min(3, far.length))] || lch(0.7, 0.12, hue(main) + 3.14);
  const A = lch(Math.min(0.8, Math.max(other[0], 0.6)), Math.max(chroma(other), 0.12), hue(other));
  const second = far.find(l => away(hue(l), hue(other)) > 0.9) || A;
  const B = lch(Math.min(0.8, Math.max(second[0], 0.6)), Math.max(chroma(second), 0.12), hue(second));
  const extra = [A, lch(Math.min(0.9, A[0] + 0.12), chroma(A) * 0.7, hue(A)), A, B, lch(Math.min(0.9, B[0] + 0.12), chroma(B) * 0.7, hue(B)), B];
  for (let i = 0; i < accentSteps; i++) steps.push(extra[i % extra.length]);
  return { ramp: strip(steps), deep: linear(lch(0.2, 0.05, hue(main))), pale: linear(lch(0.94, 0.02, hue(main))), line: linear(lch(0.17, 0.03, hue(main))), canvas: linear(lch(0.92, 0.006, 4.4)) };
}
// The paints of the three pictures that stay as they were.
function paintsOf(node, soften) {
  const own = [...new Set(node.colors)].map(toLab), main = own[0];
  const body = [];
  own.slice().sort((p, q) => hue(p) - hue(q) || p[0] - q[0]).forEach((l, i) => {
    const full = lch(Math.min(0.82, Math.max(l[0], 0.55)), Math.max(chroma(l), 0.11), hue(l));
    body.push(full, i % 2 ? lch(Math.min(0.9, full[0] + 0.16), chroma(full) * 0.6, hue(l) + 0.06) : lch(Math.max(0.42, full[0] - 0.14), chroma(full) * 1.05, hue(l) - 0.07));
  });
  const others = FULL.map(d => toLab(d.color)).filter(l => away(hue(l), hue(main)) > 0.8 && chroma(l) > 0.06);
  const start = Math.floor(seedOf(node.number + "accents")) % Math.max(1, others.length);
  const accents = [0, 1, 2, 3].map(i => others[(start + i * 2) % others.length]).filter(Boolean).map(l => lch(Math.min(0.84, Math.max(l[0], 0.55)), Math.max(chroma(l), 0.11), hue(l)));
  const steps = [];
  for (let i = 0; i < 24; i++) {
    const elsewhere = i % 3 === 2 && accents.length, j = Math.floor(i / 3);
    steps.push(elsewhere && (!soften || j % 4 === 1) ? accents[j % accents.length] : body[(i * 5 + (elsewhere ? 3 : 0)) % body.length]);
  }
  const dark = own.slice().sort((p, q) => p[0] - q[0])[0], light = own.slice().sort((p, q) => q[0] - p[0])[0];
  return { ramp: strip(steps), deep: linear(lch(0.2, 0.05, hue(dark))), pale: linear(lch(0.93, 0.022, hue(light))), line: linear(lch(0.16, 0.03, hue(dark))), canvas: linear(lch(0.92, 0.006, 4.4)) };
}
// The paints of the painting of the whole Database: six tones of each domain's own colors,
// one domain after another, on a neutral ground.
function generalOf(families) {
  const steps = [];
  for (const colors of families) {
    const own = [...new Set(colors.map(c => c.toLowerCase()))].map(toLab);
    // the domain's own color, a deeper and a lighter tone of it, and three of its units' colors
    const full = l => lch(Math.min(0.76, Math.max(l[0], 0.5)), Math.max(chroma(l), 0.11), hue(l));
    const main = full(own[0]), others = own.slice(1).sort((p, q) => chroma(q) - chroma(p)).map(full);
    const unit = i => others[i] || lch(main[0], chroma(main), hue(main) + (i % 2 ? 0.28 : -0.28));
    steps.push(main, lch(0.44, chroma(main) * 0.95, hue(main)), unit(0), unit(1), lch(Math.min(0.84, main[0] + 0.1), chroma(main) * 0.8, hue(main)), unit(2));
  }
  // the ground is a warm paper, and the line is the black of the Database's mark
  return { ramp: strip(steps), deep: linear(lch(0.2, 0.01, 1.4)), pale: linear(lch(0.95, 0.02, 1.5)), line: linear(lch(0.14, 0.01, 1.4)), canvas: linear(lch(0.93, 0.012, 1.4)) };
}

  function make(type, source) {
    var shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    return shader;
  }
  var corner = make(gl.VERTEX_SHADER, "attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }");
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  var NAMES = ["u_res", "u_time", "u_seed", "u_bare", "u_var", "u_view", "u_ramp", "u_deep", "u_pale", "u_line", "u_canvas", "u_own"];


  // Each painting is a program of its own, compiled when it is first shown.
  var programs = {};
  function programFor(way) {
    if (way in programs) return programs[way];
    var entry = null;
    try {
      var program = gl.createProgram();
      gl.attachShader(program, corner);
      gl.attachShader(program, make(gl.FRAGMENT_SHADER, P.prelude + P.ways[way] + P.tail));
      gl.bindAttribLocation(program, 0, "a");
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
      entry = { program: program, U: {} };
      NAMES.forEach(function (name) { entry.U[name] = gl.getUniformLocation(program, name); });
    } catch (problem) {
      entry = null;
    }
    programs[way] = entry;
    return entry;
  }

  // The paints of a painting, as a strip of colors on the graphics chip.
  var looks = {};
  function lookOf(number) {
    if (looks[number]) return looks[number];
    var node = P.nodes[number];
    var paints = { number: number, colors: node.colors, other: node.other };
    var look = node.general
      ? generalOf(P.domains.map(function (domain) { return P.nodes[domain.number].colors; }))
      : node.kept ? paintsOf(paints, node.kept === "composition") : tonesOf(paints);
    look.texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, look.texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 256, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, look.ramp);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    looks[number] = look;
    return look;
  }

  var FIRST = P.first;
  var chosen = null;
  var shown = null;
  var clock = 30;
  var last = null;
  var drawnAt = 0;
  var gap = 33;
  var slow = 0;
  var scale = 1;
  var live = false;
  var inView = true;
  var still = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  function fit() {
    var box = art.querySelector("picture").getBoundingClientRect();
    // one picture for each pixel of the screen, up to two for each pixel of the page
    var ratio = Math.min(window.devicePixelRatio || 1, 2) * scale;
    var width = Math.max(2, Math.round(box.width * ratio));
    var height = Math.max(2, Math.round(box.height * ratio));
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
  }

  function draw() {
    var node = P.nodes[shown];
    var entry = node && programFor(node.way);
    if (!entry) return false;
    var look = lookOf(shown);
    var U = entry.U;
    gl.useProgram(entry.program);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.bindTexture(gl.TEXTURE_2D, look.texture);
    gl.uniform1i(U.u_ramp, 0);
    gl.uniform2f(U.u_res, canvas.width, canvas.height);
    gl.uniform1f(U.u_time, clock);
    gl.uniform1f(U.u_seed, seedOf(shown));
    gl.uniform1f(U.u_bare, 0);
    gl.uniform1f(U.u_var, 0);
    gl.uniform3f(U.u_view, 0, 0, 1);
    gl.uniform1f(U.u_own, 21 / 24);
    gl.uniform3fv(U.u_deep, look.deep);
    gl.uniform3fv(U.u_pale, look.pale);
    gl.uniform3fv(U.u_line, look.line);
    gl.uniform3fv(U.u_canvas, look.canvas);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    return true;
  }

  // A unit without a painting of its own shows its domain's painting.
  function resolve(number) {
    if (!number) return null;
    if (P.nodes[number]) return number;
    var domain = String(number).split(".")[0];
    return P.nodes[domain] ? domain : null;
  }

  // The painting that leaves stays on a veil over the band while the next one is drawn, and then fades.
  function show(number) {
    if (!number || number === shown) return;
    var before = shown;
    if (live) {
      veil.width = canvas.width;
      veil.height = canvas.height;
      veil.getContext("2d").drawImage(canvas, 0, 0);
      veil.style.transition = "none";
      veil.style.opacity = "1";
      void veil.offsetWidth;
    }
    shown = number;
    fit();
    if (!draw()) {
      shown = before;
      if (!live) return;
      draw();
    }
    if (!live) {
      live = true;
      art.classList.add("is-live");
    }
    veil.style.transition = "opacity 0.9s ease";
    veil.style.opacity = "0";
  }

  function frame(now) {
    window.requestAnimationFrame(frame);
    if (!live || document.visibilityState !== "visible" || !inView) {
      last = now;
      return;
    }
    var moving = !still;
    if (moving && last !== null) clock += Math.min(0.1, (now - last) / 1000);
    last = now;
    if (!moving || now - drawnAt < 30) return;
    // A slow machine gets a smaller picture, which the band stretches.
    gap += (Math.min(200, now - drawnAt) - gap) * 0.1;
    slow = gap > 55 ? slow + 1 : 0;
    if (slow > 40 && scale > 0.55) {
      scale *= 0.8;
      slow = 0;
      gap = 33;
      fit();
    }
    drawnAt = now;
    draw();
  }

  if ("IntersectionObserver" in window) {
    new IntersectionObserver(function (entries) { inView = entries[0].isIntersecting; }).observe(art);
  }
  canvas.addEventListener("webglcontextlost", function (event) {
    event.preventDefault();
    live = false;
    art.classList.remove("is-live");
  });
  var timer = null;
  window.addEventListener("resize", function () {
    window.clearTimeout(timer);
    timer = window.setTimeout(function () {
      if (!live) return;
      fit();
      draw();
    }, 150);
  });

  // The page's own script names the chosen domain or unit by its number; nothing chosen is null.
  window.aibdBanner = {
    choose: function (number) {
      chosen = resolve(number);
      show(chosen || FIRST);
    },
  };
  window.aibdBanner.choose(window.aibdChosen || null);
  window.requestAnimationFrame(frame);
})();
