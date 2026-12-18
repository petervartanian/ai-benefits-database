vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.35);
  float id = floor(p.x / 0.62);
  vec2 q = vec2((fract(p.x / 0.62) - 0.5) * 0.62, p.y);
  float front = box(q - vec2(0.0, 0.33), vec2(0.285, 0.33));
  vec3 wall = mix(u_pale, own(h11(id * 3.0 + 1.0)), 0.55);
  col = mix(col, lay(wall, wall, 1.0, front, p, vec2(0.0, 1.0)), cover(front, p));
  col = draw(col, front, p, 0.0035);
  float window0 = box(q - vec2(-0.1, 0.28), vec2(0.12, 0.17));
  col = mix(col, lay(mix(u_pale, accent(0.1), 0.5), u_pale, 1.0, window0, p, vec2(1.0, 0.0)), cover(window0, p));
  col = draw(col, window0, p, 0.003);
  float door = box(q - vec2(0.16, 0.23), vec2(0.065, 0.23));
  col = mix(col, lay(u_deep * 2.6, u_deep * 2.6, 1.0, door, p, vec2(0.0, 1.0)), cover(door, p));
  col = draw(col, door, p, 0.003);
  // the awning: stripes of two tones, and a scalloped edge
  float drop = 0.66 - 0.055 * abs(sin(q.x * 3.1416 / 0.0775)) + 0.006 * sin(BEAT + q.x * 14.0 + id);
  float awning = max(max(abs(q.x) - 0.31, drop - p.y), p.y - 0.9 + 0.35 * (p.y - 0.9) * 0.0);
  vec3 a = own(h11(id * 5.0 + 2.0)), b = mix(u_pale, own(0.2), 0.1);
  vec3 stripe = mix(a, b, step(0.5, fract(q.x / 0.0775)));
  col = mix(col, lay(stripe * (0.82 + 0.3 * smoothstep(0.62, 0.9, p.y)), stripe, 1.0, awning, p, vec2(0.0, 1.0)), cover(awning, p));
  col = draw(col, awning, p, 0.0035);
  return col;
}
