vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.5), 0.28);
  vec2 g = vec2(p.x / 0.14, (p.y - 0.02) / 0.24);
  vec2 cellOf = floor(g);
  vec2 q = fract(g) * vec2(0.14, 0.24);
  vec2 slot = floor((q - vec2(0.022, 0.03)) / vec2(0.048, 0.06));
  vec2 d = q - vec2(0.022, 0.03) - (slot + 0.5) * vec2(0.048, 0.06);
  float inCell = step(0.0, slot.x) * step(slot.x, 1.0) * step(0.0, slot.y) * step(slot.y, 2.0);
  float raised = step(h21(cellOf * 7.0 + slot + 3.0), 0.5) * inCell * step(0.12, h21(cellOf + 9.0));
  float dotD = length(d) - 0.017;
  float finger = mod(GO + cellOf.y * 1.3, aspect + 0.6) - 0.3;
  float touched = smoothstep(0.16, 0.0, abs(p.x - finger));
  col = mix(col, mix(u_deep * 2.2, own(0.05), 0.5), smoothstep(px, -px, length(d - vec2(0.004, -0.005)) - 0.017) * raised * 0.5);
  col = mix(col, mix(mix(u_pale, own(0.2), 0.35), accent(0.1), touched), smoothstep(px, -px, dotD) * raised);
  col = mix(col, u_line * 1.3, linework(dotD, p, 0.0018) * raised * 0.8);
  col = mix(col, own(0.38), smoothstep(px, -px, abs(dotD + 0.011) - 0.002) * inCell * (1.0 - raised) * 0.35);
  return col;
}
