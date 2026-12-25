# Changes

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
