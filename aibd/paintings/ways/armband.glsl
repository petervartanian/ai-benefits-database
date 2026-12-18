vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.7), 0.3);
  float mid = 0.52 + 0.1 * sin(p.x * 1.6 + 0.2 * sin(BEAT));
  float slope = 0.16 * cos(p.x * 1.6);
  float v = (p.y - mid) / sqrt(1.0 + slope * slope);
  float band = abs(v) - 0.15;
  float u = p.x + GO;
  float zone = mod(floor(u / 0.55), 3.0);
  vec3 paint = zone < 0.5 ? own(0.05) : zone < 1.5 ? accent(0.1) : mix(u_pale, own(0.3), 0.35);
  col = mix(col, lay(paint, paint, 1.0, band, p, vec2(1.0, slope)), cover(band, p));
  col = draw(col, band, p, 0.0035);
  // the measure's marks along its upper edge
  float tick = abs(fract(u / 0.055) - 0.5) * 0.055;
  float longer = step(abs(fract(u / 0.275 + 0.5) - 0.5), 0.1);
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, max(tick - 0.004, max(0.15 - mix(0.05, 0.09, longer) - v, v - 0.15))) * step(band, 0.0));
  // the window through which the arm's measure is read
  float wx = (floor(p.x / 1.5) + 0.5) * 1.5;
  float window0 = abs(box(vec2(p.x - wx, v + 0.02), vec2(0.06, 0.07))) - 0.007;
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, window0));
  // the forecast: a dashed line that runs on ahead
  float ahead = abs(p.y - 0.12 - 0.06 * sin(p.x * 1.6 + 1.0)) - 0.006;
  col = mix(col, own(0.05), smoothstep(px, -px, ahead) * step(0.45, fract((p.x - GO) / 0.09)));
  return col;
}
