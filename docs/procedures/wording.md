# The headline and the description of a benefit

These rules are for two fields of every benefit: `headline` (at most 90 characters) and `summary`, which the site calls the description (at most 300 characters). Peter H. Vartanian set them on November 25 and December 12, 2026. A reader whom we have in mind is an American at a university who speaks no language but English and has never heard of the system, the town, or the agency in the entry.

Whoever rewrites or drafts these two fields works from the benefit's own entry. Every fact, figure, and name about the benefit must already be in the entry. A rewrite changes the wording and leaves the substance alone: it drops nothing that the old wording said and adds nothing that the old wording lacked. In particular, it adds no caveat of its own (“The figures have no outside audit.”), even when the entry would support one.

## The headline

1. The headline tells what happened and for whom. The news is told by a specific subject and an active verb in the present tense. People and organizations act: police arrest, a court finds, a city records. A raid, an operation, a study, or a document does none of these.
2. The word “AI” comes in the first half of the headline. Peter's model is “[whose] AI [verb] [result]”: *A Tokyo ward’s AI cuts asset searches on tax debtors from 30 minutes to 3*. He rejected *A Brazilian city arrests a fugitive within an hour of an AI camera alert*, because “AI” arrives too late.
3. No name appears that the reader would not know at once. The headline says what the thing is: “a Brazilian city”, “a Spanish hospital”, “an adaptive math program”. A system's or product's name stays out unless the public knows it (ChatGPT, Google, an Apple Watch). The file `data/wording-known-names.json` lists the names that a headline may use. A private person is never named.
4. Numbers are numerals, and each one is a figure from the entry, unchanged. A headline needs no number; however, a concrete figure tells more than a label does.
5. The headline is written in sentence case and ends without a period. It has no colon, semicolon, dash, parenthesis, quotation mark, or asterisk, and no clause before or behind a comma (“After an AI alert, a city arrests a man” is out).
6. The headline claims no more than the entry supports. An attribution or a limit that the old headline had (“says”, “in a trial”, “in tests”, “by its own count”, “may have”) stays in the new one in some form. “That” follows “say” and “find” in a headline as it does everywhere else: “A court finds that an AI tool …”.
7. Within one batch, headlines open in different ways. A reader who scans a list skips rows that begin with the same words.
8. The wording is plain American English: a serial comma, U.S. spelling, no intensifier, no marketing verb (“revolutionizes”, “leverages”), no “AI-powered” or “AI-driven”, and no jargon (“referable”, “sensitivity”) where plain words say the same.
9. A system that is itself the AI has no AI of its own: “the AI chatbot ChatGPT”, never “ChatGPT’s AI”. A specific word of the old headline is not traded for a looser one (“off-grid energy” does not become “clean energy”).

| Now | Proposed |
|---|---|
| *IA Contra o Crime* alert leads to a fugitive’s arrest in an hour | A Brazilian city’s AI camera alert leads to a fugitive’s arrest within an hour |
| Nerima’s *unpaid-tax support AI* cuts asset searches to 3 minutes | A Tokyo ward’s AI cuts asset searches on tax debtors from 30 minutes to 3 |
| *QP Prostate* flags a tiny tumor that a biopsy confirms in Girona | A Spanish hospital’s AI assistant flags a tiny prostate tumor that a biopsy confirms |

The headline may say “AI” on either of two grounds: a source in the entry calls the system AI, artificial intelligence, or machine learning, or the entry shows that the system learns from data (its field `learns_from_data` has the value “shown”). When neither ground holds, the headline names the kind of system and leaves “AI” out. The rewriter then says so in the note, and an editor decides whether the benefit belongs on the site.

## The description

1. The description is one connected sentence, or two when one would have to be read twice. It tells who says so, what the system is, what it did, for whom, where, and when. Two facts that belong together are joined by the link between them (“after”, “although”, “before”, “and that”); a short second sentence that only adds a remark is out.
2. The description names the AI system and tells what it is at the first mention.
3. What a system, a place, or an organization of the entry is comes from the entry. What a common term is (the Linux kernel, an MRI) may come from general knowledge when it is certain. Every other name that the reader would not know is also introduced with what it is, and the explanation is part of the sentence's own grammar: “the Brazilian city of Aparecida de Goiânia”, “the Spanish newspaper Diario de Mallorca”, “the camera system that the state of Goiás calls IA Contra o Crime”. A short explanation may follow the name in parentheses: “QP Prostate (an AI assistant that marks likely cancer on prostate scans)”. A name followed by a comma and its explanation (“Aparecida de Goiânia, a city in Brazil, says”) is out.
4. A name in a foreign language gets its English meaning in parentheses and quotation marks directly after it: IA Contra o Crime (“AI Against Crime”). The translation is given only when the words themselves make it certain.
5. The writer keeps whoever says so in the sentence, with “that” after the verb of saying: “The city says that …”. A newspaper, an agency, a company, or a court may say, report, or find. A study, a report, or a document does not; its authors do.
6. No limit is lost. Words such as “by its own count”, “with early glitches”, or “while gains on state tests were not meaningful” stay in some form.
7. Dates follow the American order with the month spelled out: “on November 5, 2026”. A comma follows the year when the sentence continues.
8. Counts and measures are numerals (“3 people”, “a 2-hour drive”), and each is a figure from the entry with its unit and its qualifier (“about”, “nearly”, “more than”) unchanged. A phrase such as “two and a half months” may stay in words, and no sentence opens with a numeral.
9. When the entry has a key figure (`metric`), its exact words stay in the description unless the account has them. Where they cannot stay, the rewriter returns a new `metric` that is word for word in the new description.
10. No private person is named. The entry's own descriptions by role or age stay (“a 58-year-old man”).
11. An abbreviation that the reader may not know is written out at its first use, and “the” goes before an agency's initials (“the FDA”).
12. A unit that the reader may not know is explained once: “Rs 67.10 lakh (a lakh is one hundred thousand rupees)”. A country that shares its name with a U.S. state is called “the nation of Georgia”.

