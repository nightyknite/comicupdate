"use strict";

const byId = (id) => document.getElementById(id);
const number = new Intl.NumberFormat("ja-JP");
const longDate = new Intl.DateTimeFormat("ja-JP", {
  month: "long", day: "numeric", weekday: "short", timeZone: "Asia/Tokyo",
});
const shortDate = new Intl.DateTimeFormat("ja-JP", {
  month: "numeric", day: "numeric", timeZone: "Asia/Tokyo",
});
const clock = new Intl.DateTimeFormat("ja-JP", {
  hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: "Asia/Tokyo",
});
const successDate = new Intl.DateTimeFormat("ja-JP", {
  year: "numeric", month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit",
  hourCycle: "h23", timeZone: "Asia/Tokyo",
});
const storageKey = "comic-nippo:saved:v1";
const pageSize = 36;
const sources = new Map();
const sourceCounts = new Map();
let items = [];
let visibleLimit = pageSize;
let kind = "all";
let saved = readSaved();
let loaded = false;
let failed = false;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
}

function safeLink(url) {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" ? parsed.href : "";
  } catch {
    return "";
  }
}

function externalLink(url, className, text) {
  const link = node("a", className, text);
  link.href = safeLink(url) || "#updates";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  return link;
}

function readSaved() {
  try {
    const entries = JSON.parse(localStorage.getItem(storageKey) || "[]");
    return new Map(entries.filter((item) => item.id && safeLink(item.url)).map((item) => [item.id, item]));
  } catch {
    return new Map();
  }
}

function normal(text) {
  return (text || "").normalize("NFKC").toLocaleLowerCase("ja").replace(/[ァ-ヶ]/g,
    (letter) => String.fromCharCode(letter.charCodeAt(0) - 0x60));
}

function matches(text, query) {
  const target = normal(text);
  return normal(query).trim().split(/\s+/).every((term) => target.includes(term));
}

function sourceIcon(source) {
  const icon = node("span", "source-icon", source.label || source.name.slice(0, 4));
  icon.dataset.tone = String([...source.id].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % 4);
  icon.setAttribute("aria-hidden", "true");
  return icon;
}

function episodeThumbnail(item, source, eager) {
  const frame = node("span", "episode-thumbnail");
  frame.append(sourceIcon(source));
  const thumbnail = safeLink(item.thumbnail);
  if (thumbnail) {
    const image = node("img");
    image.alt = "";
    image.loading = eager ? "eager" : "lazy";
    image.decoding = "async";
    image.referrerPolicy = "no-referrer";
    image.addEventListener("error", () => image.remove(), { once: true });
    frame.append(image);
    image.src = thumbnail;
  }
  return frame;
}

function updateSavedCount() {
  const count = byId("saved-count");
  count.hidden = saved.size === 0;
  count.textContent = number.format(saved.size);
}

function updateBookmark(button, item) {
  const isSaved = saved.has(item.id);
  button.setAttribute("aria-pressed", isSaved);
  button.setAttribute("aria-label", `${item.title}を${isSaved ? "保存済みから削除" : "保存"}`);
  button.title = isSaved ? "保存済みから削除" : "この更新を保存";
}

function toggleSaved(item, source, button) {
  const removing = saved.has(item.id);
  if (removing) {
    saved.delete(item.id);
  } else {
    saved.set(item.id, { ...item, sourceInfo: source });
  }
  let announcement = removing ? "保存済みから削除しました。" : "エピソードを保存しました。";
  try {
    localStorage.setItem(storageKey, JSON.stringify([...saved.values()]));
  } catch {
    announcement += "このブラウザーでは変更を永続保存できません。";
  }
  byId("announcement").textContent = announcement;
  updateBookmark(button, item);
  updateSavedCount();
  if (!byId("saved-view").hidden) {
    const buttons = [...byId("saved-list").querySelectorAll(".bookmark-button")];
    const index = buttons.indexOf(button);
    renderSaved();
    const remaining = byId("saved-list").querySelectorAll(".bookmark-button");
    (remaining[Math.min(index, remaining.length - 1)] || byId("saved-heading")).focus();
  }
}

