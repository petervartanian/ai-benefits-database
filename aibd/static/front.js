// The front page's table: a press on a domain or a unit narrows it, a press on a column head sorts it,
// and "Show more benefits" extends it. The first rows are in the page; the others load on the first press.
(function () {
  "use strict";
  var table = document.querySelector("[data-benefits]");
  if (!table) return;
  var body = table.tBodies[0];
  var count = document.querySelector("[data-count]");
  var order = document.querySelector("[data-order]");
  var more = document.querySelector("[data-more]");
  var STEP = body.rows.length || 25;
  var EVIDENCE = { Found: 0, Studied: 1, Reported: 2, Claimed: 3 };
  var ORDERS = {
    day: ["Newest first", "Oldest first"],
    evidence: ["Strongest evidence first", "Weakest evidence first"],
    depth: ["Deepest first", "Shallowest first"],
  };
  var state = { domain: "", unit: "", sort: "day", turned: false, shown: STEP, query: "", found: null };
  var empty = document.querySelector("[data-empty]");
  var data = null;
  var loading = null;

  function load() {
    if (data) return Promise.resolve(data);
    if (!loading) {
      loading = fetch(table.getAttribute("data-source"))
        .then(function (answer) {
          if (!answer.ok) throw new Error(String(answer.status));
          return answer.json();
        })
        .then(function (file) {
          var at = {};
          file.keys.forEach(function (key, place) { at[key] = place; });
          data = { rows: file.rows, units: file.units, at: at };
          return data;
        })
        .catch(function (problem) {
          loading = null;
          throw problem;
        });
    }
    return loading;
  }

  function text(value) {
    return String(value).replace(/[&<>"]/g, function (sign) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[sign];
    });
  }

  function rowHtml(row) {
    var at = data.at;
    var unit = data.units[row[at.unit]];
    var flag = row[at.flag]
      ? '<img class="flag" src="flags/' + text(row[at.flag]) + '" alt="" width="18" height="12" loading="lazy" decoding="async">'
      : "";
    // The headline and the description arrive as markup that the build has already escaped.
    return (
      '<tr><td class="col-benefit"><h3><a href="benefit/' + text(row[at.id]) + '.html">' + row[at.headline] + "</a></h3>" +
      (row[at.summary] ? "<p>" + row[at.summary] + "</p>" : "") + "</td>" +
      '<td class="col-unit">' + (unit ? '<i class="sq" style="--color: ' + text(unit[3]) + '"></i><span class="unit-number">' + text(unit[0]) + "</span> " + text(unit[1]) : "") + "</td>" +
      '<td class="col-day">' + (row[at.day] ? '<time datetime="' + text(row[at.day]) + '">' + text(row[at.shown]) + "</time>" : "") + "</td>" +
      '<td class="col-place">' + flag + text(row[at.place]) + "</td>" +
      '<td class="col-evidence">' + text(row[at.evidence]) + "</td>" +
      '<td class="col-depth">' + (row[at.depth] || "") + "</td>" +
      '<td class="col-who">' + text(row[at.who]) + "</td></tr>"
    );
  }

  function chosen() {
    var at = data.at;
    var rows = data.rows.filter(function (row) {
      var unit = data.units[row[at.unit]];
      if (state.found && !state.found.has(row[at.id])) return false;
      if (state.unit) return row[at.unit] === state.unit;
      if (state.domain) return !!unit && unit[2] === state.domain;
      return true;
    });
    // A search opens with its best matches first. A press on a column head sorts the matches like any rows.
    if (state.found && state.sort === "match") {
      return rows.slice().sort(function (a, b) { return state.found.get(a[at.id]) - state.found.get(b[at.id]); });
    }
    // The file's own order is newest first, with ties already settled by the build.
    if (state.sort === "day") return state.turned ? rows.slice().reverse() : rows;
    var sign = state.turned ? -1 : 1;
    return rows
      .map(function (row, place) { return [row, place]; })
      .sort(function (a, b) {
        var left = state.sort === "evidence" ? EVIDENCE[a[0][at.evidence]] : -a[0][at.depth];
        var right = state.sort === "evidence" ? EVIDENCE[b[0][at.evidence]] : -b[0][at.depth];
        return (left - right) * sign || a[1] - b[1];
      })
      .map(function (pair) { return pair[0]; });
  }

  function draw() {
    var rows = chosen();
    body.innerHTML = rows.slice(0, state.shown).map(rowHtml).join("");
    count.textContent = rows.length.toLocaleString("en-US") + (rows.length === 1 ? " benefit" : " benefits");
    order.textContent = state.sort === "match" ? "Best matches first" : ORDERS[state.sort][state.turned ? 1 : 0];
    if (empty) empty.hidden = rows.length > 0;
    if (more) more.hidden = rows.length <= state.shown;
    table.querySelectorAll("th").forEach(function (head) {
      var button = head.querySelector("[data-sort]");
      if (!button) return;
      if (button.getAttribute("data-sort") === state.sort) {
        head.setAttribute("aria-sort", state.turned ? "ascending" : "descending");
      } else {
        head.removeAttribute("aria-sort");
      }
    });
    mark();
    var address = new URL(location.href);
    ["domain", "unit", "q"].forEach(function (key) {
      if (key === "q") {
        if (state.query) address.searchParams.set("q", state.query);
        else address.searchParams.delete("q");
        return;
      }
      if (state[key]) address.searchParams.set(key, state[key]);
      else address.searchParams.delete(key);
    });
    history.replaceState(null, "", address);
  }

  // Each domain's tones and painting and each unit's tones stand in the page itself, so that a press
  // changes the page at once and does not wait for the list of benefits.
  var facts = { domains: {}, units: {} };
  try {
    facts = JSON.parse(document.getElementById("front-facts").textContent);
  } catch (problem) {
    // Without the facts the page keeps its first painting and its white ground.
  }
  var art = document.querySelector("[data-art]");
  var first = art && {
    webp: art.querySelector("source").getAttribute("srcset"),
    jpg: art.querySelector("img").getAttribute("src"),
    set: art.querySelector("img").getAttribute("srcset"),
    alt: art.querySelector("img").getAttribute("alt"),
    note: art.getAttribute("title") || "",
    caption: art.querySelector("[data-credit]") ? art.querySelector("[data-credit]").innerHTML : "",
  };
  var painted = "";
  var fetched = {};

  // Ask for a domain's painting. The browser chooses the width as it does for the painting on the page.
  function fetchPainting(key) {
    var painting = facts.domains[key] && facts.domains[key].painting;
    if (!painting) return null;
    if (!fetched[key]) {
      var image = new Image();
      image.decoding = "async";
      image.sizes = "100vw";
      image.srcset = painting.webp;
      image.src = painting.jpg;
      fetched[key] = image;
    }
    return fetched[key];
  }

  // The page takes the tones of the chosen domain, or of the chosen unit: a light ground, a surface,
  // a rule and a dark ink of one hue. Without a choice it returns to white and black.
  function tone(theme) {
    var root = document.documentElement;
    ["accent", "ground", "surface", "rule", "ink"].forEach(function (name) {
      if (theme && /^#[0-9a-f]{6}$/i.test(theme[name])) root.style.setProperty("--" + name, theme[name]);
      else root.style.removeProperty("--" + name);
    });
    if (theme) root.setAttribute("data-accent", "");
    else root.removeAttribute("data-accent");
    var bar = document.querySelector('meta[name="theme-color"]');
    if (bar) bar.setAttribute("content", theme ? theme.ground : "#ffffff");
  }

  function show(painting) {
    var image = art.querySelector("img");
    art.querySelector("source").setAttribute("srcset", painting.webp);
    if (painting.set) image.setAttribute("srcset", painting.set);
    else image.removeAttribute("srcset");
    image.setAttribute("src", painting.jpg);
    image.setAttribute("alt", painting.alt || "");
    // The Database's own paintings have no credit: the band has no tooltip and no note then.
    if (painting.note) art.setAttribute("title", painting.note);
    else art.removeAttribute("title");
    // The caption is markup that the build has already escaped.
    var credit = art.querySelector("[data-credit]");
    if (credit) credit.innerHTML = painting.caption || "";
  }

  // A chosen domain shows its own painting in place of the page's painting. The painting on the page
  // stays until the next one has arrived whole, so that the band never stands empty.
  function paint() {
    var unit = state.unit && facts.units[state.unit];
    var domain = state.domain && facts.domains[state.domain];
    tone(unit ? unit.theme : domain ? domain.theme : null);
    // The band's own script draws the painting of the chosen unit or domain. It may load after this one.
    window.aibdChosen = unit ? unit.number : domain ? domain.number : null;
    if (window.aibdBanner) window.aibdBanner.choose(window.aibdChosen);
    var next = domain && domain.painting ? state.domain : "";
    if (!art || painted === next) return;
    painted = next;
    if (!next) {
      show(first);
      return;
    }
    var image = fetchPainting(next);
    var done = function () {
      if (painted === next) show(facts.domains[next].painting);
    };
    if (image.complete && image.naturalWidth) done();
    else if (image.decode) image.decode().then(done, done);
    else image.onload = image.onerror = done;
  }

  // The pressed domain and unit are marked, the chosen domain's units are listed, and the page is toned.
  function mark() {
    document.querySelectorAll("[data-domain]").forEach(function (button) {
      var on = button.getAttribute("data-domain") === state.domain;
      button.setAttribute("aria-pressed", String(on));
      var units = document.getElementById(button.getAttribute("aria-controls"));
      if (units) units.hidden = !on;
    });
    document.querySelectorAll("[data-unit]").forEach(function (button) {
      button.setAttribute("aria-pressed", String(button.getAttribute("data-unit") === state.unit));
    });
    paint();
  }

  function act(change) {
    load().then(function () {
      change();
      draw();
    }).catch(function () {
      // Without the data the page keeps its first rows, and the full list is one link away.
      location.href = "all-benefits.html";
    });
  }

  document.querySelectorAll("[data-domain]").forEach(function (button) {
    button.addEventListener("click", function () {
      var key = button.getAttribute("data-domain");
      state.domain = state.domain === key ? "" : key;
      state.unit = "";
      state.shown = STEP;
      mark();
      act(function () {});
    });
    // The painting is asked for as soon as a pointer, a finger or the keyboard reaches the domain.
    ["pointerenter", "focus", "touchstart"].forEach(function (kind) {
      button.addEventListener(kind, function () { fetchPainting(button.getAttribute("data-domain")); }, { passive: true });
    });
  });
  document.querySelectorAll("[data-unit]").forEach(function (button) {
    button.addEventListener("click", function () {
      var code = button.getAttribute("data-unit");
      state.unit = state.unit === code ? "" : code;
      state.shown = STEP;
      mark();
      act(function () {});
    });
  });
  table.querySelectorAll("[data-sort]").forEach(function (button) {
    button.addEventListener("click", function () {
      var key = button.getAttribute("data-sort");
      act(function () {
        state.turned = state.sort === key ? !state.turned : false;
        state.sort = key;
        state.shown = STEP;
      });
    });
  });
  if (more) {
    more.addEventListener("click", function () {
      act(function () { state.shown += STEP; });
    });
  }

  // The search field narrows the table on this page. The words go to the site's search worker, which
  // answers with the matching benefits in order: those that match in a key field, then those that match
  // in the details. Without the worker the form opens the list page, as it does without a script.
  var find = document.querySelector("[data-find]");
  var worker = null;
  var asked = 0;
  var answered = null;
  function search(words, done) {
    if (!worker) {
      worker = new Worker(table.getAttribute("data-search-worker"));
      worker.onmessage = function (event) {
        var result = event.data;
        if (result.seq !== asked || result.failed) return;
        // The details arrive after the key fields, and the answer is then sent again with them.
        if (answered) answered(result);
      };
    }
    asked += 1;
    answered = done;
    worker.postMessage({ seq: asked, q: words });
  }
  function runSearch(words, scroll) {
    words = words.trim();
    if (!words) {
      act(function () {
        state.query = "";
        state.found = null;
        if (state.sort === "match") state.sort = "day";
        state.turned = false;
        state.shown = STEP;
      });
      return;
    }
    load().then(function () {
      search(words, function (result) {
        var found = new Map();
        result.main.concat(result.more).forEach(function (id) {
          if (!found.has(id)) found.set(id, found.size);
        });
        state.query = words;
        state.found = found;
        state.sort = "match";
        state.turned = false;
        state.shown = STEP;
        draw();
      });
      if (scroll) {
        var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        document.getElementById("list-heading").scrollIntoView({ behavior: still ? "auto" : "smooth", block: "start" });
      }
    }).catch(function () {
      location.href = "benefits.html?q=" + encodeURIComponent(words);
    });
  }
  if (find && window.Worker && table.getAttribute("data-search-worker")) {
    var field = find.querySelector('input[type="search"]');
    find.addEventListener("submit", function (event) {
      event.preventDefault();
      runSearch(field.value, true);
    });
    // The field's own clear mark empties the search.
    field.addEventListener("search", function () {
      if (!field.value) runSearch("", false);
    });
  }

  // The menu of the Modes opens the list of benefits in the chosen view: ?m= and the Mode's letter.
  // Its last line opens the downloads. A reader who comes back finds the menu at rest again.
  var need = document.querySelector("[data-need]");
  if (need) {
    need.addEventListener("change", function () {
      var address = new URL(need.getAttribute("data-list"), location.href);
      var letter = need.options[need.selectedIndex].getAttribute("data-letter");
      if (need.value === "data") address.searchParams.set("open", "data");
      else if (letter) address.searchParams.set("m", letter);
      location.assign(address.href);
    });
    window.addEventListener("pageshow", function () { need.selectedIndex = 0; });
  }

  // An address that names a domain or a unit opens the page narrowed to it.
  var named = new URL(location.href).searchParams;
  if (named.get("domain") || named.get("unit")) {
    // The tones and the painting do not wait for the list of benefits.
    var namedUnit = facts.units[named.get("unit")];
    var namedDomain = namedUnit ? namedUnit.domain : (named.get("domain") || "").replace(/[^A-Z]/g, "");
    if (facts.domains[namedDomain]) {
      state.domain = namedDomain;
      state.unit = namedUnit ? named.get("unit") : "";
      mark();
    }
    act(function () {
      var unit = data.units[named.get("unit")];
      if (unit) {
        state.unit = named.get("unit");
        state.domain = unit[2];
      } else if (document.querySelector('[data-domain="' + (named.get("domain") || "").replace(/[^A-Z]/g, "") + '"]')) {
        state.domain = named.get("domain");
      }
    });
  }
  // An address that carries words opens the page with their matches.
  if (named.get("q") && find && window.Worker) {
    find.querySelector('input[type="search"]').value = named.get("q");
    runSearch(named.get("q"), false);
  }
})();
