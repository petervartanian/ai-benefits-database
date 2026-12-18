// Science and foresight: bodies that travel on their orbits.
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_deep * 1.5, washes(p, 0.6), 0.3);
  float grid = min(abs(fract(p.x / 0.25 + 0.5) - 0.5), abs(fract(p.y / 0.25 + 0.5) - 0.5)) * 0.25;
  col = mix(col, u_pale, linework(grid, p, 0.0011) * 0.12);
  vec2 sc = floor(p / 0.085);
  if (h21(sc + 9.0) < 0.45) {
    vec2 sp = (sc + 0.2 + 0.6 * h22(sc)) * 0.085;
    float star = length(p - sp) - 0.0035 * (0.5 + h21(sc + 5.0));
    col = mix(col, u_pale, smoothstep(px, -px, star) * (0.45 + 0.35 * sin(BEAT * 2.0 + 6.283 * h21(sc + 1.0))));
  }
  float P = 1.18;
  float near = floor(p.x / P);
  for (int k = -1; k <= 1; k++) {
    float fk = near + float(k);
    vec2 c = vec2((fk + 0.5) * P, 0.52 + 0.08 * (h11(fk * 5.0 + 2.0) - 0.5));
    if (abs(p.x - c.x) > 0.88) continue;
    for (int j = 0; j < 3; j++) {
      float fj = float(j);
      float a = 0.27 + 0.25 * fj + 0.04 * h11(fk * 13.0 + fj), b = min(a * (0.42 + 0.22 * h11(fk * 17.0 + fj * 3.0)), 0.39);
      float lean = (h11(fk * 7.0 + fj * 5.0 + 3.0) - 0.5) * (0.5 - 0.17 * fj);
      vec2 q = turn(lean) * (p - c);
      vec2 e = q / vec2(a, b);
      float le = length(e);
      float d = (le - 1.0) * le / max(length(e / vec2(a, b)), 0.001);
      if (abs(d) > 0.06) continue;
      float way = h11(fk * 19.0 + fj) < 0.5 ? 1.0 : -1.0;
      float phi = GO / a * way + 6.283 * h11(fk * 23.0 + fj * 7.0);
      float ahead = mod((atan(e.y, e.x) - phi) * way, 6.283);
      float coming = step(ahead, 2.0);
      float ln = linework(d, p, 0.003);
      // the observed path fades with its age; the path to come is dashed
      float old = clamp(1.0 - (6.283 - ahead) / 2.6, 0.0, 1.0);
      col = mix(col, mix(u_pale, own(h11(fk + fj * 5.0)), 0.3), ln * (0.2 + 0.65 * old) * (1.0 - coming));
      col = mix(col, accent(0.2) * 1.15, ln * coming * step(0.42, fract(ahead * a / 0.085)));
      float r = 0.02 + 0.016 * h11(fk * 29.0 + fj);
      for (int g = 1; g <= 2; g++) {
        float fa = phi + way * 0.8 * float(g);
        float ring = abs(length(q - vec2(a * cos(fa), b * sin(fa))) - r);
        col = mix(col, accent(0.2) * 1.15, linework(ring, p, 0.0022) * (1.0 - 0.28 * float(g)));
      }
      float moon = length(q - vec2(a * cos(phi), b * sin(phi))) - r;
      col = lay(col, own(h11(fk * 37.0 + fj)) * 1.25, cover(moon, p), moon, p, vec2(1.0, 0.0));
      col = draw(col, moon, p, 0.002);
    }
    float sun = length(p - c) - (0.06 + 0.025 * h11(fk * 9.0));
    if (sun > 0.3) continue;
    vec3 fire = own(h11(fk * 11.0 + 4.0)) * 1.2;
    col += fire * 0.22 * exp(-max(sun, 0.0) * 20.0);
    col = lay(col, fire, cover(sun, p), sun, p, vec2(0.7, 0.7));
    col = draw(col, sun, p, 0.003);
  }
  // the graduated limb along the foot of the chart
  if (p.y < 0.09) {
    float limb = p.y - 0.055;
    col = lay(col, accent(0.1) * 0.95, cover(limb, p), limb, p, vec2(1.0, 0.0));
    col = draw(col, limb, p, 0.0028);
    float tx = abs(fract(p.x / 0.05 + 0.5) - 0.5) * 0.05;
    float major = step(abs(fract(p.x / 0.25 + 0.5) - 0.5) * 0.25, 0.012);
    col = mix(col, u_line * 1.3, linework(tx, p, 0.0014) * step(mix(0.03, 0.012, major), p.y) * step(limb, -0.004) * 0.85);
  }
  return col;
}