function episodeRow(item, eager) {
  const source = sources.get(item.source) || item.sourceInfo;
  const row = node("li", "episode-row");
  const link = externalLink(item.url, "episode-link");
  const main = node("div", "episode-main");
  const title = node("strong", "episode-title", item.title);
  const meta = node("span", "episode-meta");
  meta.append(node("span", "", source.name));
  if (item.episode && item.episode !== item.title) meta.append(node("span", "", item.episode));
  if (!item.episode && item.seriesOnly) meta.append(node("span", "", "作品ページ"));
  if (item.publishedAt) {
    const time = node("time", "", clock.format(new Date(item.publishedAt)));
    time.dateTime = item.publishedAt;
    meta.append(time);
  }
  const kinds = { first: "第1話・新連載", oneshot: "読み切り" };
  if (kinds[item.kind]) meta.append(node("span", "kind-label", kinds[item.kind]));
  const role = item.serialization || "unknown";
  const roleLabel = {
    original: "連載元", secondary: "他サイト配信", unknown: "配信区分未確認",
  }[role];
  meta.append(node("span", role === "unknown" ? "" : "kind-label", roleLabel));
  if (item.serializationOrigin && item.serializationOrigin !== source.name) {
    meta.append(node("span", "", `連載媒体：${item.serializationOrigin}`));
  }
  main.append(title, meta);
  link.append(episodeThumbnail(item, source, eager), main, byId("external-icon").content.cloneNode(true));
  const bookmark = node("button", "bookmark-button");
  bookmark.type = "button";
  bookmark.append(byId("bookmark-icon").content.cloneNode(true));
  updateBookmark(bookmark, item);
  bookmark.addEventListener("click", () => toggleSaved(item, source, bookmark));
  row.append(link, bookmark);
  return row;
}

function renderGroups(output, entries, emptyMessage) {
  const groups = new Map();
  for (const item of entries) {
    if (!groups.has(item.date)) groups.set(item.date, []);
    groups.get(item.date).push(item);
  }
  if (!groups.size) {
    output.replaceChildren(node("p", "empty", emptyMessage));
    return;
  }
  const sections = document.createDocumentFragment();
  let rowIndex = 0;
  for (const [day, list] of groups) {
    const section = node("section", "day-group");
    const heading = node("h3", "day-title");
    const time = node("time", "", longDate.format(new Date(day)));
    time.dateTime = day;
    heading.append(time);
    const rows = node("ul", "episode-list");
    rows.append(...list.map((item) => episodeRow(item, rowIndex++ < 8)));
    section.append(heading, rows);
    sections.append(section);
  }
  output.replaceChildren(sections);
}

function uniqueEpisodes(entries) {
  const groups = new Map();
  for (const item of entries) {
    const key = `${item.date}|${item.url}|${item.seriesOnly ? item.episode : ""}`;
    const first = groups.get(key);
    if (!first) groups.set(key, item);
    else if (!first.thumbnail && item.thumbnail) groups.set(key, { ...first, thumbnail: item.thumbnail });
  }
  return [...groups.values()];
}

function filteredItems() {
  const query = byId("query").value;
  const sourceId = byId("source-filter").value;
  const date = byId("date-filter").value;
  const serialization = byId("serialization-filter").value;
  return uniqueEpisodes(items.filter((item) => {
    const source = sources.get(item.source);
    return (!sourceId || item.source === sourceId) && (!date || item.date === date)
      && (kind === "all" || item.kind === kind)
      && (!serialization || (item.serialization || "unknown") === serialization)
      && matches(`${item.title} ${item.episode} ${source.name} ${source.publisher}`, query);
  }));
}

