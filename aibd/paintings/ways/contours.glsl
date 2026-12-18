float heightAt(vec2 p) { return fbm(p * vec2(1.1, 1.7) + 4.0) + 0.25 * sin(p.x * 1.3 + p.y * 2.0); }
vec3 painting(vec2 p, float aspect) {
  float hgt = heightAt(p);
  float level = floor(hgt * 9.0);
  vec3 col = ground(mix(u_pale, own(0.08 * level + 0.1), 0.6), p);
  float e = 0.002;
  float grad = length(vec2(heightAt(p + vec2(e, 0.0)) - hgt, heightAt(p + vec2(0.0, e)) - hgt)) / e;
  col = mix(col, u_line * 1.4, linework((0.5 - abs(fract(hgt * 9.0) - 0.5)) / 9.0 / max(grad, 0.1), p, 0.0022) * 0.75);
  // the river
  float river = abs(p.y - 0.42 - 0.16 * sin(p.x * 1.9) - 0.05 * sin(p.x * 5.3)) - 0.026;
  col = mix(col, lay(accent(0.6), accent(0.6), 1.0, river, p, vec2(1.0, 0.0)), cover(river, p));
  col = draw(col, river, p, 0.0026);
  // the wind
  float lane = p.y + 0.06 * sin(p.x * 2.4 + p.y * 3.0);
  float gust = abs(fract(lane / 0.16) - 0.5) * 0.16 - 0.003;
  col = mix(col, u_pale, smoothstep(px, -px, gust) * step(0.45, fract((p.x - GO) / 0.22 + floor(lane / 0.16) * 0.37)) * 0.85);
  return col;
}
