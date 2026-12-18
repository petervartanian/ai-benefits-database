/* Searches off the page's main thread. The key fields load first; the details load
   after the first query, and the latest query is answered again once they arrive. */
var version = new URLSearchParams(self.location.search);
importScripts('search.js?v=' + (version.get('s') || '1'));
var index = self.AIBDSearch.createIndex();
var latest = null, moreRequested = false, failed = false;

function answer() {
  if (!latest || !index.tiers().main) return;
  var result = index.query(latest.q, { explain: 400 });
  result.seq = latest.seq;
  result.failed = failed;
  self.postMessage(result);
}

function load(name, tier) {
  return fetch(name + '?v=' + (version.get(tier) || '1')).then(function (response) {
    if (!response.ok) throw new Error('Search request failed');
    return response.json();
  }).then(function (data) { index.add(data, tier); });
}

var ready = load('search-main.json', 'main').then(answer).catch(function () {
  failed = true;
  self.postMessage({ seq: latest ? latest.seq : 0, failed: true, main: [], more: [], tiers: index.tiers() });
});

self.onmessage = function (event) {
  latest = event.data;
  ready.then(answer);
  if (!moreRequested && latest.q) {
    moreRequested = true;
    ready.then(function () { return load('search-more.json', 'more'); }).then(answer).catch(function () {});
  }
};
