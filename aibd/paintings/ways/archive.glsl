vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.4);
  vec2 g = vec2(p.x / 0.2, p.y / 0.3333);
  vec2 id = floor(g), q = (fract(g) - 0.5) * vec2(0.2, 0.3333);
  float boxD = box(q - vec2(0.0, -0.012), vec2(0.083, 0.135));
  vec3 paint = own(h21(id + 3.0));
  col = mix(col, lay(paint, paint, 1.0, boxD, p, vec2(0.0, 1.0)), cover(boxD, p));
  col = draw(col, boxD, p, 0.003);
  float label = box(q - vec2(0.0, 0.035), vec2(0.05, 0.03));
  col = mix(col, mix(u_pale, own(0.2), 0.06), cover(label, p));
  col = mix(col, u_deep * 2.6, step(abs(q.y - 0.035), 0.004) * step(abs(q.x), 0.036) * 0.6);
  float pull = length(q - vec2(0.0, -0.08)) - 0.018;
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, abs(pull) - 0.004));
  float shelf = abs(fract(g.y) - 0.5) * 0.3333 - 0.158;
  col = mix(col, u_deep * 2.8, step(0.0, shelf));
  // the one that is wanted
  float turnOf = floor(BEAT * 0.2);
  vec2 want = vec2(floor(h11(turnOf * 3.0 + 1.0) * aspect / 0.2), floor(h11(turnOf * 5.0 + 2.0) * 3.0));
  if (distance(id, want) < 0.5) {
    col = mix(col, accent(0.1), linework(boxD, p, 0.008));
    col = mix(col, accent(0.1), cover(label, p) * 0.6);
  }
  return col;
}
