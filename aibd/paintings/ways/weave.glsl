// Inclusion: a chain of rings, each linked through the next.
vec2 linkAt(float i) { return vec2(-0.1 + 0.4 * i, 0.5 + 0.06 * sin(i * 1.7) + 0.012 * sin(BEAT + i)); }
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.5), 0.4);
  vec2 q = turn(0.62) * p + vec2(GO, 0.0);
  float P = 0.3, W = 0.118;
  vec2 id = floor(q / P), f = (fract(q / P) - 0.5) * P;
  float warp = abs(f.x) - W, weft = abs(f.y) - W;
  float over = mod(id.x + id.y, 2.0);
  vec3 cw = (h11(id.x * 3.0 + 5.0) < 0.13 ? accent(0.1) : own(h11(id.x * 7.0 + 1.0))) * (0.95 + 0.07 * sin(q.y * 3.0 - BEAT));
  vec3 cf = (h11(id.y * 3.0 + 6.0) < 0.13 ? accent(0.1) : own(h11(id.y * 7.0 + 2.0) + 0.5)) * (0.95 + 0.07 * sin(q.x * 3.0 + BEAT));
  vec2 along = turn(-0.62) * vec2(1.0, 0.0), across = turn(-0.62) * vec2(0.0, 1.0);
  // the strand that passes under is laid first, and darkens beside the strand that crosses it
  if (over > 0.5) {
    col = lay(col, cf * (1.0 - 0.32 * smoothstep(W + 0.05, W, abs(f.x))), cover(weft, p), weft, p, along);
    col = draw(col, weft, p, 0.003);
    col = lay(col, cw, cover(warp, p), warp, p, across);
    col = draw(col, warp, p, 0.003);
  } else {
    col = lay(col, cw * (1.0 - 0.32 * smoothstep(W + 0.05, W, abs(f.y))), cover(warp, p), warp, p, across);
    col = draw(col, warp, p, 0.003);
    col = lay(col, cf, cover(weft, p), weft, p, along);
    col = draw(col, weft, p, 0.003);
  }
  return col;
}
