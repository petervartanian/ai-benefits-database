// Government and public money: a colonnade under its pediment, with coins at its foot.
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.55), 0.42);
  vec2 q = p - vec2(aspect * 0.5, 0.78);
  float ped = max(q.y + abs(q.x) * (0.17 / (aspect * 0.4)) - 0.17, -q.y);
  col = lay(col, own(0.13), cover(ped, p), ped, p, vec2(1.0, 0.0));
  col = draw(col, ped, p, 0.0035);
  float arch = box(p - vec2(aspect * 0.5, 0.735), vec2(aspect * 0.44, 0.03));
  col = lay(col, own(0.38), cover(arch, p), arch, p, vec2(1.0, 0.0));
  col = draw(col, arch, p, 0.003);
  for (int s = 0; s < 2; s++) {
    float fs = float(s);
    float st = box(p - vec2(aspect * 0.5, 0.105 - 0.06 * fs), vec2(aspect * (0.46 + 0.03 * fs), 0.028));
    col = lay(col, own(0.63 + 0.2 * fs), cover(st, p), st, p, vec2(1.0, 0.0));
    col = draw(col, st, p, 0.003);
  }
  float n = floor(aspect * 0.86 / 0.23), pitch = aspect * 0.86 / n;
  float gx = (p.x - aspect * 0.07) / pitch;
  float id = floor(gx), fx = (fract(gx) - 0.5) * pitch;
  if (id >= 0.0 && id < n) {
    float lit = 0.85 + 0.3 * smoothstep(0.6, 1.0, sin(id * 0.9 - BEAT) * 0.5 + 0.5);
    float w = pitch * 0.27;
    // the public money holds up the house: thirteen coins to a column
    float thick = 0.57 / 13.0;
    float cj = floor((p.y - 0.135) / thick);
    if (cj >= 0.0 && cj < 13.0) {
      vec2 cq = vec2(fx - (h21(vec2(id, cj)) - 0.5) * 0.007, p.y - 0.135 - (cj + 0.5) * thick);
      float coin = box(cq, vec2(w * 1.04 - 0.005, thick * 0.5 - 0.0075)) - 0.005;
      vec3 metal = h21(vec2(id * 3.0, cj + 7.0)) < 0.27 ? accent(0.1 + 0.8 * h21(vec2(id, cj * 5.0))) : own(h11(id * 3.0 + 1.0)) * (0.84 + 0.3 * h21(vec2(id * 7.0, cj)));
      col = lay(col, metal * lit, cover(coin, p), coin, p, vec2(1.0, 0.0));
      col = mix(col, u_line * 1.4, step(abs(fract(cq.x / 0.014) - 0.5), 0.11) * step(coin, -0.005) * 0.26);
      col = draw(col, coin, p, 0.0022);
    }
    float cap = box(vec2(fx, p.y - 0.69), vec2(w * 1.35, 0.016));
    col = lay(col, own(h11(id * 5.0 + 2.0) + 0.2), cover(cap, p), cap, p, vec2(1.0, 0.0));
    col = draw(col, cap, p, 0.0025);
  }
  return col;
}
