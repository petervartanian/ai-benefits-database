(function () { var s = document.currentScript, mode = document.documentElement.getAttribute('data-mode') || '', parts = JSON.parse(s.getAttribute('data-modes') || '{}'), url = parts[mode] && !/[?&]open=random/.test(location.search) ? 'browse-' + mode + '.json?v=' + parts[mode] : s.getAttribute('data-url');
  // The index is large, and the first rows are already in the page. The index starts once
  // those rows are on screen, so that nothing the first view needs waits behind it. A browser
  // that cannot say when that is starts it when the page has loaded.
  var response = new Promise(function (resolve) {
    var started = false, timer = 0;
    var go = function () { if (started) return; started = true; resolve(fetch(url)); };
    var soon = function (wait) { clearTimeout(timer); timer = setTimeout(go, wait); };
    var painted = false;
    try {
      if ((PerformanceObserver.supportedEntryTypes || []).indexOf('largest-contentful-paint') !== -1) {
        // Each larger element that appears restarts a short wait; the index follows the last one.
        new PerformanceObserver(function () { painted = true; soon(350); }).observe({ type: 'largest-contentful-paint', buffered: true });
      }
    } catch (e) { painted = false; }
    var loaded = function () { if (!painted) soon((PerformanceObserver.supportedEntryTypes || []).indexOf('largest-contentful-paint') !== -1 ? 2500 : 0); };
    if (document.readyState === 'complete') loaded();
    else window.addEventListener('load', loaded, { once: true });
  });
  window.AIBDBrowse = { url: url, response: response }; })();
