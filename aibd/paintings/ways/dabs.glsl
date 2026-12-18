// ---- three paintings that stay as they were ----
vec3 painting(vec2 p, float aspect) {
  vec3 col = ground(u_pale * 0.98, p);
  float size = 0.05;
  vec2 ip = floor(p / size);
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
    vec2 id = ip + vec2(float(i), float(j));
    vec2 c = (id + 0.5 + (h22(id) - 0.5) * 0.7) * size;
    float flow = fbm(c * 1.1 + vec2(GO, 0.0)) * 6.283 * 1.5;
    vec2 q = turn(-flow) * (p - c);
    float d = (length(q / vec2(0.034, 0.0125)) - 1.0) * 0.0125;
    float zone = fbm(c * vec2(0.8, 1.4) + 11.0) * 1.7 + (h21(id + 4.0) - 0.5) * 0.16;
    col = lay(col, pal(zone) * (0.9 + 0.2 * h21(id + 8.0)), cover(d, p) * 0.95, d, p, vec2(cos(flow), sin(flow)));
  }
  return col;
}
