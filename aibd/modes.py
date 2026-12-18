"""Modes change the look of the site and lift one field on every row.

A reader picks a Mode from the masthead. The address keeps it as ?m= and the
Mode's letter, so a shared link opens in the same Mode. Rows that lack the lifted field stay, dimmed
and after the others.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from .models import FOUND_KINDS, Record

ROOT = Path(__file__).resolve().parents[1]

MODES = [
    {
        "slug": "viator",
        "letter": "A",
        "reader": "a multilateralist",
        "pick": "map where AI was made or used",
        "name": "Viator",
        "subtitle": "Maps of where AI was made, used, moved",
        "banner": "maps each benefit, where the system was used, where its maker is based, the routes between them, and which crossed a border",
    },
    {
        "slug": "limes",
        "letter": "B",
        "reader": "a trade official",
        "pick": "follow AI across borders",
        "name": "Limes",
        "subtitle": "Systems made in one country, used in another",
        "banner": "shows each benefit whose system crossed a border, from the maker’s country to the country of use",
    },
    {
        "slug": "chanticleer",
        "letter": "C",
        "reader": "a threat-watcher",
        "pick": "see how early AI warned",
        "name": "Chanticleer",
        "subtitle": "How soon each alarm came",
        "banner": "shows how soon each alarm in security came, with what followed",
    },
    {
        "slug": "annalist",
        "letter": "D",
        "reader": "a historian",
        "pick": "know what happened later",
        "name": "Annalist",
        "subtitle": "What happened after the first report",
        "banner": "shows what happened to each benefit after its first report, with the date",
    },
    {
        "slug": "tabella",
        "letter": "E",
        "reader": "a subscriber",
        "pick": "see what is new",
        "name": "Tabella",
        "subtitle": "The last half year, week by week",
        "banner": "shows the benefits of the last half year, week by week, by the date that their sources give, the newest first",
    },
    {
        "slug": "portio",
        "letter": "F",
        "reader": "an advocate",
        "pick": "see whom each benefit reached",
        "name": "Portio",
        "subtitle": "Whom each benefit reached, with the depth for each",
        "banner": "shows whom each benefit reached, a person, an organization, society, with the depth of the gain for each",
    },
    {
        "slug": "amicus",
        "letter": "G",
        "reader": "an adjudicator",
        "pick": "see AI in the justice system",
        "name": "Amicus",
        "subtitle": "Whom each benefit helps in the justice system",
        "banner": "shows whom each benefit helps in the justice system, with how the system’s work was checked",
    },
    {
        "slug": "arbiter",
        "letter": "H",
        "reader": "a regulator",
        "pick": "see who had the final say",
        "name": "Arbiter",
        "subtitle": "Who decided before the benefit happened",
        "banner": "shows who had the final say in each benefit, a person who checked the system’s output, the system itself, no one that the sources name",
    },
    {
        "slug": "votum",
        "letter": "I",
        "reader": "a safety officer",
        "pick": "see the dangers AI averted",
        "name": "Votum",
        "subtitle": "Serious harm averted, lives preserved",
        "banner": "shows each benefit that averted serious harm or preserved a life or a livelihood, with its date, its place, its words",
    },
    {
        "slug": "nilometer",
        "letter": "J",
        "reader": "an assessor",
        "pick": "find the biggest benefits",
        "name": "Nilometer",
        "subtitle": "Each benefit’s magnitude on SCSP’s scale",
        "banner": "shows the magnitude of each benefit on SCSP’s scale, biggest first",
    },
    {
        "slug": "fructus",
        "letter": "K",
        "reader": "an economist",
        "pick": "follow the money",
        "name": "Fructus",
        "subtitle": "Amounts of money in the colors of banknotes",
        "banner": "shows each amount of money in the colors of a banknote of its currency",
    },
    {
        "slug": "adyt",
        "letter": "L",
        "reader": "a researcher",
        "pick": "compare with and without AI",
        "name": "Adyt",
        "subtitle": "Results without the system next to results with it",
        "banner": "shows each result without the system next to the result with it",
    },
    {
        "slug": "pharmakon",
        "letter": "M",
        "reader": "a risk officer",
        "pick": "see what each benefit cost",
        "name": "Pharmakon",
        "subtitle": "What each benefit cost",
        "banner": "shows the cost that came with each benefit",
    },
    {
        "slug": "querist",
        "letter": "N",
        "reader": "a fact-checker",
        "pick": "check the makers’ claims",
        "name": "Querist",
        "subtitle": "The parties’ claim next to an independent source",
        "banner": "shows the parties’ claim next to an independent source",
    },
    {
        "slug": "obelus",
        "letter": "O",
        "reader": "a maintainer",
        "pick": "find gaps in the evidence",
        "name": "Obelus",
        "subtitle": "What the sources leave unknown",
        "banner": "shows what the sources leave unknown about each benefit",
    },
    {
        "slug": "norma",
        "letter": "P",
        "reader": "a norm-shaper",
        "pick": "see how each benefit is coded",
        "name": "Norma",
        "subtitle": "The rules applied to each benefit",
        "banner": "shows how each benefit is coded, its kind, the basis of its date, whether the system is shown to learn from data, who wrote its sources",
    },
    {
        "slug": "glossa",
        "letter": "Q",
        "reader": "a correspondent",
        "pick": "read non-English sources",
        "name": "Glossa",
        "subtitle": "Each quotation in its own language, with the translation",
        "banner": "shows each quotation from a source in another language beside its translation",
    },
    {
        "slug": "lydius",
        "letter": "R",
        "reader": "an assayer",
        "pick": "see how sure we can be",
        "name": "Lydius",
        "subtitle": "The design of each study, with its certainty",
        "banner": "shows how each benefit was tested, with the certainty that the test allows",
    },
    {
        "slug": "faber",
        "letter": "S",
        "reader": "an engineer",
        "pick": "find a maker, system or model",
        "name": "Faber",
        "subtitle": "The maker, the system, the model version",
        "banner": "shows the maker of each system, the system itself, the model version where the sources name it",
    },
    {
        "slug": "propositum",
        "letter": "T",
        "reader": "a patent examiner",
        "pick": "see what AI was built for",
        "name": "Propositum",
        "subtitle": "What each system was built for, beside what it did",
        "banner": "shows what each system was built for, beside the benefit it brought",
    },
    {
        "slug": "policymakers",
        "letter": "U",
        "reader": "a policymaker",
        "pick": "brief a policymaker",
        "name": "Policymakers",
        "subtitle": "Black type on white, with the strongest support",
        "banner": "shows each benefit in black type on white, with the strongest support for it",
    },
    {
        "slug": "talea",
        "letter": "V",
        "reader": "a deployer",
        "pick": "repeat a benefit elsewhere",
        "name": "Talea",
        "subtitle": "Where each benefit happened again",
        "banner": "shows where each benefit was tried again, with what it needs to happen again",
    },
    {
        "slug": "emptor",
        "letter": "W",
        "reader": "a buyer",
        "pick": "check before buying",
        "name": "Emptor",
        "subtitle": "What a benefit took, for a buyer",
        "banner": "shows the stage of use of each benefit, with what must hold for it to happen again",
    },
    {
        "slug": "remedium",
        "letter": "X",
        "reader": "an incident analyst",
        "pick": "see benefits that answer harms",
        "name": "Remedium",
        "subtitle": "Benefits that followed a harm",
        "banner": "shows each benefit that answered a harm, with the harm it answered",
    },
    {
        "slug": "genus",
        "letter": "Y",
        "reader": "a technologist",
        "pick": "see what kind of AI did it",
        "name": "Genus",
        "subtitle": "The kind of AI behind each benefit",
        "banner": "shows the kind of AI behind each benefit, in the words of its entry",
    },
    {
        "slug": "populus",
        "letter": "Z",
        "reader": "a community worker",
        "pick": "see which people AI helped",
        "name": "Populus",
        "subtitle": "The people whom each benefit helped",
        "banner": "shows the people whom each benefit helped, as its entry names them",
    },
    {
        "slug": "scopus",
        "letter": "α",
        "reader": "a program officer",
        "pick": "see the global goals served",
        "name": "Scopus",
        "subtitle": "The Sustainable Development Goal that each benefit serves",
        "banner": "shows the Sustainable Development Goal that each benefit serves, read from the result that its entry states",
    },
    {
        "slug": "census",
        "letter": "β",
        "reader": "a statistician",
        "pick": "see rich and poor countries",
        "name": "Census",
        "subtitle": "Benefits by the income of the country of use",
        "banner": "shows each benefit by the income of the country where the system was used, in the World Bank’s four groups",
    },
    {
        "slug": "ager",
        "letter": "γ",
        "reader": "a sector specialist",
        "pick": "see one field of work",
        "name": "Ager",
        "subtitle": "Benefits by the field in which the system was used",
        "banner": "shows each benefit by the field in which the system was used",
    },
    {
        "slug": "fasti",
        "letter": "δ",
        "reader": "a chronicler",
        "pick": "see when each benefit happened",
        "name": "Fasti",
        "subtitle": "Benefits by the day they happened",
        "banner": "shows the benefits whose sources date the event itself, by the day each happened, the newest first",
    },
]
# The masthead menu opens on "I want to…", and each Mode finishes the sentence with a
# task. Readers choose by task rather than by job, and several jobs share every Mode.
MODE_PROMPT = "I need to…"
# Each Mode's public identity is its letter, written beside it above. The letters run down the
# menu, group by group, and the address carries the letter (?m=G); the Latin slugs stay inside
# the code. A new Mode takes the next unused letter, and a Mode that goes leaves its letter
# empty, so that no address changes its meaning.
# Until 11 November 2026 the letters followed the order in which the Modes were built, and
# addresses carried them as ?mode=J. Those addresses keep their meaning for good: the old
# letters stay below and in static/mode.js, and nothing new is written with them.
OLD_LETTERS = {"A": "policymakers", "B": "nilometer", "C": "fructus", "D": "querist", "E": "viator", "F": "faber", "G": "adyt", "H": "portio", "I": "chanticleer", "J": "amicus", "K": "arbiter", "L": "annalist", "M": "pharmakon", "N": "obelus", "O": "norma", "P": "talea", "Q": "emptor", "R": "limes", "S": "glossa", "T": "remedium", "U": "lydius", "V": "votum", "W": "propositum", "X": "tabella"}
# After Z the letters go on in Greek, α, β, γ: the Unicode collation order sets the Greek alphabet
# directly after the Latin one. An address may also name a Greek letter in full (?m=alpha).
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZαβγδεζηθικλμνξοπρστυφχψω"
GREEK_NAMES = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon"}
MODE_LETTERS = {mode["slug"]: mode["letter"] for mode in MODES}
MODE_SLUGS = {mode["letter"]: mode["slug"] for mode in MODES}
# A pending Mode keeps its letter and waits for its data; the menu and the Guide leave it out.
MODE_NAV = [mode for mode in MODES if not mode.get("pending")]
# The menu lists the Modes by the question each answers, task first, never by audience.
GROUPS = [
    ("Where", ["viator", "limes"]),
    ("When", ["chanticleer", "annalist", "tabella", "fasti"]),
    ("Who", ["portio", "amicus", "arbiter", "votum"]),
    ("How much", ["nilometer", "fructus", "adyt", "pharmakon"]),
    ("How sure", ["querist", "obelus", "norma", "glossa", "lydius"]),
    ("The systems", ["faber", "propositum"]),
    ("What to do", ["policymakers", "talea", "emptor", "remedium"]),
    ("What kind", ["genus", "populus", "scopus", "census", "ager"]),
]
MODE_GROUP = {slug: label for label, slugs in GROUPS for slug in slugs}
MODE_GROUPS = [(label, [mode for mode in MODE_NAV if mode["slug"] in slugs]) for label, slugs in GROUPS]

# Glossa reads the language of a quotation from its script, then from its commonest words,
# then from the country code of its source's address. A quotation that none of these places
# reads as another language.
LANGUAGE_NAMES = {
    "zh": "Chinese", "ja": "Japanese", "ko": "Korean", "ar": "Arabic", "ru": "Russian", "hi": "Hindi",
    "th": "Thai", "he": "Hebrew", "el": "Greek", "pt": "Portuguese", "es": "Spanish", "fr": "French",
    "de": "German", "nl": "Dutch", "it": "Italian", "tr": "Turkish", "vi": "Vietnamese", "id": "Indonesian",
    "da": "Danish", "no": "Norwegian", "sv": "Swedish", "pl": "Polish", "fi": "Finnish", "cs": "Czech",
    "hu": "Hungarian", "ro": "Romanian", "uk": "Ukrainian", "is": "Icelandic", "other": "Another language",
}
# Each language in its own script and its own word for itself, for Glossa's sheet.
NATIVE_NAMES = {
    "zh": "中文", "ja": "日本語", "ko": "한국어", "ar": "العربية", "ru": "Русский", "hi": "हिन्दी",
    "th": "ไทย", "he": "עברית", "el": "Ελληνικά", "pt": "Português", "es": "Español", "fr": "Français",
    "de": "Deutsch", "nl": "Nederlands", "it": "Italiano", "tr": "Türkçe", "vi": "Tiếng Việt",
    "id": "Bahasa Indonesia", "da": "Dansk", "no": "Norsk", "sv": "Svenska", "pl": "Polski",
    "fi": "Suomi", "cs": "Čeština", "hu": "Magyar", "ro": "Română", "uk": "Українська", "is": "Íslenska",
}
_SCRIPTS = [
    ("ja", re.compile(r"[\u3040-\u30ff]")), ("zh", re.compile(r"[\u4e00-\u9fff]")), ("ko", re.compile(r"[\uac00-\ud7af]")),
    ("ar", re.compile(r"[\u0600-\u06ff]")), ("uk", re.compile(r"[іїєґ]")), ("ru", re.compile(r"[\u0400-\u04ff]")),
    ("hi", re.compile(r"[\u0900-\u097f]")), ("th", re.compile(r"[\u0e00-\u0e7f]")), ("he", re.compile(r"[\u0590-\u05ff]")),
    ("el", re.compile(r"[\u0370-\u03ff]")),
]
_WORDS = {
    "pt": "de que não uma com para dos das foi são mais pelo pela também ao os um em é como a o mas ou por se nos na no da do à está tem ser já muito entre sobre",
    "es": "de que el la los las una con para por del como también más es fue son se y al lo en un sin pero sus esta este entre sobre hasta desde muy",
    "fr": "le la les des une est pour dans sur avec qui que pas plus aux été ont sont du et un en au ce cette ses par comme mais selon entre très",
    "de": "der die das und ist nicht mit für auf eine einen wird sind wurde dem den im zu bei auch ein von des als nach über aus noch sich werden",
    "nl": "de het een van en is niet met voor op zijn wordt werd ook dat die aan bij door naar om er tot uit als nog meer onder over",
    "it": "di che il la un una per con non sono del della gli le più anche è nel alla dei in da si come ha al delle sul tra",
    "tr": "ve bir bu için ile olarak da de daha olan gibi çok kadar sonra yüzde olduğunu tarafından en ise ya ama her ancak göre üzerinden ait oldu olduğu ilk yeni kez mi ne",
    "vi": "và của các là được trong có cho với này đã những người một không để từ theo về đến khi cũng như tại sẽ",
    "id": "dan yang di dengan untuk ini dari pada adalah tidak juga akan telah oleh ke itu dalam sebagai atau bisa karena lebih",
    "da": "og er det af til en at den for med som på ikke har de et kan blev fra skal om også efter være",
    "no": "og er det av til en at den for med som på ikke har de et kan ble fra skal om også etter være",
    "sv": "och är det av till en att den för med som på inte har de ett kan blev från ska om också efter vara",
    "pl": "i w na z się nie jest do że to o jak przez dla są co od po tak aby ale lub które został",
    "fi": "ja on että ei se oli myös kuin mutta joka ovat tämä kun niin hän vuonna sen ole voi jo sekä tai",
    "cs": "že jsou pro byl jako také které od po aby nebo ale jeho jak již tak než podle mezi byla bylo",
    "hu": "a az és hogy nem is egy van volt meg de ez már csak el mint ki még fel vagy szerint",
    "ro": "și de în la cu pentru este care sunt din pe au nu mai fost prin sau dar ca al această",
    "is": "og að er í á sem við til um ekki en af var fyrir það með hefur eru þetta því hann hún þeir",
}
# Letters that belong to few languages add weight before the words are counted.
_MARKS = [("tr", re.compile(r"[ğışİ]")), ("vi", re.compile(r"[ăđơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]")), ("pl", re.compile(r"[łńśźż]")), ("cs", re.compile(r"[ěřů]")), ("hu", re.compile(r"[őű]")), ("ro", re.compile(r"[șț]")), ("is", re.compile(r"[ðþ]")), ("de", re.compile(r"ß")), ("pt", re.compile(r"[ãõ]")), ("es", re.compile(r"ñ")), ("fr", re.compile(r"œ")), ("sv", re.compile(r"[åäö]")), ("da", re.compile(r"[æøå]")), ("no", re.compile(r"[æøå]"))]
_WORD_SETS = {code: set(words.split()) for code, words in _WORDS.items()}
_TLDS = {
    "br": "pt", "pt": "pt", "es": "es", "mx": "es", "ar": "es", "cl": "es", "co": "es", "pe": "es", "fr": "fr", "be": "fr",
    "de": "de", "at": "de", "ch": "de", "nl": "nl", "it": "it", "tr": "tr", "vn": "vi", "id": "id", "dk": "da", "no": "no",
    "se": "sv", "pl": "pl", "fi": "fi", "cz": "cs", "hu": "hu", "ro": "ro", "cn": "zh", "tw": "zh", "hk": "zh", "jp": "ja",
    "kr": "ko", "gr": "el", "ru": "ru", "ua": "uk", "il": "he", "th": "th", "in": "hi", "sa": "ar", "ae": "ar", "eg": "ar",
}


def language_of(quote: str, url: str = "") -> str:
    """The language code of a quotation in another language."""
    for code, pattern in _SCRIPTS:
        if pattern.search(quote):
            return code
    tokens = re.findall(r"[^\W\d_]+", quote.lower())
    scores = {code: sum(1 for t in tokens if t in words) for code, words in _WORD_SETS.items()}
    for code, pattern in _MARKS:
        if pattern.search(quote):
            scores[code] = scores.get(code, 0) + 2
    best = max(scores, key=lambda c: (scores[c], c)) if scores else "other"
    host = re.search(r"https?://([^/]+)", url or "")
    tld = host.group(1).rsplit(".", 1)[-1].lower() if host else ""
    hint = _TLDS.get(tld)
    if scores.get(best, 0) >= 3 and (not hint or hint == best or scores[best] >= scores.get(hint, 0) + 2):
        return best
    if hint:
        return hint
    return best if scores.get(best, 0) >= 2 else "other"


# Lydius reads the certainty that the editor's confirmed designs allow (aibd.certainty).
_DESIGNS: dict | None = None


def certainty_fields(record) -> dict:
    global _DESIGNS
    from .certainty import certainty_of, load_designs

    if _DESIGNS is None:
        _DESIGNS = load_designs()
    return certainty_of(record, _DESIGNS)


CERTAINTY_ORDER = ["high", "moderate", "low", "very low", "not rated"]
CERTAINTY_LABELS = {"high": "High", "moderate": "Moderate", "low": "Low", "very low": "Very low", "not rated": "Not rated"}


def _report_date_words(value: str) -> str:
    """A report's date in words: 13 October 2022, or October 2022 when the day is unknown."""
    import datetime as _dt

    try:
        if len(value) == 10:
            day = _dt.date.fromisoformat(value)
            return f"{day.strftime('%B')} {day.day}, {day.year}"
        day = _dt.date.fromisoformat(value + "-01")
        return day.strftime("%B %Y")
    except ValueError:
        return value


