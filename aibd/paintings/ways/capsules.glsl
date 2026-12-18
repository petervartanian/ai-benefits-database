// Treatment made faster or better: capsules, each in two halves.
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.35), 0.42);
  float near = floor(p.x / 0.2);
  for (int i = -2; i <= 2; i++) {
    float fi = near + float(i);
    if (fi < 0.0) continue;
    vec2 c = vec2((fi + 0.5 + 1.2 * (h11(fi * 3.0 + 1.0) - 0.5)) * 0.2, 0.5 + 0.7 * (h11(fi * 5.0 + 2.0) - 0.5));
    float spin = 6.283 * h11(fi * 7.0 + 3.0) + BEAT * 0.5 * (h11(fi * 9.0) < 0.5 ? 1.0 : -1.0);
    vec2 q = turn(spin) * (p - c);
    float d = length(vec2(max(abs(q.x) - (0.09 + 0.07 * h11(fi * 11.0 + 4.0)), 0.0), q.y)) - (0.045 + 0.02 * h11(fi * 13.0));
    if (d > 0.04) continue;
    vec3 a = own(h11(fi * 15.0 + 5.0)), b = h11(fi * 17.0) < 0.3 ? mix(u_pale, a, 0.25) : (h11(fi * 17.0) > 0.86 ? accent(fi * 0.2) : own(h11(fi * 19.0 + 6.0)));
    col = lay(col, q.x > 0.0 ? a : b, cover(d, p), d, p, normalize(turn(-spin) * vec2(1.0, 0.0)));
    col = draw(col, d, p, 0.003);
    col = mix(col, u_line * 1.3, linework(q.x, p, 0.002) * step(d, -0.004) * 0.7);
  }
  return col;
}
