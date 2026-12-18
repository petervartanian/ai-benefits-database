vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.25), 0.34);
  float near = floor(p.x / 0.7);
  for (int k = -1; k <= 1; k++) {
    float fk = near + float(k);
    vec2 hub = vec2((fk + 0.5 + 0.3 * (h11(fk * 5.0 + 61.0) - 0.5)) * 0.7, 0.55 + 0.14 * h11(fk * 3.0 + 60.0));
    if (abs(p.x - hub.x) > 0.36) continue;
    float mill = max(abs(p.x - hub.x) - mix(0.02, 0.009, clamp(p.y / hub.y, 0.0, 1.0)), max(-p.y - 0.05, p.y - hub.y));
    for (int b = 0; b < 3; b++) {
      vec2 q = turn(GO / 0.31 + float(b) * 2.0944 + fk) * (p - hub);
      mill = min(mill, max(abs(q.x) - 0.005 - 0.02 * clamp(1.0 - q.y / 0.31, 0.0, 1.0) * smoothstep(0.0, 0.06, q.y), max(-q.y, q.y - 0.31)));
    }
    mill = min(mill, length(p - hub) - 0.026);
    col = mix(col, lay(own(0.05), own(0.05), 1.0, mill, p, vec2(0.0, 1.0)), cover(mill, p));
    col = draw(col, mill, p, 0.003);
  }
  return col;
}
