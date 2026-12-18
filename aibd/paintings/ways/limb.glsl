vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.6), 0.3);
  vec2 c = vec2(aspect * 0.3, -0.55);
  float world = length(p - c) - 1.0;
  col = mix(col, lay(own(0.05), own(0.05), 1.0, world, p, vec2(1.0, 0.3)), cover(world, p));
  col = draw(col, world, p, 0.004);
  vec2 q = turn(0.35) * (p - c);
  float ring = abs(length(q / vec2(1.0, 0.24)) - 1.5) * 0.24 - 0.02;
  col = mix(col, lay(own(0.62), own(0.62), 1.0, ring, p, vec2(1.0, 0.0)), cover(ring, p) * step(0.0, world));
  col = draw(col, max(ring, -world), p, 0.003);
  // the craft's path, and the craft
  float path = abs(p.y - (0.3 + 0.5 * smoothstep(aspect * 0.35, aspect, p.x))) - 0.004;
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, path) * step(0.5, fract(p.x / 0.06)) * step(aspect * 0.42, p.x));
  float cx = aspect * (0.5 + 0.4 * fract(GO * 0.75));
  float craft = box(turn(-0.5) * (p - vec2(cx, 0.3 + 0.5 * smoothstep(aspect * 0.35, aspect, cx))), vec2(0.05, 0.02));
  col = mix(col, lay(u_deep * 2.6, u_deep * 2.6, 1.0, craft, p, vec2(1.0, 0.0)), cover(craft, p));
  return col;
}
