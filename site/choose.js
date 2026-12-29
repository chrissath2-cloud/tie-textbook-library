/* "Choose books for AI": filtering and the three copied texts. The same functions run in the tests. */
(function () {
  "use strict";

  function select(data, c) {
    return data.books.filter(function (b) {
      if (c.levels.indexOf(b.level) < 0 || c.subjects.indexOf(b.subject) < 0) return false;
      if (data.common.indexOf(b.subject) >= 0) return c.common;
      return c.medium === "all" || b.medium === data.views[c.medium];
    });
  }

  /* The ready-made pages that together hold exactly the selection: one link when all standards or one standard and all subjects or one subject are chosen. */
  function scopes(data, c) {
    var books = select(data, c);
    var levels = data.levels.every(function (l) { return c.levels.indexOf(l.id) >= 0; }) ? [null] : c.levels;
    var subjects = data.subjects.every(function (s) { return c.subjects.indexOf(s.id) >= 0; }) ? [null] : c.subjects;
    var out = [];
    levels.forEach(function (l) {
      subjects.forEach(function (s) {
        if (!books.some(function (b) { return (!l || b.level === l) && (!s || b.subject === s); })) return;
        out.push("select/" + c.medium + (c.common ? "" : "-without-common") + "/" + (l || "all-standards") + "/" + (s ? s + "/" : ""));
      });
    });
    return out.map(function (p) { return data.base + p; });
  }

  function describe(data, c) {
    var names = function (all, chosen) {
      var n = all.filter(function (x) { return chosen.indexOf(x.id) >= 0; });
      return n.length === all.length ? "all" : n.map(function (x) { return x.name; }).join(", ");
    };
    return "Medium: " + data.viewNames[c.medium] + ". Common subjects: " + (c.common ? "included" : "not included") +
      ". Standards: " + names(data.levels, c.levels) + ". Subjects: " + names(data.subjects, c.subjects) + ".";
  }

  function link(data, c) { return scopes(data, c).join("\n"); }

  function manifest(data, c) {
    return JSON.stringify({
      schema: "ai-textbook-library/selection/1", library: data.name, selection: describe(data, c),
      pages: scopes(data, c), indexes: scopes(data, c).map(function (u) { return u + "index.json"; }),
      resources: select(data, c)
    }, null, 1);
  }

  function prompt(data, c) {
    var books = select(data, c);
    var lines = ["Use only the textbooks in this selection as your source for the textbook content. Do not use other books of the library.", "",
      "Library: " + data.name, describe(data, c), "", "Lists of the selected books (web page, then the same list as JSON):"];
    scopes(data, c).forEach(function (u) { lines.push(u, u + "index.json"); });
    if (books.length <= 8) {
      lines.push("", "Books (" + books.length + "), each with its map of chapters and pages:");
      books.forEach(function (b) { lines.push(b.title + (b.isbn ? " (ISBN " + b.isbn + ")" : "") + ": " + b.map); });
    } else lines.push("", books.length + " books are in these lists; each book there has a map address.");
    return lines.join("\n") + "\n\n" + data.rules;
  }

  var api = { select: select, scopes: scopes, link: link, manifest: manifest, prompt: prompt };
  if (typeof module !== "undefined") { module.exports = api; return; }

  var form = document.getElementById("choose");
  if (!form) return;
  var data = JSON.parse(document.getElementById("choose-data").textContent);
  function ticked(name) { return Array.prototype.map.call(form.querySelectorAll("input[name=" + name + "]:checked"), function (i) { return i.value; }); }
  function update() {
    var c = { medium: form.querySelector("input[name=medium]:checked").value, common: form.querySelector("input[name=common]").checked, levels: ticked("level"), subjects: ticked("subject") };
    var books = select(data, c), ul = document.getElementById("chosen");
    document.getElementById("count").textContent = books.length ? books.length + (books.length === 1 ? " book selected" : " books selected") : "No books match. Tick at least one standard and one subject.";
    ul.textContent = "";
    books.forEach(function (b) {
      var li = document.createElement("li"), a = document.createElement("a");
      a.href = b.url;
      a.textContent = b.title;
      li.appendChild(a);
      ul.appendChild(li);
    });
    var text = { link: link(data, c), prompt: prompt(data, c), json: manifest(data, c) };
    Object.keys(text).forEach(function (k) {
      var button = form.querySelector("[data-choose=" + k + "]");
      button.dataset.copy = books.length ? text[k] : "";
      button.disabled = !books.length;
    });
    document.getElementById("links").value = books.length ? text.link : "";
  }
  form.addEventListener("change", update);
  form.addEventListener("submit", function (e) { e.preventDefault(); });
  form.hidden = false;
  update();
})();
