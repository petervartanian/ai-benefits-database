vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.3), 0.3);
  float beam = box(vec2(p.x, p.y - 0.86), vec2(aspect * 2.0, 0.05));
  float base = box(vec2(p.x, p.y - 0.07), vec2(aspect * 2.0, 0.04));
  float fx = (fract(p.x / 0.34) - 0.5) * 0.34 + 0.004 * sin(BEAT + floor(p.x / 0.34)) * p.y;
  float shaft = box(vec2(fx, p.y - 0.46), vec2(0.06, 0.35));
  float caps = min(box(vec2(fx, p.y - 0.79), vec2(0.085, 0.022)), box(vec2(fx, p.y - 0.13), vec2(0.085, 0.022)));
  col = mix(col, lay(own(0.2) * (0.9 + 0.12 * sin(fx * 180.0)), own(0.2), 1.0, shaft, p, vec2(0.0, 1.0)), cover(shaft, p));
  col = draw(col, shaft, p, 0.003);
  col = mix(col, lay(own(0.62), own(0.62), 1.0, caps, p, vec2(1.0, 0.0)), cover(caps, p));
  col = draw(col, caps, p, 0.003);
  col = mix(col, lay(own(0.05), own(0.05), 1.0, min(beam, base), p, vec2(1.0, 0.0)), cover(min(beam, base), p));
  col = draw(col, min(beam, base), p, 0.0035);
  return col;
}
