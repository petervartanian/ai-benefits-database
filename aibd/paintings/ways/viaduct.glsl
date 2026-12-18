// Economy and infrastructure: a viaduct in two tiers, with a train that crosses it.
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.4), 0.42);
  // the water under the arches, and barges that carry crates upstream
  float water = p.y - 0.16 - 0.006 * sin(p.x * 26.0 + BEAT);
  col = lay(col, mix(u_pale, accent(0.6), 0.45), cover(water, p), water, p, vec2(1.0, 0.0));
  if (p.y < 0.3) {
  float drift = p.x - GO;
  float boat = floor(drift / 0.78);
  vec2 bq = vec2(mod(drift, 0.78) - 0.39, p.y - 0.13 - 0.004 * sin(BEAT + boat));
  float hull = max(box(bq, vec2(0.2, 0.04)), -(bq.y + 0.04) - (0.2 - abs(bq.x)) * 0.6);
  col = lay(col, own(0.05 + 0.3 * fract(boat * 0.37)) * 0.75, cover(hull, p), hull, p, vec2(1.0, 0.0));
  col = draw(col, hull, p, 0.0028);
  for (int c = 0; c < 3; c++) {
    float fc = float(c);
    float crate = box(bq - vec2(-0.11 + 0.11 * fc, 0.082), vec2(0.048, 0.04));
    col = lay(col, fract(boat * 0.3 + fc * 0.4) < 0.4 ? accent(fc * 0.3) : own(fract(boat * 0.17 + fc * 0.23)), cover(crate, p), crate, p, vec2(0.0, 1.0));
    col = draw(col, crate, p, 0.0024);
  }
  }
  for (int t = 0; t < 2; t++) {
    float ft = float(t);
    float y0 = 0.46 * ft, h = t == 0 ? 0.46 : 0.2, pitch = t == 0 ? 0.52 : 0.26;
    float gx = p.x / pitch + 0.3 * ft;
    float id = floor(gx), fx = (fract(gx) - 0.5) * pitch, y = p.y - y0;
    if (y > h + 0.03 || y < -0.13) continue;
    float a = pitch * 0.36, spring = h - a - 0.06;
    float opening = y < spring ? max(abs(fx) - a, -y - 0.1) : length(vec2(fx, y - spring)) - a;
    float wall = max(max(-y - 0.1, y - h), -opening);
    col = lay(col, own(h21(vec2(floor(gx + 0.5), ft * 7.0))) * (0.93 + 0.09 * sin(y * 70.0)), cover(wall, p), wall, p, vec2(1.0, 0.0));
    col = draw(col, wall, p, 0.0032);
  }
  float deck = box(p - vec2(aspect * 0.5, 0.668), vec2(aspect, 0.013));
  col = lay(col, own(0.7), cover(deck, p), deck, p, vec2(1.0, 0.0));
  col = draw(col, deck, p, 0.003);
  // a goods train: wagons with their loads and wheels, and an engine at the head of each train
  float along = p.x + GO;
  float car = floor(along / 0.3);
  vec2 wq = vec2(mod(along, 0.3) - 0.15, p.y - 0.685);
  float place = mod(car, 7.0);
  if (place < 5.5 && p.y > 0.66) {
    float engine = step(place, 0.5);
    float wagon = box(wq - vec2(0.0, 0.094), vec2(0.13, mix(0.058, 0.078, engine)));
    vec3 paint = engine > 0.5 ? u_deep * 2.6 : (fract(car * 0.31) < 0.34 ? accent(car * 0.21) : own(fract(car * 0.173)));
    col = lay(col, paint, cover(wagon, p), wagon, p, vec2(1.0, 0.0));
    col = draw(col, wagon, p, 0.0028);
    float load = box(wq - vec2(0.01, 0.19), vec2(0.08, 0.04));
    col = lay(col, own(fract(car * 0.41) + 0.3), cover(load, p) * (1.0 - engine) * step(0.4, fract(car * 0.29)), load, p, vec2(1.0, 0.0));
    float stack = box(wq - vec2(-0.075, 0.2), vec2(0.024, 0.05));
    col = lay(col, u_deep * 2.2, cover(stack, p) * engine, stack, p, vec2(0.0, 1.0));
    float steam = length(wq - vec2(-0.075 + 0.03 * sin(BEAT), 0.272)) - 0.032;
    col = lay(col, u_pale, cover(steam, p) * engine * 0.8, steam, p, vec2(1.0, 0.3));
    float wheel = min(length(wq - vec2(-0.075, 0.024)), length(wq - vec2(0.075, 0.024))) - 0.026;
    col = lay(col, u_deep * 2.0, cover(wheel, p), wheel, p, vec2(1.0, 0.0));
  }
  return col;
}
