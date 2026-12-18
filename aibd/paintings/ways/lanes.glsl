vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.3);
  vec2 c = vec2(aspect * 0.5, -1.05);
  float r = length(p - c);
  float lane = floor((r - 1.2) / 0.105);
  if (lane >= 0.0 && lane < 7.0) {
    float track = max(1.2 - r, r - 1.935);
    col = lay(col, mix(own(0.05), own(0.38), 0.25 * mod(lane, 2.0)) * 0.96, cover(track, p), track, p, vec2(1.0, 0.0));
    float line = abs(fract((r - 1.2) / 0.105) - 0.5) * 0.105;
    col = mix(col, u_pale, linework(0.0525 - line, p, 0.0028) * 0.9);
    // a runner in each lane
    float turnAt = atan(p.x - c.x, p.y - c.y);
    float at = 0.5 * sin(BEAT * 0.075 + lane * 1.9);
    vec2 q = vec2((turnAt - at) * r, r - 1.2 - (lane + 0.5) * 0.105);
    float runner = length(q) - 0.03;
    col = lay(col, h11(lane * 3.0 + 1.0) < 0.3 ? accent(0.1) : mix(u_pale, own(0.2), 0.1), cover(runner, p), runner, p, vec2(1.0, 0.0));
    col = draw(col, runner, p, 0.0024);
  }
  return col;
}
