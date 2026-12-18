// Security and sovereignty: a harbor. Ships of many lands lie together in calm water, each
// under its own flag (sovereignty), behind a sea wall and under the lamp of a lighthouse that
// keeps watch over them all (security).
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.1), 0.34);
  // the lamp's light: a soft beam that moves slowly over the harbor
  float lx = (floor(p.x / 2.5) + 0.5) * 2.5 - 0.85;
  vec2 lamp = vec2(lx, 0.83);
  vec2 d = p - lamp;
  float aim = -0.2 + 0.2 * sin(BEAT * 0.28);
  float beam = smoothstep(0.24, 0.0, abs(atan(d.y, abs(d.x)) - aim)) * smoothstep(1.5, 0.1, length(d));
  col = mix(col, mix(u_pale, accent(0.1), 0.35), beam * 0.45);
  // the sea wall behind the ships
  float wall = box(vec2(p.x, p.y - 0.3), vec2(aspect * 2.0, 0.035));
  col = mix(col, lay(own(0.38), own(0.38), 1.0, wall, p, vec2(1.0, 0.0)), cover(wall, p));
  col = mix(col, u_line * 1.3, linework((0.5 - abs(fract(p.x / 0.12) - 0.5)) * 0.12, p, 0.0014) * step(wall, -0.004) * 0.4);
  col = draw(col, wall, p, 0.003);
  // the lighthouse on the wall: a tower in bands, a gallery, the lamp
  vec2 t = p - vec2(lx, 0.0);
  float girth = mix(0.062, 0.04, clamp((t.y - 0.33) / 0.42, 0.0, 1.0));
  float tower = max(abs(t.x) - girth, max(0.33 - t.y, t.y - 0.75));
  vec3 bands = mod(floor((t.y - 0.33) / 0.105), 2.0) < 0.5 ? mix(u_pale, own(0.2), 0.08) : own(0.05);
  col = mix(col, lay(bands, bands, 1.0, tower, p, vec2(0.0, 1.0)), cover(tower, p));
  col = draw(col, tower, p, 0.0034);
  float gallery = box(t - vec2(0.0, 0.765), vec2(0.066, 0.014));
  float house = box(t - vec2(0.0, 0.83), vec2(0.038, 0.05));
  float cap = max(abs(t.x) - 0.055 * (1.0 - (t.y - 0.88) / 0.07), max(0.88 - t.y, t.y - 0.95));
  col = mix(col, lay(accent(0.1), accent(0.1), 1.0, house, p, vec2(1.0, 0.0)), cover(house, p));
  col = draw(col, house, p, 0.003);
  col = mix(col, lay(u_deep * 2.6, u_deep * 2.6, 1.0, min(gallery, cap), p, vec2(1.0, 0.0)), cover(min(gallery, cap), p));
  col = draw(col, min(gallery, cap), p, 0.003);
  // the calm water
  float water = p.y - 0.2 - 0.004 * sin(p.x * 9.0 + BEAT);
  col = mix(col, lay(mix(u_pale, own(0.3), 0.5), own(0.3), 1.0, water, p, vec2(1.0, 0.0)), cover(water, p));
  float ripple = abs(fract(p.y / 0.045 + 0.2 * sin(p.x * 6.0 - BEAT)) - 0.5) * 0.045;
  col = mix(col, u_pale, linework(0.0225 - ripple, p, 0.0014) * 0.35 * step(water, -0.008));
  // the ships at anchor, each with its mast and its flag
  float near = floor(p.x / 0.56);
  for (int k = -1; k <= 1; k++) {
    float id = near + float(k);
    float bob = 0.006 * sin(BEAT + id * 1.9);
    vec2 q = p - vec2((id + 0.5 + 0.3 * (h11(id * 3.0 + 1.0) - 0.5)) * 0.56, 0.19 + bob);
    if (abs(q.x) > 0.3) continue;
    float lenOf = 0.17 + 0.05 * h11(id * 5.0 + 2.0);
    float hull = max(box(q, vec2(lenOf, 0.045)), -(q.y + 0.045) - (lenOf - abs(q.x)) * 0.7);
    float mastTop = 0.44 + 0.14 * h11(id * 7.0 + 3.0);
    float mast = box(q - vec2(-0.03, mastTop * 0.5), vec2(0.006, mastTop * 0.5));
    float cabin = box(q - vec2(0.05, 0.07), vec2(0.06, 0.03));
    // a mast is finer than a brush's edge
    col = mix(col, u_deep * 2.6, smoothstep(px, -px, mast));
    col = mix(col, lay(mix(u_pale, own(0.2), 0.1), u_pale, 1.0, cabin, p, vec2(1.0, 0.0)), cover(cabin, p));
    col = draw(col, cabin, p, 0.0026);
    vec3 paint = own(h11(id * 9.0 + 4.0));
    col = mix(col, lay(paint, paint, 1.0, hull, p, vec2(1.0, 0.0)), cover(hull, p));
    col = draw(col, hull, p, 0.0032);
    // the flag: two colors and its own device; it stirs a little
    vec2 f = q - vec2(-0.024, mastTop - 0.062);
    f.y -= 0.006 * sin(f.x * 26.0 - BEAT + id) * clamp(f.x / 0.17, 0.0, 1.0);
    float cloth = box(f - vec2(0.088, 0.0), vec2(0.088, 0.056));
    if (cloth < 0.03) {
      vec2 uv = vec2(f.x / 0.176, f.y / 0.056);
      float device = floor(h11(id * 11.0 + 5.0) * 6.0);
      vec3 a = h11(id * 13.0 + 6.0) < 0.5 ? mix(u_pale, own(0.2), 0.1) : u_deep * 2.6;
      vec3 b = h11(id * 15.0 + 7.0) < 0.6 ? accent(h11(id * 17.0 + 8.0)) : own(h11(id * 19.0 + 9.0));
      float charge = device < 1.0 ? step(0.0, uv.y)
        : device < 2.0 ? step(abs(uv.x - 0.5), 0.17)
        : device < 3.0 ? step(abs(uv.y * 0.5 - (uv.x - 0.5) * 0.62), 0.14)
        : device < 4.0 ? step(length(vec2((uv.x - 0.5) * 1.55, uv.y * 0.5)), 0.27)
        : device < 5.0 ? step(uv.x, 0.45) * step(0.0, uv.y)
        : step(uv.x * 1.2 + abs(uv.y) * 0.6, 0.6);
      vec3 flagPaint = mix(a, b, charge);
      col = mix(col, lay(flagPaint, flagPaint, 1.0, cloth, p, vec2(1.0, 0.0)), cover(cloth, p));
      col = draw(col, cloth, p, 0.0026);
    }
  }
  return col;
}
