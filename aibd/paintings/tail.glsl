void main() {
  float aspect = u_res.x / u_res.y * u_view.z;
  px = u_view.z / u_res.y;
  vec2 p = gl_FragCoord.xy / u_res.y * u_view.z + u_view.xy;
  vec3 col = painting(p, aspect);
  if (u_bare > 0.5) {
    // a part without benefits: the bare ground with only the drawing of its picture
    float value = dot(col, vec3(0.3, 0.6, 0.1));
    float drawn = clamp(length(vec2(dFdx(value), dFdy(value))) * 9.0, 0.0, 1.0);
    col = u_canvas * (0.96 + 0.06 * fbm(p * vec2(3.0, 12.0)));
    col = mix(col, u_line * 2.2, drawn * 0.55 * (0.6 + 0.4 * vnoise(p * 40.0)));
  }
  float weave = vnoise(gl_FragCoord.xy * vec2(0.9, 0.14)) * 0.5 + vnoise(gl_FragCoord.xy * vec2(0.14, 0.9)) * 0.5;
  col *= 0.96 + 0.08 * weave;
  vec2 v = gl_FragCoord.xy / u_res - 0.5;
  col *= 1.0 - 0.16 * dot(v, v);
  col = pow(max(col, 0.0), vec3(1.0 / 2.2));
  col += (h21(gl_FragCoord.xy + 3.0) - 0.5) * 0.014;
  gl_FragColor = vec4(col, 1.0);
}
