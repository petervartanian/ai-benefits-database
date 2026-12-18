vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.25), 0.34);
  float id = floor(p.x / 0.4);
  vec2 q = vec2((fract(p.x / 0.4) - 0.5) * 0.4, p.y);
  float tall = 0.42 + 0.18 * h11(id * 3.0 + 1.0);
  // the smoke: less from each chimney than from the one before
  float much = max(0.0, 0.9 - 0.16 * mod(id, 7.0));
  float rise = p.y - tall;
  float drift = q.x - 0.1 * rise - 0.03 * sin(rise * 14.0 - BEAT + id);
  float plume = abs(drift) - (0.02 + 0.22 * rise) * much;
  float thin = fbm(vec2(drift * 9.0, rise * 6.0 - GO * 6.0) + id);
  col = mix(col, mix(u_deep * 2.8, own(0.38), 0.5), smoothstep(0.03, -0.03, plume) * step(0.0, rise) * much * smoothstep(0.25, 0.6, thin + 0.25 * much) * (1.0 - smoothstep(0.2, 0.55, rise)));
  float chimney = max(abs(q.x) - mix(0.05, 0.035, q.y / tall), q.y - tall);
  vec3 brick = own(h11(id * 5.0 + 2.0));
  col = mix(col, lay(brick, brick, 1.0, chimney, p, vec2(0.0, 1.0)), cover(chimney, p));
  col = draw(col, chimney, p, 0.0035);
  float band = max(abs(q.y - tall + 0.05) - 0.014, abs(q.x) - 0.05);
  col = mix(col, accent(0.1), smoothstep(px, -px, band));
  float works = box(vec2(p.x, p.y - 0.06), vec2(aspect * 2.0, 0.07));
  col = mix(col, lay(u_deep * 2.6, u_deep * 2.6, 1.0, works, p, vec2(1.0, 0.0)), cover(works, p));
  return col;
}
