# Athanas Inspires AI Textbook Library

Tanzania school textbooks, chapter by chapter, in forms that people and AI tools can open, read and cite by page.

**Owner:** start with [START-HERE.md](START-HERE.md).

## What is here now

| Book | Medium | Chapters | Pages | Folder |
| --- | --- | --- | --- | --- |
| Science Pupil’s Book Standard Three (2023) | English | 5 | 106 | `content/science/em/std-03/pb-2023` |
| Science Pupil’s Book Standard Four (2024) | English | 6 | 162 | `content/science/em/std-04/pb-2024` |
| Sayansi Kitabu cha Mwanafunzi Darasa la Tatu (2023) | Kiswahili | 5 | 113 | `content/science/km/std-03/pb-2023` |
| Sayansi Kitabu cha Mwanafunzi Darasa la Nne (2024) | Kiswahili | 6 | 170 | `content/science/km/std-04/pb-2024` |

The website always lists what is really in `content/`, so use it as the up-to-date list.

## How it works

- Every book has its own folder in `content/`: one PDF and one Markdown file for each chapter, one ZIP with the figures, and `book.json`, which records the edition, pages, checksums and version.
- After every upload, **Check the library** runs by itself. It checks every file and compares the books with what is online.
- **Publish the library** runs only when the owner presses the button. It checks again, builds the website and puts it online. Each published version gets a name such as `published/3`, so the owner can go back to it.
- An older version cannot replace a newer one by accident, and a withdrawn book cannot return by restoring its files. See [docs/ADDING-CONTENT.md](docs/ADDING-CONTENT.md).
- New subjects, standards, mediums and resource types appear on the website by themselves when their folders are added.

| Folder or file | What it is for |
| --- | --- |
| `content/` | The books |
| `library.json` | Name, permission statement, search engine setting, optional fixed web address |
| `taxonomy.json` | Display names of subjects, mediums and resource types |
| `ledger/` | Every identifier ever used, and the list of books taken off the site on purpose |
| `schemas/` | The rules for `book.json` |
| `site/` | Styles, scripts and typeface of the website |
| `tools/` | The checks, the website builder, the update and withdrawal tools and their tests. They need only Python 3.12 or newer |
| `docs/ADDING-CONTENT.md` | How to prepare new books, for people and AI assistants |
| `docs/CHANGELOG.md` | What changed in each version of the library |

## Rights

The textbooks are the copyright of the Tanzania Institute of Education (TIE). See [LICENSE-NOTICE.md](LICENSE-NOTICE.md). This repository is public. Private, draft or incomplete material must never be uploaded here.
