vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.25), 0.38);
  vec2 g = vec2(p.x + 0.1 * p.y, p.y - 0.04);
  vec2 room = vec2(0.34, 0.46);
  vec2 pid = floor(g / room), pf = (fract(g / room) - 0.5) * room;
  float panel = box(pf, room * 0.5 - 0.014);
  vec3 glass = mix(u_deep * 2.4, own(h21(pid + 3.0)), 0.36);
  float sx = mod(p.x - GO, 1.7) - 0.85;
  float glint = exp(-(sx * sx + (p.y - 0.62) * (p.y - 0.62)) / 0.05);
  glass = mix(glass, accent(0.1), glint * 0.75) * (0.92 + 0.12 * sin((p.x + p.y) * 5.0 - BEAT));
  col = mix(col, lay(glass, glass, 1.0, panel, p, vec2(0.3, 1.0)), cover(panel, p));
  float seam = min(abs(abs(pf.x) - 0.052), min(abs(pf.y), abs(abs(pf.y) - 0.108)));
  col = mix(col, mix(u_pale, own(0.3), 0.4), linework(seam, p, 0.0013) * 0.4 * step(panel, -0.005));
  col = draw(col, panel, p, 0.003);
  return col;
}
