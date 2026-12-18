vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.15), 0.3);
  vec2 q = vec2((fract(p.x / 0.9) - 0.5) * 0.9, p.y - 0.2);
  for (int k = 4; k >= 0; k--) {
    float fk = float(k);
    float lift = 0.06 + 0.07 * fk + 0.012 * sin(BEAT + fk);
    float leaf = max(abs(q.y - lift * (abs(q.x) / 0.36) * (2.0 - abs(q.x) / 0.36) - 0.02 * fk) - 0.012, abs(q.x) - 0.36 + 0.02 * fk);
    col = mix(col, lay(mix(u_pale, own(0.2 + 0.1 * fk), 0.2 + 0.1 * fk), u_pale, 1.0, leaf, p, vec2(1.0, 0.0)), cover(leaf, p));
    col = draw(col, leaf, p, 0.003);
  }
  float spine = box(q - vec2(0.0, 0.0), vec2(0.012, 0.05));
  col = mix(col, u_deep * 2.6, cover(spine, p));
  return col;
}
