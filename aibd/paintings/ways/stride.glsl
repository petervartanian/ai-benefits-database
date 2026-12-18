vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.5), 0.3);
  // movement: each step is an arc from one footfall to the next
  float walk = GO;
  float id = floor((p.x - walk) / 0.42);
  float t = fract((p.x - walk) / 0.42);
  float arc = 0.5 + 0.3 * 4.0 * t * (1.0 - t);
  float slope = 0.3 * 4.0 * (1.0 - 2.0 * t) / 0.42;
  col = mix(col, own(0.05), linework((p.y - arc) / sqrt(1.0 + slope * slope), p, 0.007));
  float foot = box(vec2((t < 0.5 ? t : t - 1.0) * 0.42, p.y - 0.47), vec2(0.05, 0.02)) - 0.012;
  col = mix(col, lay(u_deep * 2.6, u_deep * 2.6, 1.0, foot, p, vec2(1.0, 0.0)), cover(foot, p));
  float ground = abs(p.y - 0.44) - 0.004;
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, ground) * 0.6);
  // speech: a voice's wave, in bars
  float bar = floor(p.x / 0.03);
  float loud = 0.02 + 0.16 * pow(abs(sin(bar * 0.31 + BEAT) * sin(bar * 0.073 + 1.0)), 1.3);
  float wave = max(abs(fract(p.x / 0.03) - 0.5) * 0.03 - 0.008, abs(p.y - 0.21) - loud);
  col = mix(col, h11(floor(bar / 9.0)) < 0.3 ? accent(0.1) : own(0.38), smoothstep(px, -px, wave));
  return col;
}
