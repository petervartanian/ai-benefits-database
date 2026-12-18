vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.28);
  float heat = 0.0, ring = 1.0;
  vec2 zone = floor(p / 0.95);
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
    vec2 z = zone + vec2(float(i), float(j));
    vec2 c = (z + 0.2 + 0.6 * h22(z + 3.0)) * 0.95;
    float grown = 0.75 + 0.25 * sin(BEAT + 6.283 * h21(z + 5.0));
    float d = length(p - c);
    heat = max(heat, exp(-d * d / (0.035 * grown)));
    if (abs(d - 0.3) < abs(ring)) ring = d - 0.3;
    float spin = atan(p.y - c.y, p.x - c.x) + GO / 0.3;
    if (abs(d - 0.3) < 0.02) col = mix(col, u_line * 1.6, linework(d - 0.3, p, 0.0024) * step(0.45, fract(spin / 6.283 * 26.0)) * 0.8);
  }
  vec2 cell = floor(p / 0.07), q = (fract(p / 0.07) - 0.5) * 0.07;
  float place = length(q) - (0.011 + 0.014 * heat);
  vec3 paint = mix(mix(u_pale, own(0.2), 0.5), own(0.05 + 0.3 * h21(cell)), smoothstep(0.1, 0.5, heat));
  col = lay(col, paint, cover(place, p), place, p, vec2(1.0, 0.0));
  col = mix(col, u_line * 1.3, linework(place, p, 0.0016) * heat * 0.8);
  return col;
}
