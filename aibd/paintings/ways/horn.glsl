// The whole Database: a horn of plenty. Out of its mouth pour the things of the twelve
// domains' own paintings (a flower, a fan of arcs, a flag, the orb with its balance, a coin, a
// toothed wheel, a wagon, a ringed planet, a book, two linked rings, an ear of grain, a leaf),
// each in its domain's colors, and they travel across the band. The picture is measured to
// the band: the horn is whole at the left, five rows of things fill the height exactly, and
// the stream reaches the right edge at every width.
vec3 tone(float d, float j) { return pal((mod(d, 12.0) * 6.0 + mod(j, 6.0) + 0.5) / 72.0); }
float cone(vec2 p, vec2 a, vec2 b, float ra, float rb, out float h) {
  vec2 pa = p - a, ba = b - a;
  h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
  return length(pa - ba * h) - mix(ra, rb, h);
}
// the horn's middle line and its girth, from the tip (0) to the mouth (1)
vec2 hornAt(float t) { return vec2(0.12 + 0.88 * t + 0.05 * pow(1.0 - t, 5.0), 0.5 - 0.3 * pow(1.0 - t, 1.7)); }
float girthAt(float t) { return 0.014 + 0.33 * pow(t, 1.3); }
// an edge finer than a brush's: it wavers only a little
float fine(float d, vec2 p) { return smoothstep(px * 1.3 + 0.001, -px * 1.3 - 0.001, d + (vnoise(p * 9.0) - 0.5) * 0.004); }

