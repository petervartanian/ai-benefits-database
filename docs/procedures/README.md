# Three procedures that people run, without AI

These procedures check the database from outside. A person runs each one. No AI drafts, rates or reads anything in them.

## 1. Right of reply

The model is the Foundation Model Transparency Index, which showed each developer its scores before publication and let it answer.

1. Before a benefit names an organization as its maker or deployer for the first time, the editor sends that organization the benefit's page as it will appear.
2. The organization has seven days to reply. It may correct a fact, add a source or object to the wording.
3. The editor checks every correction against a source. A reply cannot raise the benefit's grade, because the grade counts only sources that the parties did not write. A reply that adds an independent source can, because of that source.
4. Where a reply changes the page, the page says what changed. Where the editor keeps the wording, the reply is kept in the private repository with the reason.
5. Nothing is sent until Peter has approved the letter below and the list of recipients.

Draft letter (not sent):

> Subject: Your organization in the AI Benefits Database
>
> The AI Benefits Database will describe a benefit that involves [system] from [organization]. The page as it will appear is attached. You have seven days to correct a fact, add a source or comment on the wording. Every correction is checked against a source. Since the grade of the evidence counts only sources that the organizations involved did not write, a reply cannot raise it by itself.
>
> Peter H. Vartanian, editor

## 2. A second reading by a person

A second person grades 60 benefits from their sources alone, without seeing the database's grades, so that the agreement between two readers can be measured.

- The sample: `second-reading-sheet.csv`, drawn by `scripts/agreement.py sample --n 60 --seed 20261104`. It is stratified by evidence grade and by kind of benefit. Each benefit's sources are in `second-reading-packets.md`.
- The reader fills in the status, the kind and one depth for each group listed, working from the sources and the guide only. A blank means not rated.
- The score: `uv run python scripts/agreement.py score --sheet <filled sheet>` reports exact agreement, Cohen's kappa for status and kind, quadratic weighted kappa and Krippendorff's ordinal alpha for depth, and agreement on whether a group is rated at all.
- Disagreements: the editor and the reader discuss each one with the sources open. Where they still disagree, a third reader decides. Every change to a benefit is made with its source.

## 3. A reader test of the words

The site sorts evidence into four words and depth into five. This test checks that readers take them as meant.

- Readers: 20 to 30, with at least eight who read English as a second language. None has worked on the database.
- Material: eight benefit rows from the site, printed without their marks, two for each evidence word.
- Tasks: (i) put the eight benefits in order of how well established each one is, (ii) say in one sentence what each evidence word means, (iii) match each depth number to its sentence.
- Measures: how often the order matches the evidence words, which words readers confuse, and how often each depth is matched to its sentence.
- Result: a word that more than a quarter of readers misread is replaced, and the test is run again with the new word.
