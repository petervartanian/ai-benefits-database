vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.35), 0.3);
  float x = mod(p.x + 0.9, 2.3);
  float wall = box(vec2(x - 1.6, p.y - 0.36), vec2(0.07, 0.42));
  if (x < 1.6) {
    // the sea: crest after crest, higher toward the wall
    float rise = 0.2 + 0.3 * smoothstep(0.2, 1.5, x);
    for (int k = 0; k < 4; k++) {
      float fk = float(k);
      float crest = rise * (1.0 - 0.22 * fk) + 0.05 * sin(x * (9.0 + fk) - BEAT + fk * 2.0);
      float sea = p.y - crest;
      col = mix(col, lay(own(0.15 + 0.2 * fk), own(0.2), 1.0, sea, p, vec2(1.0, 0.0)), cover(sea, p));
      col = draw(col, sea, p, 0.003);
    }
  } else {
    // the dry ground, and the roofs on it
    float land = p.y - 0.16;
    col = mix(col, lay(mix(u_pale, own(0.5), 0.4), own(0.5), 1.0, land, p, vec2(1.0, 0.0)), cover(land, p));
    col = draw(col, land, p, 0.003);
    float hx = mod(x - 1.75, 0.2) - 0.1;
    float home = max(box(vec2(hx, p.y - 0.24), vec2(0.06, 0.08)), x - 2.28);
    col = mix(col, lay(own(0.7), own(0.7), 1.0, home, p, vec2(0.0, 1.0)), cover(home, p));
    col = draw(col, home, p, 0.003);
  }
  col = mix(col, lay(u_deep * 2.8, u_deep * 2.8, 1.0, wall, p, vec2(0.0, 1.0)), cover(wall, p));
  col = draw(col, wall, p, 0.0035);
  return col;
}