// One thing of domain k (0 to 11), in a square whose half-side is 1, laid over col.
vec3 thing(vec3 col, float k, vec2 q, vec2 p, float unit, float id) {
  float d = 1.0, inner = 1.0, rr = length(q), a = atan(q.y, q.x);
  vec3 paint = tone(k, 0.0);
  if (k < 0.5) {
    // Health: a flower
    d = rr - (0.58 + 0.3 * cos(5.0 * a));
    paint = rr < 0.24 ? tone(k, 4.0) : tone(k, mod(id, 2.0) * 2.0);
    inner = abs(rr - 0.24);
  } else if (k < 1.5) {
    // Safety of life: a fan of ringed arcs
    vec2 f = q + vec2(0.0, 0.45);
    float fr = length(f) / 0.95 * 3.0;
    d = max(length(f) - 0.95, -f.y);
    paint = tone(k, floor(fr) * 2.0);
    inner = abs(fract(fr + 0.5) - 0.5) * 0.95 / 3.0;
  } else if (k < 2.5) {
    // Security and sovereignty: a flag on its mast
    float pole = box(q - vec2(-0.6, 0.0), vec2(0.04, 0.88)), cloth = box(q - vec2(0.08, 0.38), vec2(0.64, 0.42));
    d = min(pole, cloth);
    paint = cloth < pole ? (q.x < -0.18 ? tone(k, 4.0) : tone(k, 0.0)) : tone(k, 1.0);
    if (length(q - vec2(0.3, 0.38)) < 0.2) paint = u_pale;
    inner = cloth < 0.0 ? min(abs(q.x + 0.18), abs(length(q - vec2(0.3, 0.38)) - 0.2)) : 1.0;
  } else if (k < 3.5) {
    // Justice and rights: the orb, and the balance inside it
    d = rr - 0.82;
    paint = mix(tone(k, 4.0), u_pale, smoothstep(0.82, 0.1, rr) * 0.7);
    float g = min(box(q - vec2(0.0, 0.3), vec2(0.46, 0.035)), box(q - vec2(0.0, -0.02), vec2(0.035, 0.34)));
    g = min(g, box(q - vec2(0.0, -0.38), vec2(0.2, 0.04)));
    vec2 s = vec2(abs(q.x) - 0.46, q.y - 0.3);
    g = min(g, max(length(s - vec2(0.0, -0.3)) - 0.17, s.y + 0.3));
    g = min(g, min(seg(s, vec2(0.0), vec2(-0.14, -0.3)), seg(s, vec2(0.0), vec2(0.14, -0.3))) - 0.012);
    if (g < 0.0) paint = tone(k, 1.0);
  } else if (k < 4.5) {
    // Government and public money: a coin with a house of columns on it
    d = rr - 0.8;
    paint = rr < 0.62 ? tone(k, 0.0) : tone(k, 4.0);
    float columns = max(abs(q.y) - 0.26, max(abs(fract(q.x / 0.22 + 0.5) - 0.5) * 0.22 - 0.05, abs(q.x) - 0.38));
    float beams = max(abs(abs(q.y) - 0.34) - 0.045, abs(q.x) - 0.44);
    if (min(columns, beams) < 0.0) paint = tone(k, 1.0);
    inner = abs(rr - 0.62);
  } else if (k < 5.5) {
    // Work: a toothed wheel
    float turned = a + GO * 12.0 * (mod(id, 2.0) < 0.5 ? 1.0 : -1.0);
    d = rr - (0.64 + 0.16 * smoothstep(0.3, 0.6, abs(fract(turned / 6.2832 * 8.0) - 0.5) * 2.0));
    paint = rr < 0.26 ? mix(u_pale, tone(k, 4.0), 0.3) : tone(k, mod(id, 3.0));
    inner = abs(rr - 0.26);
  } else if (k < 6.5) {
    // Economy and infrastructure: a goods wagon
    float body = box(q - vec2(0.0, 0.12), vec2(0.74, 0.36)), wheels = length(vec2(abs(q.x) - 0.42, q.y + 0.46)) - 0.22;
    d = min(body, wheels);
    paint = wheels < body ? u_deep * 2.6 : tone(k, mod(id, 3.0) * 2.0);
    inner = body < 0.0 ? abs(abs(q.x) - 0.25) : 1.0;
  } else if (k < 7.5) {
    // Science and foresight: a planet and its ring
    float ball = rr - 0.5;
    vec2 e = turn(0.45) * q;
    float ring = abs(length(e / vec2(0.95, 0.3)) - 1.0) * 0.3 - 0.05;
    if (e.y > 0.0 && ball < 0.0) ring = 1.0;
    d = min(ball, ring);
    paint = ring < ball ? tone(k, 4.0) : tone(k, 0.0);
  } else if (k < 8.5) {
    // Learning, information and culture: a book
    vec2 b = turn(0.2 * (mod(id, 2.0) * 2.0 - 1.0)) * q;
    d = box(b, vec2(0.5, 0.74));
    paint = b.x < -0.3 ? tone(k, 1.0) : tone(k, mod(id, 3.0) < 0.5 ? 2.0 : 0.0);
    if (box(b - vec2(0.1, 0.25), vec2(0.24, 0.14)) < 0.0) paint = u_pale;
    if (abs(abs(b.y) - 0.56) < 0.035 && b.x < -0.3) paint = tone(k, 4.0);
    inner = abs(b.x + 0.3);
  } else if (k < 9.5) {
    // Inclusion: two linked rings
    float A = abs(length(q - vec2(-0.3, 0.0)) - 0.5) - 0.12, B = abs(length(q - vec2(0.3, 0.0)) - 0.5) - 0.12;
    d = min(A, B);
    bool first = A < 0.0 && (B >= 0.0 || q.y > 0.0);
    paint = first ? tone(k, 0.0) : tone(k, 1.0);
    inner = (A < 0.0 && B < 0.0) ? (q.y > 0.0 ? -A : -B) : 1.0;
  } else if (k < 10.5) {
    // Food and farming: an ear of grain
    d = box(q - vec2(0.0, -0.5), vec2(0.03, 0.4));
    for (int i = 0; i < 3; i++) {
      vec2 kq = turn(-0.5) * vec2(abs(q.x) - 0.2, q.y - (-0.22 + 0.36 * float(i)));
      d = min(d, (length(kq / vec2(0.14, 0.26)) - 1.0) * 0.14);
    }
    d = min(d, (length((q - vec2(0.0, 0.76)) / vec2(0.13, 0.22)) - 1.0) * 0.13);
    paint = q.x > 0.0 ? tone(k, 0.0) : tone(k, 4.0);
  } else {
    // Environment and energy: a leaf
    vec2 l = turn(0.5 * (mod(id, 2.0) * 2.0 - 1.0)) * q;
    d = length(vec2(abs(l.x) + 0.5, l.y)) - 0.98;
    paint = l.x > 0.0 ? tone(k, 0.0) : tone(k, 4.0);
    inner = min(abs(l.x), abs(fract(l.y * 2.5 - abs(l.x) * 1.5) - 0.5) / 2.5);
  }
  float db = d * unit;
  col = mix(col, lay(paint, paint, 1.0, db, p, vec2(0.6, 0.8)), fine(db, p));
  col = mix(col, u_line * 1.3, smoothstep(0.0015 + px, 0.0015 - px, abs(inner * unit)) * step(db, -0.004) * 0.75);
  col = mix(col, u_line * 1.3, smoothstep(0.0022 + px, 0.0022 - px, abs(db)) * (0.8 + 0.2 * vnoise(p * 40.0)));
  return col;
}

