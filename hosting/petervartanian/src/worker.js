// petervartanian.xyz as GitHub Pages served it. A file is served at its own path without this
// script. The script answers the rest: a folder's index.html for the folder, /name for name.html,
// a slash added to a folder named without one, and /404.html with status 410 for a miss.
const APEX = 'petervartanian.xyz';
// The headers that GitHub Pages sent with every response. headers.txt sets them on the files
// served without this script.
const SITE_HEADERS = {
  'access-control-allow-origin': '*',
  'strict-transport-security': 'max-age=31556952',
  // Lets tools on other sites read the typed links below.
  'access-control-expose-headers': 'Link',
};
// The AIBD's landing page also answers for machines: its signposts as HTTP links, and its
// description as JSON-LD to a client that asks for JSON-LD before HTML.
const AIBD = '/aibd/';
const JSONLD = ['application/ld+json', 'application/vnd.schemaorg.ld+json'];
const HTML = ['text/html', 'application/xhtml+xml'];

// Security headers for every page that this script serves, except the vault under /200/.
const SECURITY_HEADERS = {
  'x-content-type-options': 'nosniff',
  'x-frame-options': 'SAMEORIGIN',
  'referrer-policy': 'strict-origin-when-cross-origin',
};
// The home page and the AIBD load nothing from other sites and run no inline scripts, so they
// take this policy. headers.txt sets the same policy on the AIBD's files.
const CONTENT_SECURITY_POLICY = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; worker-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'; upgrade-insecure-requests";

function inVault(pathname) {
  return pathname === '/200' || pathname.startsWith('/200/');
}

function withSiteHeaders(response, status = response.status, pathname = '', extra = {}) {
  const headers = new Headers(response.headers);
  for (const [name, value] of Object.entries({ ...SITE_HEADERS, ...extra })) headers.set(name, value);
  if (!inVault(pathname)) {
    for (const [name, value] of Object.entries(SECURITY_HEADERS)) headers.set(name, value);
    const aibd = pathname === '/aibd' || pathname.startsWith('/aibd/');
    if (aibd) headers.set('content-usage', 'train-ai=y');
    if (status < 400 && (pathname === '/' || aibd)) {
      headers.set('content-security-policy', CONTENT_SECURITY_POLICY);
    }
  }
  return new Response(response.body, { status, headers });
}

function redirect(location, pathname) {
  return withSiteHeaders(new Response(null, { status: 301, headers: { location } }), 301, pathname);
}

async function asset(env, request, pathname) {
  const url = new URL(request.url);
  url.pathname = pathname;
  const response = await env.ASSETS.fetch(new Request(url, { method: request.method, headers: request.headers }));
  return response.ok || response.status === 304 ? response : null;
}

// The highest quality that the Accept header gives to any of the types.
function quality(accept, types) {
  let best = 0;
  for (const range of (accept || '').toLowerCase().split(',')) {
    const [type, ...params] = range.split(';').map((s) => s.trim());
    if (!types.includes(type)) continue;
    const q = params.find((p) => p.startsWith('q='));
    const value = q ? Number(q.slice(2)) : 1;
    if (value > best) best = value;
  }
  return best;
}

// The landing page's links from linkset.json, written as one Link header.
async function signposts(env, request) {
  const url = new URL(AIBD + 'linkset.json', request.url);
  const response = await env.ASSETS.fetch(new Request(url));
  if (!response.ok) return null;
  const anchor = `https://${APEX}${AIBD}`;
  const entry = (await response.json()).linkset.find((e) => e.anchor === anchor);
  if (!entry) return null;
  const links = [];
  for (const [rel, targets] of Object.entries(entry)) {
    if (rel === 'anchor') continue;
    for (const t of targets) {
      links.push(`<${t.href}>; rel="${rel}"` + (t.type ? `; type="${t.type}"` : '') + (t.profile ? `; profile="${t.profile}"` : ''));
    }
  }
  links.push(`<${anchor}linkset.json>; rel="linkset"; type="application/linkset+json"`);
  return links.join(', ');
}

async function landing(request, env) {
  const accept = request.headers.get('accept');
  const machine = quality(accept, JSONLD) > Math.max(0, quality(accept, HTML));
  const file = await asset(env, request, machine ? AIBD + 'metadata.jsonld' : AIBD + 'index.html');
  if (!file) return null;
  const extra = { vary: 'Accept' };
  if (machine) extra['content-type'] = 'application/ld+json';
  const link = await signposts(env, request);
  if (link) extra.link = link;
  return withSiteHeaders(file, file.status, AIBD, extra);
}

// A data file above Cloudflare's size limit for one file is stored compressed, as name.gz. Its
// plain address answers with the stored bytes and names their encoding, so a client that asks
// for records.json receives records.json. The response is built here, not in withSiteHeaders,
// because the runtime must be told that the body is already encoded.
async function packedData(request, env, pathname) {
  if (!/^\/aibd\/data\/[A-Za-z0-9._-]+\.json$/.test(pathname)) return null;
  if (request.method !== 'GET' && request.method !== 'HEAD') return null;
  const url = new URL(request.url);
  url.pathname = pathname + '.gz';
  const stored = await env.ASSETS.fetch(new Request(url, { method: request.method }));
  if (!stored.ok) return null;
  const headers = new Headers(stored.headers);
  for (const [name, value] of Object.entries({ ...SITE_HEADERS, ...SECURITY_HEADERS })) headers.set(name, value);
  headers.set('content-usage', 'train-ai=y');
  headers.set('content-type', 'application/json');
  headers.set('content-encoding', 'gzip');
  headers.set('vary', 'Accept-Encoding');
  return new Response(stored.body, { status: 200, headers, encodeBody: 'manual' });
}

