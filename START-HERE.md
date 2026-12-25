# START HERE

This guide takes you from the ZIP file to a working website. You need a GitHub account and a computer with Chrome or Edge. Plan about 30 minutes for the first time.

You have two ZIP files. Only one of them goes to GitHub:

- `Athanas_Inspires_AI_Textbook_Library_V1.0.2_GitHub_Ready.zip`: upload what is inside.
- The ZIP with **PRIVATE** in its name: keep it on your own computer and in your own backup. **Never upload it.** Everything in a public repository can be seen and copied by anyone, and deleting it later does not remove it from the history.

**Is the library already online?** Yours is, at https://chrissath2-cloud.github.io/tie-textbook-library/ Then skip parts 1 to 5. Use the small update package and part 7. The complete ZIP is your backup, and the way to start again if the repository is ever lost. Keep only the newest complete ZIP, because older files must not be uploaded again.

## 1. Create the repository

1. Sign in at github.com. Press the **+** at the top right, then **New repository**.
2. Repository name: `tie-textbook-library`. The name becomes part of the web address, so keep it as it is.
3. Choose **Public**. GitHub's free plan publishes websites only from public repositories.
4. Turn on **Add a README file**.
5. Press **Create repository**.

## 2. Turn on the website

1. In the repository, open **Settings**, then **Pages** in the menu on the left.
2. Under **Build and deployment**, set **Source** to **GitHub Actions**. Nothing else is needed here. Ignore the suggested templates.

## 3. Upload the files

1. On your computer, right-click the GitHub Ready ZIP and choose **Extract All**.
2. Open the extracted folder until you see `content`, `docs`, `tools`, `README.md` and the other items. There is also a folder named `.github`. It must be uploaded too, because it holds the publishing buttons.
3. Install the free program **GitHub Desktop** (desktop.github.com) and sign in with your GitHub account.
4. In GitHub Desktop choose **File**, then **Clone repository**. Choose your new repository and press **Clone**.
5. Open the menu **Repository** and choose **Show in Explorer**. Copy everything from the extracted folder into the folder that opens: the items themselves, not the folder around them. Replace files when Windows asks.
6. Go back to GitHub Desktop. Write a short message at the bottom left, for example “First version”, press **Commit to main**, and then press **Push origin**. A slow connection needs some time.

## 4. Check

1. Open the **Actions** tab. A run named after your message appears under **Check the library**.
2. Wait for the green tick. It takes one to three minutes.
3. A red cross means that something is missing or damaged. Open the run and read the list. It names the file and says what to do, usually to upload that file again.

If the **Actions** tab shows no run, the `.github` folder was not uploaded. Copy that folder again and push once more.

## 5. Publish

1. In **Actions**, choose **Publish the library** on the left.
2. Press **Run workflow**. Leave the text box empty. Press the green **Run workflow** button.
3. Wait for three green ticks: Check and build, Put it online, Record this version.
4. Open **Settings**, then **Pages**, to see your address. It looks like this: `https://chrissath2-cloud.github.io/tie-textbook-library/`

This button is your approval. Nothing goes online without it.

## 6. Get your permanent AI links

1. Open the website, then a book, then a chapter.
2. Press **Copy AI prompt** and paste it into ChatGPT, Claude or another AI tool. Write your request at the end.
3. Press **Copy AI link** when you want only the address.

Every level of the library has these buttons, so choose the smallest level that holds what you need:

| You need | Open this page and press **Copy AI prompt** |
| --- | --- |
| One chapter | The chapter |
| One book | The book |
| All books of one standard, medium or subject | The page of that standard, medium or subject |
| All books | The home page |

**Copy JSON index link** gives the address of a list that programs can read. It names every book, chapter and file of that level. The complete list of the whole library is `https://chrissath2-cloud.github.io/tie-textbook-library/index.json`.

An AI tool should read the web page, the text file or the Markdown file. They have the same words, the ISBN and the printed page numbers. The PDF is for looking at the pages and pictures. Do not use it for citations.

