vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.7), 0.3);
  float id = floor(p.x / 0.46);
  vec2 q = vec2((fract(p.x / 0.46) - 0.5) * 0.46, p.y - 0.3 - 0.006 * sin(BEAT + id));
  float loaf = max(length(q / vec2(1.0, 0.72)) - 0.19, -q.y - 0.05);
  col = mix(col, lay(own(h11(id * 3.0 + 1.0)), own(0.3), 1.0, loaf, p, vec2(1.0, 0.0)), cover(loaf, p));
  col = draw(col, loaf, p, 0.0035);
  float slash = abs(fract((q.x + q.y * 0.8) / 0.09) - 0.5) * 0.09 - 0.006;
  col = mix(col, u_line * 1.3, smoothstep(px, -px, max(slash, max(loaf + 0.04, 0.02 - q.y))) * 0.8);
  float shelf = abs(p.y - 0.235) - 0.006;
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, shelf));
  return col;
}
