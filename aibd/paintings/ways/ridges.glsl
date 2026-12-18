float ridgeField(vec2 p) {
  float cx = (floor(p.x / 2.4) + 0.5) * 2.4;
  float bump = exp(-(p.x - cx) * (p.x - cx) / 0.38);
  return (p.y + 0.12) / (0.34 + 0.66 * bump) + 0.05 * vnoise(p * 2.3) + 0.012 * sin(p.x * 9.0);
}
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_deep * 1.9, washes(p, 0.1), 0.3);
  float f = ridgeField(p), e = 0.002;
  float grad = length(vec2(ridgeField(p + vec2(e, 0.0)) - f, ridgeField(p + vec2(0.0, e)) - f)) / e;
  float level = f * 17.0;
  float away = (0.5 - abs(fract(level) - 0.5)) / 17.0 / max(grad, 0.2);
  // a ridge breaks here and there, as the ridges of a finger do
  float whole = step(0.13, vnoise(vec2(floor(level + 0.5) * 7.3, p.x * 2.6)));
  float scan = mod(GO, aspect + 0.6) - 0.3;
  float read = smoothstep(0.5, 0.0, scan - p.x) * step(p.x, scan);
  col = mix(col, mix(mix(u_pale, own(0.3), 0.45), u_pale, read), linework(away, p, 0.0052) * whole * (0.55 + 0.45 * read));
  col = mix(col, u_pale, smoothstep(0.012, 0.0, abs(p.x - scan)) * 0.55);
  // the marks: small squares where ridges end
  vec2 cellOf = floor(p / 0.3);
  vec2 at = (cellOf + 0.2 + 0.6 * h22(cellOf + 4.0)) * 0.3;
  float mark = abs(box(p - at, vec2(0.024))) - 0.004;
  col = mix(col, accent(0.1), smoothstep(px, -px, mark) * step(at.x, scan) * step(h21(cellOf + 6.0), 0.55));
  return col;
}
