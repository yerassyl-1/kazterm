// KazTerm — живой поиск (debounce 300 мс), горячая клавиша "/" и отправка оценки «Пайдалы ма?»
// Все DOM-элементы создаются безопасно через createElement/textContent (без innerHTML).

(function () {
  const input = document.getElementById("search-input");
  const resultsBox = document.getElementById("search-results");
  let timer = null;

  function clearBox(el) {
    while (el.firstChild) {
      el.removeChild(el.firstChild);
    }
  }

  function renderResults(query, items) {
    if (!resultsBox) return;
    clearBox(resultsBox);

    if (!query) return;

    if (!items.length) {
      const p = document.createElement("p");
      p.className = "empty-state";
      p.textContent = "«" + query + "» сұрауы бойынша термин табылмады. Басқаша жазып көріңіз.";
      resultsBox.appendChild(p);
      return;
    }

    const ul = document.createElement("ul");
    ul.className = "term-list";

    items.forEach(function (t) {
      const li = document.createElement("li");
      li.className = "term-card-mini";

      const a = document.createElement("a");
      a.href = "/term/" + encodeURIComponent(t.id);

      const main = document.createElement("span");
      main.className = "term-row-main";

      const kk = document.createElement("span");
      kk.className = "term-kk";
      kk.textContent = t.term_kk;

      const lat = document.createElement("span");
      lat.className = "term-latin";
      lat.textContent = t.term_kk_latin;

      main.appendChild(kk);
      main.appendChild(lat);

      const tr = document.createElement("span");
      tr.className = "term-translations";
      tr.textContent = t.term_en + " · " + t.term_ru;

      const badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = t.formation_label_kk;

      a.appendChild(main);
      a.appendChild(tr);
      a.appendChild(badge);
      li.appendChild(a);
      ul.appendChild(li);
    });

    resultsBox.appendChild(ul);
  }

  if (input) {
    document.addEventListener("keydown", function (event) {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
      const tag = document.activeElement ? document.activeElement.tagName : "";
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      event.preventDefault();
      input.focus();
    });
  }

  if (input && resultsBox) {
    input.addEventListener("input", function () {
      const q = input.value.trim();
      clearTimeout(timer);
      if (!q) {
        clearBox(resultsBox);
        return;
      }
      timer = setTimeout(async function () {
        try {
          const resp = await fetch("/api/search?q=" + encodeURIComponent(q));
          if (!resp.ok) return;
          const data = await resp.json();
          renderResults(q, data);
        } catch (_err) {
          // Если сеть временно недоступна, пользователь всё равно может нажать кнопку «Іздеу».
        }
      }, 300);
    });
  }

  // Кнопки обратной связи на странице карточки термина
  const buttons = document.querySelectorAll(".btn-feedback");
  const statusEl = document.getElementById("feedback-status");

  buttons.forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const termId = Number(btn.getAttribute("data-term-id"));
      const useful = btn.getAttribute("data-feedback") === "true";

      buttons.forEach(function (b) {
        b.disabled = true;
      });

      try {
        const resp = await fetch("/api/feedback", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ term_id: termId, useful: useful }),
        });
        if (!resp.ok) throw new Error("request failed");
        btn.classList.add("is-selected");
        if (statusEl) {
          statusEl.textContent = "Пікіріңіз сақталды. Рақмет!";
        }
      } catch (_err) {
        buttons.forEach(function (b) {
          b.disabled = false;
        });
        if (statusEl) {
          statusEl.textContent = "Қате орын алды. Қайталап көріңіз.";
        }
      }
    });
  });
})();
