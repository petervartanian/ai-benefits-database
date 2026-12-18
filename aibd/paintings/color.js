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

