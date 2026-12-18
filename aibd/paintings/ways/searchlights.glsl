vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_deep * 2.4, washes(p, 0.75), 0.2);
  float swell = abs(fract(p.y / 0.085 + 0.25 * sin(p.x * 5.0 - BEAT)) - 0.5) * 0.085;
  col = mix(col, u_pale, linework(0.0425 - swell, p, 0.0014) * 0.12);
  float light = 0.0;
  float near = floor(p.x / 1.1);
  for (int k = -1; k <= 1; k++) {
    float fk = near + float(k);
    vec2 src = vec2((fk + 0.5) * 1.1, -0.12);
    float aim = 0.4 * sin(BEAT * 0.17 + fk * 2.2);
    vec2 d = p - src;
    float off = abs(atan(d.x, d.y) - aim);
    light = max(light, smoothstep(0.13, 0.03, off) * smoothstep(1.5, 0.2, length(d)));
  }
  col = mix(col, mix(u_pale, accent(0.1), 0.25), light * 0.5);
  // the people in the water
  vec2 cellOf = floor(p / vec2(0.55, 0.5));
  vec2 at = (cellOf + 0.25 + 0.5 * h22(cellOf + 2.0)) * vec2(0.55, 0.5);
  float person = length(p - at) - 0.018;
  col = mix(col, u_pale, smoothstep(px, -px, person) * (0.35 + 0.65 * light));
  float buoy = abs(length(p - at) - 0.05) - 0.011;
  float quarters = step(0.5, fract(atan(p.y - at.y, p.x - at.x) / 6.283 * 4.0 + 0.125));
  col = mix(col, mix(accent(0.1), u_pale, quarters), smoothstep(px, -px, buoy) * smoothstep(0.25, 0.7, light));
  return col;
}
