vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.15), 0.3);
  vec2 g = vec2(p.x / 0.3, (p.y - 0.04) / 0.31);
  vec2 id = floor(g), q = (fract(g) - 0.5) * vec2(0.3, 0.31);
  float desk = box(q - vec2(0.0, 0.03), vec2(0.105, 0.055));
  col = mix(col, lay(own(0.38), own(0.38), 1.0, desk, p, vec2(1.0, 0.0)), cover(desk, p));
  col = draw(col, desk, p, 0.003);
  float page0 = box(q - vec2(-0.03, 0.03), vec2(0.035, 0.03));
  col = mix(col, mix(u_pale, own(0.2), 0.05), cover(page0, p));
  // the pupil: a head and shoulders, seen from above; the newest one is marked
  float taken = step(h21(id + 3.0), 0.82);
  float newest = step(distance(id, vec2(floor(mod(BEAT * 0.2, 6.0)) * 2.0 + 1.0, 1.0)), 0.5);
  float pupil = min(length(q - vec2(0.0, -0.075)) - 0.034, box(q - vec2(0.0, -0.085), vec2(0.06, 0.022)) - 0.014);
  vec3 paint = newest > 0.5 ? accent(0.1) : own(h21(id + 5.0));
  col = mix(col, lay(paint, paint, 1.0, pupil, p, vec2(1.0, 0.0)), cover(pupil, p) * max(taken, newest));
  col = mix(col, u_line * 1.3, linework(pupil, p, 0.0024) * max(taken, newest));
  return col;
}
