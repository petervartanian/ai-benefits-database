vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.5), 0.3);
  float gate = (floor(p.x / 1.6) + 0.5) * 1.6;
  float from = p.x - gate;
  float wide = 0.2 + 0.03 * sin(BEAT);
  // light through the opening
  float shaft = abs(from) - wide * (1.2 - 0.45 * p.y);
  col = mix(col, mix(u_pale, accent(0.1), 0.55), smoothstep(0.02, -0.02, shaft) * 0.8);
  // the people who pass
  float who = floor((p.y + GO) / 0.2);
  vec2 f = vec2(from - 0.07 * sin(who * 2.4), mod(p.y + GO, 0.2) - 0.1);
  float body = min(box(f - vec2(0.0, -0.02), vec2(0.02, 0.035)) - 0.01, length(f - vec2(0.0, 0.05)) - 0.024);
  col = mix(col, lay(own(0.05), own(0.05), 1.0, body, p, vec2(0.0, 1.0)), cover(body, p) * step(abs(from), wide));
  // the bars, pushed aside at the opening
  float push = sign(from) * wide * exp(-abs(from) / 0.25);
  float u = (p.x + push * (0.4 + 0.6 * smoothstep(0.0, 1.0, 1.0 - abs(p.y - 0.5))) ) / 0.085;
  float bars = abs(fract(u) - 0.5) * 0.085 - 0.014;
  float shut = step(wide, abs(from));
  col = mix(col, lay(own(0.38) * 0.75, own(0.38), 1.0, bars, p, vec2(0.0, 1.0)), cover(bars, p) * shut);
  col = mix(col, u_line * 1.3, linework(bars, p, 0.002) * shut * 0.8);
  return col;
}
