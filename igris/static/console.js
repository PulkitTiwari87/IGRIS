// Keeps the main screen up to date. Everything else on the console works without this file.
"use strict";

const rows = document.getElementById("rows");
const EVERY = 3000, MOST = 100;

async function update() {
  if (document.hidden) return;
  const reply = await fetch(`/events?after=${rows.dataset.last}&show=${rows.dataset.show}`);
  if (reply.status === 401) return location.reload(); // the session has ended
  if (!reply.ok) throw new Error(reply.status);
  const news = await reply.json(); // HTML that the server has already escaped
  rows.dataset.last = news.last;
  if (news.rows.trim()) {
    rows.insertAdjacentHTML("afterbegin", news.rows);
    while (rows.children.length > MOST) rows.lastElementChild.remove();
    document.getElementById("empty")?.remove();
  }
  replace("summary", news.summary);
  replace("menu", news.menu);
}

function replace(id, html) {
  const part = document.getElementById(id);
  // Not while the analyst is using it: that would move the keyboard focus, or a button under the pointer.
  if (part.matches(":hover") || part.contains(document.activeElement) || part.seen === html) return;
  part.innerHTML = part.seen = html;
}

async function keepUpdating() {
  const stopped = document.getElementById("stopped");
  try {
    await update();
    stopped.hidden = true;
  } catch {
    stopped.hidden = false;
  }
  setTimeout(keepUpdating, EVERY);
}

if (rows) setTimeout(keepUpdating, EVERY);
