// Food and farming: ears of grain that sway on their stalks.
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.7), 0.38);
  float fv = (p.y + 0.42 * p.x) / 0.1;
  col *= 0.965 + 0.05 * sin(fv * 6.283);
  col = mix(col, mix(col, u_deep * 2.4, 0.5), linework((0.5 - abs(fract(fv) - 0.5)) * 0.1, p, 0.002) * 0.3);
  float S = 2.3;
  float near = floor(p.x / 0.8);
  for (int i = -2; i <= 1; i++) {
    float fi = near + float(i);
    float lean = 0.85 + 0.25 * (h11(fi * 7.0 + 3.0) - 0.5) + 0.03 * sin(BEAT + fi * 1.3);
    vec2 base = vec2((fi + 0.5 + 0.3 * (h11(fi * 3.0 + 1.0) - 0.5)) * 0.8, -0.12);
    vec2 q = turn(-lean) * (p - base) / S;
    float topY = 0.6 + 0.12 * h11(fi * 5.0 + 2.0);
    q.x -= 0.1 * (h11(fi * 9.0 + 4.0) - 0.5) * q.y * q.y;
    if (abs(q.x) > 0.2 || q.y < -0.03 || q.y > topY + 0.2) continue;
    vec2 axis = vec2(sin(lean), cos(lean));
    vec3 stalk = own(h11(fi * 9.0)) * 0.62;
    col = mix(col, stalk, smoothstep(px, -px, max(abs(q.x) - 0.005, q.y - topY + 0.02) * S) * 0.9);
    float side = h11(fi * 13.0) < 0.5 ? 1.0 : -1.0;
    vec2 lq = vec2(q.x * side, q.y - (0.06 + 0.08 * h11(fi * 11.0)));
    float blade = max(abs(lq.y - lq.x * 1.1 + lq.x * lq.x * 4.5) - 0.013 * (1.0 - lq.x / 0.15), max(-lq.x, lq.x - 0.15)) * S;
    col = lay(col, stalk * 1.3, cover(blade, p), blade, p, axis);
    float earLen = 0.44;
    float along = (q.y - (topY - earLen)) / earLen;
    if (along > 0.0 && along < 1.0) {
      float kn = floor(along * 10.0);
      float size = 0.05 * (1.0 - 0.55 * abs(along - 0.4));
      vec2 kq = turn(-0.32) * vec2(abs(q.x) - size * 0.36, (fract(along * 10.0) - 0.5) * earLen / 10.0);
      kq.y -= 0.5 * abs(kq.x);
      float dk = (length(kq / vec2(size * 0.3, size * 1.12)) - 1.0) * size * 0.3 * S;
      col = lay(col, h21(vec2(fi, kn)) < 0.34 ? accent(kn * 0.13) : own(h21(vec2(fi * 3.0, kn * 5.0))), cover(dk, p), dk, p, axis);
      col = draw(col, dk, p, 0.003);
    }
    if (q.y > topY - earLen && q.y < topY + 0.16) {
      float slot = floor((q.y - (topY - earLen)) / (earLen / 10.0));
      float away = 1.0;
      for (int m = 0; m < 4; m++) {
        float kk = slot - float(m);
        if (kk < 0.0 || kk > 9.5) continue;
        float sz = 0.05 * (1.0 - 0.55 * abs((kk + 0.5) / 10.0 - 0.4));
        float y1 = topY - earLen + (kk + 0.8) * earLen / 10.0;
        away = min(away, seg(vec2(abs(q.x), q.y), vec2(sz * 0.55, y1), vec2(sz * 0.55 + 0.035, y1 + 0.115)));
      }
      col = trace(col, away * S, p, 0.0018, u_line * 2.2);
    }
  }
  // the food: one great bowl, heaped with grain
  vec2 bq = p - vec2(aspect * 0.5, 0.4);
  if (abs(bq.x) < 0.66 && p.y < 0.72) {
    float heap = max(-bq.y, (length((bq + vec2(0.0, 0.03)) / vec2(1.0, 0.5)) - 0.5) * 0.5);
    col = mix(col, lay(accent(0.1), accent(0.1), 1.0, heap, p, vec2(1.0, 0.0)), cover(heap, p));
    vec2 gcell = floor(bq / 0.052), gq = turn(6.283 * h21(gcell + 30.0)) * ((fract(bq / 0.052) - 0.5) * 0.052);
    float grain = (length(gq / vec2(0.022, 0.0085)) - 1.0) * 0.0085;
    col = mix(col, h21(gcell + 31.0) < 0.5 ? mix(u_pale, accent(0.1), 0.35) : accent(0.6) * 0.82, smoothstep(px, -px, grain) * step(heap, -0.006) * 0.9);
    col = draw(col, heap, p, 0.003);
    float bowl = max((length(bq / vec2(1.0, 0.62)) - 0.56) * 0.62, bq.y);
    float girth = length(bq / vec2(1.0, 0.62)) / 0.56;
    vec3 glaze = own(0.05) * (0.85 + 0.25 * smoothstep(-0.3, 0.0, bq.y));
    glaze = mix(glaze, mix(u_pale, own(0.2), 0.2), step(abs(girth - 0.8), 0.035));
    col = mix(col, lay(glaze, glaze, 1.0, bowl, p, vec2(1.0, 0.0)), cover(bowl, p));
    col = draw(col, bowl, p, 0.0035);
    float footD = box(p - vec2(aspect * 0.5, 0.045), vec2(0.17, 0.02));
    col = lay(col, own(0.05) * 0.7, cover(footD, p), footD, p, vec2(1.0, 0.0));
    col = draw(col, footD, p, 0.003);
  }
  return col;
}
