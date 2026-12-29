# How AI tools get the books

All of this is made by the normal build, so a new book gets it with no extra step.

* **Copy for AI** (`choose/` page): copies the textbook text itself, with a mark at every printed page. Works in any AI tool.
* **Links**: only for AI that can open web pages (a browsing AI or a browser assistant). Ordinary chat often cannot.
* **`map.txt`** (one per book): chapters, pages, topics and the text address of each.
* **Parts**: a long chapter is also published as `<chapter>-part-N.txt`, cut only between pages.
* **Picture descriptions**: add `descriptions/<book-id>.json`. Only entries with `"status": "reviewed"` and a `reviewed_by` name are published, marked "Added by the library". Drafts stay out of this repository.

```json
{"figures": {"<picture file name>.jpg": {"text": "...", "status": "reviewed", "reviewed_by": "Name"}}}
```
