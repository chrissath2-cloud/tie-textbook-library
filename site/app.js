/* Copy buttons and search. Everything else on the site works without JavaScript. */
(function () {
  "use strict";

  function copy(text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
    return new Promise(function (done, fail) {
      var t = document.createElement("textarea");
      t.value = text;
      t.style.position = "fixed";
      t.style.opacity = "0";
      document.body.appendChild(t);
      t.select();
      var ok = false;
      try { ok = document.execCommand("copy"); } catch (e) { /* handled below */ }
      t.remove();
      ok ? done() : fail();
    });
  }

  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-copy], [data-copy-from]");
    if (!b) return;
    var from = b.dataset.copyFrom && document.getElementById(b.dataset.copyFrom);
    var text = from ? from.value : b.dataset.copy;
    var said = b.parentElement.querySelector(".said");
    copy(text).then(function () {
      said.textContent = b.dataset.done;
    }, function () {
      /* No clipboard: show the text so it can be selected by hand. */
      var box = from || document.createElement("textarea");
      if (!from) { box.value = text; box.rows = 2; b.parentElement.after(box); }
      box.hidden = false;
      var d = box.closest("details");
      if (d) d.open = true;
      box.focus();
      box.select();
      said.textContent = "Press Ctrl+C to copy";
    });
    clearTimeout(said.timer);
    said.timer = setTimeout(function () { said.textContent = ""; }, 4000);
  });

  var form = document.getElementById("search");
  if (!form) return;
  var base = form.dataset.base, box = document.getElementById("results"), input = form.q, index = null, shards = {}, turn = 0;
  var KIND = { topic: "Topic", task: "Activity or exercise", figure: "Figure", table: "Table", term: "Vocabulary" };

  function plain(s) { return s.toLowerCase().replace(/[’‘']/g, "").normalize("NFD").replace(/[\u0300-\u036f\u0640\u064b-\u0652]/g, ""); }
  function words(s) { return (plain(s).match(/[a-z0-9]+|[\u0600-\u06ff]+|[\u4e00-\u9fff]/g) || []); }
  function get(u) { return fetch(u).then(function (r) { if (r.ok) return r.json(); if (r.status === 404) return {}; throw new Error(r.status); }); }
  function load() { return index ? Promise.resolve(index) : get(base + "index.json").then(function (d) { return (index = d); }); }
  function shard(w) { var k = /^[a-z]/.test(w) ? w.slice(0, 2) : "u" + ("000" + w.charCodeAt(0).toString(16)).slice(-4); return shards[k] || (shards[k] = get(base + "w/" + k + ".json")); }

  function el(tag, text, cls) { var n = document.createElement(tag); if (text != null) n.textContent = text; if (cls) n.className = cls; return n; }
  function place(p) { var g = index.pages[p], part = index.parts[g[0]]; return { url: part[2] + "#p" + g[1], page: g[1], topic: g[2], part: part[1], book: index.books[part[0]][0], b: part[0] }; }
  function list(title, rows) {
    box.append(el("h2", title));
    var ul = el("ul", null, "hits");
    rows.forEach(function (r) {
      var li = el("li"), a = el("a", r[0]);
      a.href = r[1];
      li.append(a, el("small", r[2]));
      ul.append(li);
    });
    box.append(ul);
  }

  function run(q) {
    var ws = words(q), my = ++turn;
    if (!ws.length) { box.replaceChildren(); return; }
    box.replaceChildren(el("p", "Searching…"));
    var long = ws.filter(function (w) { return /^([a-z]{3,}|[\u0600-\u06ff]{2,}|[\u4e00-\u9fff])$/.test(w); });
    Promise.all([load()].concat(long.map(shard))).then(function (got) {
      if (my !== turn) return;
      var titles = index.items.filter(function (i) { var t = words(i[0]); return ws.every(function (w) { return t.some(function (x) { return x.indexOf(w) === 0; }); }); });
      var pages = null;
      long.forEach(function (w, n) {
        var s = got[n + 1], set = {};
        Object.keys(s).forEach(function (k) { if (k.indexOf(w) === 0) s[k].forEach(function (p) { set[p] = 1; }); });
        pages = pages ? pages.filter(function (p) { return set[p]; }) : Object.keys(set).map(Number);
      });
      pages = (pages || []).sort(function (a, b) { return a - b; });
      box.replaceChildren();
      if (!titles.length && !pages.length) {
        box.append(el("p", "Nothing found for “" + q + "”. Try one word, or the word used in the book: Kiswahili for Kiswahili-medium books, English for English-medium books."));
        return;
      }
      if (titles.length) list("Topics, activities and figures (" + titles.length + ")", titles.slice(0, 40).map(function (i) { var p = place(i[2]); return [i[0], p.url, KIND[i[1]] + ", page " + p.page + ". " + p.part + ". " + p.book]; }));
      if (pages.length) list("Pages with these words (" + pages.length + ")", pages.slice(0, 60).map(function (n) { var p = place(n); return ["Page " + p.page + (p.topic ? ": " + p.topic : ""), p.url, p.part + ". " + p.book]; }));
      if (titles.length > 40 || pages.length > 60) box.append(el("p", "Only the first results are shown. Add another word to narrow the search."));
    }).catch(function () {
      if (my === turn) box.replaceChildren(el("p", "The search could not load. Check the connection and try again, or use the topic indexes below."));
    });
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var q = input.value.trim();
    history.replaceState(null, "", q ? "?q=" + encodeURIComponent(q) : location.pathname);
    run(q);
  });
  var start = new URLSearchParams(location.search).get("q");
  if (start) { input.value = start; run(start); }
})();
