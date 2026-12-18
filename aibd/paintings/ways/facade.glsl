vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(own(0.38) * 0.7, washes(p, 0.5), 0.3);
  vec2 g = vec2(p.x / 0.2, (p.y - 0.03) / 0.235);
  vec2 id = floor(g), q = (fract(g) - 0.5) * vec2(0.2, 0.235);
  float pane = box(q, vec2(0.06, 0.075));
  float home = step(fract(GO * 1.3 + h21(id + 3.0)), 0.6);
  vec3 lit = mix(u_deep * 2.0, mix(accent(0.1), u_pale, 0.25), home);
  col = mix(col, lay(lit, lit, 1.0, pane, p, vec2(0.0, 1.0)), cover(pane, p));
  col = mix(col, u_pale, linework(pane, p, 0.003) * 0.85);
  col = mix(col, u_pale, linework(max(abs(q.x), abs(q.y) - 0.075), p, 0.002) * 0.7);
  float sill = box(q - vec2(0.0, -0.09), vec2(0.075, 0.008));
  col = mix(col, u_pale, cover(sill, p) * 0.8);
  float floors = abs(fract(g.y) - 0.5) * 0.235 - 0.113;
  col = mix(col, u_deep * 2.2, step(0.0, floors) * 0.5);
  return col;
}