The address of a chapter stays the same when the chapter is corrected. The parts are always in the same order:

`https://chrissath2-cloud.github.io/tie-textbook-library/science/em/std-04/pb-2024/ch-03/`

| Part | Meaning |
| --- | --- |
| `science` | Subject |
| `em` or `km` | English medium or Kiswahili medium |
| `std-04` | Standard Four |
| `pb-2024` | Pupil’s book, 2024 edition |
| `ch-03` | Chapter Three |

Check that the AI has really read the chapter. The prompt asks it to name the link it opened and to quote the first sentence. Compare that sentence with the chapter page.

## 7. Add later packages

Every later package is a ZIP with only new or changed files.

**With GitHub Desktop**

1. Extract the ZIP and open the folder `UPLOAD-THESE`.
2. In GitHub Desktop, choose your repository and press **Fetch origin**. If the button then says **Pull origin**, press it too.
3. Open the menu **Repository** and choose **Show in Explorer**.
4. Copy everything that is inside `UPLOAD-THESE` into the folder that opens. When Windows asks, choose **Replace the files in the destination**.
5. Go back to GitHub Desktop. The **Changes** tab shows the number of files that `HOW-TO-UPLOAD.txt` names. If it shows many more, stop and choose **Branch**, then **Discard all changes**, and start again at step 2.
6. Write a short message at the bottom left, press **Commit to main**, and then press **Push origin**.

You can also upload everything inside `UPLOAD-THESE` on the GitHub website: **Add file**, then **Upload files**, and drag it onto the page. GitHub takes 100 files at a time there.

**Then, on GitHub**

1. Wait for the green tick under **Check the library**.
2. Publish, as in part 5.
3. Wait ten minutes. Then open **Actions**, choose **Check the live website** and press **Run workflow**. It compares every page and file on the website with your library and tells you whether anything is missing, old or changed.

**New textbooks.** Follow [docs/OWNER-CHECKLIST.md](docs/OWNER-CHECKLIST.md). You send the original PDFs in a ZIP together with the prompt from [docs/MASTER-PROMPT.md](docs/MASTER-PROMPT.md), and you get an update package back. The new subjects, standards and books appear on the website by themselves.

A package that was made for an older version of a book is refused by the check, so it cannot overwrite newer work.

Upload one package, publish it, and only then upload the next one.

## 8. When something goes wrong

**The check shows a red cross.** The website has not changed. Read the message, upload the named file again, and wait for the new check. To see the whole list, open the run and look at the summary.

**A mistake is already online.**

1. In **Actions**, open **Publish the library** and press **Run workflow**.
2. In the text box, type the last good version, for example `published/3`. You find the names under **Code**, in the branch menu, on the **Tags** tab.
3. Press **Run workflow**. The website goes back to that version. Books that were withdrawn later stay off.
4. The wrong files are still in the repository. Upload the corrected files, wait for the green tick, and publish with an empty text box.

**The check says “this is the older version”, or “the files of an OLDER library package were uploaded”.** You uploaded an old package over a newer one. Upload the newest package again. To put an older version online on purpose, use the text box as described above. Never upload old files for that.

**You deleted or replaced files by accident.** Upload the files from your **newest** full package again, and after it any later update packages in their order. If a book was taken off the site since then, the check shows a red cross. Put its record back (the check prints the line to copy) and delete the folder of that book again, as in part 9. Keep every ZIP you receive in one folder with a backup. With the free program GitHub Desktop you can also open **History**, right-click the wrong change and choose **Revert changes in commit**.

**An AI tool says that it cannot open a link.** Find out where the fault is before you change anything.

1. Open the link yourself. If it opens, the website works.
2. In **Actions**, run **Check the live website**. A green tick means that every page and file is online and correct. The limit is then in the AI tool or its network.
3. A red cross comes with a list of addresses and what is wrong with them. If you published less than ten minutes ago, wait and run it again. Otherwise publish again.
4. For the AI tool, try the next link in the prompt, or attach the text file of the chapter. The page **Use with AI** on the website explains the usual messages.