def first_sentences(text: str, count: int = 1, limit: int = 220) -> str:
    """The opening sentence or two of a statement, cut at a word when long."""
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    out = " ".join(parts[:count]).strip()
    if len(out) > limit:
        out = out[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return out


DATE_BASIS_WORDS = {"event": "Happened", "source publication": "Reported", "source information": "Known", "source access": "Seen"}
HALF_YEAR_DAYS = 182


def recent(day) -> bool:
    """Whether a benefit's date falls within the last half year."""
    import datetime as _dt

    return (_dt.date.today() - day).days <= HALF_YEAR_DAYS


def week_key(day) -> str:
    """The Monday of the week that holds the day, as a key: 2026-11-02."""
    import datetime as _dt

    monday = day - _dt.timedelta(days=day.weekday())
    return monday.isoformat()


def week_label(key: str) -> str:
    import datetime as _dt

    monday = _dt.date.fromisoformat(key)
    return f"Week of {monday.strftime('%B')} {monday.day}, {monday.year}"


# The nine functions of the FI2I report, each served by at least one Mode. Maintainers keep a
# reliable, revisable account; Deployers assess risks and select controls; Threat-watchers detect
# emerging misuse; Norm-shapers define terms and coding rules; Multilateralists compare across
# countries; Assessors test and price reported results; Regulators monitor harms and responses;
# Producers of knowledge explain patterns and outcomes; Adjudicators resolve disputes.
FUNCTIONS = {
    "Maintainers": ["obelus", "norma", "tabella"],
    "Deployers": ["faber", "pharmakon", "talea", "emptor", "propositum", "genus", "ager"],
    "Threat-watchers": ["chanticleer", "remedium"],
    "Norm-shapers": ["norma"],
    "Multilateralists": ["viator", "limes", "glossa", "scopus", "census"],
    "Assessors": ["nilometer", "fructus", "querist", "lydius"],
    "Regulators": ["policymakers", "portio", "arbiter", "votum", "populus"],
    "Producers of knowledge": ["adyt", "annalist", "fasti"],
    "Adjudicators": ["amicus", "remedium"],
}


def mode_letter(slug: str) -> str:
    """The letter that stands for a Mode in addresses, or the value itself when it is not a Mode."""
    return MODE_LETTERS.get(slug, slug)
# Each Mode is one view: the list of its benefits under a chart of them that filters the
# list. A chart counts the Mode's benefits by one field; Viator and Amicus draw a map.
# "lens" holds groupings that only a Mode uses, written as "<mode>:<label>".
MODE_CHARTS = {
    "policymakers": [("sector", "Sector")],
    # Viator's regions are a grid of maker's region by region of use, so it draws no bars.
    "viator": [("year", "Year of the benefit")],
    "nilometer": [("lens", "Magnitude"), ("reach", "Reach"), ("lasting", "Duration"), ("often", "Frequency"), ("share", "Distribution"), ("unrated", "Why some benefits have no magnitude")],
    "fructus": [("lens", "Currency")],
    "querist": [("lens", "Documents"), ("lag", "From the makers\u2019 claim to the first independent source")],
    "adyt": [("kind", "Kind"), ("comparison", "Comparison")],
    "chanticleer": [("lens", "Domain"), ("soon", "How soon"), ("sense", "Which way")],
    "amicus": [("year", "Year of the benefit")],
    "portio": [("share", "Who got a share, where the sources place it")],
    "arbiter": [],
    "faber": [("named", "What the sources name")],
    "emptor": [("later", "What happened later"), ("tries", "Tried in other settings")],
    "norma": [("kind", "Kind of benefit"), ("learns", "Learns from data"), ("party", "Sources by the parties")],
    "annalist": [("later", "Later outcome")],
    "pharmakon": [("cost", "What the cost was"), ("depth", "Depth of the benefit")],
    "obelus": [("gap", "What the sources leave out, counted"), ("evidence", "Strongest support")],
    "talea": [("lens", "Tried again")],
    "limes": [("year", "Year of the benefit")],
    "glossa": [("language", "Language of the source")],
    "lydius": [("design", "How the benefit was tested"), ("certainty", "Certainty")],
    "tabella": [("week", "Week of the benefit")],
    "votum": [("depth", "Depth of the benefit"), ("sector", "Sector")],
    "propositum": [("unexpected", "Planned or not"), ("kind", "Kind of benefit")],
    "remedium": [("remedy", "Named by the sources, or comparable"), ("sector", "Sector")],
    "genus": [("lens", "Kind of AI"), ("evidence", "Strongest support")],
    "populus": [("lens", "People"), ("evidence", "Strongest support")],
    "scopus": [("lens", "Goal"), ("evidence", "Strongest support")],
    "census": [("lens", "Income of the country of use"), ("evidence", "Strongest support")],
    "ager": [("lens", "Field of work"), ("evidence", "Strongest support")],
    "fasti": [("year", "Year in which the benefit happened"), ("evidence", "Strongest support")],
}
# The readings behind the Modes after X. Each is one fact about a benefit with the words of the
# entry that show it: the kind of AI (data/kinds.json), the people helped (data/people.json) and
# the Sustainable Development Goal that the result serves (data/goals.json). The income group of
# each country is the World Bank's (data/income-groups.json).


def _reading(name: str) -> dict:
    path = Path(__file__).resolve().parents[1] / "data" / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


KINDS = _reading("kinds.json")
PEOPLE = _reading("people.json")
GOALS = _reading("goals.json")
INCOME = _reading("income-groups.json")
# Benefits whose entry states only the year in which the project or the use began (data/began.json),
# with the words that state it. The benefit happened in that year or later.
BEGAN = _reading("began.json")
KIND_ORDER = ["image reading", "prediction from data", "language model", "speech", "machine in the world", "planning"]
# The labels are wider than the reading's own values, because a system that makes an image or a
# piece of music, or one that controls a plant, was read under the nearest of the six.
KIND_LABELS = {
    "image reading": "Images and video",
    "prediction from data": "Prediction from data",
    "language model": "Text and language",
    "speech": "Speech and sound",
    "machine in the world": "Machines that act",
    "planning": "Planning and control",
}
PEOPLE_ORDER = [
    "children", "students", "patients", "older people", "people with disabilities", "women and mothers", "farmers",
    "health workers", "teachers", "public servants", "other workers", "drivers and travelers",
    "people at risk of disaster", "consumers", "refugees and migrants", "researchers", "the public",
]
PEOPLE_LABELS = {name: name[0].upper() + name[1:] for name in PEOPLE_ORDER}
GOAL_NAMES = {
    1: "No poverty", 2: "Zero hunger", 3: "Good health and well-being", 4: "Quality education", 5: "Gender equality",
    6: "Clean water and sanitation", 7: "Affordable and clean energy", 8: "Decent work and economic growth",
    9: "Industry, innovation and infrastructure", 10: "Reduced inequalities", 11: "Sustainable cities and communities",
    12: "Responsible consumption and production", 13: "Climate action", 14: "Life below water", 15: "Life on land",
    16: "Peace, justice and strong institutions", 17: "Partnerships for the goals",
}
# The colors that the United Nations gives the seventeen goals.
GOAL_COLORS = {
    1: "#E5243B", 2: "#DDA63A", 3: "#4C9F38", 4: "#C5192D", 5: "#FF3A21", 6: "#26BDE2", 7: "#FCC30B", 8: "#A21942",
    9: "#FD6925", 10: "#DD1367", 11: "#FD9D24", 12: "#BF8B2E", 13: "#3F7E44", 14: "#0A97D9", 15: "#56C02B",
    16: "#00689D", 17: "#19486A",
}
INCOME_ORDER = ["Low income", "Lower middle income", "Upper middle income", "High income"]


def goal_label(number: int) -> str:
    return f"{number} {GOAL_NAMES[number]}"


def income_of(country: str | None) -> str | None:
    return (INCOME.get("groups") or {}).get(country or "")
MODE_MAPS = {"viator": ["made", "country"]}
# Arbiter: who had the final say, read from each benefit's sources (data/arbiter.json).
SAY_ORDER = ["person", "system", "unstated"]
SAY_LABELS = {
    "person": "A person decided",
    "system": "The system acted",
    "unstated": "Not stated",
}
# Portio: SCSP's distribution band, as the Guide defines it.
SHARE_LABELS = {
    "1": "Mainly to groups already better off",
    "2": "Groups that it missed are listed",
    "3": "Shared alike",
    "4": "Reached a disadvantaged group",
    "5": "Narrowed a measured gap",
    "none": "Not placed",
}
GROUP_LABELS = {"personal": "A person", "organizational": "An organization", "societal": "Society"}
DEPTH_KEYS = {"personal": "depthPersonal", "organizational": "depthOrganizational", "societal": "depthSocietal"}
# Faber: which of the three names the sources give.
NAMED_LABELS = {"maker": "The maker", "system": "The system", "version": "The model version"}
# Nilometer: why a benefit has no magnitude, grouped from the editor's reason.
UNRATED_LABELS = {
    "test": "Shown in a test, not yet received",
    "groups": "The sources compare no groups",
    "inputs": "An input of the size is not documented",
    "other": "Another reason",
}
SIZE_INPUTS = ("reach", "duration", "distribution", "frequency")
# Emptor: the stage of use in words, as the Stage filter names it.
STAGE_WORDS = {
    "proposed": "Proposed",
    "simulated": "Tested in a simulation",
    "laboratory test": "Tested in a laboratory",
    "pilot": "In a pilot",
    "routine use": "In routine use",
    "scaling": "Expanding",
    "retired": "Retired",
    "not established": "Stage not established",
}
# Nilometer: the four inputs that the database records for SCSP's magnitude.
INPUT_KEYS = [("reach", "Reach"), ("lasting", "Duration"), ("share", "Distribution"), ("often", "Frequency")]
# Norma: how each benefit is coded, in the Guide's words.
NORMA_KINDS = {
    "benefit created": "Benefit created or restored",
    "harm prevented": "Specific harm prevented",
    "protective response": "Protective response, prevention unproven",
    "aggregate result": "Aggregate result",
    "program": "Program",
}
NORMA_BASIS = {
    "event": "Dated by the event",
    "source publication": "Dated by the source",
    "source information": "Dated as of the source",
    "source access": "Dated by the check",
    "unassessed": "Date not assessed",
}
# Adyt: how much the figure changed, from the figure without the system to the figure with it.
CHANGE_LABELS = {
    "down75": "Cut by three quarters or more",
    "down50": "Cut by half to three quarters",
    "down25": "Cut by a quarter to a half",
    "down": "Cut by less than a quarter",
    "same": "Unchanged",
    "up": "Up by less than a third",
    "up33": "Up by a third to double",
    "up2": "Doubled or more",
}
# Pharmakon: the kind of cost that the trade-off names.
COST_LABELS = {
    "money": "Money",
    "time": "Time and workload",
    "errors": "Errors and false alarms",
    "privacy": "Privacy and surveillance",
    "environment": "Energy and environment",
    "safety": "Safety and harm",
    "jobs": "Jobs and skills",
    "access": "Access and fairness",
    "other": "Another kind of cost",
}
COST_PATTERNS = [
    ("money", r"\b(cost|costs|costly|price|pric|fee|fees|expens|budget|subscription|licen[cs]e fee|dollar|euro|pound|\$|€|£|capital|investment)"),
    ("time", r"\b(time|hours|minutes|workload|slower|delay|burden|effort|training time|learning curve)"),
    ("errors", r"\b(false (positive|alarm|match|negative)|error|errors|inaccura|mistak|miss(ed|es)|wrong|hallucinat|over-?diagnos|unnecessary)"),
    ("privacy", r"\b(privacy|surveillance|data protection|consent|personal data|tracking|biometric)"),
    ("environment", r"\b(energy|electricity|carbon|emission|water|environment)"),
    ("safety", r"\b(harm|injur|unsafe|danger|risk of|side effect|adverse|death)"),
    ("jobs", r"\b(job|jobs|employment|staff|workers|skill|deskill|redundan|layoff|labour|labor)"),
    ("access", r"\b(exclu|access|inequal|unequal|divide|disparit|bias|discriminat|literacy|language barrier)"),
]
# Obelus: what the sources leave out, counted.
GAP_LABELS = {
    "comparison": "No comparison",
    "later": "Nothing later known",
    "share": "No distribution band",
    "independent": "No independent source",
    "learns": "Learning from data not shown",
    "system": "System not named",
    "cost": "No cost stated",
}


def change_key(record) -> str:
    """How much the figure changed, where both sides of the comparison hold a number."""
    ratio = change_ratio(record)
    if ratio is None:
        return ""
    if ratio <= 0.25:
        return "down75"
    if ratio <= 0.5:
        return "down50"
    if ratio <= 0.75:
        return "down25"
    if ratio < 1:
        return "down"
    if ratio == 1:
        return "same"
    if ratio < 4 / 3:
        return "up"
    if ratio < 2:
        return "up33"
    return "up2"


def _first_number(text: str | None) -> float | None:
    if not text:
        return None
    m = re.search(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?", text)
    if not m:
        return None
    whole = m.group(1).replace(",", "")
    return float(whole + ("." + m.group(2) if m.group(2) else ""))


def change_ratio(record) -> float | None:
    comparator = record.comparator
    if not comparator or not comparator.before or not comparator.after:
        return None
    before, after = _first_number(comparator.before), _first_number(comparator.after)
    if before is None or after is None or before <= 0 or after < 0:
        return None
    # The two sides must speak the same unit: both percentages, or neither.
    if ("%" in comparator.before) != ("%" in comparator.after):
        return None
    return after / before


def cost_values(record, profile) -> list[str]:
    line = _page_line(profile, "outcomes[].tradeoffs")
    if not line or (not line["note"] and NO_COST.match(line["text"])):
        return []
    text = line["text"].lower()
    found = [key for key, pattern in COST_PATTERNS if re.search(pattern, text)]
    return found or ["other"]


def gap_values(record, profile, independent: str, learns: str, share: str, comparison: str, later: str, system_named: bool) -> list[str]:
    gaps = []
    if comparison == "none":
        gaps.append("comparison")
    if later in ("unknown", "none"):
        gaps.append("later")
    if share == "none":
        gaps.append("share")
    if independent == "no":
        gaps.append("independent")
    if learns in ("none", "not shown"):
        gaps.append("learns")
    if not system_named:
        gaps.append("system")
    if not cost_values(record, profile):
        gaps.append("cost")
    return gaps


# Amicus: whom in the justice system each benefit helps, for the map's key.
SIDE_ORDER = ["courts", "parties", "police", "custody", "people", "officials"]
SIDE_LABELS = {
    "courts": "Courts and tribunals",
    "parties": "Parties to a case",
    "police": "Police, prosecutors and enforcement",
    "custody": "Prisons, probation and pretrial release",
    "people": "People seeking justice",
    "officials": "Officials and legal work",
}
ADYT_COMPARISONS = {
    "measured": "Measured comparison",
    "assumed": "Assumed comparison",
    "undocumented": "No documented comparison",
}
NILOMETER_BANDS = [f"{lo / 10:.1f} to {(lo + 1) / 10:.1f}" for lo in range(10)]
TALEA_OUTCOMES = ["It happened again", "It did not happen again", "No known outcome"]
# Short names for the regions, for the heads of a grid on a phone.
REGION_SHORT = {"Northern America": "N. America", "Latin America and the Caribbean": "Latin America", "Not stated": "None"}
# The four grades of support, in the words of the benefit pages.
GRADE_WORDS = {
    "found": "Found by a body with authority",
    "studied": "Independently studied",
    "reported": "Independently reported",
    "claimed": "Claimed by the parties",
}
for _mode in MODES:
    # Without its name, a Mode's sentence reads as the caption of its view.
    _mode["caption"] = _mode["banner"].removeprefix("shows ")
    _mode["caption"] = _mode["caption"][0].upper() + _mode["caption"][1:] + "."


# The money view's chart names each currency in words, as its banknote does.
CURRENCY_WORDS = {
    "USD": "US dollar", "EUR": "Euro", "GBP": "Pound sterling", "INR": "Indian rupee",
    "CNY": "Chinese yuan", "JPY": "Japanese yen", "KRW": "South Korean won",
    "TWD": "New Taiwan dollar", "AUD": "Australian dollar", "SGD": "Singapore dollar",
    "BRL": "Brazilian real", "ZAR": "South African rand", "GHS": "Ghanaian cedi",
    "DKK": "Danish krone", "NOK": "Norwegian krone", "ARS": "Argentine peso",
}


def mode_lens(
    records: list[Record],
    mode_rows: dict[str, dict],
    curated_collections: list[dict],
) -> dict[str, list[str]]:
    """The groupings that only a Mode's chart uses, for each benefit in that Mode."""
    lens: dict[str, list[str]] = {r.id: [] for r in records}

    def add(record_id: str, mode: str, label: str) -> None:
        value = f"{mode}:{label}"
        if mode in (mode_rows.get(record_id) or {}) and value not in lens[record_id]:
            lens[record_id].append(value)

    for collection in curated_collections:
        if collection["slug"] in ("querist", "chanticleer"):
            for group in collection["presentation"]["groups"]:
                for record_id in group["record_ids"]:
                    add(record_id, collection["slug"], group["label"])
    for record_id, fields in mode_rows.items():
        # A claim set beside an independent source, outside the official documents.
        if "querist" in (fields or {}) and not any(
            v.startswith("querist:") for v in lens[record_id]
        ):
            add(record_id, "querist", "Independent sources")
        if "fructus" in (fields or {}):
            code = fields["fructus"].get("code")
            add(record_id, "fructus", CURRENCY_WORDS.get(code, "Another currency"))
    for r in records:
        if r.magnitude is not None:
            add(r.id, "nilometer", NILOMETER_BANDS[min(int(r.magnitude * 10), 9)])
        if r.replication and r.replication.echoes:
            outcomes = {echo.outcome for echo in r.replication.echoes}
            add(
                r.id,
                "talea",
                TALEA_OUTCOMES[
                    0 if "recurred" in outcomes else 1 if "did not recur" in outcomes else 2
                ],
            )
    for record_id, fields in mode_rows.items():
        fields = fields or {}
        for label in (fields.get("genus") or {}).get("kinds", []):
            add(record_id, "genus", label)
        for label in (fields.get("populus") or {}).get("people", []):
            add(record_id, "populus", label)
        for goal in (fields.get("scopus") or {}).get("goals", []):
            add(record_id, "scopus", goal_label(goal["n"]))
        for group in (fields.get("census") or {}).get("groups", []):
            add(record_id, "census", group)
        if "ager" in fields:
            add(record_id, "ager", fields["ager"]["sector"])
    return lens


def _squarify(items: list[tuple[str, float]], x: float, y: float, w: float, h: float) -> list[tuple[str, float, float, float, float]]:
    """Lay rectangles of the given areas into a box, each as near to a square as the box allows."""
    out = []
    left = list(items)
    while left and w > 0 and h > 0:
        short = min(w, h)

        def worst(areas: list[float]) -> float:
            total = sum(areas)
            return max(short * short * max(areas) / (total * total), total * total / (short * short * min(areas)))

        row = [left.pop(0)]
        while left and worst([a for _, a in row] + [left[0][1]]) <= worst([a for _, a in row]):
            row.append(left.pop(0))
        total = sum(a for _, a in row)
        if w >= h:
            strip = total / h
            at = y
            for key, area in row:
                out.append((key, x, at, strip, area / strip))
                at += area / strip
            x, w = x + strip, w - strip
        else:
            strip = total / w
            at = x
            for key, area in row:
                out.append((key, at, y, area / strip, strip))
                at += area / strip
            y, h = y + strip, h - strip
    return out


def nice_breaks(top: int) -> list[int]:
    """Five thresholds for a count-shaded map, from 1 up toward the pool's largest count."""
    ladder = [1, 2, 3, 4, 5, 6, 8, 10, 13, 15, 20, 25, 30, 40, 50, 75, 100, 150, 200, 300, 500]

    def below(limit: float, floor: int) -> int:
        fits = [v for v in ladder if v <= limit and v > floor]
        return max(fits) if fits else floor + 1

    c = below(max(top * 0.6, 5), 4)
    b = below(c * 0.4, 2)
    a = below(b * 0.4, 2)
    return [1, 2, a, b, c]


def break_labels(breaks: list[int]) -> list[str]:
    labels = []
    for i, low in enumerate(breaks):
        high = breaks[i + 1] - 1 if i + 1 < len(breaks) else None
        if high is None:
            labels.append(f"{low} or more")
        elif high == low:
            labels.append(str(low))
        else:
            labels.append(f"{low} to {high}")
    return labels


def change_slopes(ratios: dict[str, float], rows: list, at: dict) -> dict:
    """Adyt's slopegraph: one line per benefit, from its figure without the system, set at one on
    the left, to its figure with the system on the right, as a multiple on a scale from a tenth
    to ten times. The three largest falls and rises are named beneath."""
    import math
    lo, hi = math.log(0.1), math.log(10)
    height, top, bottom = 260, 10, 250

    def y_of(ratio: float) -> float:
        r = min(max(ratio, 0.1), 10)
        return round(top + (1 - (math.log(r) - lo) / (hi - lo)) * (bottom - top), 1)

    lines = []
    for row in rows:
        record_id = row[at["id"]]
        ratio = ratios.get(record_id)
        if ratio is None:
            continue
        words = (f"{round((1 - ratio) * 100)}% lower" if ratio < 1 else f"{round((ratio - 1) * 100)}% higher" if ratio > 1 else "the same")
        lines.append({"id": record_id, "y": y_of(ratio), "ratio": ratio, "title": row[at["headline"]], "phrase": f"With the system the figure is {words}"})
    ticks = [(0.1, "a tenth"), (0.25, "a quarter"), (0.5, "half"), (1, "the same"), (2, "double"), (4, "four times"), (10, "ten times")]
    by_ratio = sorted(lines, key=lambda l: l["ratio"])
    return {
        "title": f"From the figure without the system to the figure with it ({len(lines):,} benefits with a number on both sides)",
        "height": height,
        "same": y_of(1),
        "lines": lines,
        "ticks": [{"y": y_of(v), "label": label} for v, label in ticks],
        "falls": [l for l in by_ratio[:3] if l["ratio"] < 1],
        "rises": [l for l in reversed(by_ratio[-3:]) if l["ratio"] > 1],
        "caption": "Each line is one benefit. It starts at the figure without the system, set at one, and ends at the figure with it, as a multiple of that. Equal steps up the scale multiply the figure. A figure beyond ten times, or under a tenth, ends at the edge. Press a line to open the benefit.",
    }


def change_strip(ratios: dict[str, float], ids: list[str]) -> dict:
    """Adyt's strip: one dot per benefit at how much its figure changed, on a scale from a tenth to ten times."""
    import math
    lo, hi = math.log(0.1), math.log(10)
    dots = []
    slots: dict[int, int] = {}
    for record_id in ids:
        ratio = ratios.get(record_id)
        if ratio is None:
            continue
        r = min(max(ratio, 0.1), 10)
        x = (math.log(r) - lo) / (hi - lo) * 100
        slot = int(x / 1.6)
        k = slots.get(slot, 0)
        slots[slot] = k + 1
        words = (f"{round((1 - ratio) * 100)}% lower" if ratio < 1 else f"{round((ratio - 1) * 100)}% higher" if ratio > 1 else "the same")
        dots.append({"id": record_id, "x": round(x, 2), "k": k, "phrase": f"The figure with the system is {words}", "banded": False, "result": ""})
    ticks = [(0.1, "a tenth"), (0.25, "a quarter"), (0.5, "half"), (1, "the same"), (2, "double"), (4, "four times"), (10, "ten times")]
    return {
        "title": f"How much the figure changed, from the figure without the system to the figure with it ({len(dots):,} benefits with a number on both sides)",
        "stack": "up",
        "rows": [{"label": "", "dots": dots, "depth": max(slots.values(), default=1)}],
        "ticks": [{"x": round((math.log(v) - lo) / (hi - lo) * 100, 2), "label": label} for v, label in ticks],
        "caption": "Each dot is one benefit, at how much its figure changed. Equal steps along the axis multiply the change. A figure beyond ten times, or under a tenth, sits at the end. Press a dot to open the benefit.",
    }


def mode_widgets(browse: dict, facet_values: list[dict], as_of: str = "", makers: dict | None = None, atlas: dict | None = None, ledger: list | None = None, ratios: dict | None = None, tally: list | None = None, wall: dict | None = None, sizes: dict | None = None, per_dollar: dict | None = None, concordance: list | None = None, brief: list | None = None) -> dict[str, dict]:
    """Each Mode's chart, map, table or grid, counted over the Mode's own benefits."""
    keys = browse["keys"]
    at = {key: keys.index(key) for key in keys}
    labels = {
        group["key"]: {o["value"]: o["label"] for o in group["values"]}
        for group in facet_values
    }
    order = {
        group["key"]: [o["value"] for o in group["values"]] for group in facet_values
    }
    widgets: dict[str, dict] = {}
    for mode in MODES:
        slug = mode["slug"]
        rows = [r for r in browse["rows"] if slug in (r[at["modes"]] or "").split()]

        def values(row, key: str) -> list[str]:
            return [v for v in dict.fromkeys(str(row[at[key]] or "").split("|")) if v]

        def counts(key: str) -> dict[str, int]:
            out: dict[str, int] = {}
            for row in rows:
                for value in values(row, key):
                    if key != "lens" or value.startswith(slug + ":"):
                        out[value] = out.get(value, 0) + 1
            return out

        def pair_counts(k1: str, k2: str) -> dict[tuple[str, str], int]:
            out: dict[tuple[str, str], int] = {}
            for row in rows:
                for a in values(row, k1):
                    for b in values(row, k2):
                        out[(a, b)] = out.get((a, b), 0) + 1
            return out

        charts = []
        for key, title in MODE_CHARTS.get(slug, []):
            found = counts(key)
            if key == "lens":
                if slug == "nilometer":
                    ranked = [f"nilometer:{band}" for band in reversed(NILOMETER_BANDS)]
                elif slug == "talea":
                    ranked = [f"talea:{o}" for o in TALEA_OUTCOMES if f"talea:{o}" in found]
                elif slug == "querist":
                    groups = ["Challenges", "Withdrawals", "Legal proceedings", "Official documents", "Independent sources"]
                    ranked = [f"querist:{g}" for g in groups if f"querist:{g}" in found]
                elif slug == "census":
                    ranked = [f"census:{g}" for g in INCOME_ORDER if f"census:{g}" in found]
                elif slug == "scopus":
                    ranked = [f"scopus:{goal_label(n)}" for n in GOAL_NAMES if f"scopus:{goal_label(n)}" in found]
                else:
                    ranked = sorted(found, key=lambda v: (-found[v], v))
                options = [
                    {"value": v, "label": v.split(":", 1)[1], "count": found.get(v, 0)}
                    for v in ranked
                ]
            else:
                ranked = [v for v in order.get(key, []) if v in found]
                if key == "sector":
                    ranked = sorted(found, key=lambda v: (-found[v], v))
                if key in ("share", "unrated", "reach", "lasting", "often", "language", "design", "certainty"):
                    ranked = [v for v in ranked if v != "none"]
                options = [
                    {"value": v, "label": labels.get(key, {}).get(v, v), "count": found[v]}
                    for v in ranked
                ]
            top = max([o["count"] for o in options] or [1]) or 1
            for o in options:
                o["share"] = round(o["count"] / top, 3)
            if key == "lag":
                title = f"{title} ({sum(found.values()):,} of {len(rows):,} benefits date both)"
            if key == "share":
                placed = sum(o["count"] for o in options)
                title = f"{title} ({placed:,} of {len(rows):,} benefits)"
            if key == "unrated":
                title = f"{title} ({sum(o['count'] for o in options):,} of {len(rows):,} benefits)"
            charts.append({"key": key, "title": title, "options": options})
        widget: dict[str, Any] = {"charts": charts}
        if slug == "chanticleer":
            widget["strip"] = alarm_strip({row[at["id"]] for row in rows}, len(rows))
            # The counts stand on the strip itself: each band of time is a bracket under its stretch
            # of the axis, and each sense is counted beside its lane. The two lists of counts go.
            soon, sense = counts("soon"), counts("sense")
            edges = [0.0] + [_axis_x(edge) for _, edge in SOON_EDGES] + [100.0]
            widget["strip"]["bands"] = [
                {"value": band, "label": SOON_LABELS[band], "left": edges[i], "width": round(edges[i + 1] - edges[i], 2), "n": soon.get(band, 0)}
                for i, band in enumerate(("seconds", "minutes", "hours", "days", "weeks"))
            ]
            widget["strip"]["unstated"] = {"value": "none", "label": SOON_LABELS["none"], "n": soon.get("none", 0)}
            for lane in widget["strip"]["rows"]:
                lane["n"] = sense.get(lane["sense"], 0)
            widget["charts"] = [chart for chart in charts if chart["key"] not in ("soon", "sense")]
        base = f"{len(rows):,} benefits"

        if slug in MODE_MAPS:
            used = counts("country")
            made = counts("made") if "made" in MODE_MAPS[slug] else {}
            measures = [
                {
                    "key": "country",
                    "label": "Where the system was used",
                    "breaks": nice_breaks(max(used.values(), default=1)),
                }
            ]
            if made:
                measures.append(
                    {
                        "key": "made",
                        "label": "Where its maker is based",
                        "breaks": nice_breaks(max((n for v, n in made.items() if v != "Unstated"), default=1)),
                    }
                )
            if made:
                # Cross-border: the countries of use, counted only where the maker is based elsewhere.
                abroad = pair_counts("country", "origin")
                measures.append(
                    {
                        "key": "abroad",
                        "label": "Where a system from abroad was used",
                        "breaks": nice_breaks(max((n for (c, o), n in abroad.items() if o == "abroad"), default=1)),
                    }
                )
            for m in measures:
                m["labels"] = break_labels(m["breaks"])
            widget["map"] = {"measures": measures, "keys": MODE_MAPS[slug]}
            if atlas:
                # One mark per benefit, at its place or its country's centre, shaded by its strongest support.
                points = []
                seen: dict[tuple[float, float], int] = {}
                for row in rows:
                    record_id = row[at["id"]]
                    point = atlas.get(record_id)
                    if not point:
                        continue
                    x, y = point["x"], point["y"]
                    k = seen.get((x, y), 0)
                    seen[(x, y)] = k + 1
                    if k:
                        import math
                        ring, slot = (k - 1) // 8 + 1, (k - 1) % 8
                        angle = slot * math.pi / 4 + ring * 0.4
                        x += math.cos(angle) * 5 * ring
                        y += math.sin(angle) * 5 * ring
                    points.append({"id": record_id, "x": round(x, 1), "y": round(y, 1), "side": row[at["evidence"]] or "claimed", "place": point["place"], "title": row[at["headline"]]})
                widget["marks"] = {
                    "points": points,
                    "sides": [{"key": k, "label": GRADE_WORDS[k], "n": sum(1 for p in points if p["side"] == k)} for k in ("found", "studied", "reported", "claimed")],
                    "unplaced": len(rows) - len(points),
                }
            # The ranked table under the map: one row per country of use or of a maker.
            independent = pair_counts("country", "independent")
            origin = pair_counts("country", "origin")
            names = sorted(
                {v for v in list(used) + [v for v in made if v != "Unstated"]},
                key=lambda v: (v == "Unstated", -used.get(v, 0), -made.get(v, 0), v),
            )
            table_rows = [
                {
                    "country": v,
                    "label": "Country not stated" if v == "Unstated" else v,
                    "n": used.get(v, 0),
                    "independent": independent.get((v, "yes"), 0),
                    "home": origin.get((v, "home"), 0),
                    "abroad": origin.get((v, "abroad"), 0),
                    "made": made.get(v, 0),
                }
                for v in names
            ]
            widget["table"] = {
                "base": base,
                "rows": table_rows,
                "made": bool(made),
                "fold": 20 if len(table_rows) > 24 else 0,
            }
            if made:
                routes = pair_counts("made", "country")
                ranked_routes = sorted(
                    ((a, b, n) for (a, b), n in routes.items() if "Unstated" not in (a, b) and a != b),
                    key=lambda t: (-t[2], t[0], t[1]),
                )
                top = max([n for _, _, n in ranked_routes] or [1])
                widget["routes"] = {
                    "base": f"{len(ranked_routes):,} routes among {len(rows):,} benefits",
                    "rows": [
                        {"from": a, "to": b, "n": n, "share": round(n / top, 3)}
                        for a, b, n in ranked_routes
                    ],
                    "fold": 20 if len(ranked_routes) > 24 else 0,
                }

        def grid(row_key, col_key, row_values, col_values, title, base_text, row_head, span, caption="", gap=False):
            """A grid of two facets: rows and columns press to filter, cells press both."""
            cells = pair_counts(row_key, col_key)
            row_counts = counts(row_key)
            rows_out = [
                {"value": v, "label": label, "n": row_counts.get(v, 0), "cells": [cells.get((v, c), 0) for c, _, _ in col_values]}
                for v, label in row_values
                if row_counts.get(v)
            ]
            return {
                "title": title,
                "base": base_text,
                "row_key": row_key,
                "col_key": col_key,
                "row_head": row_head,
                "span": span,
                "cols": [{"value": c, "label": label, "short": short} for c, label, short in col_values],
                "rows": rows_out,
                "col_totals": [sum(r["cells"][i] for r in rows_out) for i in range(len(col_values))],
                "caption": caption,
                "gap": gap,
            }

        depth_cols = [("1", "1", "1"), ("2", "2", "2"), ("3", "3", "3"), ("4", "4", "4"), ("5", "5", "5"), ("n/a", "Not rated", "Not rated")]
        if slug == "obelus":
            grades = [(v, GRADE_WORDS.get(v, v)) for v in order.get("evidence", [])]
            widget.setdefault("grids", []).append(grid("evidence", "depth", grades, depth_cols, "Benefits by the strongest support and the depth of the benefit", base, "Strongest support", "Depth of the benefit", gap=True))
        if slug == "nilometer":
            sectors = counts("sector")
            bands = [f"nilometer:{band}" for band in reversed(NILOMETER_BANDS) if counts("lens").get(f"nilometer:{band}")]
            widget.setdefault("grids", []).append(grid(
                "sector", "lens",
                [(v, v) for v in sorted(sectors, key=lambda v: (v == "Other", -sectors[v], v))],
                [(b, b.split(":", 1)[1], b.split(":", 1)[1].split(" to ")[0]) for b in bands],
                "Benefits by sector and magnitude", base, "Sector", "Magnitude, from the top band down",
                "Each column is a band of magnitude on SCSP\u2019s scale.",
            ))
        if slug == "adyt":
            sectors = counts("sector")
            widget.setdefault("grids", []).append(grid(
                "sector", "comparison",
                [(v, v) for v in sorted(sectors, key=lambda v: (v == "Other", -sectors[v], v))],
                [(v, label, label.replace(" comparison", "").replace("No documented", "None documented")) for v, label in ADYT_COMPARISONS.items()],
                "Benefits by sector and how the comparison was made", base, "Sector", "Comparison",
            ))
        if slug == "talea":
            widget.setdefault("grids", []).append(grid(
                "lens", "tries",
                [(f"talea:{o}", o) for o in TALEA_OUTCOMES],
                [("one", "One other setting", "One"), ("two", "Two", "Two"), ("three", "Three", "Three"), ("four", "Four or more", "Four or more")],
                "Benefits by whether they happened again and how many other settings they were tried in", base, "Tried again", "Other settings it was tried in",
                "A benefit counts as having happened again when any repeat recurred. Its page lists each repeat.",
            ))

        if slug == "policymakers":
            sectors = counts("sector")
            ranked = sorted(sectors, key=lambda v: (v == "Other", -sectors[v], v))
            cells = pair_counts("sector", "depth")
            cols = [("1", "1"), ("2", "2"), ("3", "3"), ("4", "4"), ("5", "5"), ("n/a", "Not rated")]
            widget.setdefault("grids", []).append({
                "title": "Benefits by sector and depth of the benefit",
                "base": base,
                "row_key": "sector",
                "col_key": "depth",
                "row_head": "Sector",
                "span": "Depth of the benefit",
                "cols": [{"value": v, "label": label, "short": label} for v, label in cols],
                "rows": [
                    {"value": v, "label": v, "n": sectors[v], "cells": [cells.get((v, c), 0) for c, _ in cols]}
                    for v in ranked
                ],
                "col_totals": [sum(cells.get((v, c), 0) for v in ranked) for c, _ in cols],
                "caption": "",
                "gap": True,
            })

        if slug == "annalist":
            later = counts("later")
            outcomes = ["persisted", "scaled", "challenged", "litigated", "reversed", "withdrawn", "declined", "undelivered"]
            cells = pair_counts("later", "since")
            since = [
                ("same", "Same year or earlier", "Same year"),
                ("1", "A year later", "1 year"),
                ("2", "Two years later", "2 years"),
                ("3to5", "Three to five years later", "3 to 5"),
                ("over5", "More than five years later", "Over 5"),
                ("none", "No later date", "No date"),
            ]
            known = sum(later.get(o, 0) for o in outcomes)
            # Time is drawn as length: each span of years is a line of its own length, the same five
            # lengths under every outcome, and a line is as heavy as the benefits that it counts.
            lengths = {"same": 8, "1": 26, "2": 44, "3to5": 70, "over5": 100}
            key_words = {"same": "Same year or earlier", "1": "A year later", "2": "Two years later", "3to5": "Three to five years", "over5": "Over five years"}
            totals = counts("since")
            heaviest = max([cells.get((o, c), 0) for o in outcomes for c in lengths] or [1]) or 1
            widget["spans"] = {
                "title": "What happened later, by the years between the first report and the latest",
                "base": f"{known:,} benefits with a known later outcome",
                "key": [{"value": v, "label": key_words[v], "len": lengths[v], "n": totals.get(v, 0)} for v, _, _ in since if v in lengths],
                "undated": {"value": "none", "label": "No later date", "n": totals.get("none", 0)},
                "rows": [
                    {
                        "value": o,
                        "label": labels.get("later", {}).get(o, o),
                        "n": later.get(o, 0),
                        "lines": [{"since": c, "len": lengths[c], "n": cells.get((o, c), 0), "share": round(cells.get((o, c), 0) / heaviest, 3)} for c in lengths],
                        "undated": cells.get((o, "none"), 0),
                    }
                    for o in outcomes
                    if later.get(o)
                ],
                "caption": "Each line is a span of years from the first report to the latest report found, and a longer line is a longer span. A line is as heavy as the number of benefits on it. The date on each benefit below is that latest report.",
            }
            widget["charts"] = [chart for chart in charts if chart["key"] != "later"]

        if slug == "policymakers":
            widget.setdefault("grids", []).append(grid(
                "year", "evidence",
                [(v, label) for v, label in (("le2019", "2019 or earlier"), ("2020", "2020 to 2021"), ("2022", "2022 to 2023"), ("2024", "2024"), ("2025", "2025"), ("2026", "2026"))],
                [(v, GRADE_WORDS[v], GRADE_WORDS[v].split(" ")[0] if v == "found" else GRADE_WORDS[v].split(" ")[-1].capitalize()) for v in ("claimed", "reported", "studied", "found")],
                "Strongest support by year of the benefit", base, "Year of the benefit", "Strongest support",
                "The year is the benefit\u2019s, not that of its entry here.",
            ))
        if slug == "querist":
            widget.setdefault("grids", []).append(grid(
                "party", "evidence",
                [("makers", "The makers\u2019 claim"), ("deployer", "The deployer\u2019s account"), ("evaluator", "The evaluator\u2019s account"), ("beneficiary", "The beneficiary\u2019s account"), ("none", "No source by the parties")],
                [(v, GRADE_WORDS[v], GRADE_WORDS[v].split(" ")[0] if v == "found" else GRADE_WORDS[v].split(" ")[-1].capitalize()) for v in ("found", "studied", "reported", "claimed")],
                "Who made the claim, by the strongest support for it", base, "Source by the parties", "Strongest support",
                "A benefit with sources by two parties counts once in each row.",
            ))
        if slug == "obelus":
            widget.setdefault("grids", []).append(grid(
                "evidence", "age",
                [(v, GRADE_WORDS.get(v, v)) for v in order.get("evidence", [])],
                [("under1", "Under a year", "Under 1"), ("1to2", "One to two years", "1 to 2"), ("2to5", "Two to five years", "2 to 5"), ("5to10", "Five to ten years", "5 to 10"), ("over10", "Ten years or more", "10 or more")],
                "Years since the latest report found, by the strongest support", base, "Strongest support", "Years since the latest report",
                "Years run from the latest dated source, follow-up or attempt on each benefit to the day of this edition.",
            ))
        if slug == "amicus":
            widget.setdefault("grids", []).append(grid(
                "claim", "stage",
                [(v, labels.get("claim", {}).get(v, v)) for v in order.get("claim", [])],
                [(v, labels.get("stage", {}).get(v, v), labels.get("stage", {}).get(v, v)) for v in order.get("stage", [])],
                "Who supports the benefit, by the stage of use", base, "Who supports the benefit", "Stage of use",
            ))
            # The sheet is a pleading, so the grid is its docket: numbered entries, typed counts.
            widget["grids"][-1]["docket"] = True
            widget["grids"][-1]["title"] = "Docket: who supports the benefit, by the stage of use"
        if slug == "viator":
            widget.setdefault("grids", []).append(grid(
                "madeRegion", "region",
                [(v, labels.get("madeRegion", {}).get(v, v)) for v in order.get("madeRegion", [])],
                [(v, labels.get("region", {}).get(v, v), REGION_SHORT.get(v, labels.get("region", {}).get(v, v))) for v in order.get("region", [])],
                "Where systems went: the region of the maker by the region of use", base, "Region of the maker", "Region where the system was used",
                "A benefit used in several regions counts once in each.",
            ))
        def grid_mixed(row_specs, col_values, title, base_text, row_head, span, caption="", gap=False, single=False):
            """A grid whose rows pair different keys: each row names its own key for its cells.
            With single, a cell presses one facet (the row's key at the column's value)."""
            rows_out = []
            for row_key, row_value, label, cell_key in row_specs:
                if single:
                    cell_counts = counts(cell_key)
                    cells = [cell_counts.get(c, 0) for c, _, _ in col_values]
                    n = sum(cells)
                else:
                    pairs = pair_counts(row_key, cell_key)
                    cells = [pairs.get((row_value, c), 0) for c, _, _ in col_values]
                    n = counts(row_key).get(row_value, 0)
                if n:
                    rows_out.append({"key": row_key, "value": row_value, "label": label, "n": n, "cells": cells, "cell_key": cell_key})
            return {
                "title": title,
                "base": base_text,
                "row_key": row_specs[0][0] if row_specs else "",
                "col_key": "",
                "mixed": True,
                "single": single,
                "row_head": row_head,
                "span": span,
                "cols": [{"value": c, "label": label, "short": short} for c, label, short in col_values],
                "rows": rows_out,
                "col_totals": [sum(r["cells"][i] for r in rows_out) for i in range(len(col_values))],
                "caption": caption,
                "gap": gap,
            }

        grade_cols = [(v, GRADE_WORDS[v], GRADE_WORDS[v].split(" ")[0] if v == "found" else GRADE_WORDS[v].split(" ")[-1].capitalize()) for v in ("found", "studied", "reported", "claimed")]
        if slug == "portio":
            widget.setdefault("grids", []).append(grid_mixed(
                [("group", g, GROUP_LABELS[g], DEPTH_KEYS[g]) for g in ("personal", "organizational", "societal")],
                depth_cols,
                "Whom the benefit reached, by the depth of the gain for each", base, "Beneficiary", "Depth of the gain for that beneficiary",
                "Each mark stands for 10 benefits: a circle for a person, a square for an organization, a triangle for society. A benefit that reached two kinds of beneficiary counts once in each row. Not rated means that the sources give no depth for that kind.",
                gap=True,
            ))
            # This grid is drawn in figures, as the rows of reach above it are.
            widget["grids"][-1]["figures"] = True
        if slug == "arbiter":
            # Three signature blocks: signed by a person, stamped by the system, blank where no
            # source says. Under each, the four kinds of support attest it. Then one line for
            # each sector, split by the same three.
            says = counts("say")
            by_grade = pair_counts("say", "evidence")
            sectors = counts("sector")
            by_sector = pair_counts("sector", "say")
            total = sum(says.values()) or 1
            widget["signatures"] = {
                "title": "Who had the final say",
                "base": base,
                "blocks": [
                    {
                        "value": v,
                        "label": SAY_LABELS[v],
                        "n": says.get(v, 0),
                        "share": round(says.get(v, 0) / total, 4),
                        "lines": [{"value": g, "label": label, "n": by_grade.get((v, g), 0)} for g, label, _ in grade_cols],
                    }
                    for v in SAY_ORDER
                ],
                "sectors": [
                    {
                        "value": name,
                        "n": sectors[name],
                        "parts": [{"value": v, "label": SAY_LABELS[v], "n": by_sector.get((name, v), 0), "share": round(by_sector.get((name, v), 0) / sectors[name], 4)} for v in SAY_ORDER],
                    }
                    for name in sorted(sectors, key=lambda v: (v == "Other", -sectors[v], v))
                ],
                "caption": "A person decided means that someone checked the system’s output or chose the action before it took effect. The system acted means that the system took the action first. Press a block, a line under it or a stretch of a sector’s line to list its benefits.",
            }
        if slug == "emptor":
            widget.setdefault("grids", []).append(grid(
                "stage", "evidence",
                [(v, labels.get("stage", {}).get(v, v)) for v in order.get("stage", [])],
                grade_cols,
                "Benefits by the stage of use and the strongest support", base, "Stage of use", "Strongest support",
                "Press a cell to read, for one stage, the benefits with that support. Each benefit below says what must hold for it to happen again.",
            ))
        if slug == "nilometer":
            band_cols = [(str(b), f"Band {b}", str(b)) for b in range(1, 6)]
            widget.setdefault("grids", []).append(grid_mixed(
                [(key, key, label, key) for key, label in INPUT_KEYS],
                band_cols,
                "The inputs of the magnitude, by band", base, "Input", "Band, from 1 to 5",
                "Each input is a band from 1 to 5 that rests on a quoted fact, as the Guide defines them. Press a cell to list the benefits in that band.",
                single=True,
            ))
        if slug == "faber" and makers:
            table_rows = []
            found_by = pair_counts("developer", "evidence")
            countries_by = pair_counts("developer", "country")
            named = counts("developer")
            for name in sorted(named, key=lambda v: (-named[v], v)):
                if name == "Unstated" or name in makers.get("placeholders", ()):
                    continue
                table_rows.append({
                    "maker": name,
                    "n": named[name],
                    "found": found_by.get((name, "found"), 0),
                    "countries": len({c for (m, c) in countries_by if m == name and c != "Unstated"}),
                    "systems": makers.get("systems", {}).get(name, ""),
                })
            unnamed_values = list(makers.get("placeholders", ())) + ["Unstated"]
            unnamed = sum(named.get(v, 0) for v in unnamed_values)
            # The long tail of makers with one benefit each stays in the Developer filter.
            singles = [r for r in table_rows if r["n"] < 2]
            table_rows = [r for r in table_rows if r["n"] >= 2]
            widget["makers"] = {
                "base": base,
                "rows": table_rows,
                "singles": len(singles),
                "unnamed": unnamed,
                "unnamed_found": sum(found_by.get((v, "found"), 0) for v in unnamed_values),
                "fold": 20 if len(table_rows) > 24 else 0,
            }
        if slug == "amicus":
            points = []
            unplaced = 0
            seen: dict[tuple[float, float], int] = {}
            for row in rows:
                record_id = row[at["id"]]
                place = AMICUS_PLACES.get(record_id)
                if not place:
                    unplaced += 1
                    continue
                x = (place["lon"] + 180) * 960 / 360
                y = (84.0 - place["lat"]) * 440 / 142.1
                # Benefits at one place take their turn around it, so that each mark can be pressed.
                k = seen.get((x, y), 0)
                seen[(x, y)] = k + 1
                if k:
                    import math
                    ring, slot = (k - 1) // 6 + 1, (k - 1) % 6
                    angle = slot * math.pi / 3 + ring * 0.5
                    x += math.cos(angle) * 7 * ring
                    y += math.sin(angle) * 7 * ring
                points.append({
                    "id": record_id,
                    "x": round(x, 1),
                    "y": round(y, 1),
                    "side": side_key(record_id),
                    "place": place["place"],
                    "level": place["level"],
                    "title": row[at["headline"]],
                })
            widget["pins"] = {
                "points": points,
                "sides": [{"key": k, "label": SIDE_LABELS[k], "n": sum(1 for p in points if p["side"] == k)} for k in SIDE_ORDER],
                "unplaced": unplaced,
                "base": base,
            }
        if slug == "norma":
            kinds = counts("kind")
            widget.setdefault("grids", []).append(grid(
                "kind", "evidence",
                [(v, labels.get("kind", {}).get(v, v)) for v in order.get("kind", []) if kinds.get(v)],
                grade_cols,
                "Kind of benefit, by the strongest support", base, "Kind", "Strongest support",
                "The kinds are the Guide’s. Each benefit carries one.",
            ))
        if slug == "annalist":
            years = [("le2019", "2019 or earlier", "to 2019"), ("2020", "2020 to 2021", "2020–21"), ("2022", "2022 to 2023", "2022–23"), ("2024", "2024", "2024"), ("2025", "2025", "2025"), ("2026", "2026", "2026")]
            cells = pair_counts("later", "year")
            # Only the outcomes that some benefit has, in the page's words.
            outcomes = [o for o in ("persisted", "scaled", "challenged", "litigated", "reversed", "withdrawn", "declined", "undelivered") if any(cells.get((o, y[0])) for y in years)]
            later_words = {o: labels.get("later", {}).get(o) or LATER_WORDS.get(o, o) for o in outcomes}
            widget["stack"] = {
                "title": "What happened later, by the year of the benefit",
                "base": base,
                "kind": "column",
                "cols": [{"value": y, "label": label, "short": short, "segments": [{"pair": f"later:{o}|year:{y}", "label": later_words[o], "value": o, "n": cells.get((o, y), 0)} for o in outcomes]} for y, label, short in years],
                "legend": [{"value": o, "label": later_words[o]} for o in outcomes],
                "caption": "Each column is a year. Its height is the number of benefits from that year with a known later outcome, and each band is one outcome.",
            }
        if slug == "portio":
            reach = counts("reach")
            unit = 10
            iso_rows = []
            for v in order.get("reach", []):
                if v == "none" or not reach.get(v):
                    continue
                n = reach[v]
                iso_rows.append({"value": v, "label": labels.get("reach", {}).get(v, v), "n": n, "full": n // unit, "half": 1 if (n % unit) >= unit / 2 else 0})
            widget["isotype"] = {
                "title": "Reach, as rows of figures",
                "base": base,
                "unit": unit,
                "rows": iso_rows,
                "caption": f"Each figure stands for {unit} benefits, half a figure for {unit // 2}. Figures are repeated, never enlarged, so a row can be counted. The rows are the Guide’s bands of reach. Press a row to list its benefits.",
            }
        if slug == "limes":
            routes = pair_counts("made", "country")
            ranked_routes = sorted(
                ((a, b, n) for (a, b), n in routes.items() if "Unstated" not in (a, b) and a != b),
                key=lambda t: (-t[2], t[0], t[1]),
            )
            top = max([n for _, _, n in ranked_routes] or [1])
            widget["routes"] = {
                "shown": True,
                "base": f"{len(ranked_routes):,} routes among {len(rows):,} benefits",
                "rows": [{"from": a, "to": b, "n": n, "share": round(n / top, 3)} for a, b, n in ranked_routes],
                "fold": 20 if len(ranked_routes) > 24 else 0,
            }
            # The picture: the makers' countries stand on the left of a frontier and the countries of
            # use on its right, and each route that carries three benefits or more is one line across it.
            crossing = [(a, b, n) for a, b, n in ranked_routes if n >= 3]
            if crossing:
                made_n, used_n = counts("made"), counts("country")
                from_names = sorted({a for a, _, _ in crossing}, key=lambda c: (-made_n.get(c, 0), c))
                to_names = sorted({b for _, b, _ in crossing}, key=lambda c: (-used_n.get(c, 0), c))
                step, head = 24, 34
                tall = max(len(from_names), len(to_names))

                def lane(names: list[str]) -> dict[str, float]:
                    first = head + (tall - len(names)) * step / 2 + step / 2
                    return {name: round(first + i * step, 1) for i, name in enumerate(names)}

                y_made, y_used = lane(from_names), lane(to_names)
                widget["frontier"] = {
                    "title": "Routes across the frontier",
                    "base": f"{len(crossing)} routes with three benefits or more, among {len(ranked_routes):,}",
                    "width": 760,
                    "height": head + tall * step + 10,
                    "makers": [{"value": c, "y": y_made[c], "n": made_n.get(c, 0)} for c in from_names],
                    "users": [{"value": c, "y": y_used[c], "n": used_n.get(c, 0)} for c in to_names],
                    # The lightest routes are drawn first, so that the heaviest lie on top.
                    "routes": [
                        {"from": a, "to": b, "n": n, "y1": y_made[a], "y2": y_used[b], "w": round(0.9 + 4.6 * (n / top) ** 0.7, 2)}
                        for a, b, n in reversed(crossing)
                    ],
                }
        if slug == "lydius":
            sure = counts("certainty")
            widget["proportion"] = {
                "title": "Certainty, as shares of the benefits listed",
                "base": base,
                "kind": "bar",
                "segments": [{"key": "certainty", "value": v, "label": CERTAINTY_LABELS[v], "n": sure.get(v, 0)} for v in CERTAINTY_ORDER],
            }
            designs = counts("design")
            widget.setdefault("grids", []).append(grid(
                "design", "certainty",
                [(v, labels.get("design", {}).get(v, v)) for v in order.get("design", []) if designs.get(v)],
                [(v, CERTAINTY_LABELS[v], CERTAINTY_LABELS[v]) for v in CERTAINTY_ORDER if sure.get(v)],
                "How the benefit was tested, by the certainty that allows", base, "Test", "Certainty",
                "Certainty follows GRADE’s four levels. A randomized trial starts high; a benefit only tested, or without a comparison, starts lower.",
            ))
        if slug == "tabella":
            dated = counts("week")
            bill_rows = [{"week": w, "label": week_label(w), "n": dated[w]} for w in sorted(dated, reverse=True) if w != "none"]
            widget["bills"] = {
                "title": "The weekly bill",
                "base": base,
                "rows": bill_rows,
                "total": sum(r["n"] for r in bill_rows),
                "fold": 13 if len(bill_rows) > 17 else 0,
            }
            # The calendar: the last half year as weeks of seven days, each benefit a dot on the day
            # that its sources give, the newest week first.
            import datetime as _dt

            today = _dt.date.today()
            first_monday = today - _dt.timedelta(days=today.weekday())
            per_day: dict[str, list[str]] = {}
            for row in rows:
                day_key = str(row[at["date"]] or "")[:10]
                if len(day_key) == 10:
                    per_day.setdefault(day_key, []).append(str(row[at["headline"]] or row[at["id"]]))
            weeks = []
            for back in range(HALF_YEAR_DAYS // 7 + 1):
                monday = first_monday - _dt.timedelta(weeks=back)
                days = []
                for offset in range(7):
                    day = monday + _dt.timedelta(days=offset)
                    titles = per_day.get(day.isoformat(), [])
                    days.append({
                        "date": day.isoformat(),
                        "num": day.day,
                        "month": day.strftime("%b") if day.day == 1 or (back == 0 and offset == 0) else "",
                        "n": len(titles),
                        "today": day == today,
                        "titles": "; ".join(titles)[:400],
                    })
                weeks.append({
                    "week": monday.isoformat(),
                    "label": week_label(monday.isoformat()),
                    "days": days,
                    "n": sum(d["n"] for d in days),
                })
            # A month's name stands once, beside the first of its weeks on the sheet.
            seen_month = ""
            for week in weeks:
                monday = _dt.date.fromisoformat(week["week"])
                name = monday.strftime("%B %Y")
                week["month"] = name if name != seen_month else ""
                week["month_short"] = monday.strftime("%b %Y") if week["month"] else ""
                seen_month = name
            for i, week in enumerate(weeks):
                week["month_weeks"] = next((j - i for j in range(i + 1, len(weeks)) if weeks[j]["month"]), len(weeks) - i) if week["month"] else 0
            widget["calendar"] = {
                "title": "The calendar of the last half year",
                "base": base,
                "days": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                "weeks": weeks,
                "total": sum(w["n"] for w in weeks),
            }
            # The calendar is the whole head of this sheet: the list of weeks goes.
            widget["charts"] = [chart for chart in charts if chart["key"] != "week"]
        if slug == "propositum" and tally:
            top = max([n for _, n in tally] or [1])
            widget["tally"] = {
                "title": "The words of purpose, ranked by the systems built for them",
                "base": base,
                "words": [{"word": w, "n": n, "share": round(n / top, 3)} for w, n in tally],
            }
        if slug == "nilometer":
            bands = [f"nilometer:{band}" for band in reversed(NILOMETER_BANDS)]
            lens = counts("lens")
            widget["proportion"] = {
                "title": "The column: benefits by band of magnitude, from the top band down",
                "base": base,
                "kind": "column",
                "segments": [{"key": "lens", "value": b, "label": b.split(":", 1)[1], "n": lens.get(b, 0)} for b in bands],
            }
        if slug == "ager":
            lens = counts("lens")
            aspect = 40.0
            ranked_fields = sorted(((value, n) for value, n in lens.items() if n), key=lambda item: (-item[1], item[0]))
            total = sum(n for _, n in ranked_fields) or 1
            laid = _squarify([(value, n * 100.0 * aspect / total) for value, n in ranked_fields], 0.0, 0.0, 100.0, aspect)
            plots = []
            for index, (value, x, y, w, h) in enumerate(laid):
                plots.append({
                    "value": value, "label": value.split(":", 1)[1], "n": lens[value], "style": index % 4,
                    "x": round(x, 3), "y": round(y * 100 / aspect, 3), "w": round(w, 3), "h": round(h * 100 / aspect, 3),
                    "small": w < 9 or h * 100 / aspect < 22,
                })
            widget["plots"] = {
                "title": "The fields, seen from the air",
                "base": base,
                "aspect": aspect,
                "plots": plots,
                "caption": "Each plot is one field of work, and its area follows the number of benefits in it. Press a plot to list its benefits.",
            }
        if slug == "census":
            # The four groups as a staircase from the poorest to the richest, with the people who
            # live in each, so that a step can be read against its population.
            lens = counts("lens")
            people = INCOME.get("population") or {}
            ladder = []
            for group in INCOME_ORDER:
                n = lens.get(f"census:{group}", 0)
                living = (people.get(group) or {}).get("people") or 0
                ladder.append({
                    "key": "lens", "value": f"census:{group}", "label": group, "n": n,
                    "people": f"{living / 1e9:.2f} billion" if living else "",
                    "rate": f"{n / (living / 1e8):.1f}" if living else "",
                })
            widget["steps"] = {
                "title": "The four income groups, as a staircase",
                "base": base,
                "steps": ladder,
                "rates": [{"label": step["label"], "people": step["people"], "rate": step["rate"]} for step in ladder],
                "caption": "Each step is one of the World Bank’s four income groups, from low to high. Its height is the number of benefits used in countries of that group. A benefit used in countries of two groups stands on both steps.",
            }
            widget["charts"] = [chart for chart in charts if chart["key"] != "lens"]
        if slug == "populus":
            lens = counts("lens")
            unit = 10
            folk_rows = []
            for name in PEOPLE_ORDER:
                value = f"populus:{PEOPLE_LABELS[name]}"
                n = lens.get(value, 0)
                if n:
                    folk_rows.append({"key": "lens", "value": value, "label": PEOPLE_LABELS[name], "n": n, "full": n // unit, "half": 0, "part": n % unit})
            folk_rows.sort(key=lambda row: -row["n"])
            widget["isotype"] = {
                "title": "The people, as rows of figures",
                "base": base,
                "unit": unit,
                "rows": folk_rows,
                "caption": f"Each figure stands for {unit} benefits, and the last figure of a row is cut to the benefits left over. A benefit that helped two groups stands in both rows. Press a row to list its benefits.",
            }
            widget["charts"] = [chart for chart in charts if chart["key"] != "lens"]
        if slug == "scopus":
            lens = counts("lens")
            widget["goals"] = {
                "title": "The seventeen goals",
                "base": base,
                "tiles": [{"value": f"scopus:{goal_label(n)}", "n": lens.get(f"scopus:{goal_label(n)}", 0), "number": n, "name": GOAL_NAMES[n], "color": GOAL_COLORS[n]} for n in GOAL_NAMES],
                "caption": "Each tile is one Sustainable Development Goal in the color that the United Nations gives it, with the number of benefits whose stated result serves it. A source names the goal for a few benefits. For the others the reading is the editor’s. Press a tile to list its benefits.",
            }
            widget["charts"] = [chart for chart in charts if chart["key"] != "lens"]
        if slug == "emptor":
            widget["steps"] = {
                "title": "The stages of use, as a staircase",
                "base": base,
                "steps": [{"key": "stage", "value": v, "label": labels.get("stage", {}).get(v, v), "n": counts("stage").get(v, 0)} for v in order.get("stage", []) if v != "not established"],
                "caption": "Each step is one stage of use, from a proposal to retirement. Its height is the number of benefits at that stage.",
            }
        if slug == "fructus" and ledger:
            widget["ledger"] = {"title": "The ledger", "base": base, "rows": ledger, "fold": 20 if len(ledger) > 24 else 0}
            # The currencies stand on an exchange board: code, name, benefits, units to the dollar.
            lens = counts("lens")
            codes = {words: code for code, words in CURRENCY_WORDS.items()}
            board = []
            for value in sorted(lens, key=lambda v: (v.endswith(":Another currency"), -lens[v], v)):
                words = value.split(":", 1)[1]
                code = codes.get(words, "")
                board.append({"value": value, "words": words, "code": code, "n": lens[value], "rate": (per_dollar or {}).get(code, ""), "note": f"notes/{code}.svg" if code in NOTE_IMAGES else ""})
            widget["board"] = {"title": "The board: currencies of the amounts", "base": base, "rows": board, "as_of": (per_dollar or {}).get("_label", "")}
            widget["charts"] = [chart for chart in charts if chart["key"] != "lens"]
        if slug == "adyt" and ratios:
            widget["slopes"] = change_slopes(ratios, rows, at)
            # One small fan for each sector takes the place of the gray grid.
            import math
            lo, hi = math.log(0.1), math.log(10)
            sectors = counts("sector")
            fans = []
            for name in sorted(sectors, key=lambda v: (v == "Other", -sectors[v], v)):
                ys = []
                for row in rows:
                    ratio = ratios.get(row[at["id"]])
                    if ratio is None or name not in values(row, "sector"):
                        continue
                    r = min(max(ratio, 0.1), 10)
                    ys.append(round(4 + (1 - (math.log(r) - lo) / (hi - lo)) * 64, 1))
                fans.append({"value": name, "n": sectors[name], "drawn": len(ys), "ys": sorted(ys)})
            widget["fans"] = {
                "title": "The same fan, sector by sector",
                "base": base,
                "rows": fans,
                "caption": "Each small fan draws the lines of one sector on the scale of the large one, from a tenth at the foot to ten times at the head. A sector’s count includes its benefits without a number on both sides, which have no line. Press a fan to list the sector’s benefits.",
            }
            widget["grids"] = [g for g in widget.get("grids", []) if g.get("row_key") != "sector"]
        if slug == "pharmakon":
            # A medicine's leaflet lists its side effects by how often they occur. The costs stand
            # the same way: by the share of this sheet's benefits that state each kind.
            costs = counts("cost")
            total = len(rows) or 1
            bands = [
                ("very-common", "Very common", "more than 1 in 10 of these benefits", 0.1, 2.0),
                ("common", "Common", "up to 1 in 10", 0.01, 0.1),
                ("uncommon", "Uncommon", "up to 1 in 100", 0.001, 0.01),
                ("rare", "Rare", "up to 1 in 1,000", -1.0, 0.001),
            ]
            groups = []
            for key, label, words, low, high in bands:
                items = [
                    {"value": v, "label": COST_LABELS.get(v, v), "n": n, "one_in": max(1, round(total / n))}
                    for v, n in sorted(costs.items(), key=lambda kv: (kv[0] == "other", -kv[1], kv[0]))
                    if v != "none" and n and low < n / total <= high
                ]
                if items:
                    groups.append({"key": key, "label": label, "words": words, "items": items})
            widget["leaflet"] = {
                "title": "What the benefits cost, as a leaflet lists side effects",
                "base": base,
                "groups": groups,
                "caption": "Each kind of cost is counted once for each benefit whose sources state it, and a benefit can state several. Press a kind to list its benefits.",
            }
            widget["charts"] = [chart for chart in charts if chart["key"] != "cost"]
        if slug == "querist":
            # Two columns: who made the claim, in red on the left, and the strongest support that
            # stands beside it, in black on the right, with a blank where none exists.
            parties = counts("party")
            beside = pair_counts("party", "evidence")
            names = [("makers", "The makers\u2019 claim"), ("deployer", "The deployer\u2019s account"), ("evaluator", "The evaluator\u2019s account"), ("beneficiary", "The beneficiary\u2019s account"), ("none", "No source by the parties")]
            top = max([parties.get(v, 0) for v, _ in names] or [1]) or 1
            widget["facing"] = {
                "title": "Who made the claim, and what stands beside it",
                "base": base,
                "rows": [
                    {
                        "value": v,
                        "label": label,
                        "n": parties.get(v, 0),
                        "share": round(parties.get(v, 0) / top, 3),
                        "sides": [{"value": g, "label": GRADE_WORDS[g], "n": beside.get((v, g), 0)} for g in ("found", "studied", "reported", "claimed")],
                    }
                    for v, label in names
                    if parties.get(v)
                ],
                "caption": "The left column counts the benefits with a source by each party. The right column splits them by the strongest support beside the claim: found, studied or reported, and blank where only the parties support it. A benefit with sources by two parties counts once in each row. Press a bar or a stretch to list its benefits.",
            }
            widget["grids"] = [g for g in widget.get("grids", []) if g.get("row_key") != "party"]
        if slug == "obelus":
            gaps = counts("gap")
            widget["band"] = {
                "title": "Each benefit is one column, with a hole for each fact that its sources leave out",
                "base": base,
                "rows": [{"value": key, "label": label, "n": gaps.get(key, 0)} for key, label in GAP_LABELS.items()],
                "caption": "The columns stand in the order of the list. A filled square is a fact that the sources give, and a hole is one that they leave out. Press a line\u2019s name to list the benefits with that hole.",
            }
            widget["charts"] = [chart for chart in charts if chart["key"] != "gap"]
        if slug == "glossa":
            import math
            tongues = counts("language")
            ranked = sorted(((v, n) for v, n in tongues.items() if v != "none"), key=lambda kv: (kv[0] == "other", -kv[1], kv[0]))
            top = max([n for _, n in ranked] or [1])
            widget["tongues"] = {
                "title": "The languages of the sources, each in its own script",
                "base": base,
                "rows": [
                    {"value": v, "native": NATIVE_NAMES.get(v, ""), "label": labels.get("language", {}).get(v, LANGUAGE_NAMES.get(v, v)), "n": n, "size": round(15 + 37 * math.sqrt(n / top))}
                    for v, n in ranked
                ],
                "caption": "Each name is sized by the number of benefits with a quotation in that language. Press a name to list them.",
            }
            widget["charts"] = [chart for chart in charts if chart["key"] != "language"]
        if slug == "lydius":
            # One sieve for each level of certainty in use, each finer than the one above. A benefit stays in the sieve of its
            # certainty, and the rest pass on to the next.
            sure = counts("certainty")
            total = len(rows) or 1
            passing = total
            sieves = []
            for level, stays_label in (("none", "Awaiting a design"), ("not rated", "Not rated"), ("very low", "Very low"), ("low", "Low"), ("moderate", "Moderate"), ("high", "High")):
                stays = sure.get(level, 0)
                if level in ("none", "not rated") and not stays:
                    continue
                sieves.append({"value": level, "label": stays_label, "enters": passing, "n": stays, "share": round(passing / total, 4)})
                passing -= stays
            widget["sieves"] = {
                "title": {4: "Four", 5: "Five", 6: "Six"}.get(len(sieves), str(len(sieves))) + " sieves, each finer than the one above",
                "base": base,
                "rows": sieves,
                "caption": "Every benefit enters at the top. A benefit stays in the sieve of its certainty, and the rest pass on, so that each sieve is as wide as the number that reached it. Press a sieve to list the benefits that stayed in it.",
            }
            widget.pop("proportion", None)
            widget["charts"] = [chart for chart in charts if chart["key"] != "certainty"]
        if slug == "faber" and widget.get("makers"):
            # A parts catalog: each maker is a plate, with its systems as the parts beneath it.
            import re as _re
            table = widget.pop("makers")
            plates = []
            for row in table["rows"]:
                parts = [part.strip() for part in (row["systems"] or "").split(", ") if part.strip()]
                more = ""
                if parts:
                    tail = _re.match(r"^(.*) and (\d+ more)$", parts[-1])
                    if tail:
                        parts[-1], more = tail.group(1), tail.group(2)
                plates.append({"maker": row["maker"], "n": row["n"], "found": row["found"], "countries": row["countries"], "parts": parts, "more": more})
            widget["plates"] = {
                "title": "The catalog: each maker with its systems",
                "base": table["base"],
                "rows": plates,
                "fold": 12 if len(plates) > 16 else 0,
                "unnamed": table["unnamed"],
                "singles": table["singles"],
                "caption": "Each plate is a maker with two benefits or more, and up to three of its systems. Counts are of benefits in this database. Press a plate to list the maker’s benefits.",
            }
        if slug == "propositum" and concordance:
            widget["concordance"] = {
                "title": "A concordance of purposes: each word in the middle of its line",
                "base": base,
                "rows": concordance,
                "caption": "Each line is the purpose of one benefit, set around one of the commonest words in the purposes that the makers state. Press a word to list the benefits whose purpose has it, or a line to open the benefit.",
            }
            widget.pop("tally", None)
        if slug == "policymakers" and brief:
            widget["brief"] = {
                "title": "The brief: benefits that a body with authority found, deepest first",
                "base": base,
                "points": brief,
                "caption": "Each point is one benefit, with the body that found it and what became of it later, where that is known. The button above prints the benefits now listed as a brief.",
            }
        if slug == "talea":
            # Three stems, one for each outcome. Each stem carries a pair of leaves for each number
            # of further settings, as large as the count of benefits there.
            import math
            tries = [("one", "One other setting"), ("two", "Two"), ("three", "Three"), ("four", "Four or more")]
            grown = pair_counts("lens", "tries")
            lens = counts("lens")
            top = max([n for n in grown.values()] or [1])
            widget["stems"] = {
                "title": "Tried again elsewhere: one stem for each outcome",
                "base": base,
                "rows": [
                    {
                        "value": f"talea:{o}",
                        "label": o,
                        "kind": {"It happened again": "again", "It did not happen again": "not"}.get(o, "unknown"),
                        "n": lens.get(f"talea:{o}", 0),
                        "leaves": [{"value": t, "label": label, "n": grown.get((f"talea:{o}", t), 0), "size": round(10 + 26 * math.sqrt(grown.get((f"talea:{o}", t), 0) / top))} for t, label in tries],
                    }
                    for o in TALEA_OUTCOMES
                ],
                "caption": "A benefit counts as having happened again when any repeat recurred. A filled pair of leaves stands for repeats that recurred, an empty pair for repeats that did not, and a dotted pair for repeats with no known outcome. Press a pair to list its benefits.",
            }
            widget["grids"] = [g for g in widget.get("grids", []) if g.get("row_key") != "lens"]
            widget["charts"] = [chart for chart in charts if chart["key"] != "lens"]
        if slug == "remedium":
            # The harm on the left of the rule and the benefit on the right: the two ways in
            # which a benefit answers a harm face each other across the same rule.
            answered = counts("remedy")
            total = (answered.get("named", 0) + answered.get("comparable", 0)) or 1
            widget["balance"] = {
                "title": "The harm that each benefit answers",
                "base": base,
                "sides": [
                    {"value": "named", "label": "A harm that its own sources name", "n": answered.get("named", 0), "share": round(answered.get("named", 0) / total, 4)},
                    {"value": "comparable", "label": "A comparable harm", "n": answered.get("comparable", 0), "share": round(answered.get("comparable", 0) / total, 4)},
                ],
            }
            widget["charts"] = [chart for chart in charts if chart["key"] != "remedy"]
        if slug == "votum" and wall:
            tablets = []
            for row in rows:
                plate = wall.get(row[at["id"]])
                if plate:
                    tablets.append({"id": row[at["id"]], "place": plate["place"], "year": (row[at["date"]] or "")[:4] or str(plate.get("year") or ""), "depth": row[at["depth"]], "title": row[at["headline"]]})
            tablets.sort(key=lambda t: (t["year"], t["id"]))
            depths = counts("depth")
            widget["wall"] = {
                "title": "The wall: one tablet for each danger averted",
                "base": base,
                "tablets": tablets,
                "keys": [
                    {"value": "5", "label": "A life or a livelihood preserved", "n": depths.get("5", 0)},
                    {"value": "4", "label": "Serious harm averted", "n": depths.get("4", 0)},
                ],
                "caption": "Each tablet is one benefit, with its place and its year, in the order of the years. A double line marks a life or a livelihood preserved. Press a tablet to open the benefit.",
            }
            widget["charts"] = [chart for chart in charts if chart["key"] != "depth"]
        if slug == "nilometer" and sizes and "impact" in at:
            # Three measuring columns on one scale from 0 to 1: impact times likelihood gives the
            # magnitude. Impact and likelihood stand for every benefit that documents them, and
            # the magnitude has one notch for each benefit that documents all six inputs.
            height, gap = 520, 10
            marks, taken = [], {}
            for row in sorted(rows, key=lambda r: -((sizes.get(r[at["id"]]) or {}).get("points") or 0)):
                points = (sizes.get(row[at["id"]]) or {}).get("points")
                if points is None:
                    continue
                y = round((1 - points / 200) * height, 1)
                k = 0
                while any(abs(y - other) < gap for other in taken.get(k, [])):
                    k += 1
                taken.setdefault(k, []).append(y)
                figure = f"{points / 200:.3f}".rstrip("0").rstrip(".")
                marks.append({"id": row[at["id"]], "y": y, "k": k, "title": row[at["headline"]], "figure": figure})
            lens = counts("lens")

            def levels(key: str, lowest: int, highest: int) -> dict:
                found = counts(key)
                top = max([n for v, n in found.items() if v != "none"] or [1])
                rows_out = [
                    {"value": str(v), "n": found.get(str(v), 0), "y": round((1 - v / highest) * height, 1), "share": round(found.get(str(v), 0) / top, 3), "figure": f"{v / highest:.2f}".rstrip("0").rstrip(".")}
                    for v in range(highest, lowest - 1, -1)
                ]
                return {"levels": rows_out, "n": sum(r["n"] for r in rows_out), "of": highest}

            widget["columns"] = {
                "title": "Impact times likelihood gives the magnitude",
                "base": base,
                "height": height,
                "ticks": [{"y": round((1 - t / 10) * height, 1), "label": f"{t / 10:.1f}"} for t in range(10, -1, -1)],
                "impact": levels("impact", 4, 20),
                "likelihood": levels("likelihood", 2, 10),
                "magnitude": {
                    "marks": marks,
                    "n": len(marks),
                    "bands": [
                        {"value": f"nilometer:{band}", "label": band, "n": lens.get(f"nilometer:{band}", 0), "y": round((1 - (i + 1) / 10) * height, 1), "h": height / 10}
                        for i, band in enumerate(NILOMETER_BANDS)
                    ],
                },
                "caption": "All three columns run from 0 at the foot to 1 at the head. Impact adds the depth, the reach, the duration and the distribution, out of 20. Likelihood adds the probability and the frequency, out of 10. A benefit has a magnitude when its sources document all six, and each notch on the third column is one such benefit. Press a bar or a band to list its benefits, or a notch to open the benefit.",
            }
            widget["charts"] = [chart for chart in charts if chart["key"] == "unrated"]
            widget.pop("proportion", None)
            widget["grids"] = [g for g in widget.get("grids", []) if g.get("mixed")]
        widget["grid_row_keys"] = [g["row_key"] for g in widget.get("grids", []) if not g.get("mixed")]

        widgets[slug] = widget if charts or slug in MODE_MAPS or any(k in widget for k in ("grids", "makers", "pins", "stack", "proportion", "steps", "ledger", "strip", "routes", "bills", "tally", "slopes", "isotype", "spans", "frontier", "calendar", "signatures", "wall", "columns", "board", "fans", "leaflet", "facing", "band", "tongues", "sieves", "plates", "concordance", "brief", "stems", "balance")) else {}
    return widgets

# Amicus, for courts: whom each benefit helps in the justice system, and how the
# system's work was checked where its sources say so (data/amicus.json).
AMICUS = json.loads((ROOT / "data" / "amicus.json").read_text(encoding="utf-8"))
# Amicus's map places each benefit where it happened (data/amicus-places.json).
AMICUS_PLACES = {
    k: v
    for k, v in json.loads(
        (ROOT / "data" / "amicus-places.json").read_text(encoding="utf-8")
    ).items()
    if k != "_about"
}
ARBITER = {
    k: v
    for k, v in json.loads(
        (ROOT / "data" / "arbiter.json").read_text(encoding="utf-8")
    ).items()
    if k != "_about"
}


def say_key(record_id: str) -> str:
    return ARBITER.get(record_id, "unstated")


def unrated_key(record) -> str:
    """Why a benefit has no magnitude: it is not yet received, or an input of the size is missing."""
    if record.magnitude is not None:
        return "none"
    if record.benefit_status in ("tested", "intended"):
        return "test"
    size = record.size
    if size is None:
        return "other"
    missing = [k for k in SIZE_INPUTS if getattr(size, k).band is None]
    if missing == ["distribution"]:
        return "groups"
    if missing:
        return "inputs"
    return "other"


def unrated_text(record) -> str:
    """The reason that the benefit has no magnitude, in the editor's words."""
    if record.unrated_because:
        return record.unrated_because
    size = record.size
    if size is not None:
        for k in SIZE_INPUTS:
            fact = getattr(size, k)
            if fact.band is None and fact.reason:
                return fact.reason
    if record.benefit_status in ("tested", "intended"):
        return "The benefit was shown in a test, and no one has received it yet."
    return "The sources do not document the inputs of the size."


def _band(size_fact) -> str:
    return str(size_fact.band) if size_fact is not None and size_fact.band else "none"


def reach_key(record) -> str:
    return _band(record.size.reach if record.size else None)


def lasting_key(record) -> str:
    return _band(record.size.duration if record.size else None)


def share_key(record) -> str:
    return _band(record.size.distribution if record.size else None)


def often_key(record) -> str:
    return _band(record.size.frequency if record.size else None)


def impact_key(record) -> str:
    """SCSP's impact sum, from 4 to 20, when scale, reach, duration and distribution are documented."""
    bands = record.size_bands
    parts = [bands[k] for k in ("scale", "reach", "duration", "distribution")]
    return "none" if any(v is None for v in parts) else str(sum(parts))


def likelihood_key(record) -> str:
    """SCSP's likelihood sum, from 2 to 10, when probability and frequency are documented."""
    bands = record.size_bands
    parts = [bands[k] for k in ("probability", "frequency")]
    return "none" if any(v is None for v in parts) else str(sum(parts))


def tablet_place(location: str | None, country: str | None = None) -> str:
    """A place in a word or two, for a tablet: the town if the sources name one, else the country."""
    text = (location or "").split("(")[0].split(":")[0].strip()
    parts = [part.strip() for part in text.replace(";", ",").split(",") if part.strip()]
    if not parts or parts[0].lower().startswith("not stated"):
        return country or "Place not stated"
    first = parts[0]
    plain = len(first.split()) <= 3 and not any(ch.isdigit() for ch in first) and " - " not in first
    return first if plain else (parts[-1] if len(parts) > 1 else country or first)


def depth_group_key(record, group: str) -> str:
    """The depth that the editor rated for one kind of beneficiary; empty when that kind is not rated."""
    for rating in record.ratings:
        if rating.group.value == group:
            return str(rating.depth) if rating.depth is not None else "n/a"
    return ""


def side_key(record_id: str) -> str:
    entry = AMICUS.get(record_id)
    return (entry or {}).get("side", "")


def _short_system(text: str | None) -> str:
    """A system's name without its gloss, for a row."""
    if not text:
        return ""
    name = re.split(r"\s*[(,;]| with | running | alongside | and ", text, maxsplit=1)[0].strip()
    return name if len(name) <= 70 else name[:67].rstrip() + "…"


def _oversight_text(profile) -> str:
    if profile is None:
        return ""
    resolution = profile.fields.get("human_oversight")
    if resolution is None or resolution.state != "value_present":
        return ""
    display = resolution.display
    if display is not None and display.answer:
        return display.answer
    value = resolution.value
    return getattr(value, "text", "") or ""
# Chanticleer, for security: how soon each alarm came or was answered, quoted from the
# benefit's own headline, figure, comparison or account, with what followed.
CHANTICLEER = json.loads(
    (ROOT / "data" / "chanticleer.json").read_text(encoding="utf-8")
)
# How soon each alarm came, as the editor coded each phrase: the seconds (a range takes
# its lower bound, "within X" reads at X, a bare unit sits at its band's middle and is
# marked banded) and the sense: ahead of the event, after the first sign, sooner than before.
SOON_LABELS = {
    "seconds": "Under a minute",
    "minutes": "A minute to under an hour",
    "hours": "An hour to under a day",
    "days": "A day to under a week",
    "weeks": "A week or more",
    "none": "No stated time",
}
SENSE_LABELS = {
    "ahead": "Ahead of the event",
    "after": "After the first sign",
    "sooner": "Sooner than before",
}
SOON_EDGES = [("seconds", 60), ("minutes", 3600), ("hours", 86400), ("days", 604800)]
AXIS_END = 2_592_000  # a month, in seconds
AXIS_TICKS = [(1, "1 s"), (60, "1 min"), (3600, "1 h"), (86400, "1 d"), (604800, "1 wk"), (AXIS_END, "1 mo")]


def soon_key(record_id: str) -> str:
    seconds = (CHANTICLEER.get(record_id) or {}).get("seconds")
    if seconds is None:
        return "none"
    for band, edge in SOON_EDGES:
        if seconds < edge:
            return band
    return "weeks"


def sense_key(record_id: str) -> str:
    return (CHANTICLEER.get(record_id) or {}).get("sense") or ""


def _axis_x(seconds: float) -> float:
    return round(min(100 * math.log10(max(seconds, 1)) / math.log10(AXIS_END), 100), 2)


def alarm_strip(ids: set[str], total: int) -> dict:
    """The alarms that state a time, as fixed dots on a time axis, one row per sense."""
    rows = []
    for sense, label in SENSE_LABELS.items():
        dots = [
            {
                "id": rid,
                "x": _axis_x(timing["seconds"]),
                "phrase": timing["soon"],
                "result": timing.get("result", ""),
                "banded": bool(timing.get("banded")),
            }
            for rid, timing in CHANTICLEER.items()
            if rid in ids and timing.get("sense") == sense and timing.get("seconds") is not None
        ]
        dots.sort(key=lambda d: (d["x"], d["id"]))
        # Dots within a dot's width of an earlier one step above and below the line.
        for i, dot in enumerate(dots):
            near = sum(1 for d in dots[:i] if dot["x"] - d["x"] < 1.6)
            dot["k"] = [0, -1, 1, -2, 2][min(near, 4)]
        rows.append({"sense": sense, "label": label, "dots": dots})
    stated = sum(len(r["dots"]) for r in rows)
    return {
        "title": f"{stated} of {total} alarms state a time",
        "rows": rows,
        "ticks": [{"x": _axis_x(s), "label": label} for s, label in AXIS_TICKS],
    }
# Annalist uses the words of the benefit's page for what happened later.
LATER_WORDS = {
    "persisted": "Persisted",
    "scaled": "Expanded",
    "challenged": "Challenged",
    "litigated": "Taken to court",
    "reversed": "Reversed",
    "withdrawn": "Withdrawn",
    "declined": "Declined after a pilot",
    "undelivered": "Promised, not delivered",
}
# A trade-off answer that only says that nothing was reported shows no cost.
NO_COST = re.compile(
    r"^No (?:costs? or harms?|harms?|costs?)\b[^.]*\b(?:reported|on record|documented|in the sources|appears in the sources)\.$"
)

# The highest note of each currency gives the colors of its amounts.
NOTES = json.loads((ROOT / "data" / "note-colors.json").read_text(encoding="utf-8"))
# The currency of an amount, checked against its source, where the symbol alone
# could mislead: "$" is also the sign of the Australian dollar and the peso.
_VALUE_CURRENCIES = ROOT / "data" / "value-currencies.json"
VALUE_CURRENCIES = (
    json.loads(_VALUE_CURRENCIES.read_text(encoding="utf-8"))
    if _VALUE_CURRENCIES.exists()
    else {}
)


# Original mockups of each currency's note, drawn by scripts/note_mockups.py.
def _note_images() -> dict[str, tuple[int, int]]:
    found = {}
    for path in sorted((Path(__file__).parent / "static" / "notes").glob("*.svg")):
        size = re.search(
            r'width="(\d+)" height="(\d+)"', path.read_text(encoding="utf-8")
        )
        if size:
            found[path.stem] = (int(size.group(1)), int(size.group(2)))
    return found


NOTE_IMAGES = _note_images()
# Each mockup leans the way that keeps its large figure inside the band.
_NOTE_TILTS = ROOT / "data" / "note-tilts.json"
NOTE_TILTS = (
    json.loads(_NOTE_TILTS.read_text(encoding="utf-8")) if _NOTE_TILTS.exists() else {}
)
# A banknote is drawn only for money that a benefit gained. An amount that the monetary
# collection reads as a reference, a transfer or a sale stays off the band.
MONEY_ROLES = {
    claim["case_id"]: claim.get("monetary_role")
    for claim in json.loads(
        (ROOT / "data" / "dividend.json").read_text(encoding="utf-8")
    ).get("claims", [])
}

# A currency named in words or by its code outranks a bare symbol, so that
# "3,600元 (New Taiwan dollars)" reads as Taiwan dollars. Within a rank, the
# earliest match wins, so "Danish crowns (about 70 million euros)" reads as kroner.
CURRENCY_NAMES = [
    ("TWD", r"NT\$|New Taiwan dollars?|\bTWD\b"),
    ("AUD", r"A\$|\bAUD\b|Australian dollars?"),
    ("SGD", r"S\$|\bSGD\b|Singapore dollars?"),
    ("BRL", r"R\$|\bBRL\b|\breais\b"),
    ("USD", r"US ?\$|\bUSD\b|U\.S\. dollars?"),
    ("GBP", r"\bGBP\b|pounds? sterling"),
    ("EUR", r"\bEUR\b|\b[Ee]uros?\b"),
    ("INR", r"\bINR\b|\bRs\.? ?\d|\blakh\b|\bcrore\b|[Rr]upees?"),
    ("KRW", r"\bKRW\b|\b[Ww]on\b"),
    ("JPY", r"\bJPY\b|\b[Yy]en\b"),
    ("CNY", r"\bCNY\b|\bRMB\b|\b[Yy]uan\b"),
    ("ZAR", r"\bZAR\b|\b[Rr]and\b"),
    ("GHS", r"GH¢|GH₵|\bGHS\b|\b[Cc]edis?\b"),
    ("DKK", r"\bDKK\b|Danish (?:crowns|kroner|krone)"),
    ("NOK", r"\bNOK\b|Norwegian (?:crowns|kroner|krone)"),
]
CURRENCY_SYMBOLS = [
    ("USD", r"\$"),
    ("GBP", r"£"),
    ("EUR", r"€"),
    ("INR", r"₹"),
    ("KRW", r"₩|원"),
    ("JPY", r"円"),
    ("CNY", r"元|¥"),
    ("ZAR", r"\bR ?\d"),
    ("DKK", r"\bkr\.(?=\s?\d)|\d\s?kr\."),
]
_RANKS = [
    [(code, re.compile(pattern)) for code, pattern in CURRENCY_NAMES],
    [(code, re.compile(pattern)) for code, pattern in CURRENCY_SYMBOLS],
]


def currency_of(amount: str, place: str | None = None) -> str | None:
    """The currency that an amount is quoted in, from its own words.

    A bare "$" is read as the US dollar only for a benefit in the United States
    or without a place. Elsewhere it stays unread unless a checked entry says.
    """
    for rank in _RANKS:
        found = [(m.start(), code) for code, rx in rank if (m := rx.search(amount))]
        if found:
            code = min(found)[1]
            bare = code == "USD" and not re.search(
                r"US ?\$|\bUSD\b|U\.S\. dollars?", amount
            )
            if bare and place and "United States" not in place:
                return None
            return code
    if re.search(r"\bkr\b|\bkroner\b|\bkrone\b", amount):
        return "NOK" if place and "Norway" in place else "DKK"
    return None


def _luminance(hex_color: str) -> float:
    channels = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _mix(a: str, b: str, share: float) -> str:
    """Mix share of color a into color b."""
    channels = [
        round(int(a[i : i + 2], 16) * share + int(b[i : i + 2], 16) * (1 - share))
        for i in (1, 3, 5)
    ]
    return "#" + "".join(f"{c:02x}" for c in channels)


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def note_colors(code: str) -> dict[str, str]:
    """The note's ground as a pale tint, and its ink darkened until it reads at 4.5:1."""
    note = NOTES[code]
    tint = _mix(note["ground"], "#fbfaf6", 0.62)
    ink = note["ink"]
    while _contrast(ink, tint) < 4.5:
        ink = _mix(ink, "#000000", 0.88)
    what = "#465760"
    while _contrast(what, tint) < 4.5:
        what = _mix(what, "#000000", 0.88)
    return {
        "tint": tint,
        "ground": note["ground"],
        "ink": ink,
        "what_ink": what,
        "name": note["name"],
    }


# Citations whose head names the authors, or cuts the body's name at a comma.
# An empty name means that the authors' own report confirms nothing on a body's behalf.
ISSUERS = [
    (
        re.compile(r"National Foundation for Educational Research"),
        "National Foundation for Educational Research",
    ),
    (
        re.compile(r"Austrian Institute for Health Technology Assessment"),
        "Austrian Institute for Health Technology Assessment",
    ),
    (
        re.compile(
            r"^Jonathan Fisher KC, Independent Review of Disclosure and Fraud Offences"
        ),
        "Independent Review of Disclosure and Fraud Offences",
    ),
    (re.compile(r"commission des lois du Sénat"), "French Senate"),
    (
        re.compile(r"^Ministry of Land, Infrastructure, Transport and Tourism"),
        "Japan’s Ministry of Land, Infrastructure, Transport and Tourism",
    ),
    (
        re.compile(r"^Ministry of Health, Labour and Welfare"),
        "Japan’s Ministry of Health, Labour and Welfare",
    ),
    (re.compile(r"^FATF and GAFILAT\."), "FATF and GAFILAT"),
    (re.compile(r"^GAFILAT\."), "GAFILAT"),
    (
        re.compile(r"^Office of the Inspector General, Los Angeles Police Commission"),
        "Office of the Inspector General of the Los Angeles Police Commission",
    ),
    (re.compile(r"Final report to the National Institute of Justice"), ""),
]


def body_of(citation: str) -> str:
    """The body that issued a document, from the head of its citation."""
    for pattern, name in ISSUERS:
        if pattern.search(citation):
            return name
    head = re.split(r"(?<=[a-z\)])\.\s", citation, maxsplit=1)[0]
    head = re.sub(r"\s*\([^)]*\)", "", head).split(",")[0].strip()
    # An author's name with initials ("Roy P") is a person, not a body.
    if re.fullmatch(r"[A-ZÀ-Ý][\w'’-]+(?: [A-Z]{1,3})+", head):
        return ""
    return head if 2 < len(head) <= 90 else ""


def _found_body(record: Record) -> str:
    for evidence in record.evidence:
        if (
            evidence.independent
            and evidence.supports_benefit
            and evidence.kind in FOUND_KINDS
        ):
            body = body_of(evidence.citation or "")
            if body:
                return body
    return ""


def _claim_and_check(record: Record) -> dict[str, str] | None:
    claim = next(
        (
            e
            for e in record.evidence
            if e.written_by in ("makers", "deployer") and (e.title or e.citation)
        ),
        None,
    )
    check = next(
        (
            e
            for e in record.evidence
            if e.independent and e.supports_benefit and (e.title or e.citation)
        ),
        None,
    )
    if not (claim and check):
        return None
    return {
        "claim": claim.title or claim.citation,
        "check": check.title or check.citation,
        "check_kind": check.kind,
    }


def _lag_words(days: int) -> str:
    """How long after the event its first source appeared."""
    if days <= 0:
        return "the same day"
    if days == 1:
        return "a day later"
    if days < 60:
        return f"{days} days later"
    if days < 730:
        return f"about {round(days / 30.44)} months later"
    return f"about {round(days / 365.25)} years later"


def _date_words(day) -> str:
    return f"{day.strftime('%B')} {day.day}, {day.year}" if day else ""


def _page_line(profile, key: str) -> dict[str, str] | None:
    """The line that the benefit's page shows for a profile field, with its label."""
    if profile is None:
        return None
    resolution = profile.fields.get(key)
    display = resolution.display if resolution else None
    if display is None:
        return None
    if resolution.state == "value_present" and not display.inferred:
        return {"text": display.answer, "note": False}
    if display.editor_note:
        return {"text": display.editor_note, "note": True}
    return None


def _tried_again(echoes) -> str:
    """Whether the benefit happened again in the other settings where it was tried."""
    again = sum(echo.outcome == "recurred" for echo in echoes)
    not_again = sum(echo.outcome == "did not recur" for echo in echoes)
    tried = len(echoes)
    if not again and not not_again:
        plural = "setting" if tried == 1 else "settings"
        return f"It was tried in {tried} other {plural}, with no known outcome."
    if tried == 1:
        return (
            "It happened again in one other setting."
            if again
            else "It did not happen again in the one other setting tried."
        )
    if again == tried:
        return f"It happened again in {'both' if tried == 2 else f'all {tried}'} other settings."
    text = f"It happened again in {again} of {tried} other settings"
    if not_again:
        text += f" and did not in {not_again}"
    return text + "."


def mode_fields(
    record: Record,
    chronology: dict | None,
    collections: dict[str, dict],
    countries: list[str],
    profile=None,
    stage: str = "",
    maker: str = "",
    system_named: bool = True,
    sector: str = "",
) -> dict[str, Any]:
    """What each Mode lifts on this benefit's row. A Mode without a field is absent."""
    fields: dict[str, Any] = {}
    # Fasti lifts the day the benefit happened, where a source dates the event itself, beside the
    # day of the first source after it.
    if record.date_basis == "event":
        day = record.date_observed
        later = sorted(e.date for e in record.evidence if e.date and e.date >= day)
        leaf = {"year": str(day.year)}
        if record.date_precision in ("month", "day"):
            leaf["month"] = day.strftime("%b")
        if record.date_precision == "day":
            leaf["day"] = str(day.day)
        fields["fasti"] = {"leaf": leaf, "happened": record.date_display, "reported": _date_words(later[0]) if later else "", "lag": _lag_words((later[0] - day).days) if later and record.date_precision == "day" else ""}
    elif record.id in BEGAN:
        year = BEGAN[record.id]["year"]
        fields["fasti"] = {"leaf": {"year": f"≥ {year}"}, "happened": f"≥ {year}", "since": year, "reported": record.date_display, "lag": ""}
    shown = " ".join((record.summary or "").split())

    def words(reading: dict) -> str:
        """The quoted words, unless the row's summary already says them."""
        quote = " ".join((reading.get("quote") or "").split())
        return "" if quote and quote in shown else quote

    # Genus lifts the kind of AI, with the entry's own words that show it.
    kind = KINDS.get(record.id) or {}
    kinds = [value for value in kind.get("values") or [] if value in KIND_LABELS]
    if kinds:
        fields["genus"] = {"kinds": [KIND_LABELS[value] for value in kinds], "quote": words(kind)}
    # Populus lifts the people whom the benefit helped, as the entry names them.
    folk = PEOPLE.get(record.id) or {}
    groups = [value for value in folk.get("values") or [] if value in PEOPLE_LABELS]
    if groups:
        fields["populus"] = {"people": [PEOPLE_LABELS[value] for value in groups], "quote": words(folk)}
    # Scopus lifts the Sustainable Development Goal that the stated result serves. A source names
    # the goal for a few benefits. For the others the reading is the editor's.
    goal = GOALS.get(record.id) or {}
    numbers = [int(value) for value in goal.get("values") or [] if int(value) in GOAL_NAMES]
    if numbers:
        fields["scopus"] = {
            "goals": [{"n": number, "name": GOAL_NAMES[number], "color": GOAL_COLORS[number]} for number in numbers],
            "named": bool(goal.get("named_by_source")),
            "quote": words(goal),
        }
    # Census lifts the income group of each country of use, and of the maker's country.
    used = [{"country": country, "group": income_of(country)} for country in countries if income_of(country)]
    if used:
        made = record.developer_country if income_of(record.developer_country) else ""
        fields["census"] = {
            # The row shows four places at most. The count takes the group of every place.
            "groups": [group for group in INCOME_ORDER if group in {place["group"] for place in used}],
            "used": used[:4],
            "more": max(0, len(used) - 4),
            "made": {"country": made, "group": income_of(made)} if made else None,
        }
    # Ager lifts the field of work, with the entry's own name for its domain.
    if sector and sector != "Unstated":
        domain = (record.domain or "").strip()
        fields["ager"] = {"sector": sector, "domain": domain if domain and domain.lower() != sector.lower() else ""}
    fields["policymakers"] = {
        "body": _found_body(record) if record.evidence_word == "found" else "",
        "status": record.claim_status,
        "magnitude": record.magnitude,
    }
    if record.value and MONEY_ROLES.get(record.id, "outcome_amount_claim") == (
        "outcome_amount_claim"
    ):
        code = VALUE_CURRENCIES.get(record.id) or currency_of(
            record.value.amount, record.location
        )
        fields["fructus"] = {
            "amount": record.value.amount,
            "what": record.value.what,
            "code": code,
            **(note_colors(code) if code in NOTES else {}),
            **(
                {
                    "image": f"notes/{code}.svg",
                    "image_size": NOTE_IMAGES[code],
                    "tilt": NOTE_TILTS.get(code, -22),
                }
                if code in NOTE_IMAGES
                else {}
            ),
        }
    # Nilometer lifts SCSP's magnitude, where the sources document all six of its inputs,
    # and otherwise the editor's reason that the benefit has none.
    if record.magnitude is not None:
        fields["nilometer"] = {"magnitude": record.magnitude}
    else:
        fields["nilometer"] = {
            "unrated": unrated_text(record),
            "why": UNRATED_LABELS.get(unrated_key(record), UNRATED_LABELS["other"]),
        }
    # Portio lifts whom the benefit reached, with the depth of the gain for each kind.
    shares = [
        {
            "group": GROUP_LABELS[rating.group.value],
            "depth": rating.depth,
            "reason": rating.reason or "",
        }
        for rating in record.ratings
    ]
    if shares:
        portio: dict[str, Any] = {"shares": shares}
        distribution = record.size.distribution if record.size else None
        if distribution is not None and distribution.band:
            portio["share"] = SHARE_LABELS[str(distribution.band)]
            portio["fact"] = distribution.fact or ""
        fields["portio"] = portio
    # Emptor lifts the stage of use with what must hold for the benefit to happen again.
    needs = [
        need if need.endswith(".") else need + "."
        for need in ((record.replication.must_hold if record.replication else None) or [])[:2]
    ]
    fields["emptor"] = {"stage": STAGE_WORDS.get(stage, "Not established"), "needs": " ".join(needs), "checks": needs}
    # Arbiter lifts who had the final say, with the sources' account of the check.
    say = say_key(record.id)
    fields["arbiter"] = {
        "say": say,
        "label": SAY_LABELS[say],
        "text": _oversight_text(profile) or ("The sources do not say who checked the system’s output or decided the action." if say == "unstated" else ""),
        # The system's own part, where the editor assessed it, under who had the final say.
        "part": first_sentences(record.ai_role.statement, 2, 330) if record.ai_role and getattr(record.ai_role, "status", "") == "assessed" and getattr(record.ai_role, "statement", "") else "",
    }
    # Norma lifts the coding of the benefit: its kind, its date's basis, learning from data, its sources.
    written = [e.written_by for e in record.evidence]
    fields["norma"] = {
        "kind": NORMA_KINDS.get(record.category, record.category),
        "basis": NORMA_BASIS.get(record.date_basis or "unassessed", "Date not assessed"),
        "learns": {"shown": "Learning from data shown", "not shown": "Learning from data not shown", "contradicted": "Learning from data contradicted"}.get(
            (record.learns_from_data.value if record.learns_from_data else "") or "", "Learning from data not checked"
        ),
        "sources": len(record.evidence),
        "parties": sum(1 for w in written if w in ("makers", "deployer", "beneficiary")),
        "independent": sum(1 for w in written if w in ("evaluator", "independent")),
    }
    # Faber lifts the maker, the system and the model version.
    fields["faber"] = {
        "maker": maker if maker and maker != "Unstated" else "",
        "system": _short_system(record.system) if system_named else "",
        "version": record.model_version or "",
    }
    pair = _claim_and_check(record)
    scrutiny = collections.get("querist", {}).get(record.id)
    if pair:
        fields["querist"] = pair
    elif scrutiny:
        # A benefit that an official document or a challenge concerns, without a claim and an
        # independent source side by side, shows that document or challenge.
        shown = scrutiny.get("presentation") or {}
        fields["querist"] = {
            "label": shown.get("summary_label") or "Official document",
            "summary": shown.get("summary") or "",
            "url": shown.get("summary_url"),
        }
    viator = collections.get("viator", {}).get(record.id)
    if viator:
        shown = viator.get("presentation") or {}
        origin = shown.get("origin") or record.developer_country
        destinations = (
            shown.get("foreign_jurisdictions")
            or shown.get("jurisdictions")
            or countries
        )
        if origin and destinations:
            destinations = list(destinations)
            fields["viator"] = {
                "origin": origin,
                "destinations": destinations[:3],
                "more": max(len(destinations) - 3, 0),
            }
    # Limes lifts a system that crossed a border: its maker's country, the countries of use elsewhere.
    maker_country = record.developer_country
    if maker_country and maker_country != "Unstated":
        elsewhere = [c for c in (countries or []) if c and c != maker_country]
        if elsewhere:
            fields["limes"] = {"origin": maker_country, "destinations": elsewhere[:3], "more": max(len(elsewhere) - 3, 0)}
    # Glossa lifts the first quotation in another language, with its translation.
    for e in record.evidence:
        if e.quote and e.quote_translation:
            code = language_of(e.quote, str(e.url or ""))
            fields["glossa"] = {"quote": e.quote, "translation": e.quote_translation, "lang": "" if code == "other" else code, "language": LANGUAGE_NAMES[code]}
            break
    # Lydius lifts how the benefit was tested and the certainty that allows.
    sure = certainty_fields(record)
    if sure.get("level") in CERTAINTY_ORDER:
        fields["lydius"] = {
            "level": sure["level"],
            "label": CERTAINTY_LABELS[sure["level"]],
            "design": (sure.get("design") or "").strip(),
            "reasons": list(sure.get("reasons") or []),
        }
    # Votum lifts a danger averted: serious harm averted or a life or livelihood preserved, with
    # its date, its place and the beneficiary's own words where a source gives them.
    deepest = max((x.depth or 0) for x in (record.ratings or [])) if record.ratings else 0
    if deepest >= 4:
        words = next((e.quote for e in record.evidence if str(e.written_by) == "beneficiary" and e.quote), "")
        fields["votum"] = {
            "depth": deepest,
            "what": "A life or a livelihood preserved" if deepest == 5 else "Serious harm averted",
            "date": ((chronology or {}).get("date_label") if isinstance(chronology, dict) else "") or "",
            "place": first_sentences(record.location or "", 1, 70),
            "words": first_sentences(words, 2, 260),
        }
    # Remedium lifts the harm that the benefit answers: an entry in an incident database, with
    # whether the benefit's own sources name that harm or the harm is a comparable one.
    pair = record.paired_incident
    if pair:
        basis = (pair.basis or "").strip()
        named = basis.lower().startswith(("named by", "direct", "partly direct"))
        fields["remedium"] = {
            "named": named,
            "label": "Answers a harm its sources name" if named else "A comparable harm",
            "title": pair.title,
            "url": str(pair.url) if pair.url else "",
            "source": pair.source,
            "date": _report_date_words(pair.date),
            "basis": basis,
        }
    # Propositum lifts what each system was built for, and says when no one planned the benefit.
    if record.purpose:
        fields["propositum"] = {"purpose": first_sentences(record.purpose, 1, 220), "unplanned": bool(record.unexpected)}
    # Tabella lifts the benefits of the last half year by the date that their sources give,
    # never by the date of entry into the database, with the basis of that date.
    when = (chronology or {}).get("date") if isinstance(chronology, dict) else None
    if when and recent(when):
        fields["tabella"] = {
            "basis": DATE_BASIS_WORDS.get(record.date_basis or "", "Dated"),
            "date": _date_words(when),
            "week": week_key(when),
        }
    comparator = record.comparator
    # Adyt lifts a figure without the system beside a figure with it: both sides hold a number.
    if (
        comparator
        and comparator.before
        and comparator.after
        and all(
            re.search(r"\d", side) and len(side) <= 120
            for side in (comparator.before, comparator.after)
        )
    ):
        fields["adyt"] = {"before": comparator.before, "after": comparator.after, "ratio": change_ratio(record)}
    elif collections.get("adyt", {}).get(record.id):
        shown = collections["adyt"][record.id]["filters"]
        fields["adyt"] = {
            "kind": shown["category"],
            "comparison": ADYT_COMPARISONS.get(shown["comparison"], ""),
        }
    watch = collections.get("chanticleer", {}).get(record.id)
    if watch:
        timing = CHANTICLEER.get(record.id)
        comparator_after = record.comparator.after if record.comparator else ""
        result = (
            timing.get("result", "")
            if timing
            else (record.metric or comparator_after or "")
        )
        if not result:
            result = re.split(r"(?<=[.!?])\s", record.summary, maxsplit=1)[0]
        # The key figure is written as a phrase; on its own it opens with a capital.
        result = result[:1].upper() + result[1:]
        if timing or result:
            # Without a stated time, the slot says so; the date stays on the meta line.
            fields["chanticleer"] = {"soon": timing["soon"] if timing else "", "result": result}
    if record.id in AMICUS:
        fields["amicus"] = AMICUS[record.id]
    later = record.later
    if later and later.status in LATER_WORDS:
        # The row's own line runs from the first report to the latest one found, in one of five
        # lengths: the span of calendar years between them, as the chart above the list counts it.
        years = later.date.year - record.date_observed.year if later.date else None
        span = "none" if years is None else "same" if years <= 0 else "1" if years == 1 else "2" if years == 2 else "3to5" if years <= 5 else "over5"
        fields["annalist"] = {
            "status": later.status,
            "word": LATER_WORDS[later.status],
            "date": _date_words(later.date),
            "iso": later.date.isoformat() if later.date else "",
            "first": _date_words(record.date_observed),
            "first_iso": record.date_observed.isoformat(),
            "span": span,
            "note": later.note,
        }
    tradeoffs = _page_line(profile, "outcomes[].tradeoffs")
    if tradeoffs and not (not tradeoffs["note"] and NO_COST.match(tradeoffs["text"])):
        fields["pharmakon"] = tradeoffs
    limits = _page_line(profile, "claims[].missingness")
    if limits and not limits["note"]:
        fields["obelus"] = limits
    replication = record.replication
    if replication and replication.echoes:
        fields["talea"] = {
            # One leaf pair for each further setting: filled where the benefit recurred there.
            "leaves": [{"recurred": "again", "did not recur": "not"}.get(echo.outcome, "unknown") for echo in replication.echoes][:12],
            "tried": _tried_again(replication.echoes),
            "needs": " ".join(
                need if need.endswith(".") else need + "."
                for need in (replication.must_hold or [])[:2]
            ),
        }
    return fields