vec3 painting(vec2 p, float aspect) {
  vec3 col = u_pale * (0.95 + 0.07 * fbm(p * vec2(1.3, 2.0) + 2.0));
  // a warm light comes out of the horn with the things
  float shine = exp(-length((p - vec2(1.12, 0.5)) * vec2(0.5, 1.3)) * 1.6) * (0.9 + 0.1 * sin(BEAT));
  col = mix(col, tone(6.0, 4.0), shine * 0.5);
  vec2 mouth = vec2(1.0, 0.5);
  float opening = (length((p - mouth) / vec2(0.085, 0.344)) - 1.0) * 0.085;
  // the horn: fluted, with three bands, in the gray of the Database's mark
  if (p.x < 1.02) {
    float best = 1.0, at = 0.0, h = 0.0;
    vec2 dir = vec2(1.0, 0.0), on = vec2(0.0);
    vec2 a = hornAt(0.0);
    float ra = girthAt(0.0), ta = 0.0;
    for (int i = 1; i <= 22; i++) {
      float t = pow(float(i) / 22.0, 1.6);
      vec2 b = hornAt(t);
      float rb = girthAt(t);
      float dd = cone(p, a, b, ra, rb, h);
      if (dd < best) { best = dd; at = mix(ta, t, h); dir = normalize(b - a); on = mix(a, b, h); }
      a = b; ra = rb; ta = t;
    }
    float body = max(best, p.x - mouth.x);
    if (body < 0.03) {
      float across = dot(p - on, vec2(-dir.y, dir.x)) / girthAt(at);
      float band = min(min(abs(at - 0.3), abs(at - 0.52)), abs(at - 0.76)) - 0.013;
      vec3 gray = mix(u_pale, u_line, band < 0.0 ? 0.3 : 0.13) * (0.9 + 0.14 * across);
      col = mix(col, lay(gray, gray, 1.0, body, p, dir), fine(body, p));
      // the flutes twist on the lower half and run straight toward the mouth
      float flute = abs(fract(across * 2.5 + 0.5 + at * 3.0 * step(at, 0.52)) - 0.5) / 2.5 * girthAt(at);
      float lines = band < 0.0 ? 1.0 : flute;
      lines = min(lines, abs(band) * 0.9);
      col = mix(col, u_line * 1.3, smoothstep(0.0021 + px, 0.0021 - px, lines) * step(body, -0.004) * 0.9);
      col = mix(col, u_line * 1.3, smoothstep(0.0034 + px, 0.0034 - px, abs(body)) * (0.85 + 0.15 * vnoise(p * 40.0)));
    }
  }
  // the mouth: dark within, and its rim
  col = mix(col, mix(u_line * 1.6, u_pale, 0.1), fine(opening, p));
  col = mix(col, u_line * 1.3, smoothstep(0.0034 + px, 0.0034 - px, abs(opening)));
  // the things pour out of the mouth and travel to the right edge
  if ((opening < 0.0 && p.x > mouth.x - 0.04) || p.x > mouth.x) {
    float room = mix(0.3, 0.5, smoothstep(0.0, 0.9, p.x - mouth.x));
    float u = (p.x - 0.9 - GO) / 0.2;
    float c = floor(u);
    // every second column is set half a place lower and has four things, so that no grid shows
    float odd = mod(c, 2.0);
    float w = (p.y - 0.5) / room * 2.5 + 0.5 * odd;
    float r = floor(w + 0.5);
    if (abs(r - 0.5 * odd) < 2.25) {
      float seed = h21(vec2(c, r));
      float unit = 0.086 * room / 0.5 * (0.86 + 0.26 * h21(vec2(c, r) + 5.0));
      vec2 q = vec2((fract(u) - 0.5) * 0.2, (w - r) * room / 2.5) / unit;
      q = turn((seed - 0.5) * 1.2 + 0.22 * sin(BEAT + seed * 6.283)) * (q - (h22(vec2(c, r) + 3.0) - 0.5) * 0.24);
      // within a column no kind comes twice, and each column begins with another kind
      col = thing(col, mod(r * 5.0 + floor(h21(vec2(c, 9.0)) * 12.0) + 24.0, 12.0), q, p, unit, floor(seed * 6.0));
    }
  }
  return col;
}
