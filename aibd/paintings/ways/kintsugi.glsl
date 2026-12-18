vec3 painting(vec2 p, float aspect) {
  vec2 x = p / 0.42;
  vec2 n = floor(x), f = fract(x);
  vec2 mg = vec2(0.0), mr = vec2(0.0);
  float md = 8.0;
  for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) {
    vec2 g = vec2(float(i), float(j));
    vec2 r = g + h22(n + g) - f;
    float d2 = dot(r, r);
    if (d2 < md) { md = d2; mr = r; mg = g; }
  }
  md = 8.0;
  for (int j = -2; j <= 2; j++) for (int i = -2; i <= 2; i++) {
    vec2 g = mg + vec2(float(i), float(j));
    vec2 r = g + h22(n + g) - f;
    if (dot(mr - r, mr - r) > 0.00001) md = min(md, dot(0.5 * (mr + r), normalize(r - mr)));
  }
  float d = md * 0.42;
  vec2 shard = n + mg;
  vec3 glaze = mix(u_pale, own(h21(shard + 3.0)), 0.3 + 0.3 * h21(shard + 5.0));
  // the vessel's painted band runs across the shards unbroken
  float band = abs(p.y - 0.5 - 0.1 * sin(p.x * 2.0)) - 0.11;
  glaze = mix(glaze, own(0.05), smoothstep(px, -px, band) * 0.75);
  glaze = mix(glaze, mix(u_pale, own(0.2), 0.2), smoothstep(px, -px, abs(band + 0.06) - 0.012));
  vec3 col = lay(glaze, glaze, 1.0, -d, p, vec2(1.0, 0.0));
  float seam = d - 0.011 - 0.004 * vnoise(p * 30.0);
  float gleam = 0.85 + 0.25 * sin(p.x * 5.0 + p.y * 3.0 - BEAT);
  col = mix(col, accent(0.1) * gleam, smoothstep(px, -px, seam));
  return col;
}
