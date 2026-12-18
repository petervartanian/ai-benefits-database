vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.15), 0.24);
  float row = floor(p.y / 0.2);
  float style = mod(row, 4.0);
  float drift = GO * (mod(row, 2.0) < 0.5 ? 1.0 : -1.0);
  vec2 g = vec2((p.x + drift) / 0.115, p.y / 0.2);
  vec2 id = floor(g), q = (fract(g) - 0.5) * vec2(0.115, 0.2);
  float gap = step(h21(id + 3.0), 0.14);
  float away = 1.0;
  for (int k = 0; k < 3; k++) {
    float fk = float(k);
    vec2 a = (h22(id + fk * 7.0 + 1.0) - 0.5) * vec2(0.07, 0.11), b = (h22(id + fk * 11.0 + 2.0) - 0.5) * vec2(0.07, 0.11);
    if (style < 0.5) { a = floor(a / 0.035 + 0.5) * 0.035; b = floor(b / 0.035 + 0.5) * 0.035; away = min(away, seg(q, a, b)); }
    else if (style < 1.5) away = min(away, abs(length(q - a * 0.6) - 0.018 - 0.02 * h21(id + fk)));
    else if (style < 2.5) away = min(away, min(seg(q, a, vec2(b.x, a.y)), length(q - b) - 0.006));
    else away = min(away, seg(q, vec2(a.x, -0.05), vec2(b.x * 0.3 + a.x, 0.05)));
  }
  if (style > 2.5) away = min(away, abs(q.y - 0.055));
  vec3 ink = h21(vec2(row, 9.0)) < 0.3 ? own(0.05) : u_deep * 2.5;
  col = mix(col, ink, linework(away, p, 0.0052) * (1.0 - gap));
  return col;
}
