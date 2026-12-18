// Deterioration caught in time: the trace of a heartbeat.
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.25), 0.38);
  float near = floor(p.x / 0.3);
  for (int i = -2; i <= 2; i++) {
    float fi = near + float(i);
    if (fi < 0.0) continue;
    vec2 root = vec2((fi + 0.5 + 0.6 * (h11(fi * 3.0 + 1.0) - 0.5)) * 0.3, h11(fi * 5.0 + 2.0) < 0.6 ? -0.1 : 1.1);
    float up = root.y < 0.5 ? 1.0 : -1.0;
    float lean = (h11(fi * 7.0 + 3.0) - 0.5) * 1.0 + 0.05 * sin(BEAT + fi * 1.9);
    vec2 q = turn(lean) * ((p - root) * vec2(1.0, up));
    float len = up > 0.0 ? 0.5 + 0.34 * h11(fi * 9.0 + 4.0) : 0.3 + 0.2 * h11(fi * 9.0 + 4.0), wid = len * (0.17 + 0.1 * h11(fi * 11.0 + 5.0));
    float r = (len * len / 4.0 + wid * wid) / (2.0 * wid);
    float d = length(vec2(abs(q.x) + r - wid, q.y - len * 0.5)) - r;
    if (d > 0.05) continue;
    col = lay(col, own(h11(fi * 13.0 + 6.0)) * (q.x > 0.0 ? 1.0 : 0.84), cover(d, p), d, p, normalize(turn(-lean) * vec2(0.35, 1.0)));
    col = draw(col, d, p, 0.003);
    float ribs = abs(fract(q.y / len * 7.0 - abs(q.x) / wid * 0.9) - 0.5) * len / 7.0;
    col = mix(col, u_line * 1.4, (linework(q.x, p, 0.0026) + 0.6 * linework(ribs, p, 0.0017)) * step(d, -0.005) * 0.75);
  }
  return col;
}
