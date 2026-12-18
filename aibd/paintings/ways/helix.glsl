vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_deep * 1.6, washes(p, 0.6), 0.25);
  float ph = p.x * 3.6 - GO * 3.6;
  float y1 = 0.5 + 0.3 * sin(ph), y2 = 0.5 - 0.3 * sin(ph);
  float depth = cos(ph);
  // the rungs, each of two halves
  float rung = abs(fract(p.x / 0.11) - 0.5) * 0.11;
  float rungId = floor(p.x / 0.11);
  float rph = (rungId + 0.5) * 0.11 * 3.6 - GO * 3.6;
  float ya = 0.5 + 0.3 * sin(rph), yb = 0.5 - 0.3 * sin(rph);
  float bar = max(rung - 0.014, max(min(ya, yb) - p.y, p.y - max(ya, yb)));
  vec3 half0 = p.y > 0.5 ? own(h11(rungId * 3.0 + 1.0)) : (h11(rungId * 5.0 + 2.0) < 0.3 ? accent(0.1) : own(h11(rungId * 7.0 + 3.0) + 0.4));
  col = mix(col, half0 * (0.6 + 0.4 * abs(cos(rph))), smoothstep(px, -px, bar));
  // the two strands; the nearer one passes in front
  float s1 = abs(p.y - y1) / sqrt(1.0 + 1.17 * cos(ph) * cos(ph)) - 0.03;
  float s2 = abs(p.y - y2) / sqrt(1.0 + 1.17 * cos(ph) * cos(ph)) - 0.03;
  vec3 c1 = mix(u_pale, own(0.3), 0.35), c2 = mix(u_pale, own(0.62), 0.6);
  if (depth > 0.0) {
    col = mix(col, c2 * 0.75, smoothstep(px, -px, s2));
    col = mix(col, c1, smoothstep(px, -px, s1));
  } else {
    col = mix(col, c1 * 0.75, smoothstep(px, -px, s1));
    col = mix(col, c2, smoothstep(px, -px, s2));
  }
  return col;
}
