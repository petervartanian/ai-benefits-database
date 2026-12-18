vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_deep * 1.8, washes(p, 0.1), 0.25);
  vec2 q = p - vec2(aspect * 0.5, 0.5);
  float pulse = 0.85 + 0.15 * sin(BEAT);
  for (int i = 4; i >= 0; i--) {
    float fi = float(i);
    vec2 size = vec2(aspect * 0.5 * (0.2 + 0.19 * fi), 0.1 + 0.095 * fi);
    float wall = box(q, size) - 0.02;
    col = mix(col, mix(u_deep * 2.2, own(0.12 + 0.17 * fi), 0.75 - 0.1 * fi), cover(wall, p));
    col = mix(col, u_pale, linework(wall, p, 0.003) * 0.75);
    // the gate of this wall
    float gate = box(vec2(abs(q.x) - size.x - 0.02, q.y), vec2(0.012, 0.045));
    col = mix(col, u_pale, smoothstep(px, -px, gate) * 0.85);
  }
  float core = box(q, vec2(aspect * 0.06, 0.05)) - 0.02;
  col = mix(col, accent(0.1) * pulse, cover(core, p));
  col += accent(0.1) * 0.25 * pulse * exp(-max(core, 0.0) * 14.0);
  return col;
}
