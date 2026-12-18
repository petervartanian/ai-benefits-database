// Environment and energy: great leaves, with their ribs, before a sun.
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.25), 0.38);
  float sx = mod(p.x - GO, 2.7) - 1.1;
  float sun = length(vec2(sx, p.y - 0.62)) - 0.33;
  col = lay(col, mix(accent(0.1), u_pale, 0.25), cover(sun, p), sun, p, vec2(0.7, 0.7));
  // the energy: turbines whose blades turn
  float near = floor(p.x / 0.78);
  for (int k = -1; k <= 1; k++) {
    float fk = near + float(k);
    vec2 hub = vec2((fk + 0.5 + 0.3 * (h11(fk * 5.0 + 61.0) - 0.5)) * 0.78, 0.6 + 0.14 * h11(fk * 3.0 + 60.0));
    if (abs(p.x - hub.x) > 0.36) continue;
    float mill = max(abs(p.x - hub.x) - mix(0.015, 0.006, clamp(p.y / hub.y, 0.0, 1.0)), max(-p.y - 0.05, p.y - hub.y));
    for (int b = 0; b < 3; b++) {
      vec2 q = turn(GO / 0.31 + float(b) * 2.0944 + fk) * (p - hub);
      mill = min(mill, max(abs(q.x) - 0.003 - 0.016 * clamp(1.0 - q.y / 0.31, 0.0, 1.0) * smoothstep(0.0, 0.06, q.y), max(-q.y, q.y - 0.31)));
    }
    mill = min(mill, length(p - hub) - 0.02);
    col = lay(col, u_deep * 2.3, smoothstep(px, -px, mill), mill, p, vec2(0.0, 1.0));
  }
  // the environment: one great leaf on its stem
  float L = 2.3;
  float lid = floor((p.x + 0.4) / L), along = fract((p.x + 0.4) / L);
  float mid = 0.3 + 0.05 * sin(along * 3.1416 + lid * 2.0) + 0.015 * sin(BEAT + lid) * along;
  float halfw = 0.33 * pow(max(sin(3.1416 * pow(along, 0.72)), 0.0), 0.8);
  float v = p.y - mid;
  float leaf = abs(v) - halfw;
  float vc = (p.x + 0.4 - abs(v) * 0.85 - 0.3 * v * v) / 0.21;
  vec3 cell = own(h21(vec2(floor(vc), (v > 0.0 ? 1.0 : 0.0) + lid * 7.0)));
  cell = mix(cell, accent(0.1), smoothstep(0.08, -0.1, sun) * 0.5);
  col = mix(col, lay(cell, cell, 1.0, leaf, p, normalize(vec2(1.0, v > 0.0 ? 0.85 : -0.85))), cover(leaf, p));
  col = mix(col, u_line * 1.4, linework((0.5 - abs(fract(vc) - 0.5)) * 0.21, p, 0.0022) * step(leaf, -0.006) * 0.75);
  col = draw(col, leaf, p, 0.0035);
  col = mix(col, u_line * 1.4, linework(v, p, 0.0055));
  return col;
}
