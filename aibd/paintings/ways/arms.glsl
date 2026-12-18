vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.3);
  float id = floor(p.x / 0.72);
  vec2 q = vec2((fract(p.x / 0.72) - 0.5) * 0.72, p.y);
  float a = 0.5 + 0.3 * sin(BEAT * 0.5 + id * 1.7), b = -1.2 + 0.35 * sin(BEAT * 0.5 + id * 2.3);
  vec2 foot = vec2(-0.12, 0.12), elbow = foot + vec2(sin(a), cos(a)) * 0.36, wrist = elbow + vec2(sin(a - b), cos(a - b)) * 0.3;
  float base = box(q - vec2(-0.12, 0.06), vec2(0.11, 0.06));
  col = mix(col, lay(own(0.05), own(0.05), 1.0, base, p, vec2(1.0, 0.0)), cover(base, p));
  col = draw(col, base, p, 0.0035);
  float upper = seg(q, foot, elbow) - 0.04, fore = seg(q, elbow, wrist) - 0.03;
  col = mix(col, lay(own(0.3), own(0.3), 1.0, upper, p, vec2(0.0, 1.0)), cover(upper, p));
  col = draw(col, upper, p, 0.0035);
  col = mix(col, lay(own(0.62), own(0.62), 1.0, fore, p, vec2(1.0, 0.0)), cover(fore, p));
  col = draw(col, fore, p, 0.0035);
  float joints = min(length(q - foot), length(q - elbow)) - 0.05;
  col = mix(col, lay(u_deep * 2.6, u_deep * 2.6, 1.0, joints, p, vec2(1.0, 0.0)), cover(joints, p));
  col = draw(col, joints, p, 0.003);
  float grip = box(q - wrist - vec2(0.0, -0.045), vec2(0.05, 0.022));
  col = mix(col, lay(u_deep * 2.6, u_deep * 2.6, 1.0, grip, p, vec2(1.0, 0.0)), cover(grip, p));
  col = draw(col, grip, p, 0.003);
  return col;
}
