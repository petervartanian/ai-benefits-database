vec3 painting(vec2 p, float aspect) {
  vec3 col = ground(mix(u_pale, own(0.5), 0.25), p);
  // the reserve's edge
  float cx = (floor(p.x / 2.6) + 0.5) * 2.6;
  float inside = length((p - vec2(cx, 0.5)) / vec2(1.1, 0.46)) - 1.0 + 0.08 * sin(atan(p.y - 0.5, p.x - cx) * 5.0);
  // the crowns
  vec2 x = p / 0.11;
  vec2 n = floor(x), f = fract(x);
  float md = 8.0;
  vec2 who = vec2(0.0);
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
    vec2 g = vec2(float(i), float(j));
    vec2 r = g + h22(n + g) - f;
    float d2 = dot(r, r);
    if (d2 < md) { md = d2; who = n + g; }
  }
  float crown = sqrt(md) * 0.11 - 0.05 - 0.02 * h21(who) - 0.003 * sin(BEAT + who.x);
  vec3 leaf = own(h21(who + 3.0)) * (0.8 + 0.3 * h21(who + 5.0));
  col = mix(col, lay(leaf, leaf, 1.0, crown, p, vec2(0.7, 0.7)), cover(crown, p) * step(inside, 0.0));
  col = mix(col, u_line * 1.3, linework(crown, p, 0.002) * step(inside, 0.0) * 0.6);
  col = mix(col, accent(0.1), linework(inside * 0.4, p, 0.006) * step(0.5, fract(atan(p.y - 0.5, p.x - cx) / 6.283 * 40.0 + GO)));
  // the track
  float along = p.x * 0.8 + p.y * 0.6, across = -p.x * 0.6 + p.y * 0.8 - 0.1 - 0.05 * sin(along * 5.0);
  vec2 t = vec2(mod(along - GO, 0.09) - 0.045, abs(across) - 0.02);
  col = mix(col, u_deep * 2.4, smoothstep(px, -px, length(t) - 0.011));
  return col;
}
