vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_deep * 1.9, washes(p, 0.1), 0.25);
  // defense: a radar's arcs and its beam
  vec2 c = vec2((floor(p.x / 2.2) + 0.5) * 2.2, 0.22);
  vec2 d = p - c;
  float r = length(d);
  if (p.y > 0.22) {
    float far = smoothstep(1.2, 0.3, r) * smoothstep(0.22, 0.34, p.y) * smoothstep(0.86, 0.72, p.y);
    col = mix(col, u_pale, linework(abs(mod(r, 0.16) - 0.08), p, 0.0016) * 0.3 * far);
    // the beam is soft on both sides and swings slowly from one side to the other
    float off = atan(d.x, d.y) - 0.7 * sin(BEAT * 0.16);
    col = mix(col, mix(u_pale, own(0.3), 0.3), exp(-off * off / 0.03) * 0.42 * far);
  }
  // arms control: rockets in a row; the retired ones are only outlines
  float id = floor(p.x / 0.17);
  vec2 q = vec2((fract(p.x / 0.17) - 0.5) * 0.17, p.y - 0.13);
  float rocket = min(box(q, vec2(0.022, 0.075)), max(abs(q.x) - 0.022 * (1.0 - (q.y - 0.075) / 0.05), max(0.075 - q.y, q.y - 0.125)));
  rocket = min(rocket, box(q - vec2(0.0, -0.065), vec2(0.04, 0.012)));
  float kept = step(h11(id * 3.0 + 5.0), 0.38);
  col = mix(col, mix(u_pale, own(0.3), 0.25), cover(rocket, p) * kept);
  col = mix(col, u_pale, linework(rocket, p, 0.0022) * step(0.5, fract((q.y + q.x) / 0.03)) * (1.0 - kept) * 0.7);
  float ground = abs(p.y - 0.045) - 0.004;
  col = mix(col, u_pale, smoothstep(px, -px, ground) * 0.5);
  // peace: an olive branch
  float stem = 0.9 + 0.02 * sin(p.x * 3.0 + 0.5);
  col = mix(col, accent(0.1), linework(p.y - stem, p, 0.004));
  float leafAt = floor(p.x / 0.11);
  vec2 l = vec2((fract(p.x / 0.11) - 0.5) * 0.11, p.y - stem);
  float sideOf = mod(leafAt, 2.0) < 0.5 ? 1.0 : -1.0;
  // each leaf lies inside its own place on the branch, pointing forward and away from it
  vec2 along = normalize(vec2(0.55, 0.85 * sideOf));
  vec2 fromMid = l - (vec2(-0.027, 0.0) + along * 0.045);
  float leaf = (length(vec2(dot(fromMid, along) / 0.043, dot(fromMid, vec2(-along.y, along.x)) / 0.014)) - 1.0) * 0.014;
  col = mix(col, lay(accent(0.4), accent(0.4), 1.0, leaf, p, vec2(1.0, 0.0)), cover(leaf, p));
  return col;
}
