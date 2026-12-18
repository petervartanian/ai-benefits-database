vec3 painting(vec2 p, float aspect) {
  // the room behind: soft lights and shapes
  vec3 room = mix(accent(0.1), u_pale, 0.35) * (0.75 + 0.35 * fbm(p * vec2(1.2, 1.6) + vec2(GO, 0.0)));
  float shape = smoothstep(0.52, 0.45, fbm(p * vec2(1.6, 1.1) + 7.0 + vec2(GO, 0.0)));
  room = mix(room, u_deep * 2.6, shape * 0.65);
  vec3 col = room;
  float n = p.y / 0.1;
  float within = fract(n);
  float slat = abs(within - 0.5) * 0.1 - 0.039;
  vec3 paint = mix(own(0.62), own(0.05), 0.35) * (0.75 + 0.5 * within);
  col = mix(col, lay(paint, paint, 1.0, slat, p, vec2(1.0, 0.0)), smoothstep(px, -px, slat));
  col = mix(col, u_line * 1.3, linework(slat, p, 0.0018) * 0.6);
  float cord = abs(p.x - (floor(p.x / 1.3) + 0.5) * 1.3) - 0.006;
  col = mix(col, u_pale, smoothstep(px, -px, cord) * 0.9);
  return col;
}
