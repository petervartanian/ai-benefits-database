vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.15), 0.2);
  float rows = p.y / 0.2, row = floor(rows);
  float base = (row + 0.3) * 0.2;
  col = mix(col, own(0.33), linework(p.y - base, p, 0.0016) * 0.5);
  col = mix(col, own(0.33), linework(p.y - base - 0.09, p, 0.0012) * 0.25);
  col = mix(col, accent(0.1), linework(p.x - 0.16, p, 0.002) * 0.6);
  // the written line reaches as far as the pen has come
  float pen = mod(GO + row * 0.9, aspect + 0.8);
  float kind = mod(row, 3.0);
  float x = p.x - 0.22;
  float y = kind < 0.5 ? 0.045 * (1.0 - cos(x * 42.0)) : kind < 1.5 ? 0.09 * abs(sin(x * 21.0)) : 0.045 + 0.045 * sin(x * 30.0) * cos(x * 9.0);
  float slope = kind < 0.5 ? 0.045 * 42.0 * sin(x * 42.0) : kind < 1.5 ? 0.09 * 21.0 * cos(x * 21.0) : 1.35 * cos(x * 30.0);
  float away = abs(p.y - base - y) / sqrt(1.0 + slope * slope);
  col = mix(col, u_deep * 2.5, linework(away, p, 0.0048) * step(0.22, p.x) * step(p.x, pen));
  return col;
}
