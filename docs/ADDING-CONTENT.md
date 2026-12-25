# Adding books and other resources

This page describes the form of the files, versions, corrections and withdrawals. **New books are prepared with the tools and steps in [ONBOARDING-PROTOCOL.md](ONBOARDING-PROTOCOL.md)**, which write this form by themselves. The owner only needs [OWNER-CHECKLIST.md](OWNER-CHECKLIST.md) and [START-HERE.md](../START-HERE.md).

## Rules that never change

1. **Never invent text.** If a page is missing or cannot be read and no reliable copy can be found, the book stays outside this repository, with the status `incomplete`, until the page is found.
2. **Never correct the publisher’s text.** Keep printed mistakes and list them at the end of the chapter as library notes.
3. **Mark everything that the library adds.** Picture descriptions start with `**[Added by the library, not TIE text]**` or, in Kiswahili books, `**[Imeongezwa na maktaba, si maandishi ya TET]**`.
4. **This repository is public.** Drafts, evidence, originals and unapproved files stay outside it. Hiding the site from search engines does not make anything private.
5. **Start from the newest repository.** Download it first, run `python tools/update.py state` and compare the result with `state.json` on the website.

## Identifiers and folders

`{subject}-{level}-{medium}-{type}-{year}`, for example `science-std-04-em-pb-2024`. The subjects, levels, mediums and types and their names are in `taxonomy.json`. The code knows none of them, so a new one needs only a line there.

| Part | Values |
| --- | --- |
| subject | small letters and hyphens, for example `mathematics`, `geography-environment` |
| level | `std-01` to `std-07`, a range such as `std-03-06`, or `pre-primary` |
| medium | `em` English, `km` Kiswahili, `both` |
| type | `pb` pupil’s book, `tg` teacher’s guide, `syl` syllabus, `ref` reference. When there are several of one kind, a name follows: `ref-atlas` |
| year | year of the edition, or `nd` when the book does not state one |

A second edition in the same year ends in `-e2`, the next in `-e3`. An identifier is never reused. Each one is registered once in `ledger/identifiers.json` with its ISBN, year and edition. The checks refuse the same identifier with another ISBN, and the same ISBN with another identifier.

The folder follows from the identifier: `science-std-04-em-pb-2024` belongs in `content/science/em/std-04/pb-2024/`.

## Files in a book folder

| File | Content |
| --- | --- |
| `book.json` | The record. The fields are explained in `schemas/book.schema.json` |
| `{id}-front.md`, `{id}-front.pdf` | Cover, certificate, contents, acknowledgements, introduction, back cover |
| `{id}-ch-01.md`, `{id}-ch-01.pdf`, … | One chapter in each pair |
| `{id}-figures.zip` | The figures as JPEG files and the cover, without folders |

Nothing else may be in the folder. Every file is listed in `book.json` with its size and SHA-256 checksum.

## Markdown form

- Front matter with `id`, `textbook_id`, `isbn`, `resource_version`, `status`, `language` and the other fields used in the existing files.
- One `# ` title, `## ` and `### ` headings for topics and boxes, `#### ` for the steps inside a box.
- Each printed page starts with a line like `**[Page 45 | PDF page 1 | source PDF page 52]**` (`**[Ukurasa 45 | ukurasa wa PDF 1 | ukurasa wa PDF chanzo 52]**` in Kiswahili books). The first number is the printed one. This is the long form. Web pages show the short form, `[Page 45]` or `[Ukurasa 45]`. The prompts and every `index.json` explain both, with examples that the builder takes from the book itself.
- A figure has its caption, then `![Figure 1: caption](figures/{file})`, then the words printed in it, then the marked description.
- Numbers and letters of lists are written exactly as printed: `15. …`, `(b) …`.
- A heading or value that the book prints once across several columns or rows is repeated in each of them, because Markdown tables have no merged cells.
- In a list of words with their meanings, a colon stands between the word and the meaning, also where the book shows only a space.
- Sums and other work whose columns matter stand between two lines of three backticks. A printed line that begins like a Markdown sign, for example `- 3`, gets a backslash in front.
- `[blank]` or `[wazi]` is an empty table cell. `____` is a space for an answer.
- Square brackets are used only for what the library adds.

## Status

| Status | Meaning | In this repository? |
| --- | --- | --- |
| `draft` | Work has started | No |
| `incomplete` | Pages or evidence are missing | No |
| `verified` | All pages are present and all checks have passed | Yes |
| `superseded` | A newer edition is in the library; `superseded_by` names it | Yes |

## Versions

`1.0.0` is the first public version. Raise the last number for small corrections, the middle number for added material and the first number for a rebuilt book. Add a line at the top of `history` in `book.json`, and write the same version in the front matter and the citation of every Markdown file of the book. `set_version` in `tools/withdrawals.py` does all of this in one step. The PDF details show the version in which that PDF was last changed. A version number that was once online cannot be used again for different files.

