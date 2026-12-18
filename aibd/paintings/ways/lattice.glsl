vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.6), 0.3);
  vec2 s = vec2(0.26, 0.15);
  vec2 a = mod(p, s * 2.0) - s, b = mod(p + s, s * 2.0) - s;
  vec2 q = dot(a, a) < dot(b, b) ? a : b;
  float atom = length(q) - 0.05 - 0.004 * sin(BEAT + p.x * 3.0);
  float bonds = min(abs(q.y), min(abs(dot(q, normalize(vec2(0.15, 0.26)))), abs(dot(q, normalize(vec2(0.15, -0.26)))))) - 0.012;
  col = mix(col, own(0.38), cover(bonds, p));
  col = draw(col, bonds, p, 0.003);
  col = mix(col, lay(own(0.05), own(0.05), 1.0, atom, p, vec2(1.0, 0.0)), cover(atom, p));
  col = draw(col, atom, p, 0.0035);
  return col;
}
