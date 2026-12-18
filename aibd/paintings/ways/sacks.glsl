vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.4);
  for (int r = 3; r >= 0; r--) {
    float fr = float(r);
    float u = p.x + 0.11 * mod(fr, 2.0);
    float id = floor(u / 0.22);
    float heap = 2.0 + 2.0 * (0.5 + 0.5 * sin(id * 0.7));
    if (fr > heap) continue;
    vec2 q = vec2((fract(u / 0.22) - 0.5) * 0.22, p.y - 0.09 - 0.15 * fr - 0.004 * sin(BEAT + id + fr));
    float sack = length(q / vec2(1.0, 0.72)) - 0.105;
    col = mix(col, lay(own(h21(vec2(id, fr))), own(0.3), 1.0, sack, p, vec2(1.0, 0.0)), cover(sack, p));
    col = draw(col, sack, p, 0.0035);
    col = mix(col, u_line * 1.3, linework(max(abs(q.y - 0.045), abs(q.x) - 0.04), p, 0.002) * 0.7);
  }
  return col;
}
