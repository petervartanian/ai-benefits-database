float shake(float x, float i) {
  float front = mod(GO + 0.4, 2.6) + i * 0.1;
  float sum = 0.0;
  for (int k = -1; k <= 1; k++) {
    float d = x - front - float(k) * 2.6;
    sum += exp(-d * d / 0.022) * sin(d * 64.0 + i) * step(d, 0.25) + 0.25 * exp(-(d + 0.5) * (d + 0.5) / 0.09) * sin(d * 37.0 + i * 2.0);
  }
  return 0.045 * sum + 0.004 * sin(x * 31.0 + i * 5.0 + BEAT);
}
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.35), 0.3);
  float row = floor(p.y / 0.111);
  for (int k = -1; k <= 1; k++) {
    float i = row + float(k);
    if (i < 0.0 || i > 8.0) continue;
    float y = (i + 0.5) * 0.111 + shake(p.x, i);
    float slope = (shake(p.x + 0.0015, i) - shake(p.x - 0.0015, i)) / 0.003;
    col = trace(col, abs(p.y - y) / sqrt(1.0 + slope * slope), p, 0.0036, mix(u_deep * 2.4, own(0.1 * i), 0.35));
  }
  // the warning: a line that reaches each place before the tremor does
  float front = mod(GO + 0.4, 2.6) + p.y * 0.9 + 0.42;
  float ahead = abs(mod(p.x - front + 1.3, 2.6) - 1.3);
  col = mix(col, accent(0.1), linework(ahead, p, 0.005) * step(0.35, fract(p.y / 0.07)) * 0.95);
  return col;
}
