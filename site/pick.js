/* "Copy text for AI": the teacher picks books, chapters, topics or pages and a task; the browser copies a short prompt with exactly those pages.
   Works in any AI tool, because nothing has to be opened from the web. The same functions run in the tests. */
(function () {
  "use strict";
  var MARK = /^\*\*\[(?:Page|Ukurasa) ([^\s|\]]+)[^\]]*\]\*\*$/gm;
  var NOTES = /^## (Library notes|Maelezo ya maktaba)[^\n]*$/m;
  var LONG = 60000;

  /* A chapter text file -> its printed pages in order: [{n, text}]. The library's notes at the end are not textbook pages. */
  function pages(file) {
    var body = file.replace(/\r\n/g, "\n"), end = body.search(NOTES);
    if (end >= 0) body = body.slice(0, end);
    var out = [], m, last = null, at = 0;
    MARK.lastIndex = 0;
    while ((m = MARK.exec(body))) {
      if (last !== null) out.push({ n: last, text: body.slice(at, m.index).trim() });
      last = m[1];
      at = MARK.lastIndex;
    }
    if (last !== null) out.push({ n: last, text: body.slice(at).trim() });
    return out;
  }

  /* "12-15, 20" -> ["12","13","14","15","20"]; null when it cannot be read. */
  function range(s) {
    var out = [], parts = String(s).split(/[,;]+/), i, m, a, z, k;
    for (i = 0; i < parts.length; i++) {
      if (!parts[i].trim()) continue;
      m = /^\s*(\d+)\s*(?:[-–—]\s*(\d+)\s*)?$/.exec(parts[i]);
      if (!m) return null;
      a = +m[1];
      z = m[2] ? +m[2] : a;
      if (z < a || z - a > 400) return null;
      for (k = a; k <= z; k++) if (out.indexOf(String(k)) < 0) out.push(String(k));
    }
    return out;
  }

  /* The pages of a topic and all its subtopics: from its own page to the page where the next topic of the same or a higher level starts. */
  function topicPages(topics, k, all) {
    var a = all.indexOf(String(topics[k].page)), n = k + 1;
    while (n < topics.length && (topics[n].level || 1) > (topics[k].level || 1)) n++;
    var z = n < topics.length ? all.indexOf(String(topics[n].page)) : all.length - 1;
    return a < 0 ? [] : all.slice(a, Math.max(a, z) + 1);
  }

  /* Typed pages that no chapter of the book holds. */
  function notFound(typed, lists) {
    return typed.filter(function (n) { return !lists.some(function (all) { return all.indexOf(n) >= 0; }); });
  }

  /* ["3","4","5","9"] -> "3–5, 9" */
  function spans(list) {
    var out = [], a = null, z = null;
    list.map(Number).sort(function (x, y) { return x - y; }).concat([NaN]).forEach(function (n) {
      if (a !== null && n === z + 1) { z = n; return; }
      if (a !== null) out.push(a === z ? String(a) : a + "–" + z);
      a = z = n;
    });
    return out.join(", ");
  }

  /* One clear sentence for everything that was asked for and could not be included. */
  function warnings(books) {
    var out = [];
    books.forEach(function (b) {
      var who = b.title + (b.level_name ? " (" + b.level_name + ")" : "") + ": ";
      if (b.missing && b.missing.length) out.push(who + "page(s) " + spans(b.missing) + " are not in its chapters and are NOT included.");
      if (b.lost && b.lost.length) out.push(who + "the pages of topic(s) " + b.lost.join("; ") + " could not be found and are NOT included.");
      if (!b.chapters.length) out.push(who + "nothing is included from this book.");
    });
    return out;
  }

  /* When a page stops in the middle of a sentence, the rest of that sentence from the next page. */
  function rest(page, next) {
    var lines = page.text.split("\n").filter(function (x) { return x.trim() && !/^(!\[|>|\*\*Figure|\*\*Kielelezo|_)/.test(x); });
    var tail = lines.length ? lines[lines.length - 1].trim() : "";
    if (!next || !tail || /^(#|\||[-*] |\d+\.)/.test(tail) || /[.?!:;)"”’\]*_]$/.test(tail)) return "";
    var first = next.text.split("\n").filter(function (x) { return x.trim() && !/^(!\[|>)/.test(x); })[0] || "";
    if (!/^[a-zà-ÿ(,;]/.test(first.trim())) return "";
    var m = /^.*?[.?!](?=\s|$)/.exec(first.trim());
    return m ? m[0] : first.trim();
  }

  /* The chosen pages of one chapter with short page marks. */
  function excerpt(list, wanted, sw) {
    var mark = sw ? "uk. " : "p. ", out = [];
    list.forEach(function (p, i) {
      if (wanted && wanted.indexOf(p.n) < 0) return;
      var text = p.text.replace(/!\[[^\]]*\]\(([^)\s]+)\)/g, (sw ? "[Picha: " : "[Picture: ") + "$1]");
      out.push("[" + mark + p.n + "]\n" + text);
      var next = list[i + 1];
      if (next && wanted && wanted.indexOf(next.n) < 0) {
        var more = rest(p, next);
        if (more) out.push("[" + mark + next.n + (sw ? ", mwisho wa sentensi]" : ", end of the sentence]") + "\n" + more);
      }
    });
    return out.join("\n\n");
  }

  var CORE = {
    en: "You help a Tanzanian primary school teacher. Use only the textbook text below.\n- If something is not in it, say \"Not in this text\". Do not fill gaps from memory.\n- After each question, answer or fact group give a short citation (book letter, p. N). Do not quote more than the task needs.\n- Use the book's language and terms.\n- If you need a picture and cannot see it, say so.",
    sw: "Unamsaidia mwalimu wa shule ya msingi Tanzania. Tumia maandishi ya kitabu yaliyo hapa chini tu.\n- Kama jambo halimo, sema \"Halimo katika maandishi haya\". Usijaze kwa kumbukumbu.\n- Baada ya kila swali, jibu au kundi la hoja weka rejeo fupi (herufi ya kitabu, uk. N). Usinukuu zaidi ya kinachohitajika.\n- Tumia lugha na istilahi za kitabu.\n- Ukihitaji picha usiyoiona, sema hivyo."
  };
  var TASKS = [
    ["exam", "Examination", "Mtihani", "Set an examination with mixed question types and marks. No answers in the paper.", "Tunga mtihani wenye aina mbalimbali za maswali na alama. Usiweke majibu kwenye karatasi."],
    ["test", "Short test", "Jaribio", "Set a short test with marks.", "Tunga jaribio fupi lenye alama."],
    ["marking", "Marking scheme", "Mwongozo wa kusahihisha", "Make a marking scheme: answer, marks, page. Say which answers are your own judgement for me to check.", "Andaa mwongozo wa kusahihisha: jibu, alama, ukurasa. Onyesha majibu yaliyotokana na uamuzi wako ili niyahakiki."],
    ["notes", "Teaching notes", "Maelezo ya somo", "Write teaching notes: objectives, key points, board summary, check questions.", "Andika maelezo ya somo: malengo, hoja kuu, muhtasari wa ubaoni, maswali ya kupima."],
    ["homework", "Homework", "Kazi ya nyumbani", "Set homework for about 20 minutes, with answers separate.", "Tunga kazi ya nyumbani ya dakika 20 hivi, majibu yakiwa pembeni."],
    ["revision", "Revision exercises", "Marudio", "Make a revision sheet: key points, practice questions, answers at the end.", "Andaa karatasi ya marudio: hoja kuu, maswali ya mazoezi, majibu mwishoni."],
    ["quiz", "Online quiz", "Chemsha bongo mtandaoni", "Make an online quiz with an answer and page for each question.", "Andaa chemsha bongo ya mtandaoni yenye jibu na ukurasa kwa kila swali."],
    ["game", "Educational game", "Mchezo wa kielimu", "Design an educational game; give the page for each item.", "Buni mchezo wa kielimu; onyesha ukurasa wa kila kipengele."],
    ["app", "Interactive application", "Programu shirikishi", "Build an interactive learning activity; give the page for each item.", "Unda zoezi shirikishi la kujifunza; onyesha ukurasa wa kila kipengele."],
    ["custom", "My own request", "Ombi langu", "", ""]
  ];
  var LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";

  function instruction(task, details, format, sw) {
    var t = TASKS.filter(function (x) { return x[0] === task; })[0], lines = [(sw ? "Kazi: " : "Task: ") + (t[sw ? 4 : 3] || "")];
    if (details.trim()) lines.push((sw ? "Maelezo: " : "Details: ") + details.trim());
    lines.push(format.trim() ? (sw ? "Muundo wa matokeo: " : "Output format: ") + format.trim()
      : (sw ? "Muundo wa matokeo: chagua unaofaa kazi hii; uliza kama ni muhimu." : "Output format: choose what suits the task; ask me if it matters."));
    return lines.join("\n");
  }

  /* books: [{title, isbn, language, chapters: [{label, list, wanted}]}] */
  function compose(books, task, details, format) {
    var sw = books.every(function (b) { return b.language === "sw"; }), gaps = [];
    books.forEach(function (b) { if (b.missing && b.missing.length) gaps.push(b.title + ": " + spans(b.missing)); });
    var out = [CORE[sw ? "sw" : "en"], instruction(task, details, format, sw), "TIE © — " + (sw ? "maandishi kutoka Maktaba ya Athanas Inspires." : "text from the Athanas Inspires textbook library.")];
    if (gaps.length) out.push((sw ? "Kurasa hizi ziliombwa lakini hazipo hapa, sema hivyo ukizihitaji: " : "These pages were asked for but are not here; say so if you need them: ") + gaps.join("; "));
    books.forEach(function (b, i) {
      out.push("=== " + (sw ? "Kitabu " : "Book ") + LETTERS[i % 26] + (i >= 26 ? Math.floor(i / 26) : "") + ": " + b.title + (b.isbn ? " (ISBN " + b.isbn + ")" : "") + " ===");
      b.chapters.forEach(function (c) {
        var text = excerpt(c.list, c.wanted, sw);
        if (text) out.push("## " + c.label + "\n\n" + text);
      });
    });
    return out.join("\n\n") + "\n";
  }

  var api = { notFound: notFound, spans: spans, warnings: warnings, pages: pages, range: range, topicPages: topicPages, excerpt: excerpt, compose: compose, instruction: instruction, TASKS: TASKS, CORE: CORE };
  if (typeof module !== "undefined") { module.exports = api; return; }

  var root = document.getElementById("pick"), form = document.getElementById("choose");
  if (!root || !form) return;
  var data = JSON.parse(document.getElementById("choose-data").textContent);
  var $ = function (id) { return document.getElementById(id); };
  var cache = {}, state = {}, current = "", turn = 0;

  function el(tag, text, attrs) {
    var n = document.createElement(tag);
    if (text) n.textContent = text;
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    return n;
  }
  function get(u, as) { return cache[u] || (cache[u] = fetch(u).then(function (r) { if (!r.ok) throw new Error(r.status); return r[as](); }).catch(function (e) { delete cache[u]; throw e; })); }
  function local(u) { return u.indexOf(data.base) === 0 ? form.dataset.root + u.slice(data.base.length) : u; }
  function tick(label, checked, on) {
    var l = el("label"), i = el("input", "", { type: "checkbox" });
    i.checked = checked;
    i.addEventListener("change", function () { on(i.checked); });
    l.append(i, " " + label);
    return l;
  }

  function chapters(b, box) {
    var s = state[b.id], base = local(b.url);
    box.textContent = "Loading…";
    Promise.all([get(base + "index.json", "json"), get(base + "topics.json", "json")]).then(function (got) {
      box.textContent = "";
      s.parts = got[0].parts.filter(function (p) { return p.kind !== "front"; });
      var pagesBox = el("input", "", { type: "text", inputmode: "numeric", placeholder: "e.g. 12-15, 20", "aria-label": "Pages of " + b.title });
      pagesBox.value = s.pages;
      pagesBox.addEventListener("input", function () { s.pages = pagesBox.value; refresh(); });
      var line = el("p", "Tick chapters or topics, or type page numbers: ");
      line.append(pagesBox);
      box.append(line);
      s.parts.forEach(function (p) {
        var row = el("div"), found = got[1].parts.filter(function (x) { return x.id === p.id; })[0];
        var topics = found ? found.items.filter(function (i) { return i.kind === "topic"; }) : [];
        row.append(tick((p.label ? p.label + ": " : "") + p.title + " (pages " + p.printed_pages.join("–") + ")", !!s.chapters[p.id], function (v) { s.chapters[p.id] = v; refresh(); }));
        if (topics.length) {
          var d = el("details");
          d.append(el("summary", "Topics"));
          topics.forEach(function (t, k) {
            var key = p.id + "#" + k;
            d.append(tick("— ".repeat((t.level || 1) - 1) + t.title + " (p. " + t.page + ")", !!s.topics[key], function (v) { if (v) s.topics[key] = { part: p.id, k: k }; else delete s.topics[key]; refresh(); }));
          });
          s.titles[p.id] = topics;
          row.append(d);
        }
        box.append(row);
      });
      refresh();
    }).catch(function () { box.textContent = "This book could not load. Check the connection, then untick and tick it again."; });
  }

  /* The books on offer follow the medium, standard and subject ticks above. */
  function offer() {
    var ticked = function (n) { return Array.prototype.map.call(form.querySelectorAll("input[name=" + n + "]:checked"), function (i) { return i.value; }); };
    var c = { medium: form.querySelector("input[name=medium]:checked").value, common: form.querySelector("input[name=common]").checked, levels: ticked("level"), subjects: ticked("subject") };
    var shown = {};
    data.books.forEach(function (b) {
      var common = data.common.indexOf(b.subject) >= 0;
      shown[b.id] = c.levels.indexOf(b.level) >= 0 && c.subjects.indexOf(b.subject) >= 0 && (common ? c.common : c.medium === "all" || b.medium === data.views[c.medium]);
    });
    data.books.forEach(function (b) { $("pick-" + b.id).hidden = !shown[b.id]; });
    refresh();
  }

  function chosen() { return data.books.filter(function (b) { return state[b.id] && state[b.id].on && !$("pick-" + b.id).hidden; }); }

  function gather(b) {
    var s = state[b.id], typed = range(s.pages || "");
    if (typed === null) return Promise.reject(new Error("Write pages like this: 12-15, 20"));
    var ticked = Object.keys(s.topics).map(function (k) { return s.topics[k]; });
    var parts = (s.parts || []).filter(function (p) { return typed.length || s.chapters[p.id] || ticked.some(function (t) { return t.part === p.id; }); });
    var lost = [];
    return Promise.all(parts.map(function (p) {
      return get(local(p.text), "text").then(function (file) {
        var list = pages(file), all = list.map(function (x) { return x.n; }), wanted = null;
        /* A ticked chapter is whole; otherwise the typed pages and the ticked topics are added together. */
        if (!s.chapters[p.id]) {
          wanted = all.filter(function (n) { return typed.indexOf(n) >= 0; });
          ticked.forEach(function (t) {
            if (t.part !== p.id) return;
            var got = topicPages(s.titles[p.id], t.k, all);
            if (!got.length) lost.push(s.titles[p.id][t.k].title);
            wanted = wanted.concat(got);
          });
        }
        return { label: (p.label ? p.label + ": " : "") + p.title, list: list, wanted: wanted, all: all, count: wanted ? all.filter(function (n) { return wanted.indexOf(n) >= 0; }).length : all.length };
      });
    })).then(function (got) {
      var missing = notFound(typed, got.map(function (x) { return x.all; }));
      got = got.filter(function (x) { return x.count; });
      return { title: b.title, level_name: b.level_name, isbn: b.isbn, language: b.language, chapters: got, missing: missing, lost: lost };
    });
  }

  function refresh() {
    var my = ++turn, size = $("pick-size"), buttons = [$("pick-copy"), $("pick-save")];
    var off = function (why) { current = ""; size.textContent = why; buttons.forEach(function (x) { x.disabled = true; x.dataset.copy = ""; }); };
    off("Choose a book, then chapters, topics or pages.");
    var books = chosen();
    if (!books.length) return;
    off("Preparing…");
    Promise.all(books.map(gather)).then(function (got) {
      if (my !== turn) return;
      var full = got.filter(function (b) { return b.chapters.length; });
      var warn = warnings(got);
      if (!full.length) return off("No pages chosen yet. Tick a chapter or topic, or check the page numbers." + (warn.length ? " WARNING: " + warn.join(" ") : ""));
      var task = $("pick-task").value;
      if (task === "custom" && !$("pick-details").value.trim()) return off("Write your request in the details box.");
      current = compose(full, task, $("pick-details").value, $("pick-format").value);
      var n = full.reduce(function (a, b) { return a + b.chapters.reduce(function (x, c) { return x + c.count; }, 0); }, 0);
      size.textContent = n + (n === 1 ? " page" : " pages") + " from " + full.length + (full.length === 1 ? " book" : " books") +
        (current.length > LONG ? ". This is long: download the file and attach it in your AI tool." : ".") +
        (warn.length ? " WARNING: " + warn.join(" ") : "");
      $("pick-copy").dataset.copy = current;
      buttons.forEach(function (x) { x.disabled = false; });
    }).catch(function (e) { if (my === turn) off(/^Write/.test(e.message) ? e.message : "Could not load the text. Check the connection and try again."); });
  }

  data.books.forEach(function (b) {
    var row = el("div", "", { id: "pick-" + b.id }), box = el("div", "", { class: "chapters-of" });
    state[b.id] = { on: false, chapters: {}, topics: {}, titles: {}, pages: "" };
    row.append(tick(b.title + " (" + b.level_name + ", " + b.medium_name + ")", false, function (v) {
      state[b.id].on = v;
      box.hidden = !v;
      if (v && !state[b.id].parts) chapters(b, box);
      refresh();
    }), box);
    $("pick-books").append(row);
  });
  TASKS.forEach(function (t) { $("pick-task").append(el("option", t[1] + " / " + t[2], { value: t[0] })); });
  $("pick-task").value = "revision";
  ["pick-task", "pick-details", "pick-format"].forEach(function (id) { $(id).addEventListener("input", refresh); });
  $("pick-save").addEventListener("click", function () {
    var a = el("a", "", { download: "textbook-text-for-ai.txt", href: URL.createObjectURL(new Blob([current], { type: "text/plain;charset=utf-8" })) });
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  });
  form.addEventListener("change", function (e) { if (/^(medium|common|level|subject)$/.test(e.target.name)) offer(); });
  root.hidden = false;
  offer();
})();