The prose rules of the Database apply to every sentence:

- “that” follows every verb that takes a clause (say, report, find, show, mean) and opens every relative clause (“a vessel that it never captured”);
- a list of three or more takes a comma before “and”;
- periods and commas go inside closing quotation marks;
- there is no semicolon, no dash, and no contraction;
- there is no antithesis (“X, not Y”, “rather than”, “instead of”);
- there is no intensifier (“significantly”, “dramatically”, “key”, “critical”) and no hedge that the entry lacks;
- no second clause hangs behind a comma with “and”, “so”, “with”, or “which”; the link between two facts is said with “after”, “when”, “because”, “although”, or “while”, or the facts become two sentences;
- people and organizations are the subjects of verbs of saying, deciding, judging, arresting, and reporting, while software does only what software does (detects, flags, alerts, translates, predicts); “the account gives”, “the study acknowledged”, “court records say”, and “a raid arrested” are out;
- an owner's name does not go in front of a noun (“officials of Clermont County”, never “Clermont County officials”), and no definition ends in a “such as” tail;
- an organization's name does not stack in front of a noun (“a spokesperson for Waymo”, never “a Waymo spokesperson”), and a row of three nouns is out;
- within one batch, no two descriptions are built alike.

| Now | Proposed |
|---|---|
| Aparecida de Goiânia says that a camera alert from the IA Contra o Crime system let its municipal guard locate and arrest a man wanted for drug trafficking on 5 November 2026. | The Brazilian city of Aparecida de Goiânia says that its municipal guard located and arrested a man wanted for drug trafficking on November 5, 2026, after an alert from the camera system that the state of Goiás calls IA Contra o Crime (“AI Against Crime”). |
| Diario de Mallorca reports that QP Prostate marked a tiny lesion on a 58-year-old man’s MRI at Clínica Girona. A biopsy confirmed cancer, and after surgery he says he is free of disease. | The Spanish newspaper Diario de Mallorca reports that QP Prostate (an AI assistant that marks likely cancer on prostate scans) marked a tiny lesion on the MRI of a 58-year-old man at the hospital Clínica Girona. After a biopsy confirmed cancer and he had surgery, he says that he is free of disease. |

## What a rewriter returns

A rewriter returns one object for each benefit: its `id`, the new `headline`, the new `summary`, a new `metric` only where rule 9 of the description requires one, and a `note`. The note is empty unless a rule could not be met, and then it says which rule and why in one sentence. Nobody publishes the note.

## What a checker does

A checker reads each new headline and description against the entry and against these rules, and returns for each benefit either `pass` or the list of its faults. A fault names the words at issue. The faults that matter most are, in this order:

1. a fact, figure, or name that the entry does not contain;
2. an attribution or a limit that the old wording had and the new wording lost, or a caveat or a fact that the new wording added;
3. an explanation of a name, or a translation, that the entry does not support;
4. a name in the headline that the reader would not know;
5. “AI” missing from the first half of the headline;
6. a breach of the prose rules.

## What the guard script checks

`scripts/wording_guards.py` checks by pattern what a pattern can find: the two lengths, the headline's form, the place of “AI”, capitalized words in a headline that the list of known names lacks, numbers and capitalized names that the entry lacks, dates in another order, and the marks of the prose rules. The script finds candidates. A person still reads each sentence.

## Dates in the other fields

The account and the other fields of the Database's own prose follow the same order of dates. `scripts/american_dates.py` turns “5 November 2026” into “November 5, 2026”, with a comma after the year when the sentence continues, and it leaves quotations, citations, source titles, the notes of the brief, and the revision history as they are. A date in another order is the same value. The script therefore carries the new text into each profile before the refresh and keeps every review of the old text in force.

## Sources

- Peter H. Vartanian's rulings of November 25 and December 12, 2026.
- Jakob Nielsen, “World’s Best Headlines: BBC News” (Nielsen Norman Group, 2009): a headline is “understandable out of context”.
- Doug Ward, “Advice on Headlines” (University of Kansas): “Don’t use proper names in heads unless the name is well enough known to be recognized immediately.”
- Defense Information School, “Headline Writing Guidelines”: “Include a specific subject and an active verb.” “Use numerals.”
- Kara Pernice, “F-Shaped Pattern of Reading on the Web” (Nielsen Norman Group, 2017), on rows that begin with the same words.
- Stanford Technical Communication Program: a technical term that must stay gets a synonym, a description, a comparison, or a definition.
- Kristin Cobb, Stanford HRP 214: “Use the main verb to carry the main news”; “Leave out names that mean nothing to the reader”.
