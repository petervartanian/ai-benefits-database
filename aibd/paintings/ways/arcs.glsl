vec3 painting(vec2 p, float aspect) {
  vec3 col = ground(u_deep * 1.4, p);
  for (int j = 3; j >= 0; j--) {
    float fj = float(j);
    float R = 0.34 + 0.05 * h11(fj * 3.0);
    float y0 = -0.06 + fj * 0.27;
    float shift = mod(fj, 2.0) < 0.5 ? 0.0 : 0.5;
    float gx = p.x / (R * 1.15) + shift;
    for (int s = -1; s <= 1; s++) {
      float id = floor(gx) + float(s);
      vec2 q = p - vec2((id + 0.5 - shift) * R * 1.15, y0);
      float len = length(q);
      float grow = R * (1.0 + 0.045 * sin(BEAT + id + fj));
      float d = max(len - grow, -q.y);
      if (d > 0.05) continue;
      float rings = floor(3.0 + 3.0 * h21(vec2(id, fj)));
      vec3 paint = pal(h21(vec2(id * 3.1 + floor(len / grow * rings), fj * 7.7)));
      paint *= 0.9 + 0.1 * min(abs(fract(len / grow * rings) - 0.5) * 2.0, 1.0);
      col = lay(col, paint, cover(d, p), d, p, normalize(vec2(-q.y, q.x) + 0.0001));
    }
  }
  return col;
}
