vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.25), 0.3);
  float layer = floor(p.y / 0.2);
  float edge = 0.02 * sin(p.x * 5.0 + layer * 2.0);
  float bed = floor((p.y + edge) / 0.2);
  // the beds, from coarse stone at the top to clear water at the bottom
  if (bed > 3.5) {
    col = mix(col, mix(u_deep * 2.6, own(0.3), 0.35), 0.85);
  } else if (bed > 0.5) {
    float grainSize = bed > 2.5 ? 0.075 : bed > 1.5 ? 0.034 : 0.016;
    vec2 x = p / grainSize;
    vec2 n = floor(x), f = fract(x) - 0.5;
    float stone = length(f + (h22(n) - 0.5) * 0.3) * grainSize - grainSize * 0.36;
    vec3 tone = bed > 2.5 ? own(h21(n + 1.0)) : bed > 1.5 ? mix(u_pale, own(0.2), 0.3 + 0.3 * h21(n)) : u_deep * (2.0 + h21(n));
    col = mix(mix(u_pale, own(0.5), 0.25), tone, smoothstep(px, -px, stone));
  } else {
    float wave = 0.01 * sin(p.x * 14.0 + BEAT);
    col = mix(mix(u_pale, accent(0.6), 0.55), u_pale, smoothstep(0.02, 0.0, abs(p.y - 0.12 - wave)) * 0.6);
  }
  col = mix(col, u_line * 1.3, linework(abs(fract((p.y + edge) / 0.2 + 0.5) - 0.5) * 0.2, p, 0.0026) * 0.6);
  // the drops on their way down
  float lane = floor(p.x / 0.13);
  vec2 q = vec2((fract(p.x / 0.13) - 0.5) * 0.13, mod(p.y + GO + h11(lane * 5.0), 0.34) - 0.17);
  float drop = length(q * vec2(1.0, 0.7)) - 0.012;
  col = mix(col, mix(u_pale, accent(0.6), 0.5), smoothstep(px, -px, drop) * step(0.2, p.y));
  return col;
}
