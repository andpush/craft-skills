// The review panel: ticks per part, comments on selected text, "?" to have it explained. Every change is saved to review_server.py.
(() => {
  const $ = (sel, el = document) => el.querySelector(sel);
  const aside = $(".checks"), state = JSON.parse($("#review-state").textContent);
  const boxes = [...aside.querySelectorAll("input")], list = $(".comments", aside), button = $(".submit", aside), note = $("p", aside);
  const SKIP = "aside, .commenter, script";
  let popup = null, done = false, saving = Promise.resolve();

  const el = (tag, cls, text) => Object.assign(document.createElement(tag), { className: cls || "", textContent: text || "" });
  const post = (what) => fetch(what, { method: "POST", body: JSON.stringify(state) }).then((r) => r.status, () => 0);
  const say = (text) => { note.textContent = text; };

  function save() {
    refresh();
    saving = saving.then(() => post("save")).then((s) => {
      if (s !== 200) say("Not saved: the agent is no longer listening. Ask it to reopen the spec.");
    });
  }

  // ---------- where the text is ----------
  function textNodes() {
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT,
      { acceptNode: (n) => n.parentElement.closest(SKIP) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT });
    const nodes = [];
    let at = 0;
    for (let n; (n = walk.nextNode()); at += n.length) nodes.push({ n, at });
    return nodes;
  }

  function locate(c) {
    const nodes = textNodes(), text = nodes.map((x) => x.n.data).join("");
    let best = -1;
    for (let i = text.indexOf(c.raw); i >= 0; i = text.indexOf(c.raw, i + 1))
      if (best < 0 || Math.abs(i - c.at) < Math.abs(best - c.at)) best = i;
    if (best < 0 || !c.raw) return null;
    const node = (pos) => nodes.findLast((x) => x.at <= pos);
    const a = node(best), b = node(best + c.raw.length - 1), range = document.createRange();
    range.setStart(a.n, best - a.at);
    range.setEnd(b.n, best + c.raw.length - b.at);
    return range;
  }

  function where(node) {
    const e = node.nodeType === 1 ? node : node.parentElement;
    if (e.closest("header")) return e.closest("h1") ? "Title" : e.closest(".lead") ? "Goal" : "Header";
    const section = e.closest("details.section"), parts = [];
    if (section) parts.push($("summary h2", section).firstChild.data.trim());
    else if (e.closest(".brief")) parts.push(e.closest("dd")?.previousElementSibling?.textContent || "In short");
    const id = $(".id", e.closest(".item") || el("i"))?.textContent || $("b", e.closest(".node") || el("i"))?.textContent
      || (e.closest("tr") && !e.closest("thead") ? $("td", e.closest("tr"))?.textContent : "");
    if (id) parts.push(id);
    return parts.join(" · ");
  }

  function paint(pending) {
    if (!window.Highlight) return;
    CSS.highlights.set("comment", new Highlight(...state.comments.map(locate).filter(Boolean), ...(pending ? [pending] : [])));
  }

  // ---------- panel ----------
  function refresh() {
    const n = state.comments.length, ticked = boxes.every((b) => b.checked), unsettled = "unsettled" in aside.dataset;
    list.replaceChildren(...state.comments.map((c, i) => {
      const li = el("li"), quote = el("button", "quote", c.quote), actions = el("div", "actions");
      const edit = el("button", "", "Edit"), del = el("button", "", "Delete");
      quote.title = c.where;
      quote.onclick = () => locate(c)?.startContainer.parentElement.scrollIntoView({ behavior: "smooth", block: "center" });
      edit.onclick = () => open(c, edit.getBoundingClientRect(), locate(c));
      del.onclick = () => { state.comments.splice(i, 1); save(); };
      actions.append(edit, del);
      li.append(quote, el("div", "text", c.text), actions);
      return li;
    }));
    paint();
    button.textContent = n ? `Send ${n} comment${n > 1 ? "s" : ""}` : "Approve";
    button.disabled = done || (!n && (unsettled || !ticked));
    if (!done) say(n ? "The agent revises the spec and reopens it." : unsettled ? "Settle the open points first."
      : ticked ? "" : "Tick each part to approve, or select text to comment.");
  }

  for (const b of boxes) {
    b.checked = state.ticks.includes(b.value);
    b.onchange = () => { state.ticks = boxes.filter((x) => x.checked).map((x) => x.value); save(); };
  }

  button.onclick = async () => {
    button.disabled = true;
    await saving;
    const n = state.comments.length, status = await post("submit");
    if (status === 200) {
      done = true;
      close();
      document.body.classList.add("sent");
      refresh();
      say(n ? "Sent. The next revision opens in a new tab." : "Approved. You can close this tab.");
    } else {
      refresh();
      say(status === 409 ? "The spec changed since you opened it. Reload the page; your comments are kept."
        : "Not sent: the agent is no longer listening. Ask it to reopen the spec.");
    }
  };

  // ---------- commenting ----------
  function close() { popup?.remove(); popup = null; }

  function place(rect) {
    popup.style.top = `${rect.bottom + scrollY + 6}px`;
    popup.style.left = `${Math.max(8, Math.min(rect.left, innerWidth - popup.offsetWidth - 16)) + scrollX}px`;
  }

  function open(c, rect, range) {
    close();
    popup = el("div", "commenter");
    const area = el("textarea"), ok = el("button", "ok", "Save"), cancel = el("button", "", "Cancel");
    area.value = c.text;
    area.placeholder = "Your comment";
    const cancelled = () => { close(); paint(); };
    cancel.onclick = cancelled;
    ok.onclick = () => {
      if (!area.value.trim()) return area.focus();
      c.text = area.value.trim();
      if (!state.comments.includes(c)) state.comments.push(c);
      state.comments.sort((a, b) => a.at - b.at);
      close();
      save();
    };
    area.onkeydown = (e) => {
      if (e.key === "Escape") cancelled();
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) ok.onclick();
    };
    popup.append(area, ok, cancel);
    document.body.append(popup);
    place(rect);
    paint(range);
    area.focus({ preventScroll: true });
  }

  async function explain(c, rect, range, ask) {
    const box = popup, answer = el("div", "answer", "Thinking…");
    ask.remove();
    box.prepend(answer);
    place(rect);
    paint(range);
    const text = await fetch("ask", { method: "POST", body: JSON.stringify({ where: c.where, quote: c.quote }) })
      .then((r) => r.json()).then((r) => r.answer || r.error, () => "");
    answer.textContent = text || "No answer: the agent is no longer listening. Ask it to reopen the spec.";
    if (popup === box) place(rect);
  }

  document.addEventListener("mousedown", (e) => {
    if (popup && !popup.contains(e.target) && !$("textarea", popup)?.value.trim()) { close(); paint(); }
  });
  document.addEventListener("mouseup", (e) => setTimeout(() => { // after the browser settles the selection
    const sel = getSelection();
    if (done || popup || e.target.closest?.(SKIP) || sel.isCollapsed || !sel.toString().trim()) return;
    const range = sel.getRangeAt(0).cloneRange();
    if (range.intersectsNode(aside)) return;
    const c = { where: where(range.startContainer), quote: sel.toString().trim(), raw: range.toString(), text: "",
      at: textNodes().find((x) => range.intersectsNode(x.n))?.at || 0 };
    const rect = range.getBoundingClientRect();
    popup = el("div", "commenter");
    const add = el("button", "ok", "Comment");
    add.onclick = () => open(c, rect, range);
    popup.append(add);
    if (state.ask) {
      const ask = el("button", "", "?");
      ask.title = "Explain this";
      ask.onclick = () => explain(c, rect, range, ask);
      popup.append(ask);
    }
    document.body.append(popup);
    place(rect);
  }));

  new MutationObserver(() => paint()).observe($("main"), { childList: true, subtree: true }); // diagrams render late
  refresh();
})();
