vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.55), 0.22);
  vec2 g = vec2(p.x / 0.3, (p.y - 0.06) / 0.22);
  vec2 id = floor(g), q = (fract(g) - 0.5) * vec2(0.3, 0.22);
  // the table's rules
  col = mix(col, own(0.38), linework((0.5 - abs(fract(g.y) - 0.5)) * 0.22, p, 0.0016) * 0.5);
  col = mix(col, own(0.38), linework((0.5 - abs(fract(g.x / 4.0) - 0.5)) * 1.2, p, 0.0022) * 0.6);
  // how many strokes this place holds by now
  float full = floor(h21(id + 3.0) * 6.0);
  float count = min(5.0, full + step(0.5, fract(GO * 1.3 + h21(id + 9.0))));
  vec3 ink = h21(id + 5.0) < 0.14 ? accent(0.1) * 0.85 : u_deep * 2.6;
  for (int k = 0; k < 4; k++) {
    float fk = float(k);
    if (fk >= count) break;
    float x0 = -0.075 + 0.05 * fk + 0.006 * (h21(id + fk) - 0.5);
    col = mix(col, ink, linework(seg(q, vec2(x0 - 0.006, -0.062), vec2(x0 + 0.006, 0.062)), p, 0.0055));
  }
  if (count > 4.5) col = mix(col, ink, linework(seg(q, vec2(-0.115, -0.04), vec2(0.115, 0.045)), p, 0.0055));
  return col;
}
