vec3 painting(vec2 p, float aspect) {
  vec3 col = ground(pal(h11(77.0)) * 0.85, p);
  for (int i = 0; i < 9; i++) {
    float fi = float(i);
    vec2 c = vec2(aspect * ((fi + 0.5) / 9.0 + 0.09 * (h11(fi * 3.0 + 1.0) - 0.5)), 0.5 + (h11(fi * 5.0 + 2.0) - 0.5) * 0.8);
    vec2 q = turn(BEAT * 0.33 * (h11(fi * 9.0) < 0.5 ? 1.0 : -1.0) + fi * 1.3) * (p - c);
    float petals = floor(3.0 + 6.0 * h11(fi * 7.0 + 3.0));
    float R = 0.16 + 0.2 * h11(fi * 11.0 + 4.0);
    float shape = R * (0.52 + 0.48 * pow(abs(cos(atan(q.y, q.x) * petals * 0.5)), 0.7 + 1.6 * h11(fi * 13.0)));
    float d = length(q) - shape;
    if (d > 0.05) continue;
    col = lay(col, pal(h11(fi * 15.0 + 5.0)), cover(d, p), d, p, normalize(q + 0.0001));
    float dc = length(q) - R * 0.2;
    col = lay(col, pal(h11(fi * 17.0 + 6.0) + 0.37), cover(dc, p), dc, p, vec2(1.0, 0.0));
  }
  return col;
}
