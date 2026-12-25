# Adding new textbooks: checklist for the owner

You need no programming. Part 1 takes a few minutes. Part 2 takes about 15 minutes, most of it waiting.

## 1. Send the books

- [ ] Put the original PDFs of **one subject** into a folder. Two books at a time are best, for example the English and the Kiswahili book of one standard.
- [ ] Open each PDF and look quickly: is the cover there, the page with the ISBN, and the last page?
- [ ] You need permission to publish each of these books. If a book is not covered by your TIE permission, leave it out.
- [ ] Right-click the folder and choose **Compress to ZIP file**. No password. The names of the files do not matter.
- [ ] If the ZIP is too large to upload, make one ZIP for each book.
- [ ] Open a **new** Claude conversation, attach the ZIP and paste the prompt from [MASTER-PROMPT.md](MASTER-PROMPT.md).
- [ ] If Claude asks for the newest library: on GitHub press **Code**, then **Download ZIP**, and attach that file too.

You get two ZIP files and a report. Read in the report which books are finished, the result of the accuracy check, and what was left out. If Claude gives you a **progress** file, keep it with the textbook ZIP. You need both to go on.

## 2. Put the books online

- [ ] Extract the ZIP with **UPDATE_ONLY** in its name and open the folder `UPLOAD-THESE`.
- [ ] In GitHub Desktop choose your repository and press **Fetch origin**, and **Pull origin** if it appears.
- [ ] Menu **Repository**, then **Show in Explorer**. Copy everything inside `UPLOAD-THESE` into that folder. If Windows asks, choose **Replace the files in the destination**.
- [ ] GitHub Desktop shows as many changed files as `HOW-TO-UPLOAD.txt` says. If there are many more, stop, choose **Branch**, then **Discard all changes**, and start again.
- [ ] Write a short message, press **Commit to main**, then **Push origin**.
- [ ] On GitHub open **Actions** and wait for the green tick of **Check the library**.
- [ ] Choose **Publish the library**, press **Run workflow**, leave the text box empty. This is your approval.
- [ ] Wait ten minutes. Choose **Check the live website** and press **Run workflow**. A green tick means that every page and file online is the same as in your library.
- [ ] Open the website and look at one chapter of each new book. Press **Copy AI prompt** and try it with one question.

The ZIP with **PRIVATE** in its name never goes to GitHub. Keep it with your backups.

## What you never have to do

Write HTML, edit an index, change the menu or the home page, or upload old books again. The website makes all of that from the new files.

## If something is red

Nothing changes on the website while a check is red. Open the run, copy the message and send it to the Claude conversation that made the package. More help is in part 8 of [START-HERE.md](../START-HERE.md).
