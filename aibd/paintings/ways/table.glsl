vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.5), 0.3);
  float board = box(vec2(p.x, p.y - 0.5), vec2(aspect * 2.0, 0.2));
  col = mix(col, lay(own(0.2), own(0.2), 1.0, board, p, vec2(1.0, 0.0)), cover(board, p));
  col = draw(col, board, p, 0.0035);
  vec2 q = vec2((fract(p.x / 0.26) - 0.5) * 0.26, abs(p.y - 0.5));
  float plate = length(q - vec2(0.0, 0.11)) - 0.055;
  col = mix(col, lay(u_pale, u_pale, 1.0, plate, p, vec2(1.0, 0.0)), cover(plate, p));
  col = draw(col, plate, p, 0.003);
  col = draw(col, plate + 0.018, p, 0.002);
  float seat = box(q - vec2(0.0, 0.31 + 0.004 * sin(BEAT + floor(p.x / 0.26))), vec2(0.07, 0.05)) - 0.015;
  col = mix(col, lay(own(0.05), own(0.05), 1.0, seat, p, vec2(1.0, 0.0)), cover(seat, p));
  col = draw(col, seat, p, 0.003);
  return col;
}
