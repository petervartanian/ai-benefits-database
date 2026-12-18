vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.5), 0.3);
  float away = 1.0;
  float flow = 0.0;
  // four levels: each channel splits in two at the next level down
  for (int k = 0; k < 4; k++) {
    float fk = float(k);
    float widthOf = 1.6 / pow(2.0, fk);
    float top = 0.94 - 0.22 * fk, bottom = top - 0.22;
    float c = (floor(p.x / widthOf) + 0.5) * widthOf;
    float childOff = widthOf * 0.25 * (p.x < c ? -1.0 : 1.0);
    float t = clamp((top - p.y) / 0.22, 0.0, 1.0);
    float x = c + childOff * smoothstep(0.0, 1.0, t);
    float d = abs(p.x - x) * step(bottom - 0.002, p.y) * step(p.y, top + 0.002) + step(p.y, bottom - 0.002) + step(top + 0.002, p.y);
    if (d < away) { away = d; flow = fk; }
  }
  float runs = 0.6 + 0.4 * sin((p.y + GO) * 40.0);
  col = mix(col, mix(own(0.05), accent(0.1), 0.25 * runs), smoothstep(px, -px, away - (0.022 - 0.004 * flow)));
  // the households at the end of every branch
  float hx = (floor(p.x / 0.1) + 0.5) * 0.1;
  float home = box(p - vec2(hx, 0.035), vec2(0.03, 0.028));
  col = mix(col, lay(accent(0.1), accent(0.1), 1.0, home, p, vec2(1.0, 0.0)), cover(home, p));
  col = draw(col, home, p, 0.0024);
  return col;
}
