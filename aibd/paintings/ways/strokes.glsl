vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.15), 0.25);
  float near = floor(p.x / 0.3);
  for (int k = -3; k <= 1; k++) {
    float id = near + float(k);
    vec2 a = vec2((id + 0.2 + 0.6 * h11(id * 3.0 + 1.0)) * 0.3, 0.16 + 0.68 * h11(id * 5.0 + 2.0));
    float bend = (h11(id * 7.0 + 3.0) - 0.5) * 1.2 + 0.05 * sin(BEAT + id);
    vec2 q = turn(bend) * (p - a);
    float lenOf = 0.5 + 0.35 * h11(id * 9.0 + 4.0);
    float grown = lenOf * (0.75 + 0.25 * sin(BEAT + id * 1.7));
    q.y += 0.12 * q.x * q.x;
    float wide = 0.075 * (1.0 - 0.6 * smoothstep(grown * 0.6, grown, q.x)) * (0.75 + 0.25 * vnoise(vec2(q.x * 9.0, id)));
    float stroke = max(abs(q.y) - wide, max(-q.x, q.x - grown));
    float bristle = vnoise(vec2(q.x * 6.0, q.y * 140.0 + id));
    vec3 paint = h11(id * 11.0 + 5.0) < 0.2 ? accent(0.1) : own(h11(id * 13.0 + 6.0));
    col = mix(col, paint * (0.85 + 0.25 * bristle), smoothstep(px, -px, stroke + 0.02 * bristle * smoothstep(grown * 0.5, grown, q.x)));
  }
  return col;
}
