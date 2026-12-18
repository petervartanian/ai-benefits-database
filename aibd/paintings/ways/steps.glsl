vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.3), 0.3);
  // the wall and its open doors
  float wall = p.y - 0.52;
  col = mix(col, mix(u_pale, own(0.62), 0.55), step(0.0, wall));
  float dx = (fract(p.x / 0.9) - 0.5) * 0.9;
  float door = max(box(vec2(dx, p.y - 0.75), vec2(0.11, 0.24)), 0.52 - p.y);
  col = mix(col, lay(accent(0.1), accent(0.1), 1.0, door, p, vec2(0.0, 1.0)), cover(door, p));
  col = draw(col, door, p, 0.0032);
  // the steps
  float n = floor(p.y / 0.087);
  if (p.y < 0.52) {
    vec3 tread = mix(u_pale, own(0.3), 0.25 + 0.09 * n);
    col = mix(col, lay(tread, tread, 1.0, -0.01, p, vec2(1.0, 0.0)), 1.0);
    col = mix(col, u_line * 1.3, linework(abs(fract(p.y / 0.087) - 0.5) * 0.087 - 0.0435, p, 0.0022) * 0.8);
    // the ramp
    float rx = mod(p.x + 0.45, 1.8) - 0.2;
    float ramp = max(abs(p.y - rx * 0.4) - 0.045, max(-p.y, p.y - 0.52));
    col = mix(col, lay(mix(u_pale, own(0.2), 0.2), u_pale, 1.0, ramp, p, vec2(1.0, 0.4)), cover(ramp, p));
    col = draw(col, ramp, p, 0.0028);
  }
  // one person on the way up
  float t = fract(GO * 0.9);
  vec2 at = vec2(aspect * (0.25 + 0.3 * t), 0.02 + 0.5 * t);
  float body = min(box(p - at - vec2(0.0, 0.07), vec2(0.022, 0.06)) - 0.012, length(p - at - vec2(0.0, 0.185)) - 0.032);
  col = mix(col, lay(u_deep * 2.6, u_deep * 2.6, 1.0, body, p, vec2(0.0, 1.0)), cover(body, p));
  return col;
}
