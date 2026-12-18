vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.55), 0.3);
  float front = box(vec2(p.x, p.y - 0.47), vec2(aspect * 2.0, 0.42));
  col = mix(col, lay(mix(u_pale, own(0.3), 0.35), u_pale, 1.0, front, p, vec2(1.0, 0.0)), cover(front, p));
  col = draw(col, front, p, 0.0035);
  vec2 g = vec2(p.x / 0.36, (p.y - 0.08) / 0.4);
  vec2 q = (fract(g) - 0.5) * vec2(0.36, 0.4);
  if (g.y > 0.0 && g.y < 2.0) {
    float opening = box(q, vec2(0.07, 0.13));
    col = mix(col, lay(own(0.05), own(0.05), 1.0, opening, p, vec2(0.0, 1.0)), cover(opening, p));
    col = draw(col, opening, p, 0.003);
    // the two shutters, swung wide
    float wings = box(vec2(abs(q.x) - 0.115 - 0.006 * sin(BEAT + floor(g.x) * 1.7), q.y), vec2(0.035, 0.13));
    col = mix(col, lay(own(0.62), own(0.62), 1.0, wings, p, vec2(0.0, 1.0)), cover(wings, p));
    col = draw(col, wings, p, 0.003);
  }
  return col;
}