// A zip above the same limit cannot shrink, so it is stored in parts: name.zip.part1,
// name.zip.part2 and so on, with their count and the zip's length in name.zip.parts. The zip's
// own address answers with the parts joined in order, so a client that asks for the zip
// receives the whole zip under one address.
async function joinedData(request, env, ctx, pathname) {
  if (!/^\/aibd\/data\/[A-Za-z0-9._-]+\.zip$/.test(pathname)) return null;
  if (request.method !== 'GET' && request.method !== 'HEAD') return null;
  const url = new URL(request.url);
  url.pathname = pathname + '.parts';
  const index = await env.ASSETS.fetch(new Request(url));
  if (!index.ok) return null;
  let plan;
  try {
    plan = await index.json();
  } catch (error) {
    return null;
  }
  const count = Number(plan.parts);
  const length = Number(plan.length);
  if (!Number.isInteger(count) || count < 1 || count > 40 || !Number.isInteger(length) || length < 1) return null;
  const headers = new Headers();
  for (const [name, value] of Object.entries({ ...SITE_HEADERS, ...SECURITY_HEADERS })) headers.set(name, value);
  headers.set('content-usage', 'train-ai=y');
  headers.set('content-type', 'application/zip');
  headers.set('content-length', String(length));
  headers.set('accept-ranges', 'none');
  if (request.method === 'HEAD') return new Response(null, { status: 200, headers });
  const { readable, writable } = new FixedLengthStream(length);
  const pump = (async () => {
    for (let part = 1; part <= count; part += 1) {
      url.pathname = pathname + '.part' + part;
      const stored = await env.ASSETS.fetch(new Request(url));
      if (!stored.ok || !stored.body) throw new Error('part ' + part + ' is missing');
      await stored.body.pipeTo(writable, { preventClose: true });
    }
    await writable.close();
  })().catch((error) => writable.abort(error));
  if (ctx) ctx.waitUntil(pump);
  return new Response(readable, { status: 200, headers });
}

async function respond(request, env, ctx) {
  const url = new URL(request.url);
  if (url.hostname === APEX && url.protocol === 'http:') {
    url.protocol = 'https:';
    return redirect(url.toString(), url.pathname);
  }
  return serve(request, env, ctx, url);
}

async function serve(request, env, ctx, url) {
  const path = url.pathname;
  // Old addresses of the AI Benefits Database forward to the benefit pages for good.
  const legacyList = path.match(/^\/aibd\/(cases|all-cases)\.html$/);
  if (legacyList) return redirect(url.origin + '/aibd/' + (legacyList[1] === 'cases' ? 'benefits' : 'all-benefits') + '.html' + url.search, path);
  const legacyRecord = path.match(/^\/aibd\/records\/(.+)$/);
  if (legacyRecord) return redirect(url.origin + '/aibd/benefit/' + legacyRecord[1] + url.search, path);
  const legacyVersion = path.match(/^\/aibd\/versions\/(AIBD-\d+)\/[0-9a-f]+\.(html|json|bib)$/);
  if (legacyVersion) return redirect(url.origin + '/aibd/benefit/' + legacyVersion[1] + '.' + legacyVersion[2], path);
  if (path === AIBD) {
    const page = await landing(request, env);
    if (page) return page;
  }
  const file = await asset(env, request, path);
  if (file) return withSiteHeaders(file, file.status, path);
  const packed = await packedData(request, env, path);
  if (packed) return packed;
  const joined = await joinedData(request, env, ctx, path);
  if (joined) return joined;
  if (path.endsWith('/')) {
    const index = await asset(env, request, path + 'index.html');
    if (index) return withSiteHeaders(index, index.status, path);
  } else if (!/\.[A-Za-z0-9]+$/.test(path)) {
    const page = await asset(env, request, path + '.html');
    if (page) return withSiteHeaders(page, page.status, path);
    if (await asset(env, request, path + '/index.html')) return redirect(url.origin + path + '/' + url.search, path);
  }
  // An address with no file is gone for good: 410 tells search engines to drop it for ever, and
  // it covers every page that the site retires later. Under /200/ a miss keeps 404, because the
  // deep-link script of the tools there reads that status.
  const status = inVault(path) ? 404 : 410;
  const gone = { 'x-robots-tag': 'noindex' };
  const missing = await asset(env, new Request(url, { method: request.method }), '/404.html');
  if (missing) return withSiteHeaders(missing, status, path, gone);
  return withSiteHeaders(new Response('Not found', { headers: { 'content-type': 'text/plain; charset=utf-8' } }), status, path, gone);
}

export default { fetch: respond };
