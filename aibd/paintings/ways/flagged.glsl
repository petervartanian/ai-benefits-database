vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.1), 0.26);
  float row = floor(p.y / 0.25);
  float drift = GO * (mod(row, 2.0) < 0.5 ? 1.0 : -1.0);
  vec2 g = vec2((p.x + drift) / 0.36, p.y / 0.25);
  vec2 id = floor(g), q = (fract(g) - 0.5) * vec2(0.36, 0.25);
  float card = box(q, vec2(0.145, 0.085)) - 0.014;
  float bad = step(h21(id + 3.0), 0.2);
  vec3 face = mix(mix(u_pale, own(h21(id + 5.0)), 0.6), mix(u_pale, own(0.3), 0.15), bad);
  col = mix(col, lay(face, face, 1.0, card, p, vec2(1.0, 0.0)), cover(card, p));
  float chip = box(q - vec2(-0.085, 0.03), vec2(0.028, 0.022));
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, chip) * 0.8);
  float lines = min(abs(q.y + 0.02), abs(q.y + 0.052)) - 0.006;
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, max(lines, abs(q.x - 0.02) - 0.1)) * 0.55);
  col = mix(col, bad > 0.5 ? accent(0.1) : u_line * 1.3, linework(card, p, mix(0.003, 0.0065, bad)));
  // a false payment is struck out
  col = mix(col, accent(0.1), linework(seg(q, vec2(-0.16, -0.1), vec2(0.16, 0.1)), p, 0.008) * bad);
  return col;
}
