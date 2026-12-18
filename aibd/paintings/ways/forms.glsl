vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.55), 0.3);
  float belt = box(vec2(p.x, p.y - 0.2), vec2(aspect * 2.0, 0.035));
  col = mix(col, own(0.38) * 0.8, cover(belt, p));
  col = mix(col, u_pale, step(abs(fract((p.x - GO) / 0.07) - 0.5), 0.12) * step(belt, -0.008) * 0.5);
  float counter = (floor(p.x / 1.5) + 0.5) * 1.5;
  float u = p.x - GO;
  float id = floor(u / 0.36);
  vec2 q = vec2((fract(u / 0.36) - 0.5) * 0.36, p.y - 0.55);
  float sheet = box(q, vec2(0.12, 0.3));
  vec3 paper = mix(u_pale, own(0.2), 0.06);
  col = mix(col, lay(paper, paper, 1.0, sheet, p, vec2(0.0, 1.0)), cover(sheet, p));
  col = draw(col, sheet, p, 0.003);
  col = mix(col, own(0.05), smoothstep(px, -px, box(q - vec2(-0.02, 0.23), vec2(0.07, 0.016))) * 0.9);
  float rows = (q.y + 0.2) / 0.05;
  col = mix(col, u_deep * 2.6, step(abs(fract(rows) - 0.5), 0.13) * step(0.0, rows) * step(q.y, 0.17) * step(abs(q.x), 0.09) * 0.5);
  // past the counter a form has its stamp
  float formAt = (id + 0.5) * 0.36 + GO;
  float stamp = length(q - vec2(0.05, -0.2)) - 0.055;
  col = mix(col, accent(0.1), cover(abs(stamp + 0.012) - 0.012, p) * step(counter, formAt));
  // the counter
  float post = box(vec2(p.x - counter, p.y - 0.55), vec2(0.016, 0.46));
  col = mix(col, lay(own(0.05), own(0.05), 1.0, post, p, vec2(0.0, 1.0)), cover(post, p));
  col = draw(col, post, p, 0.003);
  return col;
}
