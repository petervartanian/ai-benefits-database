float roadY(float x) { return 0.5 + 0.17 * sin(x * 1.5 + 0.4); }
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.35), 0.35);
  float slope = 0.255 * cos(p.x * 1.5 + 0.4);
  float n = (p.y - roadY(p.x)) / sqrt(1.0 + slope * slope);
  float road = abs(n) - 0.2;
  col = mix(col, lay(u_deep * 2.7, u_deep * 2.7, 1.0, road, p, normalize(vec2(1.0, slope))), cover(road, p));
  col = mix(col, u_pale, linework(abs(n) - 0.178, p, 0.003) * 0.9);
  col = mix(col, u_pale, linework(n, p, 0.0034) * step(0.5, fract(p.x / 0.12)) * 0.9);
  for (int k = 0; k < 2; k++) {
    float way = k == 0 ? 1.0 : -1.0;
    float u = p.x - way * GO;
    for (int j = -1; j <= 1; j++) {
      float id = floor(u / 0.44) + float(j);
      if (h11(id * 3.0 + float(k) * 7.0) > 0.72) continue;
      float cx = (id + 0.5) * 0.44 + way * GO;
      float s = 0.255 * cos(cx * 1.5 + 0.4);
      vec2 across = vec2(-s, 1.0) / sqrt(1.0 + s * s);
      vec2 q = turn(atan(s)) * (p - vec2(cx, roadY(cx)) + across * 0.095 * way);
      float car = box(q, vec2(0.07, 0.036)) - 0.014;
      if (car > 0.03) continue;
      vec3 paint = h11(id * 5.0 + float(k)) < 0.3 ? accent(id * 0.3) : own(h11(id * 7.0 + float(k) * 3.0));
      paint = mix(paint, u_deep * 2.2, step(abs(q.x - way * 0.022), 0.016) * step(abs(q.y), 0.034));
      col = mix(col, lay(paint, paint, 1.0, car, p, vec2(1.0, 0.0)), cover(car, p));
      col = draw(col, car, p, 0.0026);
    }
  }
  return col;
}
