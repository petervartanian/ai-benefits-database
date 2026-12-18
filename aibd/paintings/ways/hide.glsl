vec3 painting(vec2 p, float aspect) {
  vec2 w = p + 0.05 * vec2(sin(BEAT + p.y * 3.0), cos(BEAT + p.x * 3.0));
  float n = fbm(w * vec2(1.5, 2.1) + 3.0) + 0.3 * vnoise(w * 6.0);
  float patch = 0.62 - n;
  vec3 col = ground(mix(u_pale, own(0.2), 0.12), p);
  col = mix(col, lay(u_deep * 2.4, u_deep * 2.4, 1.0, patch, p, vec2(0.6, 0.8)), smoothstep(0.012, -0.012, patch));
  // short hairs along the hide
  float hair = vnoise(vec2(p.x * 70.0 + p.y * 18.0, p.y * 9.0));
  col *= 0.94 + 0.1 * hair;
  // the ear tag
  float tx = (floor(p.x / 1.7) + 0.5) * 1.7;
  vec2 q = turn(0.2) * (p - vec2(tx, 0.56));
  float tag = min(box(q, vec2(0.085, 0.1)) - 0.02, box(q - vec2(0.0, 0.14), vec2(0.03, 0.04)) - 0.01);
  col = mix(col, lay(accent(0.1), accent(0.1), 1.0, tag, p, vec2(0.0, 1.0)), cover(tag, p));
  col = draw(col, tag, p, 0.0035);
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, length(q - vec2(0.0, 0.14)) - 0.013));
  col = mix(col, u_deep * 2.6, (step(abs(q.y - 0.02), 0.008) + step(abs(q.y + 0.03), 0.008)) * step(abs(q.x), 0.055) * 0.7);
  return col;
}
