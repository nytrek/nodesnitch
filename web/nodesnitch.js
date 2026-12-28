// The NodeSnitch tab of ComfyUI's sidebar.
// Everything it shows comes from other extensions (names of files, sites, commands), so it is only ever written as text.

import { api } from "../../scripts/api.js";
import { app } from "../../scripts/app.js";

const TAB = "nodesnitch";
const HELP = "https://github.com/nytrek/nodesnitch#what-it-cannot-see";
const SERIOUS = 2;

let state = null;
let problem = "";
let root = null;
const open = new Set();
const announced = new Set();

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value === true) node.setAttribute(name, "");
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  node.append(...children.flat(Infinity).filter((child) => child != null && child !== false));
  return node;
}

const plural = (count, one, many = `${one}s`) => `${count} ${count === 1 ? one : many}`;
const when = (seconds) => new Date(seconds * 1000).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
const NAMES = { ComfyUI: "ComfyUI itself", Unknown: "Could not tell which one" };
const nameOf = (group) => NAMES[group] ?? group;
const through = (fact) => (fact.through ? `, through the ${fact.through} library` : "");

async function load() {
  try {
    const answer = await api.fetchApi("/nodesnitch/state");
    const content = await answer.json();
    problem = answer.ok ? "" : content.error;
    if (answer.ok) state = content;
  } catch {
    problem = "ComfyUI is not answering.";
  }
  draw();
  setBadge();
  announce();
}

async function markSeen(ids) {
  await api.fetchApi("/nodesnitch/seen", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ids }),
  });
  await load();
}

function toLookAt() {
  if (!state) return [];
  return state.groups
    .flatMap((group) => group.facts.filter((fact) => fact.look).map((fact) => ({ ...fact, group: group.name })))
    .sort((a, b) => b.level - a.level || a.first - b.first);
}

function setBadge() {
  // The tabs that ComfyUI returns are reactive: changing one is enough to redraw its icon.
  const tab = app.extensionManager.getSidebarTabs?.().find((one) => one.id === TAB);
  const count = toLookAt().length;
  if (tab) tab.iconBadge = count ? String(count) : null;
}

function announce() {
  const fresh = toLookAt().filter((fact) => fact.level >= SERIOUS && !announced.has(fact.id));
  if (!fresh.length) return;
  fresh.forEach((fact) => announced.add(fact.id));
  const [first] = fresh;
  app.extensionManager.toast?.add({
    severity: "warn",
    summary: fresh.length === 1 ? nameOf(first.group) + through(first) : `NodeSnitch: ${fresh.length} serious things to look at`,
    detail: fresh.length === 1 ? first.text : "Open the NodeSnitch tab in the sidebar.",
    life: 12000,
  });
}

function foldable(key, className, summary, body) {
  const node = el("details", { class: className, open: open.has(key) }, el("summary", {}, summary));
  if (open.has(key)) node.append(...body());
  node.addEventListener("toggle", () => {
    if (node.open === open.has(key)) return;
    node.open ? open.add(key) : open.delete(key);
    if (node.open && node.children.length === 1) node.append(...body());
  });
  return node;
}

function mark(fact) {
  if (fact.level >= SERIOUS) return el("span", { class: "ns-mark ns-serious", role: "img", "aria-label": "Serious" });
  if (fact.level) return el("span", { class: "ns-mark ns-notice", role: "img", "aria-label": "Worth a look" });
  return el("span", { class: "ns-mark" });
}

function factDetails(group, fact) {
  const asked = fact.asked_by && `, called by ${fact.asked_by}`;
  const line = fact.where ? `${fact.direct ? "In" : "Started in"} ${group}/${fact.where}${asked}` : nameOf(group);
  const where = (fact.where || fact.through) && line + through(fact);
  const times = fact.count === 1 ? when(fact.first) : `${fact.count} times, the last one on ${when(fact.last)}`;
  return [
    fact.why && el("p", {}, fact.why),
    fact.new && el("p", {}, `It had not done this before${fact.version ? ` version ${fact.version}` : ""}.`),
    fact.details.length > 0 && el("ul", { class: "ns-code" }, fact.details.map((line) => el("li", {}, line))),
    el("p", { class: "ns-muted" }, [where, times].filter(Boolean).join(". "), "."),
  ].filter(Boolean);
}

