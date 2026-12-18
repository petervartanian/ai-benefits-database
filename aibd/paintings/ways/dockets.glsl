vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.3), 0.3);
  float id = floor(p.x / 0.105);
  float fx = (fract(p.x / 0.105) - 0.5) * 0.105;
  float pillar = step(mod(id, 8.0), 0.5);
  float read = mod(GO, aspect + 1.0) - 0.5;
  float seen = step(p.x, read);
  if (pillar > 0.5) {
    float shaft = box(vec2(fx, p.y - 0.5), vec2(0.036, 0.42));
    col = mix(col, lay(mix(u_pale, own(0.2), 0.2) * (0.92 + 0.1 * sin(fx * 300.0)), u_pale, 1.0, shaft, p, vec2(0.0, 1.0)), cover(shaft, p));
    col = draw(col, shaft, p, 0.003);
    float caps = min(box(vec2(fx, p.y - 0.935), vec2(0.05, 0.02)), box(vec2(fx, p.y - 0.065), vec2(0.05, 0.02)));
    col = mix(col, lay(own(0.62), own(0.62), 1.0, caps, p, vec2(1.0, 0.0)), cover(caps, p));
    col = draw(col, caps, p, 0.0026);
  } else {
    float lean = (h11(id * 3.0 + 1.0) - 0.5) * 0.08;
    vec2 q = turn(lean) * vec2(fx, p.y - 0.1);
    float tall = 0.56 + 0.12 * h11(id * 5.0 + 2.0);
    float file = box(q - vec2(0.0, tall * 0.5), vec2(0.043, tall * 0.5));
    float tab = box(q - vec2(-0.02 + 0.02 * floor(h11(id * 7.0 + 3.0) * 3.0), tall + 0.022), vec2(0.02, 0.026));
    float d = min(file, tab);
    vec3 paint = own(h11(id * 9.0 + 4.0));
    col = mix(col, lay(paint, paint, 1.0, d, p, vec2(0.0, 1.0)), cover(d, p));
    col = draw(col, d, p, 0.003);
    // a file that has been read has its mark
    float mark = box(q - vec2(0.0, tall * 0.62), vec2(0.022, 0.03));
    col = mix(col, mix(u_pale, accent(0.1), seen), cover(mark, p));
  }
  col = mix(col, u_pale, smoothstep(0.07, 0.0, abs(p.x - read)) * 0.45);
  float shelf = box(vec2(p.x, p.y - 0.085), vec2(aspect * 2.0, 0.014));
  col = mix(col, u_deep * 2.6, cover(shelf, p));
  return col;
}
