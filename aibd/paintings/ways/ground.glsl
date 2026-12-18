// A part whose painting is still to come: only the washed ground in its colors.
vec3 painting(vec2 p, float aspect) {
  return mix(u_pale, washes(p, 0.3), 0.5);
}
