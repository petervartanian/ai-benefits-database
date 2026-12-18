vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.4);
  // the blocks: courses with their joints staggered, each block a line of code
  float course = floor(p.y / 0.125);
  float top = 3.0 + floor(2.0 * sin(floor(p.x / 0.6) * 1.3) + 2.0);
  vec2 g = vec2(p.x / 0.3 + 0.5 * mod(course, 2.0), p.y / 0.125);
  vec2 q = (fract(g) - 0.5) * vec2(0.3, 0.125);
  if (course < top) {
    float block = box(q, vec2(0.138, 0.05));
    vec3 paint = own(h21(floor(g) + 3.0));
    col = mix(col, lay(paint, paint, 1.0, block, p, vec2(1.0, 0.0)), cover(block, p));
    col = draw(col, block, p, 0.003);
    col = mix(col, u_deep * 2.6, step(abs(q.y), 0.008) * step(abs(q.x + 0.02), 0.07 * (0.4 + h21(floor(g)))) * 0.5);
  }
  // the scaffold
  float pole = abs(fract(p.x / 0.6) - 0.5) * 0.6 - 0.292;
  col = mix(col, u_deep * 2.6, smoothstep(-px, px, pole) * 0.9);
  float plank = abs(mod(p.y, 0.375) - 0.36) - 0.008;
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, plank) * 0.75);
  // the hook and its block
  float hx = (floor(p.x / 1.2) + 0.55) * 1.2;
  float drop = 0.92 - 0.2 * fract(GO * 5.0);
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, max(abs(p.x - hx) - 0.004, drop + 0.05 - p.y)));
  float carried = box(p - vec2(hx, drop), vec2(0.138, 0.05));
  col = mix(col, lay(accent(0.1), accent(0.1), 1.0, carried, p, vec2(1.0, 0.0)), cover(carried, p));
  col = draw(col, carried, p, 0.003);
  return col;
}
