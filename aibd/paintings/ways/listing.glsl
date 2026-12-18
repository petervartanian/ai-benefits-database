vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_deep * 1.8, washes(p, 0.1), 0.2);
  // the wall, and the attacks that stop at it
  float wallX = 0.5;
  float lane = floor(p.y / 0.1);
  float t = fract(GO * 0.93 + h11(lane * 5.0 + 2.0));
  float head = mix(-0.2, wallX - 0.03, min(1.0, t * 1.6));
  float shot = max(abs(p.y - (lane + 0.5) * 0.1) - 0.007, max(head - 0.14 - p.x, p.x - head));
  col = mix(col, accent(0.1), smoothstep(px, -px, shot) * (1.0 - smoothstep(0.62, 1.0, t)) * step(h11(lane * 7.0 + 3.0), 0.6));
  float wall = box(vec2(p.x - wallX, p.y - 0.5), vec2(0.018, 0.6));
  col = mix(col, mix(u_pale, own(0.3), 0.3), cover(wall, p));
  // the code: lines set in from the margin, and a flaw found in some of them
  if (p.x > wallX + 0.1) {
    float rows = (0.94 - p.y) / 0.075;
    float row = floor(rows);
    float block = floor(p.x / 1.5);
    float x = mod(p.x - wallX - 0.1, 1.5);
    float inset = 0.07 * floor(h21(vec2(row, block)) * 4.0);
    float len = 0.25 + 0.75 * h21(vec2(row + 9.0, block));
    float line = max(abs(fract(rows) - 0.5) * 0.075 - 0.011, max(inset - x, x - inset - len));
    float flaw = step(h21(vec2(row + 17.0, block)), 0.16);
    float seen = step(fract(GO * 1.3 + 0.3), 1.0 - row / 13.0 + 0.2);
    vec3 ink = mix(mix(u_pale, own(0.3), 0.5), accent(0.1), flaw * seen);
    col = mix(col, ink, smoothstep(px, -px, line) * step(0.0, rows) * step(x, 1.36) * (0.55 + 0.4 * flaw));
    float box0 = abs(box(vec2(x - inset - len * 0.5, (fract(rows) - 0.5) * 0.075), vec2(len * 0.5 + 0.02, 0.028))) - 0.003;
    col = mix(col, accent(0.1), smoothstep(px, -px, box0) * flaw * seen * step(0.0, rows) * step(x, 1.36));
  }
  return col;
}
