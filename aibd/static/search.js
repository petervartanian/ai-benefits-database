/* Search over the public field answers of each benefit. The key fields (title,
   summary, system, makers, places, people) rank first. The details follow.
   Filters and the chosen sort remain separate. */
(function (root, factory) {
  var api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.AIBDSearch = api;
})(typeof self !== 'undefined' ? self : typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  // British and American spellings meet in one form on both sides of a match.
  var SPELLING = [
    [/paed/g, 'ped'], [/haem/g, 'hem'], [/anaem/g, 'anem'], [/leukaem/g, 'leukem'], [/oesoph/g, 'esoph'],
    [/oestr/g, 'estr'], [/oedem/g, 'edem'], [/foet/g, 'fet'], [/gynaec/g, 'gynec'], [/anaesth/g, 'anesth'],
    [/diarrhoea/g, 'diarrhea'], [/faec/g, 'fec'], [/programme/g, 'program'], [/ageing/g, 'aging'],
    [/travell/g, 'travel'], [/modell/g, 'model'], [/labell/g, 'label'], [/cancell/g, 'cancel'], [/fuell/g, 'fuel'],
    [/signall/g, 'signal'], [/counsell/g, 'counsel'], [/\b(lic|def|off)ence/g, '$1ense'], [/\bgrey/g, 'gray'],
    [/\bmould/g, 'mold'], [/\b(\w{3,})is(e|es|ed|ing|er|ers|ation|ations)\b/g, '$1iz$2'],
    [/\b(\w{3,})ys(e|es|ed|ing|er|ers)\b/g, '$1yz$2'], [/\b(\w{2,})our(s|ed|ing|able|ite|ites)?\b/g, '$1or$2'],
    [/\b(\w{3,}[^aeiou\s])re\b/g, '$1er'], [/\b(\w{4,})ogue\b/g, '$1og']
  ];

  function normalize(value) {
    var text = String(value == null ? '' : value).replace(/№/g, ' ').normalize('NFKD')
      .replace(/\p{M}/gu, '').replace(/\b(?:[A-Za-z]\.){2,}/g, function (word) { return word.replace(/\./g, ''); })
      .replace(/(\p{L})['’]s\b/gu, '$1')
      .toLowerCase()
      .replace(/(\p{L})(?=\p{N})|(\p{N})(?=\p{L})/gu, '$1$2 ')
      .replace(/([\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7af])/g, ' $1 ')
      .replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
    for (var i = 0; i < SPELLING.length; i++) text = text.replace(SPELLING[i][0], SPELLING[i][1]);
    return text;
  }

  // Country names that the site's geography uses, and the words that ordinary
  // readers use for the same things. Quoted phrases never expand.
  var ALIASES = {
    usa: ['usa', 'us', 'united states'], us: ['us', 'usa', 'united states'],
    america: ['america', 'united states', 'usa'], american: ['american', 'united states', 'usa'], americans: ['americans', 'united states', 'usa'],
    uk: ['uk', 'united kingdom', 'britain', 'british'], britain: ['britain', 'british', 'uk', 'united kingdom'],
    british: ['british', 'britain', 'uk', 'united kingdom'], uae: ['uae', 'united arab emirates'],
    czechia: ['czechia', 'czech republic'], turkiye: ['turkiye', 'turkey'], turkey: ['turkey', 'turkiye'],
    drc: ['drc', 'democratic republic of the congo'], holland: ['holland', 'netherlands', 'dutch'], dutch: ['dutch', 'netherlands'],
    kid: ['kid', 'child', 'children'], kids: ['kids', 'child', 'children'], child: ['child', 'children'], children: ['children', 'child'],
    person: ['person', 'people'], people: ['people', 'person'], man: ['man', 'men'], men: ['men', 'man'], woman: ['woman', 'women'], women: ['women', 'woman'],
    elderly: ['elderly', 'older', 'senior', 'seniors'], senior: ['senior', 'seniors', 'older', 'elderly'], seniors: ['seniors', 'senior', 'older', 'elderly'],
    doctor: ['doctor', 'physician', 'clinician'], doctors: ['doctors', 'physician', 'clinician'], physician: ['physician', 'doctor'], physicians: ['physicians', 'doctor'],
    cop: ['cop', 'police'], cops: ['cops', 'police'], car: ['car', 'vehicle'], cars: ['cars', 'vehicle'],
    ai: ['ai', 'artificial intelligence'], ml: ['ml', 'machine learning'],
    llm: ['llm', 'large language model'], llms: ['llms', 'large language model'], nlp: ['nlp', 'natural language processing'],
    covid: ['covid', 'coronavirus'], coronavirus: ['coronavirus', 'covid'], lives: ['lives', 'life'], life: ['life', 'lives'],
    smartwatch: ['smartwatch', 'smart watch', 'watch'], smartwatches: ['smartwatches', 'smart watch', 'watch'],
    'old people': ['old people', 'older people', 'older adults', 'elderly', 'seniors'], 'older people': ['older people', 'older adults', 'elderly', 'seniors'],
    'old person': ['old person', 'older person', 'older adult', 'elderly'], 'the elderly': ['elderly', 'older people', 'older adults', 'seniors'],
    auc: ['auc', 'area under the curve'], icu: ['icu', 'intensive care unit', 'intensive care'],
    rct: ['rct', 'randomized controlled trial', 'randomized trial'], rcts: ['rcts', 'randomized controlled trial', 'randomized trial'],
    pharmacovigilance: ['pharmacovigilance', 'adverse drug', 'drug safety', 'side effect', 'side effects']
  };
  // Capitals that spell a common word: WHO is not "who", NICE is not "nice".
  var CAPITAL_WORDS = ' who it us all can may nice act aid aim art arm cap care cat dot far fit hit mad man map max net now one pal pen pet ram rat red sat sea set sun tag tan ten top war was win am an as at be by do go he if in is me my no of on or so to up we ask bed bee big box car cut day did dog eat end eye few fun got had has her him his how its job key law let lot low new not off old our out own put run saw say see she sit six two use way why yes yet you able also back best call cool core ease fair fast fire free good hand help here hope just keep kind lead less life like line live long look made make more most move much must need next only open over part plan play rest safe same save says show side sign some such sure take talk team tell than that them then they this time true turn very view walk want ward well what when will with word work year your ';

  function variants(word, suffixes) {
    var out = [];
    function add(stem, list) { if (stem.length >= 3) out.push([stem, stem.length === 3 ? ['', 's', 'es'] : list]); }
    add(word, suffixes);
    var m;
    if ((m = /^(.+)ies$/.exec(word))) add(m[1] + 'y', suffixes);
    else if ((m = /^(.+?)(ch|sh|ss|x|z)es$/.exec(word))) add(m[1] + m[2], suffixes);
    else if ((m = /^(.+[^su])s$/.exec(word))) add(m[1], suffixes);
    if ((m = /^(.+)ness$/.exec(word))) add(m[1], suffixes);
    if ((m = /^(.{4,})ly$/.exec(word))) add(m[1], suffixes);
    if ((m = /^(.+)ings?$/.exec(word)) || (m = /^(.+)ed$/.exec(word))) {
      add(m[1], suffixes); add(m[1] + 'e', suffixes);
      if (/([^aeiou])\1$/.test(m[1])) add(m[1].slice(0, -1), suffixes);
    }
    if ((m = /^(.+)ations?$/.exec(word))) add(m[1] + 'ate', suffixes);
    if ((m = /^(.+)ions?$/.exec(word))) add(m[1], suffixes);
    if ((m = /^(.+)osis$/.exec(word))) add(m[1] + 'ose', suffixes);
    return out;
  }
  var SUFFIXES = ['', 's', 'es', 'd', 'ed', 'ing', 'ings', 'er', 'ers', 'ly', 'ness'];
  var E_DROP = ['ing', 'ings', 'ion', 'ions', 'ive', 'or', 'ors', 'is', 'ation', 'ations', 'al', 'tic', 'tics'];
  var Y_CHANGE = ['ies', 'ied', 'ier', 'iers'];
  function escape(text) { return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  // One word becomes a pattern for its inflections: "farmers" also finds
  // "farmer", "saving" finds "saved" and "save", "blindness" finds "blind".
  function wordPattern(word, prefix) {
    if (word.length <= 2 || /\d/.test(word)) return escape(word) + (prefix && word.length > 1 ? '[\\p{L}\\p{N}]*' : '');
    var forms = variants(word, SUFFIXES), parts = [];
    forms.slice().forEach(function (form) {
      if (form[0].length > 4 && /e$/.test(form[0])) forms.push([form[0].slice(0, -1), E_DROP]);
      if (form[0].length > 4 && /y$/.test(form[0])) forms.push([form[0].slice(0, -1), Y_CHANGE]);
    });
    forms.forEach(function (form) {
      // "predict" finds "prediction", "detect" finds "detector".
      var list = form[1] === SUFFIXES && form[0].length >= 5 && /t$/.test(form[0]) ? form[1].concat(['ion', 'ions', 'or', 'ors', 'ive']) : form[1];
      parts.push(escape(form[0]) + '(?:' + list.map(escape).join('|') + ')');
    });
    if (prefix) parts.push(escape(word) + '[\\p{L}\\p{N}]*');
    return '(?:' + parts.join('|') + ')';
  }
  function compile(source) { return new RegExp('(?:^| )(?:' + source + ')(?= |$)', 'u'); }

  function term(text, kind, raw) {
    var words = text.split(' ');
    var alternatives = kind === 'phrase' ? [text] : ALIASES[text] || [text];
    var exact = compile(alternatives.map(function (value) { return value.split(' ').map(escape).join(' '); }).join('|'));
    var source = alternatives.map(function (value, index) {
      var parts = value.split(' ');
      if (kind === 'phrase' || parts.length > 1) return parts.map(escape).join(' ');
      return wordPattern(value, kind === 'prefix' && index === 0);
    }).join('|');
    var capitals = kind !== 'phrase' && raw && /^[A-Z]{2,6}$/.test(raw) && !ALIASES[text] && CAPITAL_WORDS.indexOf(' ' + text + ' ') !== -1 ? new RegExp('(?<![A-Za-z0-9])' + raw + '(?![A-Za-z0-9])') : null;
    return { text: text, raw: raw, words: words, phrase: kind === 'phrase', prefix: kind === 'prefix', alternatives: alternatives, pattern: compile(source), exact: exact, capitals: capitals };
  }

  // Quoted text is a phrase. A word with inner punctuation ("GPT-4", "self-driving",
  // "Viz.ai") is a phrase of its parts. The last word, while typed, matches as a prefix.
  function parse(query) {
    var terms = [], seen = Object.create(null), match;
    var parts = /"([^"]*)"|"([^"]+)$|([^"]+)/g;
    query = String(query || '').replace(/[“”]/g, '"');
    var open = /[^\s"]$/.test(query) && (query.match(/"/g) || []).length % 2 === 0;
    while ((match = parts.exec(query))) {
      var quoted = match[3] === undefined;
      if (quoted) {
        var phrase = normalize(match[1] === undefined ? match[2] : match[1]);
        if (phrase && !seen['p:' + phrase]) { seen['p:' + phrase] = true; terms.push(term(phrase, 'phrase')); }
        continue;
      }
      var chunks = match[3].split(/\s+/).filter(Boolean);
      chunks.forEach(function (chunk, index) {
        var value = normalize(chunk);
        if (!value) return;
        var last = open && match.index + match[0].length === query.length && index === chunks.length - 1;
        var kind = value.indexOf(' ') !== -1 ? 'phrase' : last && value.length >= 3 ? 'prefix' : 'word';
        var key = (kind === 'phrase' ? 'p:' : 'w:') + value;
        if (seen[key]) return;
        seen[key] = true;
        terms.push(term(value, kind, chunk.replace(/[^A-Za-z]/g, '')));
      });
    }
    return terms;
  }

  var STOPWORDS = ' a an and the of in on at to for with by from or as is are was were be been it its this that these those how what which who about into than then there their they them using use used uses via ai artificial intelligence help helps helped helping benefit benefits my me i we our you your can could would will does do did has have had people person thing things way ways ';
  function content(terms) {
    return terms.filter(function (t) { return t.phrase || t.capitals || STOPWORDS.indexOf(' ' + t.text + ' ') === -1; });
  }

  function field(label, text) {
    return { label: label, value: { text: text, normalized: normalize(text) } };
  }

  function hits(item, t) {
    if (t.capitals) return t.capitals.test(item.value.text);
    return t.pattern.test(item.value.normalized);
  }

  function match(fields, terms) {
    if (!terms.length) return [];
    if (!fields || !terms.every(function (t) { return fields.some(function (item) { return hits(item, t); }); })) return null;
    return fields.map(function (item, position) {
      return { field: item, position: position, terms: terms.filter(function (t) { return hits(item, t); }) };
    }).filter(function (item) { return item.terms.length; }).sort(function (a, b) {
      // Prefer the field that explains the most words. When tied, show an
      // actual field answer before repeating the title that is already visible.
      return b.terms.length - a.terms.length || Number(a.field.label === 'Title') - Number(b.field.label === 'Title') || a.position - b.position;
    });
  }

  function excerpt(text, terms, limit) {
    limit = limit || 180;
    text = text.replace(/\s+/g, ' ').trim();
    if (text.length <= limit) return text;
    // Find the matching passage in the original text. Tracking character
    // offsets keeps accents and punctuation intact in the displayed excerpt.
    var normalized = '', offsets = [];
    for (var i = 0; i < text.length;) {
      var character = String.fromCodePoint(text.codePointAt(i));
      var part = character.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase();
      for (var j = 0; j < part.length; j++) {
        var letter = /[\p{L}\p{N}]/u.test(part[j]) ? part[j] : ' ';
        if (letter === ' ' && (!normalized || normalized.endsWith(' '))) continue;
        normalized += letter; offsets.push(i);
      }
      i += character.length;
    }
    var at = -1;
    terms.some(function (t) {
      var found = t.pattern.exec(normalized);
      if (found) at = found.index + (found[0][0] === ' ' ? 1 : 0);
      return at !== -1;
    });
    var start = at < 0 ? 0 : Math.max(0, (offsets[at] || 0) - 45);
    if (start) { var space = text.indexOf(' ', start); if (space !== -1 && space < start + 24) start = space + 1; }
    var end = Math.min(text.length, start + limit);
    if (end < text.length) { var last = text.lastIndexOf(' ', end); if (last > start + limit / 2) end = last; }
    return (start ? '…' : '') + text.slice(start, end) + (end < text.length ? '…' : '');
  }

  function explain(matches) {
    if (!matches || !matches.length) return null;
    var best = matches[0], covered = new Set(best.terms), also = [];
    matches.slice(1).forEach(function (item) {
      if (item.terms.some(function (t) { return !covered.has(t); })) {
        item.terms.forEach(function (t) { covered.add(t); });
        if (also.indexOf(item.field.label) === -1) also.push(item.field.label);
      }
    });
    return { label: best.field.label, text: excerpt(best.field.value.text, best.terms), also: also };
  }

  // The pooled index format: labels and values are listed once, records point to them.
  function prepare(data) {
    if (!data || typeof data !== 'object' || Array.isArray(data)) throw new Error('Invalid search index');
    var records = Object.create(null);
    if (data.version === 2) {
      if (!Array.isArray(data.labels) || !Array.isArray(data.values) || !data.records) throw new Error('Invalid search index');
      var values = data.values.map(function (value) { return { text: String(value), normalized: normalize(value) }; });
      Object.keys(data.records).forEach(function (id) {
        records[id] = data.records[id].map(function (pair) {
          if (!values[pair[1]] || typeof data.labels[pair[0]] !== 'string') throw new Error('Invalid search field');
          return { label: data.labels[pair[0]], value: values[pair[1]] };
        });
      });
    } else {
      // A cached index from the previous release stays searchable during deploy.
      Object.keys(data).forEach(function (id) { records[id] = [field('Text', String(data[id]))]; });
    }
    return records;
  }

  var WEIGHTS = { Title: 10, Identifier: 10, System: 8, 'Developer of the application': 6, Provider: 6, Model: 5, Summary: 5, Participants: 4, Benefit: 4, Benefits: 4, Sector: 3, Category: 3, Jurisdictions: 3, Beneficiaries: 2, 'Kinds of beneficiary': 1, 'Other identifiers': 2 };
  var IDENTIFIER = /^\s*(?:aibd\s*-?\s*|№\s*|#\s*|no\.?\s*)?0*(\d{1,4})\s*$/i;

  function editDistance(a, b, limit) {
    if (Math.abs(a.length - b.length) > limit) return limit + 1;
    var prev = [], cur, i, j;
    for (j = 0; j <= b.length; j++) prev[j] = j;
    for (i = 1; i <= a.length; i++) {
      cur = [i];
      var low = cur[0];
      for (j = 1; j <= b.length; j++) {
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (cur[j] < low) low = cur[j];
      }
      if (low > limit) return limit + 1;
      prev = cur;
    }
    return prev[b.length];
  }

  // An index over every benefit. Key fields load first; the details join later.
  function createIndex() {
    var docs = [], byId = Object.create(null), vocabulary = Object.create(null), sorted = null, tiers = { main: false, more: false };
    function remember(normalized) {
      normalized.split(' ').forEach(function (word) { if (word.length > 2) vocabulary[word] = (vocabulary[word] || 0) + 1; });
      sorted = null;
    }
    function add(data, tier) {
      var records = prepare(data);
      Object.keys(records).forEach(function (id) {
        var doc = byId[id];
        if (!doc) { doc = byId[id] = { id: id, order: docs.length, main: [], more: [], moreText: '' }; docs.push(doc); }
        records[id].forEach(function (item) { remember(item.value.normalized); });
        if (tier === 'main') doc.main = records[id];
        else { doc.more = records[id]; doc.moreText = records[id].map(function (item) { return item.value.normalized; }).join(' ~ '); }
      });
      tiers[tier] = true;
    }
    function words() {
      if (!sorted) sorted = Object.keys(vocabulary);
      return sorted;
    }
    function known(t) {
      var list = words();
      for (var i = 0; i < list.length; i++) if (t.pattern.test(list[i])) return true;
      return false;
    }
    // A word that appears nowhere takes the nearest word that does, by spelling.
    function correct(t) {
      if (t.phrase || t.capitals || t.text.length < (t.prefix ? 5 : 4) || /\d/.test(t.text) || ALIASES[t.text] || known(t)) return null;
      var limit = t.text.length >= 8 ? 2 : 1, best = null, bestKey = null;
      words().forEach(function (word) {
        if (Math.abs(word.length - t.text.length) > limit || (word[0] !== t.text[0] && word[1] !== t.text[1])) return;
        var distance = editDistance(t.text, word, limit);
        if (distance > limit) return;
        var shared = 0;
        while (shared < word.length && word[shared] === t.text[shared]) shared++;
        for (var k = 1; k <= word.length && word[word.length - k] === t.text[t.text.length - k]; k++) shared++;
        // A swapped vowel is a likelier slip than a swapped consonant.
        var consonants = 0;
        if (word.length === t.text.length) for (var c = 0; c < word.length; c++) if (word[c] !== t.text[c] && !(/[aeiouy]/.test(word[c]) && /[aeiouy]/.test(t.text[c]))) consonants++;
        var key = [distance, consonants, -shared, -vocabulary[word]];
        for (var n = 0; n < key.length; n++) {
          if (bestKey && key[n] > bestKey[n]) return;
          if (!bestKey || key[n] < bestKey[n]) break;
        }
        if (bestKey && n === key.length) return;
        best = word; bestKey = key;
      });
      return best;
    }
    // Two words typed apart that the sources write as one ("open ai", "chat gpt")
    // also match the joined word.
    function clauses(terms) {
      var out = [];
      for (var i = 0; i < terms.length; i++) {
        var a = terms[i], b = terms[i + 1];
        if (b && !a.phrase && !b.phrase && !a.capitals && !b.capitals && a.text.length + b.text.length >= 5) {
          var joined = term(a.text + b.text, b.prefix ? 'prefix' : 'word');
          if (known(joined)) { out.push({ parts: [term(a.text + ' ' + b.text, 'phrase')], joined: joined }); i++; continue; }
        }
        out.push({ parts: [a] });
      }
      return out;
    }
    function fieldScore(items, t) {
      var best = 0;
      items.forEach(function (item) {
        if (!hits(item, t)) return;
        var weight = WEIGHTS[item.label] || 1, quality = t.capitals || t.exact.test(item.value.normalized) ? 1 : t.prefix ? 0.6 : 0.85;
        if (weight * quality > best) best = weight * quality;
      });
      return best;
    }
    function clauseScore(items, clause) {
      var joined = clause.joined ? fieldScore(items, clause.joined) * 1.2 : 0;
      var parts = 0;
      for (var i = 0; i < clause.parts.length; i++) {
        var score = fieldScore(items, clause.parts[i]);
        if (!score) { parts = 0; break; }
        parts += score / clause.parts.length;
      }
      return Math.max(joined, parts);
    }
    function moreHas(doc, clause) {
      function one(t) { return t.capitals ? doc.more.some(function (item) { return hits(item, t); }) : t.pattern.test(doc.moreText); }
      return (clause.joined && one(clause.joined)) || clause.parts.every(one);
    }
    function query(text, options) {
      options = options || {};
      var phraseKey = normalize(text);
      var terms = ALIASES[phraseKey] && phraseKey.indexOf(' ') !== -1 ? [term(phraseKey, 'word')] : parse(text), corrected = null;
      var exactId = IDENTIFIER.exec(text || '');
      exactId = exactId ? 'AIBD-' + ('000' + exactId[1]).slice(-4) : null;
      if (!terms.length) return { terms: 0, main: [], more: [], corrected: null, exactId: null, tiers: tiers };
      terms = terms.map(function (t) { return t.prefix && !t.capitals && known(term(t.text, 'word')) ? term(t.text, 'word', t.raw) : t; });
      if (!(exactId && byId[exactId])) {
        var changed = false;
        terms = terms.map(function (t) {
          var better = correct(t);
          if (!better) return t;
          changed = true;
          return term(better, 'word');
        });
        if (changed) corrected = terms.map(function (t) { return t.phrase ? '"' + t.text + '"' : t.text; }).join(' ');
      }
      var list = clauses(terms), main = [], more = [];
      var meaningful = list.filter(function (clause) { return clause.joined || content(clause.parts).length; });
      if (meaningful.length) list = meaningful;
      var phrase = terms.length > 1 && terms.every(function (t) { return !t.phrase; }) ? compile(terms.map(function (t) { return escape(t.text); }).join(' ')) : null;
      docs.forEach(function (doc) {
        var total = 0, inMain = true;
        for (var i = 0; i < list.length; i++) {
          var score = clauseScore(doc.main, list[i]);
          if (!score) { inMain = false; break; }
          total += score;
        }
        if (inMain) {
          if (phrase) doc.main.forEach(function (item) { if (phrase.test(item.value.normalized)) total += 2 * (WEIGHTS[item.label] || 1); });
          var title = doc.main.filter(function (item) { return item.label === 'Title'; });
          if (title.length && list.every(function (clause) { return clauseScore(title, clause); })) total += 10;
          main.push({ id: doc.id, score: total, order: doc.order });
          return;
        }
        if (!tiers.more) return;
        var all = doc.main.concat(doc.more);
        if (!list.every(function (clause) { return clauseScore(doc.main, clause) || moreHas(doc, clause); })) return;
        total = 0;
        list.forEach(function (clause) { total += clauseScore(all, clause) || 1; });
        more.push({ id: doc.id, score: total, order: doc.order });
      });
      function rank(a, b) { return b.score - a.score || a.order - b.order; }
      main.sort(rank); more.sort(rank);
      // A longer question that finds almost nothing also shows the benefits that
      // match all of its words but one, in the key fields.
      if (list.length >= 3 && main.length + more.length < 5) {
        var taken = new Set(main.concat(more).map(function (item) { return item.id; })), close = [];
        docs.forEach(function (doc) {
          if (taken.has(doc.id)) return;
          var total = 0, missed = 0;
          list.forEach(function (clause) { var score = clauseScore(doc.main, clause); if (score) total += score; else missed++; });
          if (missed === 1) close.push({ id: doc.id, score: total, order: doc.order });
        });
        close.sort(rank);
        more = more.concat(close);
      }
      if (exactId && byId[exactId]) {
        main = main.filter(function (item) { return item.id !== exactId; });
        more = more.filter(function (item) { return item.id !== exactId; });
        main.unshift({ id: exactId, score: Infinity, order: -1 });
      }
      var explanations = {}, limit = options.explain || 0;
      var flat = list.reduce(function (all, clause) { return all.concat(clause.joined ? [clause.joined] : [], clause.parts); }, []);
      // Say where a benefit matched only when its title and summary do not show it.
      main.concat(more).slice(0, limit || Infinity).forEach(function (item) {
        var doc = byId[item.id];
        var visible = doc.main.filter(function (f) { return f.label === 'Title' || f.label === 'Summary'; });
        if (list.every(function (clause) { return clauseScore(visible, clause); })) return;
        var pool = list.every(function (clause) { return clauseScore(doc.main, clause); }) ? doc.main : doc.main.concat(doc.more);
        var hidden = pool.filter(function (f) { return f.label !== 'Title' && f.label !== 'Summary'; });
        var needed = flat.filter(function (t) { return !visible.some(function (f) { return hits(f, t); }) && hidden.some(function (f) { return hits(f, t); }); });
        var why = explain(match(hidden, needed));
        if (why) explanations[item.id] = why;
      });
      return {
        terms: terms.length,
        main: main.map(function (item) { return item.id; }),
        more: more.map(function (item) { return item.id; }),
        explanations: explanations,
        corrected: corrected,
        exactId: exactId && byId[exactId] ? exactId : null,
        tiers: { main: tiers.main, more: tiers.more }
      };
    }
    return { add: add, query: query, tiers: function () { return { main: tiers.main, more: tiers.more }; } };
  }

  var EVIDENCE = { found: 4, studied: 3, reported: 2, claimed: 1 };
  var STATUS = { reported: 5, mixed: 4, tested: 3, intended: 2, unclear: 1 };
  function value(row, key) {
    if (key === 'depth' || key === 'sources' || key === 'magnitude') {
      var number = Number(row[key]);
      return row[key] === '' || row[key] == null || !Number.isFinite(number) ? null : number;
    }
    if (key === 'evidence') return EVIDENCE[row.evidence] || null;
    if (key === 'status') return STATUS[row.status] || null;
    if (key === 'date') return row.reported || row.date || null;
    if (key === 'happened') return row.happened || null;
    return normalize(row[key] || '') || null;
  }
  function compareValue(a, b, direction) {
    if (a === null || b === null) return a === b ? 0 : a === null ? 1 : -1;
    return (a < b ? -1 : a > b ? 1 : 0) * -direction;
  }
  // In a Mode, the benefits that carry its field come first, unless the reader chose an order.
  function lifted(row, mode) { return (' ' + (row.modes || '') + ' ').indexOf(' ' + mode + ' ') !== -1; }
  function compareRows(a, b, key, direction, chosen) {
    key = key || 'date';
    var mode = typeof document !== 'undefined' ? document.documentElement.getAttribute('data-mode') : null;
    if (!chosen && mode && mode !== 'policymakers' && lifted(a, mode) !== lifted(b, mode)) return lifted(a, mode) ? -1 : 1;
    // The Mode for the days of the events orders its benefits by those days.
    if (key === 'date' && mode === 'fasti') key = 'happened';
    var order = compareValue(value(a, key), value(b, key), direction);
    if (order) return order;
    var ties = key === 'depth' ? ['evidence', 'date'] : key === 'date' ? ['evidence', 'depth'] : key === 'evidence' ? ['status', 'depth', 'date'] : key === 'magnitude' ? ['evidence', 'depth', 'date'] : ['depth', 'evidence', 'date'];
    for (var i = 0; i < ties.length; i++) {
      if (ties[i] === key) continue;
      order = compareValue(value(a, ties[i]), value(b, ties[i]), 1);
      if (order) return order;
    }
    return a.id < b.id ? -1 : a.id > b.id ? 1 : 0;
  }

  return { normalize: normalize, parse: parse, prepare: prepare, field: field, match: match, explain: explain, compareRows: compareRows, createIndex: createIndex };
});
