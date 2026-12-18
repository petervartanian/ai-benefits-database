// Work: a train of toothed wheels that drive one another.
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.2), 0.5);
  vec2 c = vec2(0.24, 0.44);
  float before = 0.0, spin = 1.0, first = 0.0;
  for (int i = 0; i < 18; i++) {
    float fi = float(i);
    float R = 0.14 + 0.15 * h11(fi * 3.0 + 1.0);
    if (i > 0) {
      // each wheel touches the one before; the train climbs and falls and keeps inside the picture
      float bend = (c.y > 0.5 ? -1.0 : 1.0) * (0.3 + 0.35 * h11(fi * 5.0));
      c += (before + R - 0.016) * vec2(cos(bend), sin(bend));
      spin = -spin;
    } else { first = R; }
    before = R;
    if (c.x - R > aspect + 0.1) break;
    vec2 q = p - c;
    float len = length(q);
    if (len - R > 0.09) continue;
    float teeth = floor(R * 58.0);
    float a = atan(q.y, q.x) + spin * GO / R + 6.283 * h11(fi * 7.0);
    float d = len - (R - 0.02 + 0.042 * smoothstep(-0.35, 0.35, sin(a * teeth)));
    vec3 paint = h11(fi * 9.0) < 0.16 ? accent(fi) : own(h11(fi * 11.0 + 2.0));
    col = lay(col, paint, cover(d, p), d, p, normalize(vec2(-q.y, q.x) + 0.0001));
    col = draw(col, d, p, 0.0032);
    float spokes = abs(sin(a * 2.5)) * len;
    float open = max(max(len - R * 0.72, R * 0.26 - len), 0.035 - spokes);
    col = lay(col, mix(u_pale, washes(p, 0.2), 0.5), cover(open, p), open, p, vec2(0.7, 0.7));
    col = draw(col, open, p, 0.0026);
    float hub = len - R * 0.1;
    col = lay(col, u_deep * 2.0, cover(hub, p), hub, p, vec2(1.0, 0.0));
  }
  return col;
}