The checks compare every book with all published versions. A book whose version is lower than the highest one that was ever online is refused, so old files cannot replace newer ones by accident. Going back on purpose is done only with the text box of **Publish the library**. After going back, the newest files stay in the repository. Publishing them again without a correction gives a warning.

## Making an update package

1. Get a fresh copy of the repository and keep it unchanged as OLD. Make a second copy, NEW, and add the work there.
2. `python NEW/tools/validate.py --baseline OLD`
3. `python -m unittest discover -s NEW/tools/tests`
4. `python NEW/tools/build.py --base-url http://localhost:8000/`, then `python -m http.server 8000 --directory NEW/_site` and look at the pages.
5. `python NEW/tools/update.py make --old OLD --new NEW --name 2027-01-science-std-05 --summary "Adds Science Standard Five" --out update.zip`

The ZIP holds only new and changed files, a list of what it changes and which version it was made for. If the library changed in the meantime, the check refuses the package and asks for a new one.

## PDF files

The PDF shows the pages. The web page, the text and the Markdown file are for reading and citing. Programs that take text out of a PDF usually leave out its details and page labels, so they lose the ISBN and the printed page numbers. The first four books have both only in those details and labels, and in the page pictures.

New PDFs from the onboarding tools carry the printed page mark in the hidden text of every page and the ISBN on the first page of every chapter. Do not rebuild PDFs that are already public only for this. Every `index.json` already says which printed page PDF page 1 is.

## Accuracy record

Two facts are kept apart in `quality` in `book.json`, and the book page shows them apart.

- `machine_agreement`: how many words two reading programs read alike. It shows where to look. It does not measure accuracy, because both programs can make the same mistake.
- `accuracy_check`: a sample of at least 10 pages, chosen at random with pages from every chapter, typed again from the page pictures by a reviewer who has not seen the library’s text, and then compared word by word. A shorter book has all its numbered pages in the sample. It passes with at most 0.5% different words and with every number, unit and negative word the same. Write down who or what the reviewer was, and what stays uncertain.

## Taking something off the site

```
python tools/withdrawals.py withdraw --id science-std-04-em-pb-2024 --reason "The publisher asked for it"
python tools/withdrawals.py withdraw --id science-std-04-em-pb-2024-ch-03 --reason "Rights of one picture"
```

The command removes the files and writes a record in `ledger/withdrawals.json`. For a chapter it also takes the chapter out of `book.json` and the figure ZIP and gives the book a new version. The file is public, so keep names and private details out of the reason.

A record is permanent. As long as it is open:

- the checks refuse the files of the book or chapter, whatever version they carry;
- the builder leaves them out even when the checks were skipped, and shows a short notice at the old address;
- going back to an earlier version leaves them out;
- the publishing run turns their Releases into drafts, and a chapter’s Releases are those of every version that still held it;
- a last look at the finished website stops the publishing when anything of them is found.

The checks compare the records with every published version. A record that was deleted or changed stops the publishing.

## Bringing a withdrawn book back

Only the owner decides this, after the reason for the withdrawal has ended, for example with a new written permission.

1. Prepare the files again in `content/` with a version higher than every version that was ever public, and a new line in `history`.
2. `python tools/withdrawals.py reinstate --id ID --reason "New permission of 1 June 2027" --version 1.1.0`, with that same version.
3. Run the checks, make an update package and let the owner publish it.

The record stays and gets a `reinstated` part with the date, the reason and the first allowed version. Versions below it stay blocked everywhere, also when the owner goes back. When the book has to leave again, `withdraw` adds a second record.

## What a withdrawal cannot do

- The files stay in the git history, in the `published/…` tags and in the source code archives that GitHub makes from tags. Anyone can open them there as long as the repository is public. Only a new repository, or a rewritten history together with GitHub Support, removes them.
- Forks, clones, downloads and copies held by search engines or AI companies are outside the owner’s control.
- Browsers and GitHub’s servers can show a deleted page for a short time from their temporary storage.
- **Immutable releases** must stay off in the repository settings. With that setting on, the publishing run may not be able to take a download offline. It then reports the problem, and the release has to be deleted by hand.

## Size

The first four books use about 69 MB, or 17 MB for each book, mostly page pictures in the PDFs. The builder gives a notice at 700 MB, which is about 40 books, and stops at 950 MB. What to do then is in “When the website is almost full” in [ONBOARDING-PROTOCOL.md](ONBOARDING-PROTOCOL.md): new books go to a second free website, and no address changes.

The indexes grow well. With 112 books, the complete `index.json` has about 780 KB and starts with the list of all subjects, mediums and standards. The index of one standard stays below 10 KB, so AI tools should use that one.
