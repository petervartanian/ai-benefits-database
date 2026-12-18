float troubled(float x, float i) {
  float storm = pow(0.5 + 0.5 * cos(x * 1.25 - 0.6 + 0.3 * sin(BEAT * 0.23)), 3.0);
  return storm * (0.06 * sin(x * 21.0 + i * 1.7 + BEAT) + 0.035 * sin(x * 47.0 - i * 2.3 - BEAT)) + (1.0 - storm) * 0.006 * sin(x * 3.0 + i);
}
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.3);
  float row = floor(p.y / 0.125);
  for (int k = -1; k <= 1; k++) {
    float i = row + float(k);
    if (i < 0.0 || i > 7.0) continue;
    float y = (i + 0.5) * 0.125 + troubled(p.x, i);
    float slope = (troubled(p.x + 0.002, i) - troubled(p.x - 0.002, i)) / 0.004;
    float away = abs(p.y - y) / sqrt(1.0 + slope * slope);
    col = trace(col, away, p, 0.0055, mix(own(0.05 + 0.12 * i), u_deep * 2.4, 0.25));
  }
  return col;
}
