vec3 painting(vec2 p, float aspect) {
  float fu = p.x + 0.35 * p.y;
  float strip = floor(fu / 0.5);
  float half0 = step(0.56 + 0.1 * sin(strip * 1.7), p.y);
  vec2 plot = vec2(strip, half0);
  vec3 soil = mix(u_pale, own(h21(plot + 3.0)), 0.5);
  vec3 col = ground(soil, p) * (0.93 + 0.1 * sin(p.x * 2.0 + p.y - BEAT));
  float dir = h21(plot + 5.0);
  float fv = dir < 0.34 ? p.y : dir < 0.67 ? fu : p.y - 0.7 * p.x;
  float furrow = abs(fract(fv / 0.045) - 0.5) * 0.045;
  col = mix(col, mix(soil, u_deep * 2.4, 0.55), linework(0.0225 - furrow, p, 0.003) * 0.6);
  float edge = min(min(fract(fu / 0.5), 1.0 - fract(fu / 0.5)) * 0.5, abs(p.y - 0.56 - 0.1 * sin(strip * 1.7)));
  col = mix(col, u_line * 1.3, linework(edge, p, 0.003) * 0.8);
  // the harvest in sacks
  float id = floor(p.x / 0.15);
  vec2 q = vec2((fract(p.x / 0.15) - 0.5) * 0.15, p.y - 0.085);
  float count = 1.0 + floor(3.0 * h11(floor(id / 3.0) * 5.0 + 1.0));
  if (mod(id, 3.0) < count) {
    float sack = length(q / vec2(1.0, 1.25)) - 0.058;
    col = mix(col, lay(accent(0.1), accent(0.1), 1.0, sack, p, vec2(0.0, 1.0)), cover(sack, p));
    col = draw(col, sack, p, 0.003);
    col = mix(col, u_line * 1.3, linework(max(abs(q.y - 0.045), abs(q.x) - 0.03), p, 0.002) * 0.8);
  }
  return col;
}