ChatGPT is a special case. It opens by itself only the exact addresses that it already knows from the public web, and can ask you to confirm the others. See `search_engines` in part 10.

**The run stops at “Read the website address”.** The website is not turned on. Do part 2 again.

**The record is missing.** This message appears when the website is online but no `published/…` name exists. Open **Releases**, then **Draft a new release**. Press the tag menu, type `published/1` (or the next free number), choose **Create new tag** and target `main`, and publish the release. Do this only when the files in the repository are the same as the ones online.

**A private file was uploaded by mistake.** Treat it as seen by others. Deleting the file does not remove it from the history. If it is serious, delete the whole repository (**Settings**, at the bottom of **General**) and upload the clean library again.

## 9. Take a book off the site

Use this when permission for a book ends, or when a book must leave the library for another reason. Both steps are needed.

1. Open the folder `ledger`, then the file `withdrawals.json`, and press the pencil. Write the record between the square brackets, with your own identifier, date and reason. The date has the form year-month-day. If there are records already, put a comma after the last one and write the new one below it.

   ```json
   "withdrawals": [
     {"id": "science-std-04-em-pb-2024", "date": "2027-03-01", "reason": "The publisher asked for it"}
   ]
   ```

   This file is public, so write no names or private details in the reason. Press **Commit changes**.
2. Open the folder of the book, for example `content/science/em/std-04/pb-2024`. Open the menu with three dots at the top right, choose **Delete directory**, and press **Commit changes**. Between step 1 and step 2 the check shows a red cross. That is expected.
3. Wait for the green tick, then publish with an empty text box.

The website then has no page, file, search result or AI link of that book. Its old address only says that the book is no longer in the library. The ZIP and PDF downloads on **Releases** are turned into drafts, which visitors cannot open. Never delete the record. It keeps the book off the site when old files are uploaded again or when you go back to an earlier version.

If the run ends with “may still be public”, open **Releases** and delete the releases that begin with the identifier of the book.

**If it is urgent**, first open **Settings**, then **Pages**, press the three dots beside the address and choose **Unpublish site**. The whole website goes offline until you publish again.

**What this cannot do.** The files leave the website and the downloads, but not the history of the public repository. Anyone who knows how can still open old versions there, and nobody can call back copies that people or AI companies already have. If the files must also leave GitHub, do this:

1. Download the newest repository (**Code**, then **Download ZIP**) after the book was taken off. Extract it.
2. Delete the old repository (**Settings**, at the bottom of **General**).
3. Create a new one with the same name and follow parts 1 to 5 with the downloaded files. The addresses stay the same. The names `published/…` start again from 1.

Copies that other people made on GitHub (forks) stay with them. Ask them to delete those copies.

**One chapter only.** Ask the person or AI assistant who prepares your packages. It needs a small update package.

**Permission comes back.** Uploading the old files does not work, on purpose. Ask for an update package that brings the book back with a new version number, a date and a reason. `docs/ADDING-CONTENT.md` explains how to make it.

## 10. Settings you may change

Open `library.json` in the repository and press the pencil.

- `search_engines`: `hide` asks Google and other search engines not to list the site. People and AI tools with a link can still open it. Write `show` when you want the library to be found by search. That may also help tools such as ChatGPT, which know addresses from the public web, but nobody can promise it.
- `permission_reference`: the number and date of your TIE permission letter, if you want it shown on the About page.
- `contact`: an e-mail address or web page for questions.

Publish again after a change.

## 11. Your own address later

When you are ready for `library.athanasinspires.co.tz`:

1. In **Settings**, then **Pages**, write the address under **Custom domain** and press **Save**.
2. With the company that manages your domain, add a `CNAME` record for `library` that points to `chrissath2-cloud.github.io`, without the repository name.
3. Wait until GitHub shows that the domain works. This can take up to 24 hours. Then turn on **Enforce HTTPS**.
4. Publish again. Every link and prompt on the website then uses the new address. GitHub sends visitors from the old address to the new one.
