vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_deep * 1.6, washes(p, 0.6), 0.25);
  float front = mod(GO, aspect + 0.6) - 0.2;
  vec2 g = vec2(p.x / 0.13, (p.y - 0.035) / 0.13);
  vec2 id = floor(g), q = (fract(g) - 0.5) * 0.13;
  if (id.y < 6.0 && id.y >= 0.0) {
    float well = length(q) - 0.045;
    float filled = step((id.x + 0.5) * 0.13, front);
    vec3 liquid = h21(id + 3.0) < 0.2 ? accent(0.1) : own(h21(id + 5.0));
    col = mix(col, mix(u_deep * 1.2, liquid, filled), smoothstep(px, -px, well));
    col = mix(col, mix(u_pale, own(0.3), 0.4), smoothstep(px, -px, abs(well) - 0.0045));
  }
  // the pipettes: one for each row, at the column that is being filled
  float tips = max(abs(q.y) - 0.012, max(front - 0.02 - p.x, p.x - front - 0.3));
  float taper = max(abs(q.y) - 0.012 * clamp((p.x - front + 0.02) / 0.08, 0.15, 1.0), max(front - 0.02 - p.x, p.x - front - 0.3));
  if (id.y < 6.0 && id.y >= 0.0) col = mix(col, u_pale, smoothstep(px, -px, taper) * 0.85);
  return col;
}
