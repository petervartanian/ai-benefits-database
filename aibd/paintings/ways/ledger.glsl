vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.55), 0.2);
  float colOf = floor(p.x / 0.95), x = mod(p.x, 0.95);
  float rows = (0.95 - p.y) / 0.1, row = floor(rows);
  float y = (fract(rows) - 0.5) * 0.1;
  col = mix(col, own(0.38), linework(0.05 - abs(y), p, 0.0014) * 0.45);
  col = mix(col, own(0.38), linework(abs(x - 0.52), p, 0.002) * 0.6);
  float kind = floor(h21(vec2(row, colOf) + 3.0) * 9.0);
  // the entry's words, and its sum as a bar that ends at the column's edge
  float words = max(abs(y) - 0.012, max(0.05 - x, x - 0.05 - 0.2 - 0.22 * h21(vec2(row, colOf))));
  col = mix(col, u_deep * 2.6, smoothstep(px, -px, words) * 0.55);
  float sum = 0.1 + 0.22 * h21(vec2(row + 5.0, colOf));
  float over = kind < 1.0 ? 0.1 : 0.0;
  float bar = max(abs(y) - 0.022, max(0.87 - sum - x, x - 0.87 - over));
  vec3 paint = own(0.05 + 0.3 * h21(vec2(row + 8.0, colOf))) * (1.0 + 0.1 * sin(p.y * 6.0 + BEAT));
  col = mix(col, paint, smoothstep(px, -px, bar));
  // waste: the part that runs past the edge is hatched
  col = mix(col, accent(0.1), smoothstep(px, -px, bar) * step(0.87, x) * step(0.5, fract((x + y) / 0.02)));
  // fraud: the whole line is struck out
  if (abs(kind - 1.0) < 0.5) col = mix(col, accent(0.1), linework(y - 0.01 * sin(x * 40.0), p, 0.006) * step(0.04, x) * step(x, 0.9));
  // error: the sum is ringed
  if (abs(kind - 2.0) < 0.5) col = mix(col, accent(0.1), linework(length(vec2(x - 0.87 + sum * 0.5, y) / vec2(sum * 0.5 + 0.035, 0.042)) - 1.0, p, 0.11) * 0.0 + smoothstep(px * 2.0, 0.0, abs((length(vec2(x - 0.87 + sum * 0.5, y) / vec2(sum * 0.5 + 0.04, 0.043)) - 1.0) * 0.043) - 0.004));
  return col;
}
