float printed(vec2 p) {
  float col0 = floor(p.x / 0.62), x = mod(p.x, 0.62);
  float rows = (0.92 - p.y) / 0.062, row = floor(rows);
  float len = mod(row, 6.0) > 4.5 ? 0.0 : 0.25 + 0.27 * h21(vec2(row, col0));
  if (mod(row, 6.0) < 0.5) len = 0.52;
  float thick = mod(row, 6.0) < 0.5 ? 0.016 : 0.009;
  return max(abs(fract(rows) - 0.5) * 0.062 - thick, max(0.05 - x, x - 0.05 - len));
}
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.3), 0.16);
  if (p.y < 0.06 || p.y > 0.94) return col;
  float off = pow(0.5 + 0.5 * cos(p.x * 1.5 + 0.3 * sin(BEAT * 0.28)), 2.0);
  vec2 slip = vec2(0.03, -0.018) * off;
  col = mix(col, accent(0.1), smoothstep(px, -px, printed(p - slip)) * 0.85);
  col = mix(col, u_deep * 2.4, smoothstep(px, -px, printed(p)) * 0.9);
  return col;
}
