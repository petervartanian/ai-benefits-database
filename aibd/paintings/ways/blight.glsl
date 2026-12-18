vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.7), 0.3);
  // the leaf's blade fills the upper part; its veins run from a midrib
  float mid = 0.66 + 0.04 * sin(p.x * 1.4);
  float v = p.y - mid;
  float blade = abs(v) - 0.3;
  float vc = (p.x - abs(v) * 0.9) / 0.19;
  vec3 green = own(0.3 + 0.1 * mod(floor(vc), 2.0));
  col = mix(col, lay(green, green, 1.0, blade, p, vec2(1.0, v > 0.0 ? 0.8 : -0.8)), cover(blade, p));
  col = mix(col, u_line * 1.4, linework((0.5 - abs(fract(vc) - 0.5)) * 0.19, p, 0.002) * step(blade, -0.006) * 0.7);
  col = mix(col, u_line * 1.4, linework(v, p, 0.005));
  col = draw(col, blade, p, 0.0035);
  // the spots, and the ring round each one that was caught
  vec2 cellOf = floor(p / 0.3);
  vec2 at = (cellOf + 0.25 + 0.5 * h22(cellOf + 2.0)) * 0.3;
  float sick = step(h21(cellOf + 4.0), 0.5) * step(blade, -0.05);
  float spot = length(p - at) - 0.03 - 0.012 * vnoise(p * 40.0);
  col = mix(col, u_deep * 2.2, smoothstep(px, -px, spot) * sick * 0.85);
  float ring = abs(length(p - at) - 0.07 - 0.006 * sin(BEAT + cellOf.x)) - 0.005;
  col = mix(col, accent(0.1), smoothstep(px, -px, ring) * sick);
  // the herd's tags
  float id = floor(p.x / 0.2);
  vec2 q = vec2((fract(p.x / 0.2) - 0.5) * 0.2, p.y - 0.15);
  float tag = min(box(q, vec2(0.06, 0.07)) - 0.015, box(q - vec2(0.0, 0.1), vec2(0.022, 0.03)) - 0.008);
  float marked = step(h11(id * 3.0 + 7.0), 0.22);
  vec3 paint = marked > 0.5 ? accent(0.1) : mix(u_pale, own(h11(id * 5.0 + 8.0)), 0.4);
  col = mix(col, lay(paint, paint, 1.0, tag, p, vec2(0.0, 1.0)), cover(tag, p));
  col = draw(col, tag, p, 0.003);
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, length(q - vec2(0.0, 0.1)) - 0.01));
  col = mix(col, u_deep * 2.6, step(abs(q.y + 0.01), 0.006) * step(abs(q.x), 0.035) * 0.6);
  return col;
}
