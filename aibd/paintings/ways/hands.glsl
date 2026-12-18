// Justice and rights, in the manner of UNESCO's cover of "AI Essentials for Judges": an open
// hand of fine dots on a deep field holds up a sphere of light. Inside the sphere are the
// law's things: its books, a balance on them, and a gavel.
float limb(vec2 p, vec2 a, vec2 b, float ra, float rb) {
  vec2 pa = p - a, ba = b - a;
  float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
  return length(pa - ba * h) - mix(ra, rb, h);
}
// An open hand seen from the side, palm up, fingers to the right. x: the distance to its
// outline (negative inside). y: how far back the part lies (0 near, 1 far). z: the distance
// to the outline of any nearer part, so that a seam can be left between two parts.
vec3 openHand(vec2 q) {
  float seam = 1.0;
  float thumb = min(limb(q, vec2(-0.2, 0.03), vec2(0.0, 0.1), 0.046, 0.036), limb(q, vec2(0.0, 0.1), vec2(0.14, 0.165), 0.036, 0.025));
  if (thumb < 0.0) return vec3(thumb, 0.1, 1.0);
  seam = min(seam, thumb);
  for (int i = 0; i < 4; i++) {
    float fi = float(i);
    vec2 base = vec2(0.08, -0.022 + 0.017 * fi), mid = vec2(0.3 - 0.015 * fi, 0.0 + 0.03 * fi), tip = vec2(0.5 - 0.05 * fi, 0.075 + 0.05 * fi);
    float f = min(limb(q, base, mid, 0.034, 0.028), limb(q, mid, tip, 0.028, 0.02));
    if (f < 0.0) return vec3(f, 0.25 + 0.25 * fi, seam);
    seam = min(seam, f);
  }
  float d = limb(q, vec2(-1.02, -0.27), vec2(-0.32, -0.06), 0.058, 0.066);
  d = min(d, limb(q, vec2(-0.32, -0.06), vec2(0.08, 0.0), 0.076, 0.07));
  d = min(d, length(q - vec2(-0.2, -0.07)) - 0.07);
  return vec3(d, 0.45, seam);
}
// The things of the law, standing on a line at y = 0 and centered on x = 0: three books that
// lie in a pile, a balance on the pile, and a gavel beside it. The distance to their outline.
float lawThings(vec2 t) {
  // the balance: a post, a level beam, two cords to each pan
  float d = min(box(t - vec2(-0.1, 0.44), vec2(0.011, 0.2)), box(t - vec2(-0.1, 0.63), vec2(0.25, 0.011)));
  d = min(d, length(t - vec2(-0.1, 0.645)) - 0.026);
  d = min(d, box(t - vec2(-0.1, 0.246), vec2(0.07, 0.012)));
  vec2 s = vec2(abs(t.x + 0.1) - 0.25, t.y - 0.63);
  d = min(d, min(seg(s, vec2(0.0), vec2(-0.075, -0.17)), seg(s, vec2(0.0), vec2(0.075, -0.17))) - 0.006);
  d = min(d, max((length((s - vec2(0.0, -0.17)) / vec2(1.0, 0.6)) - 0.09) * 0.6, s.y + 0.17));
  // the gavel: its head on the line, its handle to the right
  d = min(d, box(turn(0.5) * (t - vec2(0.33, 0.075)), vec2(0.075, 0.042)) - 0.008);
  d = min(d, limb(t, vec2(0.35, 0.06), vec2(0.62, 0.03), 0.015, 0.018));
  // the pile of books, each a little askew, with a gap between two books
  for (int i = 0; i < 3; i++) {
    float fi = float(i);
    d = min(d, box(t - vec2(-0.1 + 0.02 * sin(fi * 2.4 + 1.0), 0.04 + 0.078 * fi), vec2(0.28 - 0.02 * fi, 0.031)));
  }
  return d;
}
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_deep * 2.1, washes(p, 0.3), 0.14);
  float size = min(1.0, aspect / 2.2);
  vec3 glow = mix(own(0.2), u_pale, 0.5);
  vec3 midtone = mix(u_deep * 3.6, own(0.62), 0.5);
  vec3 paper = mix(u_pale, own(0.2), 0.08);
  // the light: a sphere that glows from within and floats a little over the palm
  float R = 0.285 * size;
  vec2 c = vec2(aspect * 0.5 + 0.1 * size, 0.5 + 0.185 * size + 0.008 * sin(BEAT));
  float r = length(p - c) / R;
  float lit = smoothstep(1.0, 0.0, length(p - c - vec2(-0.02, 0.03) * size) / R);
  col += glow * 0.14 * exp(-max(r - 1.0, 0.0) * 2.4) * (0.85 + 0.15 * sin(BEAT));
  col = mix(col, mix(midtone, glow, 0.35 + 0.65 * lit), smoothstep(1.03, 0.93, r));
  // inside it, the law's things
  float k = 0.43 * R / 0.285;
  float things = lawThings((p - c - vec2(-0.02, -0.165) * (R / 0.285)) / k) * k;
  col = mix(col, u_deep * 2.4, smoothstep(px, -px, things) * smoothstep(0.99, 0.9, r) * 0.88);
  // the hand: a cloud of dots under the sphere
  float S = 0.92 * size;
  vec2 origin = vec2(c.x - 0.12 * size, 0.5 - 0.3 * size);
  float g = max(0.0082, 3.0 * px);
  vec2 cellOf = floor(p / g);
  vec2 jot = h22(cellOf + 7.0) - 0.5;
  vec2 spot0 = (cellOf + 0.5) * g;
  // toward the wrist the dots thin out and drift apart
  float fade = smoothstep(-1.0, -0.42, (spot0.x - origin.x) / S);
  vec2 dotAt = spot0 + jot * g * mix(0.9, 0.5, fade);
  vec3 form = openHand((dotAt - origin) / S);
  float rim = smoothstep(-0.04, -0.003, form.x);
  float shown = step(h21(cellOf + 3.0), mix(0.1, 0.92, fade) * mix(0.5, 1.0, rim)) * step(0.0055, form.z) * step(form.x, -0.002);
  float twinkle = 0.8 + 0.2 * sin(BEAT * 2.0 + 6.283 * h21(cellOf + 1.0));
  float spot = length(p - dotAt) - max(0.0021, 0.95 * px) * (0.8 + 0.5 * h21(cellOf + 5.0));
  col = mix(col, paper, smoothstep(px * 0.8, -px * 0.8, spot) * shown * (1.0 - 0.4 * form.y) * twinkle);
  return col;
}
