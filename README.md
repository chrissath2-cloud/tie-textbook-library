# Athanas Inspires AI Textbook Library

Tanzania school textbooks, chapter by chapter, in forms that people and AI tools can open, read and cite by page.

**Website:** https://chrissath2-cloud.github.io/tie-textbook-library/

**For AI tools:** the [complete index](https://chrissath2-cloud.github.io/tie-textbook-library/index.json) lists every subject, medium, standard, book, chapter, ISBN, printed page range and address. [llms.txt](https://chrissath2-cloud.github.io/tie-textbook-library/llms.txt) is a short overview. When the website cannot be reached, the Markdown files in `content/` hold the same words.

**Owner:** start with [START-HERE.md](START-HERE.md). To add textbooks, use [docs/OWNER-CHECKLIST.md](docs/OWNER-CHECKLIST.md).

**AI assistants that prepare new books:** follow [docs/ONBOARDING-PROTOCOL.md](docs/ONBOARDING-PROTOCOL.md).

## What is here now

The website and its [complete index](https://chrissath2-cloud.github.io/tie-textbook-library/index.json) always show what the library holds, with the number of books, chapters, pages and figures. Here on GitHub, every book has a folder in `content/`, named by subject, medium, standard and edition, for example `content/{subject}/em/std-04/pb-2024/`.

## How it works

- Every book has its own folder in `content/`: one PDF and one Markdown file for each chapter, one ZIP with the figures, and `book.json`, which records the edition, pages, checksums and version.
- After every upload, **Check the library** runs by itself. It checks every file and compares the books with what is online.
- **Publish the library** runs only when the owner presses the button. It checks again, builds the website and puts it online. Each published version gets a name such as `published/3`, so the owner can go back to it.
- **Check the live website** runs when the owner presses the button. It builds the website once more from the last published version, compares every page and file with the public one, and says whether a problem is in the website or somewhere else.
- An older version cannot replace a newer one by accident, and a withdrawn book cannot return by restoring its files. See [docs/ADDING-CONTENT.md](docs/ADDING-CONTENT.md).
- New subjects, standards, mediums and resource types appear on the website by themselves when their folders are added. No page, menu or index is edited by hand.

| Folder or file | What it is for |
| --- | --- |
| `content/` | The books |
| `library.json` | Name, permission statement, search engine setting, optional fixed web address |
| `taxonomy.json` | Display names of subjects, levels, mediums, resource types and languages |
| `ledger/` | Every identifier ever used, and the list of books taken off the site on purpose |
| `schemas/` | The rules for `book.json` |
| `site/` | Styles, scripts and typeface of the website |
| `tools/` | The checks, the website builder, the live check, the update and withdrawal tools and their tests. They need only Python 3.12 or newer |
| `tools/onboard.py` | The tools that turn original PDFs into a book of the library. They need more programs, which `setup` gets. GitHub does not need them |
| `docs/ONBOARDING-PROTOCOL.md` | The fixed way from original PDFs to an update package, and the plan for the time when the website is full |
| `docs/MASTER-PROMPT.md`, `docs/OWNER-CHECKLIST.md` | What the owner copies into a new conversation, and what the owner does |
| `docs/ADDING-CONTENT.md` | The form of the files, versions, corrections and withdrawals |
| `docs/CHANGELOG.md` | What changed in each version of the library |

## Rights

The textbooks are the copyright of the Tanzania Institute of Education (TIE). See [LICENSE-NOTICE.md](LICENSE-NOTICE.md). This repository is public. Private, draft or incomplete material must never be uploaded here.
