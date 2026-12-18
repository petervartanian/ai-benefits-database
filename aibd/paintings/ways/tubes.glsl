// Care and tests brought closer to patients: test tubes in their rack, with bubbles that rise.
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.6), 0.42);
  float rail = min(abs(p.y - 0.3), abs(p.y - 0.66)) - 0.014;
  col = lay(col, own(0.2) * 0.8, cover(rail, p), rail, p, vec2(1.0, 0.0));
  col = draw(col, rail, p, 0.0026);
  float pitch = 0.24;
  float gx = p.x / pitch;
  for (int s = -1; s <= 1; s++) {
    float id = floor(gx) + float(s);
    float lean = (h11(id * 3.0 + 1.0) - 0.5) * 0.14 + 0.02 * sin(BEAT + id);
    vec2 q = turn(lean) * (p - vec2((id + 0.5) * pitch, 0.5));
    float w = 0.055, top = 0.36, bottom = -0.38;
    // a tube: straight sides, a round bottom, and a rim
    float tube = q.y > bottom + w ? max(abs(q.x) - w, q.y - top) : length(vec2(q.x, q.y - (bottom + w))) - w;
    if (tube > 0.05) continue;
    float level = mix(-0.2, 0.22, h11(id * 5.0 + 2.0)) + 0.008 * sin(BEAT + id * 2.0 + q.x * 30.0);
    float liquid = max(tube + 0.009, q.y - level);
    col = lay(col, mix(u_pale, own(0.5), 0.1), cover(tube, p) * 0.75, tube, p, vec2(0.0, 1.0));
    col = lay(col, h11(id * 7.0) < 0.2 ? accent(id * 0.3) : own(h11(id * 9.0 + 3.0)), cover(liquid, p), liquid, p, vec2(0.0, 1.0));
    col = draw(col, tube, p, 0.003);
    float rim = box(q - vec2(0.0, top), vec2(w * 1.25, 0.012));
    col = lay(col, own(h11(id * 11.0 + 4.0)) * 0.7, cover(rim, p), rim, p, vec2(1.0, 0.0));
    col = draw(col, rim, p, 0.0025);
    for (int b = 0; b < 3; b++) {
      float fb = float(b);
      float by = bottom + w + fract(GO * 2.5 + h11(id * 13.0 + fb)) * (level - bottom - w - 0.03);
      float bubble = abs(length(q - vec2((h11(id * 17.0 + fb) - 0.5) * w, by)) - 0.009) - 0.0022;
      col = mix(col, u_pale, smoothstep(px, -px, bubble) * 0.85);
    }
  }
  return col;
}
