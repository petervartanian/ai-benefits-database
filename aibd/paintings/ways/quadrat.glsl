vec3 painting(vec2 p, float aspect) {
  // the ground cover: small leaves in all directions
  vec2 x = p / 0.09;
  vec2 n = floor(x), f = fract(x);
  vec3 col = ground(mix(u_pale, own(0.5), 0.3), p);
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
    vec2 g = vec2(float(i), float(j));
    vec2 q = turn(6.283 * h21(n + g + 2.0) + 0.1 * sin(BEAT + n.x + g.x)) * ((g + h22(n + g) - f) * 0.09);
    float leaf = (length(q / vec2(0.05, 0.022)) - 1.0) * 0.022;
    vec3 green = own(h21(n + g + 4.0));
    col = mix(col, green, smoothstep(px, -px, leaf));
    col = mix(col, u_line * 1.3, linework(leaf, p, 0.0016) * 0.6);
  }
  // the frame, and the marks
  vec2 s = p / 0.25;
  vec2 sid = floor(s), sq = (fract(s) - 0.5) * 0.25;
  float frame = min(abs(sq.x), abs(sq.y));
  col = mix(col, u_pale, smoothstep(px, -px, 0.125 - max(abs(sq.x), abs(sq.y)) - 0.006));
  col = mix(col, u_line * 1.3, linework(0.125 - max(abs(sq.x), abs(sq.y)) - 0.006, p, 0.002));
  float done = step(fract(GO + h21(sid + 6.0)), 0.5);
  float tick = min(seg(sq, vec2(-0.03, 0.0), vec2(-0.008, -0.026)), seg(sq, vec2(-0.008, -0.026), vec2(0.036, 0.034)));
  col = mix(col, accent(0.1), linework(tick, p, 0.0095) * done);
  return col;
}
