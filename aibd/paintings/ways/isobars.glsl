float pressure(vec2 p) {
  float t = BEAT * 0.15;
  return sin(p.x * 1.3 + 0.6 * sin(p.y * 2.1 + t)) + cos(p.y * 2.5 - 0.7 * sin(p.x * 1.7 - t * 0.8)) + 0.5 * sin((p.x + p.y) * 1.9 + t * 0.6);
}
vec3 painting(vec2 p, float aspect) {
  float f = pressure(p);
  vec3 col = mix(u_pale, mix(own(0.2), own(0.05), smoothstep(-1.5, 2.0, f)), 0.22 + 0.2 * smoothstep(0.8, 2.3, f));
  col = ground(col, p);
  float e = 0.002;
  float grad = length(vec2(pressure(p + vec2(e, 0.0)) - f, pressure(p + vec2(0.0, e)) - f)) / e;
  float level = f * 3.0;
  float away = (0.5 - abs(fract(level) - 0.5)) / 3.0 / max(grad, 0.05);
  float heavy = step(abs(mod(floor(level + 0.5), 3.0)), 0.5);
  col = trace(col, away, p, mix(0.0022, 0.0042, heavy), mix(u_deep * 2.6, own(0.05), 0.3));
  return col;
}
