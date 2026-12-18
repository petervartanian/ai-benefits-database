vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.35), 0.36);
  // the railway: ballast, sleepers, two rails
  float bedD = abs(p.y - 0.3) - 0.17;
  col = mix(col, mix(u_pale, own(0.55), 0.35), cover(bedD, p) * 0.9);
  float sleeper = box(vec2((fract(p.x / 0.1) - 0.5) * 0.1, p.y - 0.3), vec2(0.024, 0.14));
  col = mix(col, lay(u_deep * 3.0, u_deep * 3.0, 1.0, sleeper, p, vec2(0.0, 1.0)), cover(sleeper, p));
  float rails = abs(abs(p.y - 0.3) - 0.085) - 0.011;
  col = mix(col, lay(u_pale * 0.92, u_pale * 0.92, 1.0, rails, p, vec2(1.0, 0.0)), cover(rails, p));
  col = draw(col, rails, p, 0.0022);
  // the boom of the crossing, in warning stripes, on its posts
  float boom = box(vec2(p.x, p.y - 0.72), vec2(aspect * 2.0, 0.06));
  vec3 stripe = mix(accent(0.1), u_deep * 2.4, step(0.5, fract((p.x + p.y) / 0.16)));
  col = mix(col, lay(stripe, stripe, 1.0, boom, p, vec2(1.0, 0.0)), cover(boom, p));
  col = draw(col, boom, p, 0.0032);
  float px0 = (floor(p.x / 0.9) + 0.5) * 0.9;
  float post = box(p - vec2(px0, 0.46), vec2(0.022, 0.5));
  if (p.y < 0.66 || p.y > 0.78) {
    col = mix(col, lay(u_deep * 2.6, u_deep * 2.6, 1.0, post, p, vec2(0.0, 1.0)), cover(post, p));
    col = draw(col, post, p, 0.0026);
  }
  // two lamps on each post, lit in turn
  for (int k = 0; k < 2; k++) {
    float sideOf = k == 0 ? -1.0 : 1.0;
    float lamp = length(p - vec2(px0 + sideOf * 0.07, 0.9)) - 0.045;
    float on = smoothstep(-0.35, 0.35, sin(BEAT) * sideOf);
    col = mix(col, lay(mix(own(0.05) * 0.55, own(0.05) * 1.25, on), own(0.05), 1.0, lamp, p, vec2(1.0, 0.0)), cover(lamp, p));
    col = draw(col, lamp, p, 0.0028);
  }
  return col;
}
