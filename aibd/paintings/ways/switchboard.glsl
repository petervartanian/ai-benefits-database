vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_deep * 2.8, washes(p, 0.8), 0.25);
  vec2 g = p / 0.125;
  vec2 id = floor(g), q = (fract(g) - 0.5) * 0.125;
  float socket = length(q) - 0.026;
  float lit = step(0.55, fract(GO * 1.3 + h21(id + 3.0)));
  col = mix(col, mix(u_deep * 1.6, accent(0.1), lit * step(h21(id + 5.0), 0.4)), smoothstep(px, -px, socket));
  col = mix(col, mix(u_pale, own(0.2), 0.3), smoothstep(px, -px, abs(socket) - 0.005));
  // the cords: each hangs from one socket to another
  float near = floor(p.x / 0.5);
  for (int k = -1; k <= 1; k++) {
    float fk = near + float(k);
    vec2 a = vec2((fk + 0.2 + 0.3 * h11(fk * 3.0 + 1.0)) * 0.5, 0.56 + 0.125 * floor(h11(fk * 5.0 + 2.0) * 3.0));
    vec2 b = a + vec2(0.375 + 0.25 * h11(fk * 7.0 + 3.0), -0.125 * floor(h11(fk * 9.0 + 4.0) * 3.0));
    a = (floor(a / 0.125) + 0.5) * 0.125; b = (floor(b / 0.125) + 0.5) * 0.125;
    float t = clamp((p.x - a.x) / (b.x - a.x), 0.0, 1.0);
    float y = mix(a.y, b.y, t) - 0.3 * 4.0 * t * (1.0 - t) * (0.5 + 0.3 * h11(fk * 11.0));
    float cord = abs(p.y - y) / sqrt(1.0 + 1.4 * (1.0 - 2.0 * t) * (1.0 - 2.0 * t));
    col = mix(col, own(h11(fk * 13.0 + 5.0)), smoothstep(px, -px, cord - 0.011) * step(a.x, p.x) * step(p.x, b.x));
    float plugs = min(length(p - a), length(p - b)) - 0.02;
    col = mix(col, mix(u_pale, own(0.2), 0.2), smoothstep(px, -px, plugs));
  }
  return col;
}