function renderFeed(reset = true) {
  if (!loaded) return;
  if (reset) visibleLimit = pageSize;
  const filtered = filteredItems();
  const shown = Math.min(visibleLimit, filtered.length);
  byId("result-count").textContent = shown < filtered.length
    ? `${number.format(filtered.length)}件中 ${number.format(shown)}件` : `${number.format(filtered.length)}件`;
  byId("load-more").hidden = shown >= filtered.length;
  const sourceId = byId("source-filter").value;
  const source = sources.get(sourceId);
  const chip = byId("clear-source");
  chip.hidden = !source;
  if (source) {
    chip.textContent = `${source.name} ×`;
    chip.setAttribute("aria-label", `${source.name}の絞り込みを解除`);
  }
  for (const button of byId("source-shortcuts").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", button.dataset.source === sourceId);
  }
  renderGroups(byId("updates-list"), filtered.slice(0, shown),
    "条件に合う更新がありません。検索語や絞り込みを変更してください。");
}

function renderSaved() {
  const current = new Map(items.map((item) => [item.id, item]));
  const entries = [...saved.values()].map((item) => current.get(item.id) || item)
    .sort((a, b) => b.date.localeCompare(a.date));
  renderGroups(byId("saved-list"), entries, "保存した更新はここに表示されます。新着一覧のしおりボタンから保存できます。");
}

function showSource(id) {
  byId("source-filter").value = id;
  byId("query").value = "";
  byId("date-filter").value = "";
  byId("serialization-filter").value = "";
  setKind("all");
  if (location.hash !== "#updates") {
    history.pushState(null, "", "#updates");
    showPage();
  }
  renderFeed();
  byId("feed-heading").scrollIntoView({ block: "start" });
}

function renderDirectory() {
  const query = byId("directory-query").value;
  const cards = [];
  const statusLabels = {
    ok: "取得済み", empty: "新着の掲載なし", error: "最終収集で取得できませんでした",
  };
  for (const source of sources.values()) {
    if (!matches(`${source.name} ${source.publisher}`, query)) continue;
    const card = node("article", "directory-card");
    const body = node("div");
    body.append(node("h2", "", source.name), node("p", "", source.publisher));
    const count = sourceCounts.get(source.id) || 0;
    const details = node("p", "source-status", `${statusLabels[source.status]} · 掲載中 ${number.format(count)}件`);
    details.dataset.status = source.status;
    body.append(details);
    const lastSuccess = node("p", "source-last-success", "最終成功：");
    const timestamp = Date.parse(source.lastSuccess);
    if (Number.isFinite(timestamp)) {
      const time = node("time", "", `${successDate.format(timestamp)} JST`);
      time.dateTime = source.lastSuccess;
      lastSuccess.append(time);
    } else {
      lastSuccess.append("記録なし");
    }
    body.append(lastSuccess);
    const actions = node("div", "directory-actions");
    if (count) {
      const browse = node("button", "", "新着を表示");
      browse.type = "button";
      browse.addEventListener("click", () => showSource(source.id));
      actions.append(browse);
    }
    const official = externalLink(source.home, "", "公式サイト");
    official.append(byId("external-icon").content.cloneNode(true));
    actions.append(official);
    card.append(sourceIcon(source), body, actions);
    cards.push(card);
  }
  const message = failed ? "配信サイトのデータを読み込めませんでした。"
    : loaded ? "条件に合う配信サイトがありません。" : "配信サイトを読み込んでいます…";
  byId("sources-list").replaceChildren(...(cards.length ? cards : [node("p", "empty", message)]));
}

