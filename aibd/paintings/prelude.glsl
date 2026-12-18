#extension GL_OES_standard_derivatives : enable
precision highp float;
uniform vec2 u_res;
uniform float u_time;
uniform float u_seed;
uniform float u_bare;
uniform float u_var;
uniform vec3 u_view;
uniform sampler2D u_ramp;
uniform vec3 u_deep;
uniform vec3 u_pale;
uniform vec3 u_line;
uniform vec3 u_canvas;

float px;

// One pace for every painting. GO is what a thing that travels has covered, in heights of
// the band; BEAT is the phase of a thing that sways, breathes, or glimmers, one swing in
// about 16 seconds. A thing that turns moves its rim at the pace of travel (GO / radius).
#define GO (u_time * 0.022)
#define BEAT (u_time * 0.4)

float h11(float n) { return fract(sin(n * 127.1 + u_seed * 0.731) * 43758.5453123); }
float h21(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7)) + u_seed * 1.37) * 43758.5453123); }
vec2 h22(vec2 p) { return vec2(h21(p), h21(p + 17.17)); }
float vnoise(vec2 p) {
  vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(h21(i), h21(i + vec2(1.0, 0.0)), f.x), mix(h21(i + vec2(0.0, 1.0)), h21(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 p) { return 0.5 * vnoise(p) + 0.3 * vnoise(p * 2.07 + 3.1) + 0.2 * vnoise(p * 4.3 + 7.7); }
vec3 pal(float t) { return pow(texture2D(u_ramp, vec2(fract(t), 0.5)).rgb, vec3(2.2)); }
// The first seven eighths of the strip of paints are the part's own color and its near
// neighbors. The last eighth is the one color from elsewhere, used sparingly.
uniform float u_own;
vec3 own(float t) { return pal(fract(t) * (u_own - 0.001)); }
vec3 accent(float t) { return pal(u_own + 0.002 + fract(t) * (0.996 - u_own)); }
mat2 turn(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
float seg(vec2 p, vec2 a, vec2 b) { vec2 pa = p - a, ba = b - a; return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0)); }
float box(vec2 q, vec2 size) { vec2 e = abs(q) - size; return max(e.x, e.y); }

// How much paint covers a point whose signed distance from a shape's edge is d (inside is
// negative). The hand does not paint a clean edge: it wavers, and a dry brush breaks up.
float cover(float d, vec2 p) {
  float waver = (vnoise(p * 7.0) - 0.5) * 0.014 + (vnoise(p * 31.0) - 0.5) * 0.005;
  float dry = (vnoise(p * vec2(90.0, 60.0)) - 0.5) * 0.008;
  return smoothstep(px * 1.3 + 0.002, -px * 1.3 - 0.002, d + waver + dry);
}
// Lay one color over what is there, in strokes that run along dir.
vec3 lay(vec3 under, vec3 col, float c, float d, vec2 p, vec2 dir) {
  float along = dot(p, dir), across = dot(p, vec2(-dir.y, dir.x));
  float strokes = fbm(vec2(along * 3.2, across * 30.0));
  float bristle = vnoise(vec2(along * 9.0, across * 150.0));
  col *= 0.84 + 0.26 * strokes + 0.08 * bristle;
  col *= 1.0 - 0.13 * smoothstep(-0.035, 0.0, d);
  float thin = 0.86 + 0.14 * vnoise(p * 17.0);
  return mix(under, col, c * thin);
}
vec3 ground(vec3 col, vec2 p) { return col * (0.9 + 0.2 * fbm(p * vec2(2.2, 9.0) + 5.0) + 0.05 * vnoise(p * 60.0)); }
// Broad washes of three neighboring tones, as a ground for a subject.
vec3 washes(vec2 p, float base) {
  vec3 col = mix(own(base), own(base + 0.24), smoothstep(0.35, 0.65, fbm(p * vec2(0.9, 1.6) + 3.0)));
  col = mix(col, own(base + 0.53), 0.7 * smoothstep(0.5, 0.8, fbm(p * vec2(1.7, 2.6) + 9.0)));
  return ground(col, p);
}
// A drawn line: its weight follows the pressure of the hand.
float linework(float away, vec2 p, float w) {
  float waver = (vnoise(p * 11.0) - 0.5) * 0.006;
  float press = 0.55 + 0.45 * vnoise(p * 6.0 + 2.0);
  return smoothstep(w * press + px * 1.2, w * press - px * 0.6, abs(away + waver)) * (0.78 + 0.22 * vnoise(p * 40.0));
}
// The outline of a shape whose edge lies where d is zero.
vec3 draw(vec3 col, float d, vec2 p, float w) { return mix(col, u_line * 1.3, linework(d, p, w)); }
// A line along a path from which a point is "away".
vec3 trace(vec3 col, float away, vec2 p, float w, vec3 with) { return mix(col, with, linework(away, p, w)); }
