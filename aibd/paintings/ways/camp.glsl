vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.35), 0.42);
  // the tents: each a ridge and two slopes
  float above = p.y > 0.5 ? 1.0 : -1.0;
  vec2 g = vec2(p.x / 0.3, (abs(p.y - 0.5) - 0.13) / 0.2);
  vec2 id = floor(g), q = (fract(g) - 0.5) * vec2(0.3, 0.2);
  if (g.y > 0.0) {
    float tent = box(q, vec2(0.115, 0.07));
    vec3 cloth = mix(u_pale, own(h21(id + above * 9.0)), 0.55);
    col = mix(col, lay(cloth * (q.y > 0.0 ? 1.0 : 0.82), cloth, 1.0, tent, p, vec2(0.0, 1.0)), cover(tent, p));
    col = draw(col, tent, p, 0.003);
    col = mix(col, u_line * 1.3, linework(q.y, p, 0.0018) * step(tent, -0.004) * 0.7);
  }
  // the road, and the trucks that carry crates of aid
  float road = abs(p.y - 0.5) - 0.085;
  col = mix(col, mix(u_pale, own(0.3), 0.2), cover(road, p) * 0.8);
  float u = p.x - GO;
  float tid = floor(u / 0.62);
  vec2 t = vec2((fract(u / 0.62) - 0.5) * 0.62, p.y - 0.5);
  if (h11(tid * 3.0 + 2.0) < 0.8) {
    float bed = box(t - vec2(-0.03, 0.0), vec2(0.13, 0.05));
    col = mix(col, lay(u_deep * 2.8, u_deep * 2.8, 1.0, bed, p, vec2(1.0, 0.0)), cover(bed, p));
    vec2 c = vec2(mod(t.x + 0.16, 0.085) - 0.0425, t.y);
    float crate = max(box(c, vec2(0.032, 0.034)), abs(t.x + 0.03) - 0.125);
    col = mix(col, lay(accent(0.1), accent(0.1), 1.0, crate, p, vec2(1.0, 0.0)), cover(crate, p));
    col = draw(col, crate, p, 0.002);
    float cab = box(t - vec2(0.15, 0.0), vec2(0.045, 0.045)) - 0.008;
    col = mix(col, lay(own(0.05), own(0.05), 1.0, cab, p, vec2(1.0, 0.0)), cover(cab, p));
    col = draw(col, cab, p, 0.0026);
    col = draw(col, bed, p, 0.0026);
  }
  return col;
}