function showPage(focus = false) {
  const view = { "#sources": "sources", "#saved": "saved" }[location.hash] || "updates";
  for (const name of ["updates", "sources", "saved"]) {
    byId(`${name}-view`).hidden = name !== view;
  }
  for (const link of document.querySelectorAll("[data-nav]")) {
    if (link.dataset.nav === view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (view === "sources") renderDirectory();
  if (view === "saved") renderSaved();
  if (focus && location.hash !== "#main") {
    if (view !== "updates") byId(`${view}-heading`).focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

function populate(data) {
  items = data.items.filter((item) => safeLink(item.url));
  for (const item of items) sourceCounts.set(item.source, (sourceCounts.get(item.source) || 0) + 1);
  for (const source of data.sources) sources.set(source.id, source);
  for (const source of [...sources.values()].sort((a, b) => a.name.localeCompare(b.name, "ja"))) {
    const option = node("option", "", source.name);
    option.value = source.id;
    byId("source-filter").append(option);
  }
  const dates = [...new Set(items.map((item) => item.date))];
  for (const day of dates) {
    const option = node("option", "", longDate.format(new Date(day)));
    option.value = day;
    byId("date-filter").append(option);
  }
  const shortcuts = ["kadokomi", "jump", "magapoke", "days", "sunday", "youngchampion"];
  for (const id of shortcuts) {
    const source = sources.get(id);
    if (!source) continue;
    const shortcut = node("button");
    shortcut.type = "button";
    shortcut.dataset.source = id;
    shortcut.append(sourceIcon(source), node("span", "", source.name),
      node("span", "source-total", number.format(sourceCounts.get(id) || 0)));
    shortcut.addEventListener("click", () => showSource(id));
    const row = node("li");
    row.append(shortcut);
    byId("source-shortcuts").append(row);
  }
  const newestDay = dates[0];
  if (newestDay) {
    byId("hero-date").dateTime = newestDay;
    byId("hero-date").textContent = longDate.format(new Date(newestDay));
  } else {
    byId("hero-date").textContent = "—";
  }
  byId("latest-count").textContent = number.format(uniqueEpisodes(items.filter((item) => item.date === newestDay)).length);
  byId("source-count").textContent = number.format(sources.size);
  byId("success-count").textContent = number.format(data.sources.filter(
    (source) => source.status === "ok" || source.status === "empty"
  ).length);
  const updated = new Date(data.updatedAt);
  byId("last-update").dateTime = data.updatedAt;
  byId("last-update").textContent = `${shortDate.format(updated)} ${clock.format(updated)} JST`;
}

function setKind(next) {
  kind = next;
  for (const button of document.querySelectorAll(".filter-tab")) {
    button.setAttribute("aria-pressed", button.dataset.kind === next);
  }
}

async function start() {
  updateSavedCount();
  showPage();
  try {
    const response = await fetch(document.body.dataset.updates || "./data/updates.json", { cache: "no-cache" });
    if (!response.ok) throw new Error(response.statusText);
    populate(await response.json());
    loaded = true;
    renderFeed();
    if (!byId("sources-view").hidden) renderDirectory();
    if (!byId("saved-view").hidden) renderSaved();
  } catch {
    failed = true;
    byId("updates-list").replaceChildren(node("p", "empty", "新着データを読み込めませんでした。時間をおいて再読み込みしてください。"));
    if (!byId("sources-view").hidden) renderDirectory();
  }
}

byId("filters").addEventListener("submit", (event) => event.preventDefault());
byId("query").addEventListener("input", () => renderFeed());
byId("source-filter").addEventListener("change", () => renderFeed());
byId("date-filter").addEventListener("change", () => renderFeed());
byId("serialization-filter").addEventListener("change", () => renderFeed());
byId("directory-query").addEventListener("input", renderDirectory);
byId("clear-source").addEventListener("click", () => {
  byId("source-filter").value = "";
  renderFeed();
  byId("source-filter").focus();
});
for (const button of document.querySelectorAll(".filter-tab")) {
  button.addEventListener("click", () => {
    setKind(button.dataset.kind);
    renderFeed();
  });
}
byId("load-more").addEventListener("click", () => {
  const previous = visibleLimit;
  visibleLimit += pageSize;
  renderFeed(false);
  byId("updates-list").querySelectorAll(".episode-link")[previous]?.focus({ preventScroll: true });
});
window.addEventListener("hashchange", () => showPage(true));
start();
