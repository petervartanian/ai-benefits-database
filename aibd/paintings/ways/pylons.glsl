vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.4);
  float span = 0.95;
  float id = floor(p.x / span), t = fract(p.x / span);
  // three lines that sag between the pylons, and the current as lights that travel
  for (int k = 0; k < 3; k++) {
    float fk = float(k);
    float y = 0.84 - 0.16 * fk - (0.2 + 0.03 * fk) * 4.0 * t * (1.0 - t) * 0.5;
    col = mix(col, u_deep * 2.6, linework(p.y - y, p, 0.0032));
    float bead = abs(fract(t * 3.0 - GO * 3.15 + fk * 0.3) - 0.5) / 3.0 * span;
    col = mix(col, accent(0.1), smoothstep(0.02, 0.0, length(vec2(bead, p.y - y))) );
  }
  // the pylon: a lattice tower with three arms
  vec2 q = vec2((fract(p.x / span + 0.5) - 0.5) * span, p.y);
  float girth = mix(0.075, 0.018, clamp(q.y / 0.9, 0.0, 1.0));
  float tower = max(abs(abs(q.x) - girth) - 0.0045, q.y - 0.9);
  float braces = max(abs(fract(q.y / 0.14 + abs(q.x) / (girth * 2.0)) - 0.5) * 0.14 - 0.004, max(abs(q.x) - girth, q.y - 0.9));
  float arms = max(abs(mod(q.y - 0.52, 0.16) - 0.08) - 0.005, max(abs(q.x) - 0.13, max(0.5 - q.y, q.y - 0.88)));
  col = mix(col, own(0.05) * 0.8, smoothstep(px, -px, min(tower, min(braces, arms))));
  return col;
}
