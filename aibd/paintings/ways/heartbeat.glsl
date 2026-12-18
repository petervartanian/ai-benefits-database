vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.05), 0.5);
  float nearDisc = floor((p.x - 0.5) / 0.75 + 0.5);
  for (int k = -1; k <= 1; k++) {
    float fk = nearDisc + float(k);
    if (fk < 0.0) continue;
    float d = length(p - vec2(0.5 + 0.75 * fk, 0.5 + 0.1 * (h11(fk) - 0.5))) - (0.2 + 0.12 * h11(fk + 3.0));
    if (d > 0.05) continue;
    col = lay(col, own(h11(fk + 6.0)), cover(d, p) * 0.7, d, p, vec2(0.6, 0.8));
  }
  vec2 q = vec2(mod(p.x + 0.1, 0.62), p.y);
  float away = min(min(min(seg(q, vec2(0.0, 0.5), vec2(0.2, 0.5)), seg(q, vec2(0.2, 0.5), vec2(0.25, 0.58))), min(seg(q, vec2(0.25, 0.58), vec2(0.3, 0.5)), seg(q, vec2(0.3, 0.5), vec2(0.34, 0.44)))),
    min(min(seg(q, vec2(0.34, 0.44), vec2(0.39, 0.86)), seg(q, vec2(0.39, 0.86), vec2(0.44, 0.2))), min(seg(q, vec2(0.44, 0.2), vec2(0.48, 0.5)), seg(q, vec2(0.48, 0.5), vec2(0.62, 0.5)))));
  float glow = exp(-abs(mod(p.x - GO, aspect + 0.6) - 0.3) / 0.12);
  return trace(col, away, p, 0.0075, mix(u_line * 1.3, accent(0.5) * 1.2, glow));
}
