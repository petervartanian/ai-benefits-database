vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.35);
  float colOf = floor(p.x / 0.95), x = mod(p.x, 0.95);
  float rows = (0.93 - p.y) / 0.145, row = floor(rows);
  if (rows < 0.0 || row > 5.5) return col;
  vec2 q = vec2(x - 0.11, (fract(rows) - 0.5) * 0.145);
  float tickBox = abs(box(q, vec2(0.04))) - 0.005;
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, tickBox));
  float done = step(row, mod(floor(BEAT * 0.2 + colOf * 2.0), 8.0) - 1.0);
  vec2 up = vec2(q.x, -q.y);
  float tick = min(seg(up, vec2(-0.026, 0.0), vec2(-0.006, -0.024)), seg(up, vec2(-0.006, -0.024), vec2(0.034, 0.034)));
  col = mix(col, accent(0.1) * 0.85, linework(tick, p, 0.0085) * done);
  float len = 0.3 + 0.35 * h21(vec2(row, colOf));
  float task = max(abs(q.y) - 0.017, max(0.1 - q.x, q.x - 0.1 - len));
  col = mix(col, mix(own(0.05), mix(u_pale, own(0.3), 0.5), done), smoothstep(px, -px, task));
  return col;
}
