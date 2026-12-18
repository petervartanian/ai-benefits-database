vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.3), 0.3);
  float bar = box(vec2(p.x, p.y - 0.5), vec2(aspect * 2.0, 0.2));
  col = mix(col, lay(own(0.05), own(0.05), 1.0, bar, p, vec2(1.0, 0.0)), cover(bar, p));
  col = draw(col, bar, p, 0.004);
  col = mix(col, u_line * 1.3, linework(abs(p.y - 0.5) - 0.165, p, 0.002) * 0.5);
  float cx = (floor(p.x / 1.5) + 0.5) * 1.5;
  vec2 q = p - vec2(cx, 0.5);
  float vial = box(q, vec2(0.34, 0.075)) - 0.03;
  col = mix(col, lay(mix(u_pale, accent(0.1), 0.45), u_pale, 1.0, vial, p, vec2(1.0, 0.0)), cover(vial, p));
  col = draw(col, vial, p, 0.0035);
  float sway = 0.05 * sin(BEAT + cx);
  float bubble = box(q - vec2(sway, 0.0), vec2(0.07, 0.045)) - 0.03;
  col = mix(col, lay(u_pale, u_pale, 1.0, bubble, p, vec2(1.0, 0.0)), cover(bubble, p));
  col = draw(col, bubble, p, 0.003);
  float marks = abs(abs(q.x) - 0.115) - 0.005;
  col = mix(col, u_deep * 2.4, smoothstep(px, -px, max(marks, abs(q.y) - 0.1)));
  return col;
}
