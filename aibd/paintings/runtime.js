// The band at the head of the front page. The page draws the painting itself: the painting of
// the whole Database first, and the painting of a domain or a unit once a reader chooses one.
// Without a script, or without WebGL, the band keeps its still picture.
(function () {
  "use strict";
  var P = window.AIBD_PAINTINGS;
  var art = document.querySelector("[data-art]");
  if (!P || !art) return;
  var canvas = art.querySelector("[data-live]");
  var veil = art.querySelector("[data-veil]");
  if (!canvas || !veil) return;
  var gl = canvas.getContext("webgl", { antialias: false, alpha: false, preserveDrawingBuffer: true });
  if (!gl) return;
  gl.getExtension("OES_standard_derivatives");
  var FULL = P.domains;

/*COLOR*/

  function make(type, source) {
    var shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    return shader;
  }
  var corner = make(gl.VERTEX_SHADER, "attribute vec2 a; void main() { gl_Position = vec4(a, 0.0, 1.0); }");
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  var NAMES = ["u_res", "u_time", "u_seed", "u_bare", "u_var", "u_view", "u_ramp", "u_deep", "u_pale", "u_line", "u_canvas", "u_own"];


  // Each painting is a program of its own, compiled when it is first shown.
  var programs = {};
  function programFor(way) {
    if (way in programs) return programs[way];
    var entry = null;
    try {
      var program = gl.createProgram();
      gl.attachShader(program, corner);
      gl.attachShader(program, make(gl.FRAGMENT_SHADER, P.prelude + P.ways[way] + P.tail));
      gl.bindAttribLocation(program, 0, "a");
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
      entry = { program: program, U: {} };
      NAMES.forEach(function (name) { entry.U[name] = gl.getUniformLocation(program, name); });
    } catch (problem) {
      entry = null;
    }
    programs[way] = entry;
    return entry;
  }

  // The paints of a painting, as a strip of colors on the graphics chip.
  var looks = {};
  function lookOf(number) {
    if (looks[number]) return looks[number];
    var node = P.nodes[number];
    var paints = { number: number, colors: node.colors, other: node.other };
    var look = node.general
      ? generalOf(P.domains.map(function (domain) { return P.nodes[domain.number].colors; }))
      : node.kept ? paintsOf(paints, node.kept === "composition") : tonesOf(paints);
    look.texture = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, look.texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 256, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, look.ramp);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.REPEAT);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    looks[number] = look;
    return look;
  }

  var FIRST = P.first;
  var chosen = null;
  var shown = null;
  var clock = 30;
  var last = null;
  var drawnAt = 0;
  var gap = 33;
  var slow = 0;
  var scale = 1;
  var live = false;
  var inView = true;
  var still = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  function fit() {
    var box = art.querySelector("picture").getBoundingClientRect();
    // one picture for each pixel of the screen, up to two for each pixel of the page
    var ratio = Math.min(window.devicePixelRatio || 1, 2) * scale;
    var width = Math.max(2, Math.round(box.width * ratio));
    var height = Math.max(2, Math.round(box.height * ratio));
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
  }

  function draw() {
    var node = P.nodes[shown];
    var entry = node && programFor(node.way);
    if (!entry) return false;
    var look = lookOf(shown);
    var U = entry.U;
    gl.useProgram(entry.program);
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.bindTexture(gl.TEXTURE_2D, look.texture);
    gl.uniform1i(U.u_ramp, 0);
    gl.uniform2f(U.u_res, canvas.width, canvas.height);
    gl.uniform1f(U.u_time, clock);
    gl.uniform1f(U.u_seed, seedOf(shown));
    gl.uniform1f(U.u_bare, 0);
    gl.uniform1f(U.u_var, 0);
    gl.uniform3f(U.u_view, 0, 0, 1);
    gl.uniform1f(U.u_own, 21 / 24);
    gl.uniform3fv(U.u_deep, look.deep);
    gl.uniform3fv(U.u_pale, look.pale);
    gl.uniform3fv(U.u_line, look.line);
    gl.uniform3fv(U.u_canvas, look.canvas);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    return true;
  }

  // A unit without a painting of its own shows its domain's painting.
  function resolve(number) {
    if (!number) return null;
    if (P.nodes[number]) return number;
    var domain = String(number).split(".")[0];
    return P.nodes[domain] ? domain : null;
  }

  // The painting that leaves stays on a veil over the band while the next one is drawn, and then fades.
  function show(number) {
    if (!number || number === shown) return;
    var before = shown;
    if (live) {
      veil.width = canvas.width;
      veil.height = canvas.height;
      veil.getContext("2d").drawImage(canvas, 0, 0);
      veil.style.transition = "none";
      veil.style.opacity = "1";
      void veil.offsetWidth;
    }
    shown = number;
    fit();
    if (!draw()) {
      shown = before;
      if (!live) return;
      draw();
    }
    if (!live) {
      live = true;
      art.classList.add("is-live");
    }
    veil.style.transition = "opacity 0.9s ease";
    veil.style.opacity = "0";
  }

  function frame(now) {
    window.requestAnimationFrame(frame);
    if (!live || document.visibilityState !== "visible" || !inView) {
      last = now;
      return;
    }
    var moving = !still;
    if (moving && last !== null) clock += Math.min(0.1, (now - last) / 1000);
    last = now;
    if (!moving || now - drawnAt < 30) return;
    // A slow machine gets a smaller picture, which the band stretches.
    gap += (Math.min(200, now - drawnAt) - gap) * 0.1;
    slow = gap > 55 ? slow + 1 : 0;
    if (slow > 40 && scale > 0.55) {
      scale *= 0.8;
      slow = 0;
      gap = 33;
      fit();
    }
    drawnAt = now;
    draw();
  }

  if ("IntersectionObserver" in window) {
    new IntersectionObserver(function (entries) { inView = entries[0].isIntersecting; }).observe(art);
  }
  canvas.addEventListener("webglcontextlost", function (event) {
    event.preventDefault();
    live = false;
    art.classList.remove("is-live");
  });
  var timer = null;
  window.addEventListener("resize", function () {
    window.clearTimeout(timer);
    timer = window.setTimeout(function () {
      if (!live) return;
      fit();
      draw();
    }, 150);
  });

  // The page's own script names the chosen domain or unit by its number; nothing chosen is null.
  window.aibdBanner = {
    choose: function (number) {
      chosen = resolve(number);
      show(chosen || FIRST);
    },
  };
  window.aibdBanner.choose(window.aibdChosen || null);
  window.requestAnimationFrame(frame);
})();
