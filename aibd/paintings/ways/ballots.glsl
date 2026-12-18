vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.55), 0.3);
  // the ballots
  vec2 g = vec2(p.x / 0.33, 0.0);
  float id = floor(g.x);
  float fall = fract(GO * 1.8 + h11(id * 5.0 + 2.0));
  vec2 q = turn((h11(id * 7.0 + 3.0) - 0.5) * 0.5) * (vec2((fract(g.x) - 0.5) * 0.33, p.y - mix(1.05, 0.5, fall)));
  float sheet = box(q, vec2(0.085, 0.115));
  vec3 paper = mix(u_pale, own(0.2), 0.06);
  col = mix(col, lay(paper, paper, 1.0, sheet, p, vec2(0.0, 1.0)), cover(sheet, p));
  col = draw(col, sheet, p, 0.003);
  for (int k = 0; k < 3; k++) {
    float fk = float(k);
    vec2 b = q - vec2(-0.045, 0.06 - 0.06 * fk);
    float tick = abs(box(b, vec2(0.017))) - 0.003;
    col = mix(col, u_deep * 2.6, smoothstep(px, -px, tick));
    col = mix(col, u_deep * 2.6, smoothstep(px, -px, box(b - vec2(0.065, 0.0), vec2(0.038, 0.006))) * 0.55);
    if (abs(fk - floor(h11(id * 9.0 + 4.0) * 3.0)) < 0.5) col = mix(col, accent(0.1) * 0.9, linework(min(seg(b, vec2(-0.014), vec2(0.014)), seg(b, vec2(-0.014, 0.014), vec2(0.014, -0.014))), p, 0.005));
  }
  // the box, with its slot, and the people in line
  float boxD = box(vec2(p.x, p.y - 0.2), vec2(aspect * 2.0, 0.21));
  col = mix(col, lay(own(0.05), own(0.05), 1.0, boxD, p, vec2(1.0, 0.0)), cover(boxD, p));
  col = draw(col, boxD, p, 0.0035);
  float slot = box(vec2((fract(p.x / 0.33) - 0.5) * 0.33, p.y - 0.385), vec2(0.105, 0.012));
  col = mix(col, u_deep * 1.8, cover(slot, p));
  float who = floor(p.x / 0.13);
  vec2 f = vec2((fract(p.x / 0.13) - 0.5) * 0.13, p.y - 0.03);
  float tall = 0.14 + 0.07 * h11(who * 3.0 + 6.0);
  float body = min(box(f - vec2(0.0, tall * 0.5), vec2(0.024, tall * 0.5)) - 0.011, length(f - vec2(0.0, tall + 0.04)) - 0.027);
  col = mix(col, lay(mix(u_pale, own(h11(who * 5.0 + 7.0)), 0.45), u_pale, 1.0, body, p, vec2(0.0, 1.0)), cover(body, p));
  col = draw(col, body, p, 0.0024);
  return col;
}
