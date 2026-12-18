vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.1), 0.3);
  float stem = 0.5 + 0.09 * sin(p.x * 2.2 + 0.5 + 0.25 * sin(BEAT));
  float branch = abs(p.y - stem) - 0.012;
  col = mix(col, u_deep * 2.6, cover(branch, p));
  float leafAt = floor(p.x / 0.2);
  vec2 l = vec2((fract(p.x / 0.2) - 0.5) * 0.2, p.y - stem);
  float sideOf = mod(leafAt, 2.0) < 0.5 ? 1.0 : -1.0;
  vec2 along = normalize(vec2(0.5, 0.87 * sideOf));
  vec2 fromMid = l - (vec2(-0.055, 0.0) + along * 0.105);
  float leaf = (length(vec2(dot(fromMid, along) / 0.1, dot(fromMid, vec2(-along.y, along.x)) / 0.032)) - 1.0) * 0.032;
  col = mix(col, lay(own(h11(leafAt * 3.0 + 2.0)), own(0.3), 1.0, leaf, p, vec2(0.0, 1.0)), cover(leaf, p));
  col = draw(col, leaf, p, 0.003);
  float fruit = length(l - vec2(0.045, -sideOf * 0.045)) - 0.026;
  col = mix(col, u_deep * 2.4, cover(fruit, p) * step(h11(leafAt * 5.0 + 3.0), 0.4));
  return col;
}
