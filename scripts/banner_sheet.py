"""The page that shows every painting: each domain, its units, and the parts of a unit.

Used by scripts/build_banner.py --sheet. A part without a painting of its own looks at its unit's
painting from nearer; an awaited part (marked *) is a pencil drawing of its painting.
"""

from __future__ import annotations

HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>A painting for every part of the taxonomy</title>
<meta name="robots" content="noindex">
<style>
@font-face { font-family: "Front Serif"; src: url("FONTSFrontSerif-Semibold.woff2") format("woff2"); font-weight: 600; }
@font-face { font-family: "Front Sans"; src: url("FONTSFrontSans-Regular.woff2") format("woff2"); font-weight: 400; }
@font-face { font-family: "Front Sans"; src: url("FONTSFrontSans-Semibold.woff2") format("woff2"); font-weight: 600; }
:root { --ink: #17161a; --soft: #5b5960; }
* { box-sizing: border-box; }
body { margin: 0; background: #fff; color: var(--ink); font-family: "Front Sans", system-ui, sans-serif; font-size: 17px; line-height: 1.35; }
.domain { padding: 56px 48px 20px; }
.banner { position: relative; margin: 0; overflow: hidden; background: #eee; }
.banner canvas { display: block; width: 100%; height: 100%; }
.lead .banner { height: clamp(210px, 24vw, 360px); }
.label { display: flex; gap: 10px; padding-top: 8px; font-size: 18px; }
.label .n { font-weight: 600; font-variant-numeric: tabular-nums; }
.label .name { font-family: "Front Serif", Georgia, serif; font-weight: 600; }
.lead .label { font-size: 22px; }
.units { display: grid; grid-template-columns: repeat(4, 1fr); gap: 26px 22px; padding-top: 30px; }
.units .banner { height: clamp(110px, 10.4vw, 156px); }
.units .label { font-size: 15.5px; }
.of { padding: 34px 0 0; font-size: 15.5px; color: var(--soft); display: flex; gap: 10px; }
.of .n { font-weight: 600; font-variant-numeric: tabular-nums; }
.parts { display: grid; grid-template-columns: repeat(6, 1fr); gap: 20px 16px; padding-top: 12px; }
.parts .banner { height: clamp(72px, 6.8vw, 100px); }
.parts .label { font-size: 13.5px; gap: 7px; padding-top: 6px; }
.note { padding: 0 48px 60px; color: var(--soft); font-size: 15px; }
@media (max-width: 800px) {
  .domain { padding: 52px 20px 10px; } .note { padding: 0 20px 40px; }
  .units { grid-template-columns: repeat(2, 1fr); gap: 18px 14px; } .parts { grid-template-columns: repeat(3, 1fr); }
}
</style>
</head>
<body>
<main id="sheet"></main>
<p class="note">* Anticipated in published sources and yet to be documented in the Database.</p>

<script src="taxonomy-full.js"></script>
<script src="paintings.js"></script>
<script>
"""

RUNTIME = """
// ---- one drawing surface on the graphics chip serves every picture on the page ----
const stage = document.createElement("canvas");
const gl = stage.getContext("webgl", { antialias: false, alpha: false, preserveDrawingBuffer: true });
gl.getExtension("OES_standard_derivatives");
const make = (type, source) => { const s = gl.createShader(type); gl.shaderSource(s, source); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
const corner = make(gl.VERTEX_SHADER, "attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }");
gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
const NAMES = ["u_res", "u_time", "u_seed", "u_bare", "u_var", "u_view", "u_ramp", "u_deep", "u_pale", "u_line", "u_canvas", "u_own"];
// Each painting is a program of its own, compiled when it is first needed.
const programs = new Map(), failed = [];
function programFor(way) {
  if (programs.has(way)) return programs.get(way);
  let entry;
  try {
    const program = gl.createProgram();
    gl.attachShader(program, corner); gl.attachShader(program, make(gl.FRAGMENT_SHADER, PRELUDE + (WAYS[way] || WAYS.ground) + TAIL));
    gl.bindAttribLocation(program, 0, "a"); gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
    entry = { program, U: Object.fromEntries(NAMES.map(n => [n, gl.getUniformLocation(program, n)])) };
  } catch (error) {
    failed.push(way + ": " + error.message); console.error("painting " + way + ": " + error.message);
    entry = way === "ground" ? null : programFor("ground");
  }
  programs.set(way, entry); return entry;
}

class Picture {
  constructor(figure, node) {
    this.figure = figure; this.node = node; this.canvas = figure.querySelector("canvas"); this.ctx = this.canvas.getContext("2d");
    const paints = { ...node, number: node.paints || node.number };
    this.look = node.general
      ? generalOf(FULL.map(d => [d.color, ...d.units.filter(u => !u.awaited).map(u => u.color)]))
      : node.kept ? paintsOf(paints, node.kept === "composition") : tonesOf(paints);
    this.texture = null; this.drawn = false;
    this.fit();
  }
  fit() {
    const box = this.figure.getBoundingClientRect(), ratio = Math.min(devicePixelRatio || 1, 2);
    this.canvas.width = Math.max(2, Math.round(box.width * ratio)); this.canvas.height = Math.max(2, Math.round(box.height * ratio));
  }
  draw(t) {
    const P = programFor(this.node.way); if (!P) return;
    const U = P.U, w = this.canvas.width, h = this.canvas.height;
    if (!this.texture) {
      this.texture = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, this.texture);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 256, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, this.look.ramp);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    }
    if (stage.width < w || stage.height < h) { stage.width = Math.max(stage.width, w); stage.height = Math.max(stage.height, h); }
    gl.useProgram(P.program); gl.viewport(0, 0, w, h);
    gl.bindTexture(gl.TEXTURE_2D, this.texture); gl.uniform1i(U.u_ramp, 0);
    const view = this.node.view || [0, 0, 1];
    gl.uniform2f(U.u_res, w, h); gl.uniform1f(U.u_time, t); gl.uniform1f(U.u_seed, seedOf(this.node.number)); gl.uniform1f(U.u_bare, this.node.awaited ? 1 : 0);
    gl.uniform1f(U.u_var, this.node.variant || 0); gl.uniform3f(U.u_view, view[0], view[1], view[2]);
    gl.uniform1f(U.u_own, 21 / 24); gl.uniform3fv(U.u_deep, this.look.deep); gl.uniform3fv(U.u_pale, this.look.pale); gl.uniform3fv(U.u_line, this.look.line); gl.uniform3fv(U.u_canvas, this.look.canvas);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    this.ctx.drawImage(stage, 0, stage.height - h, w, h, 0, 0, w, h);
    this.drawn = true;
  }
}

// ---- the whole taxonomy: each domain, its units, and the parts of a unit ----
const live = [];
function add(parent, node) {
  const el = document.createElement("div");
  el.innerHTML = `<figure class="banner" role="img" aria-label="A painting for ${node.name}."><canvas></canvas></figure><div class="label"><span class="n">${node.number === "0" ? "" : node.number}</span><span class="name">${node.name}${node.awaited ? " *" : ""}</span></div>`;
  parent.append(el); live.push(new Picture(el.querySelector(".banner"), node));
}
// A part looks at its unit's picture from nearer, at its own place and in its own arrangement.
const NEAR = [[0.74, 0.5], [0.6, 0.2], [0.82, 0.8], [0.66, 0.4], [0.78, 0.1], [0.58, 0.65], [0.86, 0.5], [0.7, 0.9]];
const sheet = document.getElementById("sheet");
{
  // the painting of the whole Database: the front page shows it before a domain is chosen
  const section = document.createElement("section"); section.className = "domain"; sheet.append(section);
  const lead = document.createElement("div"); lead.className = "lead"; section.append(lead);
  add(lead, { number: "0", name: "The front page, before a domain is chosen", colors: [], general: true, way: PLAN["0"].way });
}
for (const d of FULL) {
  const section = document.createElement("section"); section.className = "domain"; sheet.append(section);
  const lead = document.createElement("div"); lead.className = "lead"; section.append(lead);
  const shown = d.units.filter(u => !u.awaited);
  const dp = PLAN[d.number] || { way: "ground" };
  add(lead, { number: d.number, name: d.name, colors: [d.color, ...shown.map(u => u.color)], way: dp.way, kept: dp.kept, other: dp.other });
  const units = document.createElement("div"); units.className = "units"; section.append(units);
  d.units.forEach((u, i) => {
    const up = PLAN[u.number] || { way: "ground" };
    const colors = u.awaited ? [d.color, ...shown.map(x => x.color)] : [u.color, d.color, d.units[(i + 3) % d.units.length].color];
    const unit = { number: u.number, name: u.name, colors, way: up.way, kept: up.kept, other: up.other, awaited: u.awaited };
    add(units, unit);
    if (!u.parts.length) return;
    const of = document.createElement("div"); of.className = "of"; of.innerHTML = `<span class="n">${u.number}</span><span>${u.name}${u.awaited ? " *" : ""}</span>`; section.append(of);
    const parts = document.createElement("div"); parts.className = "parts"; section.append(parts);
    u.parts.forEach((part, n) => {
      const pp = PLAN[part.number] || {};
      const [zoom, at] = NEAR[n % NEAR.length];
      add(parts, { ...unit, number: part.number, name: part.name, paints: u.number, way: pp.way || unit.way, awaited: part.awaited, variant: n + 1, view: [0, (1 - zoom) * at, zoom] });
    });
  });
}

let still = matchMedia("(prefers-reduced-motion: reduce)").matches, clock = 30, last = null, shown = 0, turn = 0, pace = 16.7, share = 4, calm = 0, wait = 300, born = performance.now();
const seen = new Set();
// a picture is painted when it first comes near the window, and moves only while it is in view
const watch = new IntersectionObserver(entries => { for (const e of entries) { const b = live.find(x => x.figure === e.target); if (e.isIntersecting) { seen.add(b); if (!b.drawn) b.draw(clock); } else seen.delete(b); } }, { rootMargin: "300px" });
live.forEach(b => watch.observe(b.figure));
function frame(now) {
  if (last !== null && !still) clock += Math.min(0.1, (now - last) / 1000);
  // the pace is the usual time between two frames; when it grows, fewer pictures are drawn a frame
  if (last !== null && now - born > 1500) pace += (Math.min(50, now - last) - pace) * 0.1;
  last = now;
  if (pace > 19 && share > 1) { share--; pace = 16.7; calm = 0; wait = Math.min(3600, wait * 2); }
  else if (pace < 17.2 && share < 4 && ++calm > wait) { share++; calm = 0; }
  if (now - shown > 14 && document.visibilityState === "visible") {
    shown = now;
    const inView = live.filter(b => seen.has(b));
    const each = Math.min(inView.length, inView.length > 4 ? Math.min(2, share) : share);
    for (let i = 0; i < each; i++) inView[(turn + i) % inView.length].draw(clock);
    turn = inView.length ? (turn + each) % inView.length : 0;
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
let timer; addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(() => live.forEach(b => { b.fit(); if (b.drawn) b.draw(clock); }), 150); });
window.sketch = { live, seen, programs, failed, get clock() { return clock; }, set clock(v) { clock = v; }, get share() { return share; } };
</script>
</body>
</html>
"""


def page(color_js: str, fonts: str = "/aibd/fonts/") -> str:
    """The whole page; `fonts` is the address of the folder that holds the Front typefaces."""
    return HEAD.replace("FONTS", fonts) + color_js + RUNTIME
