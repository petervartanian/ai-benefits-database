vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.15), 0.35);
  float want = floor(mod(BEAT * 0.2, aspect / 0.085));
  for (int k = 3; k >= 0; k--) {
    float id = floor(p.x / 0.085) - float(k);
    float raised = abs(id - want) < 0.5 ? 0.14 : 0.0;
    vec2 q = p - vec2((id + 0.5) * 0.085 + 0.14, 0.0);
    float tabAt = -0.11 + 0.11 * mod(id, 3.0);
    float card = box(q - vec2(0.0, 0.3 + raised * 0.5), vec2(0.17, 0.34 + raised * 0.5));
    float tab = box(q - vec2(tabAt, 0.68 + raised), vec2(0.05, 0.05));
    float d = min(card, tab);
    vec3 paper = raised > 0.0 ? accent(0.1) : mix(u_pale, own(h11(id * 3.0 + 1.0)), 0.35);
    col = mix(col, lay(paper, paper, 1.0, d, p, vec2(0.0, 1.0)), cover(d, p));
    col = draw(col, d, p, 0.003);
    col = mix(col, u_deep * 2.6, step(abs(q.y - 0.68 - raised), 0.006) * step(abs(q.x - tabAt), 0.03) * 0.7);
  }
  float drawer = box(vec2(p.x, p.y - 0.06), vec2(aspect * 2.0, 0.08));
  col = mix(col, lay(own(0.05) * 0.8, own(0.05), 1.0, drawer, p, vec2(1.0, 0.0)), cover(drawer, p));
  col = draw(col, drawer, p, 0.0035);
  return col;
}