function lookRow(fact) {
  const title = [
    mark(fact),
    el("span", { class: "ns-text" }, fact.text, el("span", { class: "ns-who" }, nameOf(fact.group) + through(fact))),
    fact.new && el("span", { class: "ns-new" }, "New"),
  ];
  return foldable(`look-${fact.id}`, "ns-row", title, () => [
    el(
      "div",
      { class: "ns-body" },
      factDetails(fact.group, fact),
      el("button", { type: "button", class: "ns-button", onclick: () => markSeen([fact.id]) }, "Mark as reviewed"),
    ),
  ]);
}

function groupRow(group) {
  const title = [
    el("span", { class: "ns-text ns-name" }, nameOf(group.name)),
    el("span", { class: "ns-count", title: plural(group.facts.length, "thing") }, String(group.facts.length)),
  ];
  return foldable(`group-${group.name}`, "ns-row ns-group", title, () =>
    group.facts.map((fact) =>
      foldable(`fact-${fact.id}`, "ns-row ns-fact", [mark(fact), el("span", { class: "ns-text" }, fact.text)], () => [
        el("div", { class: "ns-body" }, factDetails(group.name, fact)),
      ]),
    ),
  );
}

function section(title, action, ...rows) {
  return el("section", {}, el("header", {}, el("h3", {}, title), action), rows);
}

async function copyReport(event) {
  const button = event.currentTarget;
  const answer = await api.fetchApi("/nodesnitch/report");
  if (!answer.ok) return;
  await navigator.clipboard.writeText(await answer.text());
  button.textContent = "Copied";
  setTimeout(() => (button.textContent = "Copy report"), 1500);
}

function content() {
  if (problem) return [el("p", { class: "ns-note" }, problem)];
  if (!state) return [];
  const { extensions, groups, quiet, missed } = state;
  if (!extensions) return [el("p", { class: "ns-note" }, "You have no other extensions installed.")];
  const look = toLookAt();
  const parts = [];
  if (look.length) {
    const all = el("button", { type: "button", class: "ns-link", onclick: () => markSeen(look.map((f) => f.id)) }, "Mark all as reviewed");
    parts.push(section("Worth a look", look.length > 1 && all, look.map(lookRow)));
  } else {
    const busy = extensions - quiet.length;
    const summary = busy
      ? `Nothing needs your attention. ${busy} of your ${plural(extensions, "extension")} did something outside ComfyUI, and all of it is ordinary or already reviewed.`
      : `Your ${plural(extensions, "extension")} did nothing outside ComfyUI.`;
    parts.push(el("p", { class: "ns-note" }, summary));
  }
  if (groups.length) parts.push(section("What each one did", null, groups.map(groupRow)));
  if (quiet.length) {
    const title = el("span", { class: "ns-text" }, `${plural(quiet.length, "extension")} stayed inside ComfyUI`);
    const names = () => [el("ul", { class: "ns-names" }, quiet.map((name) => el("li", {}, name)))];
    parts.push(el("section", {}, foldable("quiet", "ns-row", title, names)));
  }
  if (missed.length) {
    parts.push(
      el("p", { class: "ns-note" }, `ComfyUI ran the startup script of ${missed.join(", ")} before NodeSnitch, so that part was not seen.`),
    );
  }
  return parts;
}

function draw() {
  if (!root) return;
  const scroll = root.querySelector(".ns-scroll")?.scrollTop ?? 0;
  root.replaceChildren(
    el(
      "div",
      { class: "ns-top" },
      el("h2", {}, "NodeSnitch"),
      state && !problem && el("button", { type: "button", class: "ns-link", onclick: copyReport }, "Copy report"),
    ),
    el(
      "div",
      { class: "ns-scroll" },
      content(),
      el(
        "footer",
        {},
        "NodeSnitch only watches. It blocks nothing, and nothing leaves this computer. ",
        el("a", { href: HELP, target: "_blank", rel: "noreferrer" }, "What it cannot see"),
      ),
    ),
  );
  root.querySelector(".ns-scroll").scrollTop = scroll;
}

app.registerExtension({
  name: TAB,
  async setup() {
    document.head.append(el("link", { rel: "stylesheet", href: new URL("./nodesnitch.css", import.meta.url).href }));
    app.extensionManager.registerSidebarTab({
      id: TAB,
      icon: "nodesnitch-icon",
      title: "NodeSnitch",
      tooltip: "NodeSnitch: what your extensions do",
      type: "custom",
      render: (element) => {
        root = el("div", { class: "nodesnitch" });
        element.replaceChildren(root);
        draw();
        load();
      },
      destroy: () => (root = null),
    });
    api.addEventListener(TAB, load);
    await load();
  },
});
