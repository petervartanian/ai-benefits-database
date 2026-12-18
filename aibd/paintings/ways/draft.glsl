vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.2);
  float grid = min(abs(fract(p.x / 0.1 + 0.5) - 0.5), abs(fract(p.y / 0.1 + 0.5) - 0.5)) * 0.1;
  col = mix(col, own(0.38), linework(grid, p, 0.001) * 0.22);
  vec3 ink = u_deep * 2.5;
  float cx = (floor(p.x / 1.6) + 0.5) * 1.6;
  vec2 q = p - vec2(cx, 0.42);
  // an arch drawn from its center, with its radius and its span measured
  float arch = max(abs(length(q) - 0.34) - 0.003, -q.y);
  float inner = max(abs(length(q) - 0.22) - 0.003, -q.y);
  col = mix(col, ink, linework(min(arch, inner), p, 0.004));
  col = mix(col, ink, linework(max(abs(q.y), abs(q.x) - 0.5), p, 0.004));
  col = mix(col, own(0.05), linework(seg(q, vec2(0.0), vec2(0.24, 0.24)), p, 0.002) * step(0.5, fract(length(q) / 0.03)));
  col = mix(col, ink, linework(max(abs(q.y + 0.13), abs(q.x) - 0.34), p, 0.0018));
  col = mix(col, ink, linework(max(abs(abs(q.x) - 0.34), abs(q.y + 0.1) - 0.05), p, 0.0018));
  // the set square, and the line that the pen is drawing along it
  vec2 s = p - vec2(cx + 0.42, 0.12);
  float square = max(max(-s.x, -s.y), s.x * 1.1 + s.y - 0.38);
  col = mix(col, lay(mix(u_pale, accent(0.1), 0.45), u_pale, 1.0, square, p, vec2(1.0, 0.0)), cover(square, p) * 0.8);
  col = draw(col, square, p, 0.003);
  float drawn = fract(GO * 2.0);
  col = mix(col, own(0.05), linework(max(abs(s.y - 0.38 + s.x * 1.1) / 1.49, max(-s.x, s.x - 0.345 * drawn)), p, 0.005));
  float dot0 = length(p - vec2(cx, 0.42)) - 0.012;
  col = mix(col, ink, smoothstep(px, -px, dot0));
  return col;
}
