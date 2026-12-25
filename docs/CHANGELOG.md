# Changes

## 1.0.2 (25 December 2026)

Better access for AI tools, after ChatGPT and Claude had read all four books on the live website. No book was changed. All four stay at version 1.0.1, and every address stays the same.

**Three findings from the live test**

- `index.json` at the top of the site is now the complete index: every subject, medium, standard, book and chapter, with ISBN, printed pages and all addresses. The old fields are still there.
- All prompts explain both forms of the page mark, such as `[Page 16]` and `[Page 16 | PDF page 1 | source PDF page 20]`, in English and Kiswahili.
- Prompts, indexes and pages offer the web page, the text and the Markdown file first. The PDF comes last and is described as the page pictures. The prompts say which printed page PDF page 1 is.

**Also new**

- Book, standard, medium, subject and library prompts now give the copies on GitHub too, for tools that cannot reach the website.
- **Check the live website** in Actions builds the website once more from the last published version and compares every page, text, index and file with the public one. It finds missing books and chapters, an old website that was not replaced, and changed words. Books that were withdrawn and earlier versions that were published again are understood. Faults of the website, short breaks and limits of the network are told apart.
- The page “Use with AI” explains the usual messages of AI tools and what to do.
- Text files start with the printed pages, all addresses and an explanation of the page marks.
- Update packages come with steps for GitHub Desktop.
- `llms.txt`, the AI page and the prompts stay short when the library grows.
- A book without an ISBN is described as such in the prompts.
- The guide in every update package names one number of files.

**Adding books**

- `docs/ONBOARDING-PROTOCOL.md` is the fixed way from original PDFs to an update package, with the tools in `tools/onboard.py`. `docs/MASTER-PROMPT.md` starts it in any new conversation, and `docs/OWNER-CHECKLIST.md` shows the owner’s part.
- Subjects, levels, kinds of resources and languages come from `taxonomy.json`. The code knows none of them. Several references for one subject and level are possible, for example `ref-atlas`.
- Sums keep their columns, pictures without a number can be shown, and books in French, Arabic and Chinese get their own language mark, direction and search.
- The home page, the pages of subjects, mediums and standards, and the indexes show the numbers of books, chapters, pages and figures.
- A number that a printed book itself skips can be recorded with its reason.
- A plan for the time when the website is full: a second free website, without moving any book (`new-shelf`).
- The list of books in `README.md`, which had to be edited by hand, was removed.

## 1.0.1 (25 December 2026)

Corrections after an independent review of 1.0.

**Publishing**

- An older version of a book can no longer replace a newer one by accident. Going back on purpose still works with the text box of **Publish the library**.
- A withdrawn book or chapter stays off the website, the downloads and every earlier version that is published again. Records in `ledger/withdrawals.json` are permanent. A controlled way to bring a book back was added.
- Chapters can be withdrawn from any place in a book.
- An old library package that is uploaded over a newer one is refused, also when it brings its own old checks.
- Update packages that are finished no longer stop the publishing after going back, or in a new repository.
- New command: `tools/withdrawals.py`.

**Website**

- The home, subject, medium, standard and latest-edition pages now have **Copy AI link**, **Copy AI prompt** and **Copy JSON index link**. Book pages have the JSON link too.
- Book pages show the accuracy check apart from the agreement between reading programs.

**Books, all four now version 1.0.1**

- The certificate page of each book had its heading twice. It is now written once, as printed.
- Standard Four, both languages: words printed inside Figures 17 and 18 of Chapter One were added.
- Science Standard Three, Chapter Three: one more “Light” label was added to a figure.
- The note at the top of each file explains two conventions: repeated headings in tables, and the colon in word lists.
- No other sentence of the books was changed.

## 1.0.0 (25 December 2026)

First version, with four Science textbooks for Standards Three and Four.
