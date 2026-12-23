// 단꿈m 자주 묻는 질문 — 검색 (첫 화면에서만 동작, 다른 화면은 첫 화면으로 검색어를 넘깁니다)
(function () {
  var input = document.getElementById("q");
  if (!input) return;
  var root = document.body.getAttribute("data-root") || "";
  var box = document.getElementById("results");
  var list = document.getElementById("results-list");
  var title = document.getElementById("results-title");
  var home = document.getElementById("home-content");
  var data = null;

  function norm(s) { return (s || "").toLowerCase().replace(/\s+/g, ""); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  function run() {
    var q = input.value.trim();
    if (!q) { box.hidden = true; home.hidden = false; return; }
    if (!data) return;
    var words = q.split(/\s+/).map(norm).filter(Boolean);
    var hits = data.map(function (d) {
      var nq = norm(d.q), na = norm(d.a), score = 0;
      for (var i = 0; i < words.length; i++) {
        var w = words[i];
        if (nq.indexOf(w) > -1) score += 3;
        else if (na.indexOf(w) > -1 || norm(d.c).indexOf(w) > -1) score += 1;
        else return null;
      }
      return { d: d, s: score };
    }).filter(Boolean).sort(function (a, b) { return b.s - a.s; });

    title.textContent = "'" + q + "' 검색 결과 " + hits.length + "건";
    list.innerHTML = hits.length ? hits.map(function (h) {
      return '<li><a href="' + root + "articles/" + h.d.id + '.html"><span>' + esc(h.d.q) +
        (h.d["new"] ? ' <span class="badge-new">NEW</span>' : "") + "<small>" + esc(h.d.c) + "</small></span><i>›</i></a></li>";
    }).join("") : '<li class="empty">검색 결과가 없습니다. 다른 단어로 검색하시거나 아래 채팅 상담을 이용해 주세요.</li>';
    box.hidden = false; home.hidden = true;
  }

  fetch(root + "assets/search-index.json").then(function (r) { return r.json(); }).then(function (j) {
    data = j;
    var p = new URLSearchParams(location.search).get("q");
    if (p) input.value = p;
    run();
  });
  input.addEventListener("input", run);
})();
