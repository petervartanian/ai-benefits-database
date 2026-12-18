// Learning, information and culture: two shelves of books.
vec3 painting(vec2 p, float aspect) {
  vec3 col = mix(u_pale, washes(p, 0.15), 0.38);
  // the culture: paintings on the wall
  float fid = floor(p.x / 0.56);
  vec2 fc = vec2((fid + 0.5 + 0.24 * (h11(fid * 3.0 + 40.0) - 0.5)) * 0.56, 0.795);
  vec2 fs = vec2(0.13 + 0.08 * h11(fid * 5.0 + 41.0), 0.125 + 0.03 * h11(fid * 7.0 + 42.0));
  vec2 nail = fc + vec2(0.0, fs.y + 0.035);
  vec2 fp = turn(0.03 * sin(BEAT + fid * 2.1)) * (p - nail) + vec2(0.0, fs.y + 0.035);
  col = mix(col, u_deep * 2.6, linework(min(seg(fp, vec2(0.0, fs.y + 0.035), vec2(-fs.x * 0.7, fs.y)), seg(fp, vec2(0.0, fs.y + 0.035), vec2(fs.x * 0.7, fs.y))), p, 0.0016) * 0.7);
  float frame = box(fp, fs);
  if (frame < 0.03) {
    col = lay(col, u_deep * 2.6, cover(frame, p), frame, p, vec2(1.0, 0.0));
    col = draw(col, frame, p, 0.003);
    vec2 v = fp / (fs - 0.02);
    float view = box(fp, fs - 0.02);
    // each painting is a few planes of color and one round form
    float planes = step(0.0, v.y - (h11(fid * 9.0 + 43.0) - 0.5) * 1.2 + v.x * (h11(fid * 11.0 + 44.0) - 0.5)) + 2.0 * step(0.0, v.x - (h11(fid * 13.0 + 45.0) - 0.5) * 1.2);
    vec3 paint = own(h21(vec2(fid, planes + 46.0)));
    float disc = length((v - (h22(vec2(fid, 47.0)) - 0.5) * 0.9) * (fs - 0.02)) - 0.045;
    paint = mix(paint, accent(fid * 0.37), step(disc, 0.0) * step(h11(fid * 15.0 + 48.0), 0.45));
    col = lay(col, paint, cover(view, p), view, p, vec2(0.6, 0.8));
    col = mix(col, u_line * 1.3, linework(view, p, 0.0018) * 0.7);
  }
  float y0 = 0.09;
  float shelf = box(p - vec2(aspect * 0.5, y0 - 0.025), vec2(aspect, 0.018));
  col = lay(col, u_deep * 2.4, cover(shelf, p), shelf, p, vec2(1.0, 0.0));
  if (p.y > 0.62) return col;
  float passing = 1.0 + 0.07 * sin(p.x * 2.2 - BEAT);
  float pitch = 0.155;
  float gx = p.x / pitch;
  for (int s = -2; s <= 1; s++) {
    float id = floor(gx) + float(s);
    float group = floor(id / 8.0);
    float place = mod(id + floor(h11(group * 3.0 + 20.0) * 8.0), 8.0);
    if (abs(place - 1.0) < 0.5 || abs(place - 5.0) < 0.5) continue;
    float x = (id + 0.5) * pitch;
    vec2 q2 = p - vec2(x + pitch * 0.5, y0);
    vec3 sheetOf = mix(u_pale, own(0.2), 0.08);
    if (abs(place) < 0.5) {
      // the information: newspapers in a pile
      if (abs(q2.x) > 0.19 || q2.y > 0.3) continue;
      for (int n = 0; n < 6; n++) {
        float fn = float(n);
        vec2 nq = q2 - vec2((h21(vec2(id, fn)) - 0.5) * 0.03, 0.02 + 0.04 * fn);
        float paper = box(nq, vec2(0.14, 0.017));
        col = lay(col, sheetOf, cover(paper, p), paper, p, vec2(1.0, 0.0));
        col = draw(col, paper, p, 0.0024);
        col = mix(col, u_line * 1.4, step(abs(nq.y), 0.004) * step(abs(nq.x + 0.03), 0.07) * 0.75);
      }
      continue;
    }
    if (abs(place - 4.0) < 0.5) {
      // and one whose front page faces the room
      vec2 v = turn(-0.07) * (q2 - vec2(0.0, 0.23));
      float sheet = box(v, vec2(0.13, 0.215));
      if (sheet > 0.03) continue;
      col = lay(col, sheetOf, cover(sheet, p), sheet, p, vec2(0.0, 1.0));
      col = draw(col, sheet, p, 0.0028);
      col = mix(col, u_line * 1.3, smoothstep(px, -px, box(v - vec2(0.0, 0.165), vec2(0.105, 0.022))) * 0.88);
      float plate = box(v - vec2(-0.048, 0.055), vec2(0.056, 0.06));
      col = lay(col, own(0.5) * 0.75, cover(plate, p), plate, p, vec2(1.0, 0.0));
      float print = (v.y + 0.19) / 0.026;
      col = mix(col, u_line * 1.4, step(abs(fract(print) - 0.5), 0.2) * step(0.0, print) * step(v.y, 0.125) * step(abs(v.x), 0.108) * step(0.007, abs(v.x - 0.014)) * step(0.008, plate) * 0.5);
      continue;
    }
    // the learning: books
    float wv = pitch * (0.33 + 0.15 * h21(vec2(id, 1.0)));
    float hv = 0.17 + 0.09 * h21(vec2(id * 3.0, 5.0));
    float lean = (h21(vec2(id * 5.0, 9.0)) < 0.14 ? 0.16 : 0.0) * (h21(vec2(id, 2.0)) < 0.5 ? 1.0 : -1.0);
    vec2 q = turn(lean) * (p - vec2(x, y0)) - vec2(0.0, hv);
    float d = box(q, vec2(wv, hv));
    if (d > 0.04) continue;
    vec3 paint = h21(vec2(id * 7.0, 0.0)) < 0.1 ? accent(id * 0.3) : own(h21(vec2(id * 9.0, 1.0)));
    paint = mix(paint, paint * 0.62, step(abs(abs(q.y) - hv * 0.76), 0.012));
    paint = mix(paint, mix(paint, u_pale, 0.7), step(abs(q.y - hv * 0.22), hv * 0.14) * step(abs(q.x), wv * 0.62) * step(0.5, h21(vec2(id * 11.0, 0.0))));
    col = lay(col, paint * passing, cover(d, p), d, p, vec2(0.0, 1.0));
    col = draw(col, d, p, 0.0032);
  }
  return col;
}
