vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.3), 0.3);
  float cx = (floor(p.x / 1.7) + 0.5) * 1.7;
  vec2 q = p - vec2(cx, 0.08);
  float dome = length(q / vec2(1.0, 0.72)) - 0.78;
  float roof = abs(dome * 0.72) - 0.022;
  // the storm: slanting strokes that fall on the canopy and end there
  vec2 s = vec2(p.x + p.y * 0.35 - GO * 0.3, p.y + GO);
  vec2 cellOf = floor(s / vec2(0.055, 0.17));
  float stroke = max(abs(fract(s.x / 0.055) - 0.5) * 0.055 - 0.004, abs(fract(s.y / 0.17) - 0.5) * 0.17 - 0.05 * h21(cellOf) - 0.02);
  col = mix(col, u_deep * 2.4, smoothstep(px, -px, stroke) * step(0.03, dome) * 0.8);
  col = mix(col, lay(own(0.05), own(0.05), 1.0, roof, p, vec2(1.0, 0.0)), cover(max(roof, -q.y), p));
  // the people beneath it
  float id = floor(p.x / 0.14);
  vec2 f = vec2((fract(p.x / 0.14) - 0.5) * 0.14, p.y);
  float tall = 0.16 + 0.12 * h11(id * 3.0 + 4.0);
  float body = min(box(f - vec2(0.0, tall * 0.5), vec2(0.026, tall * 0.5)) - 0.012, length(f - vec2(0.0, tall + 0.045)) - 0.03);
  // a person is drawn whole, and only where the canopy covers the whole of them
  float under = length((vec2((id + 0.5) * 0.14 - cx, tall + 0.07 - 0.08)) / vec2(1.0, 0.72)) - 0.78;
  if (under < -0.14 && abs((id + 0.5) * 0.14 - cx) < 0.6) {
    col = mix(col, lay(h11(id * 5.0) < 0.2 ? accent(0.1) : own(h11(id * 7.0 + 1.0)), own(0.3), 1.0, body, p, vec2(0.0, 1.0)), cover(body, p));
    col = draw(col, body, p, 0.0026);
  }
  return col;
}
