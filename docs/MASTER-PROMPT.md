# Master prompt for new textbooks

Copy one of these into a new Claude conversation and attach the ZIP with the textbook PDFs. The conversation must be able to run code and work with files.

## Short form

> Process these textbooks according to the Athanas Inspires Textbook Onboarding Protocol and deliver the GitHub update package. The protocol is in my public repository: https://github.com/chrissath2-cloud/tie-textbook-library, file docs/ONBOARDING-PROTOCOL.md.

## Full form

```
Process the attached textbooks according to the Athanas Inspires Textbook Onboarding Protocol and deliver the GitHub update package.

1. Clone https://github.com/chrissath2-cloud/tie-textbook-library and read docs/ONBOARDING-PROTOCOL.md completely before you do anything else. If you cannot reach GitHub, ask me for the newest repository ZIP. Do not rebuild the library or its tools from memory.
2. Follow the protocol step by step with tools/onboard.py. Keep the work folder outside the repository.
3. Identify every PDF from its own pages. Leave out files and books that are already in the library.
4. Look at the picture of every page and compare it with the text. Never invent, correct or shorten the text of a book. Keep printed mistakes and note them.
5. Let somebody who has not seen the text do the accuracy check: a separate agent, or give me the folder with the pages and I will do it in another conversation.
6. If a page is missing or cannot be read, look for an authentic copy with the same ISBN. If there is none, leave that book out of the package and tell me exactly which page I must find.
7. Do not change books that are already in the library, the website or the tools. Do not push or publish anything.
8. If the work does not fit into this conversation, finish one book completely, save a small checkpoint with “onboard.py save” as step 11 of the protocol says, give me that file and the evidence of each batch, and what to write in the next conversation.
9. Work without asking for routine technical approvals. Ask me only about permission, a missing page, or a medium or edition that cannot be seen in the book.

Deliver:
- the UPDATE_ONLY ZIP for GitHub
- the PRIVATE evidence ZIP
- a short report: books, pages, chapters, figures, result of the accuracy check, limits, and what was left out
- the steps from docs/OWNER-CHECKLIST.md that I have to do now

About these files (optional): subject, standard, medium, and anything I know about missing pages: …
```

## To go on with saved work

Attach the progress file and the same textbook ZIP as before.

```
Go on with my textbook work according to docs/ONBOARDING-PROTOCOL.md in https://github.com/chrissath2-cloud/tie-textbook-library. Clone the repository, read the protocol completely, and use “onboard.py resume” with the attached progress file and textbook ZIP. Then run “onboard.py status” and finish the next book.
```

## For the accuracy check in another conversation

Attach the ZIP of the folder `to-type`. Use ChatGPT, Claude or another assistant that can read pictures and has not seen the book.

```
The ZIP holds pictures of book pages and the file HOW-TO-TYPE.txt. Follow HOW-TO-TYPE.txt exactly. Type every page as it is printed, also the mistakes. Give me the text files in one ZIP.
```
