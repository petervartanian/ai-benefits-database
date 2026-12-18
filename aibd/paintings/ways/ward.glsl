vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.3);
  float side = p.y > 0.5 ? 1.0 : -1.0;
  float along = p.x / 0.46 + (side > 0.0 ? 0.0 : 0.5);
  float room = floor(along), rx = (fract(along) - 0.5) * 0.46, ry = abs(p.y - 0.5) - 0.12;
  float walls = box(vec2(rx, ry - 0.24), vec2(0.21, 0.23));
  col = lay(col, mix(u_pale, own(h21(vec2(room, side))), 0.5), cover(walls, p), walls, p, vec2(1.0, 0.0));
  col = draw(col, walls, p, 0.0035);
  vec2 bq = vec2(rx + 0.05, ry - 0.25);
  float bed = box(bq, vec2(0.075, 0.14)) - 0.012;
  vec3 linen = mix(u_pale, own(0.2), 0.08);
  col = lay(col, bq.y < 0.03 ? own(h21(vec2(room * 3.0, side + 5.0))) : linen, cover(bed, p), bed, p, vec2(0.0, 1.0));
  col = draw(col, bed, p, 0.0026);
  float pillow = box(bq - vec2(0.0, 0.095), vec2(0.048, 0.024)) - 0.008;
  col = mix(col, u_line * 1.3, linework(pillow, p, 0.0018) * 0.7);
  // the people in the corridor
  for (int k = 0; k < 2; k++) {
    float way = k == 0 ? 1.0 : -1.0;
    float u = p.x - way * GO + 0.2 * float(k);
    vec2 q = vec2((fract(u / 0.52) - 0.5) * 0.52, p.y - 0.5 - way * 0.048);
    float body = length(q) - 0.026;
    col = lay(col, h11(floor(u / 0.52) * 3.0 + float(k)) < 0.3 ? accent(0.1) : u_deep * 2.6, cover(body, p), body, p, vec2(1.0, 0.0));
    col = draw(col, body, p, 0.0022);
  }
  return col;
}
