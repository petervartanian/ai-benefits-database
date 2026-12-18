vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.55), 0.3);
  vec2 g = p / 0.167;
  vec2 id = floor(g), q = (fract(g) - 0.5) * 0.167;
  float site = box(q, vec2(0.048)) - 0.006;
  float chosen = step(h21(id + 3.0), 0.16);
  vec3 paint = mix(mix(u_pale, own(h21(id + 5.0)), 0.3), own(0.05), chosen);
  col = mix(col, lay(paint, paint, 1.0, site, p, vec2(1.0, 0.0)), cover(site, p));
  col = mix(col, u_line * 1.3, linework(site, p, 0.002) * (0.35 + 0.65 * chosen));
  // the frame: four corners round a chosen site
  vec2 a = abs(q);
  float frame = max(abs(max(a.x, a.y) - 0.07) - 0.0045, 0.04 - min(a.x, a.y));
  float pulse = 0.6 + 0.4 * sin(BEAT + 6.283 * h21(id + 7.0));
  col = mix(col, accent(0.1), smoothstep(px, -px, frame) * chosen * pulse);
  // the seal on a site that has been seen
  float seen = chosen * step(fract(GO * 1.3 + h21(id + 9.0)), 0.6);
  col = mix(col, accent(0.1), cover(length(q - vec2(0.02, -0.02)) - 0.02, p) * seen);
  return col;
}
