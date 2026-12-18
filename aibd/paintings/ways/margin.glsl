vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.4);
  // the costs
  float row = floor((p.y - 0.56) / 0.11);
  if (p.y > 0.56 && row < 4.0) {
    float y = (fract((p.y - 0.56) / 0.11) - 0.5) * 0.11;
    float x = mod(p.x, 1.3);
    float len = 0.7 + 0.4 * h21(vec2(row, floor(p.x / 1.3)));
    float cut = len * (0.55 + 0.2 * h21(vec2(row + 4.0, floor(p.x / 1.3))));
    float kept = max(abs(y) - 0.034, max(0.06 - x, x - cut));
    col = mix(col, lay(own(0.05 + 0.2 * row), own(0.05), 1.0, kept, p, vec2(1.0, 0.0)), cover(kept, p));
    col = draw(col, kept, p, 0.003);
    float gone = max(abs(y) - 0.034, max(cut + 0.03 - x, x - len));
    col = mix(col, u_deep * 2.6, linework(gone, p, 0.002) * step(0.5, fract((x + y) / 0.03)) * 0.7);
    col = mix(col, accent(0.1), linework(max(abs(x - cut - 0.015), abs(y) - 0.05), p, 0.005));
  }
  // the takings
  float pile = floor(p.x / 0.16);
  vec2 q = vec2((fract(p.x / 0.16) - 0.5) * 0.16, p.y - 0.03);
  float count = 1.0 + mod(pile, 9.0);
  float cj = floor(q.y / 0.048);
  if (cj >= 0.0 && cj < count && p.y < 0.5) {
    float coin = box(vec2(q.x, q.y - (cj + 0.5) * 0.048), vec2(0.058, 0.017)) - 0.005;
    vec3 metal = (cj > count - 2.5 ? accent(0.1) : own(0.05 + 0.4 * h21(vec2(pile, cj)))) * (1.0 + 0.1 * sin(p.x * 3.0 - BEAT));
    col = mix(col, lay(metal, metal, 1.0, coin, p, vec2(1.0, 0.0)), cover(coin, p));
    col = draw(col, coin, p, 0.0022);
  }
  return col;
}
