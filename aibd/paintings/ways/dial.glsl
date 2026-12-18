vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.3);
  vec2 c = vec2(aspect * 0.5, -0.95);
  vec2 d = p - c;
  float r = length(d), a = atan(d.x, d.y);
  float face = abs(r - 1.55) - 0.33;
  col = mix(col, lay(mix(u_pale, own(0.2), 0.25), u_pale, 1.0, face, p, vec2(1.0, 0.0)), cover(face, p));
  col = draw(col, face, p, 0.004);
  // the hours given back
  float given = max(face + 0.03, abs(a - 0.16) - 0.13);
  col = mix(col, lay(accent(0.1), accent(0.1), 1.0, given, p, vec2(1.0, 0.0)), cover(given, p) * 0.85);
  float hour = abs(fract(a / 0.26179 + 0.5) - 0.5) * 0.26179 * r;
  float minute = abs(fract(a / 0.05236 + 0.5) - 0.5) * 0.05236 * r;
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, max(hour - 0.012, abs(r - 1.76) - 0.085)));
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, max(minute - 0.004, abs(r - 1.83) - 0.03)) * 0.8);
  float at = 0.3 * sin(BEAT * 0.11);
  vec2 tip = c + vec2(sin(at), cos(at)) * 1.72;
  col = mix(col, own(0.05), smoothstep(px, -px, seg(p, c, tip) - 0.011));
  return col;
}
