vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.55), 0.3);
  // the tape
  float mid = 0.7 + 0.03 * sin(p.x * 2.4 + BEAT);
  float tapeD = abs(p.y - mid) - 0.2;
  vec3 paper = mix(u_pale, own(0.2), 0.05);
  col = mix(col, lay(paper, paper, 1.0, tapeD, p, vec2(1.0, 0.0)), cover(tapeD, p));
  col = draw(col, tapeD, p, 0.003);
  float u = p.x + GO;
  float item = floor(u / 0.09);
  float within = (fract(u / 0.09) - 0.5) * 0.09;
  float total = step(mod(item, 7.0), 0.5);
  float len = total > 0.5 ? 0.3 : 0.08 + 0.18 * h11(item * 3.0 + 1.0);
  float entry = max(abs(within) - mix(0.01, 0.018, total), max(mid + 0.16 - len - p.y, p.y - mid - 0.16));
  col = mix(col, total > 0.5 ? own(0.05) : u_deep * 2.6, smoothstep(px, -px, entry) * step(tapeD, -0.01) * mix(0.55, 1.0, total));
  // the coins that came back
  float pile = floor(p.x / 0.22);
  vec2 q = vec2((fract(p.x / 0.22) - 0.5) * 0.22, p.y - 0.03);
  float count = floor(2.0 + 7.0 * fract(pile * 0.137 + 0.2 * sin(pile * 0.9)));
  float cj = floor(q.y / 0.045);
  if (cj >= 0.0 && cj < count && p.y < 0.46) {
    float coin = box(vec2(q.x - (h21(vec2(pile, cj)) - 0.5) * 0.012, q.y - (cj + 0.5) * 0.045), vec2(0.078, 0.016)) - 0.005;
    vec3 metal = h21(vec2(pile, cj + 9.0)) < 0.55 ? accent(0.1 + 0.6 * h21(vec2(cj, pile))) : own(0.05 + 0.3 * h21(vec2(pile, cj)));
    col = mix(col, lay(metal, metal, 1.0, coin, p, vec2(1.0, 0.0)), cover(coin, p));
    col = draw(col, coin, p, 0.0022);
  }
  return col;
}
