// The website. It draws the hall, sends guest lists to the solver (AWS Lambda)
// and walks guests from their old seat to their new one.

import { API_URL } from "./config.js";

const $ = (id) => document.getElementById(id);
const SVG = "http://www.w3.org/2000/svg";

// Map sizes, in SVG units.
const LEFT = 92, TOP = 52, COLUMN_GAP = 156, ROW_GAP = 108;
const SEAT_RING = 37;
const DOOR = { x: LEFT + 3 * COLUMN_GAP, y: TOP + 5 * ROW_GAP + 92 };

let sample = null;       // {tables, guests_csv, late_csv} from the solver
let plan = null;         // the latest answer from the solver
let slots = {};          // guest id -> {table, slot}: which chair they use
let before = null;       // the chairs before the latest change
let dots = new Map();    // guest id -> their dot on the map
let comparing = false;   // are we showing the "starting over" plan?

// ---------- talking to the solver ----------

async function ask(action, data = {}) {
  let response;
  try {
    // Plain text keeps the browser from sending an extra check-up request.
    response = await fetch(API_URL, {
      method: "POST",
      headers: { "Content-Type": "text/plain" },
      body: JSON.stringify({ action, ...data }),
    });
  } catch {
    throw new Error("Could not reach the solver. Check your connection and try again.");
  }
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(answer.error || "The solver had a problem. Try again.");
  return answer;
}

// Runs a job while the buttons are off, and shows any error.
async function busy(text, job) {
  const buttons = document.querySelectorAll(".story button, #upload");
  buttons.forEach((b) => (b.disabled = true));
  $("message").textContent = text;
  try {
    await job();
    $("message").textContent = plan?.warnings?.[0] ?? "";
  } catch (error) {
    $("message").textContent = error.message;
  } finally {
    buttons.forEach((b) => (b.disabled = false));
    $("use-sample").disabled = !sample;
  }
}

// ---------- CSV ----------

const cell = (text) => (/[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text);

function toCsv(guests) {
  const lines = guests.map((g) => [
    g.name, g.family, g.side, g.age_group, g.wheelchair ? "yes" : "no", g.keep_apart_from.join(";"),
  ].map(cell).join(","));
  return ["name,family,side,age_group,wheelchair,keep_apart_from", ...lines].join("\n");
}

function saveFile(name, text) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(["\ufeff" + text], { type: "text/csv" }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

// ---------- drawing ----------

function draw(tag, attributes, parent, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text) node.textContent = text;
  parent.append(node);
  return node;
}

function make(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

const tableById = (id) => sample.tables[id - 1];
const centre = (table) => ({ x: LEFT + table.column * COLUMN_GAP, y: TOP + table.row * ROW_GAP });

function chair({ table: id, slot }) {
  const table = tableById(id), { x, y } = centre(table);
  const angle = (slot / table.seats) * 2 * Math.PI - Math.PI / 2;
  return { x: x + SEAT_RING * Math.cos(angle), y: y + SEAT_RING * Math.sin(angle) };
}

function drawHall() {
  const map = $("map");
  map.replaceChildren();
  // Cold air coming in from the door.
  for (const [dx, bend] of [[-150, -110], [-40, -40], [40, 50], [150, 120]]) {
    draw("path", { class: "draught", d: `M${DOOR.x + dx / 3} ${DOOR.y} q ${bend / 3} -90 ${bend} -190` }, map);
  }
  draw("line", { class: "door", x1: DOOR.x - 62, x2: DOOR.x + 62, y1: DOOR.y, y2: DOOR.y }, map);
  draw("text", { class: "note", x: DOOR.x + 80, y: DOOR.y + 5 }, map, "Main entrance, cold air comes in here");

  draw("g", { id: "trails" }, map); // under the tables, so numbers stay readable

  for (const table of sample.tables) {
    const { x, y } = centre(table);
    const group = draw("g", {
      class: "table" + (table.warm ? " warm" : ""), id: `table-${table.id}`, tabindex: 0, role: "button",
      "aria-label": `Table ${table.id}, ${table.warm ? "warm" : "cool"}${table.near_entrance ? ", near the entrance" : ""}`,
    }, map);
    draw("circle", { class: "reach", cx: x, cy: y, r: 49 }, group);
    draw("circle", { class: "top", cx: x, cy: y, r: 23 }, group);
    draw("text", { x, y: y + 6 }, group, String(table.id));
    for (let slot = 0; slot < table.seats; slot++) {
      const seat = chair({ table: table.id, slot });
      draw("circle", { class: "seat", cx: seat.x, cy: seat.y, r: 5.5 }, group);
    }
    if (table.heater) {
      draw("path", { class: "flame", d: `M${x + 66} ${y - 18} c 10 10 11 22 0 26 c -11 -4 -10 -14 -4 -18 c 1 4 4 4 4 -8 z` }, map);
      draw("text", { class: "note hot", x: x + 53, y: y + 25 }, map, "Heater");
    }
    group.addEventListener("click", () => chooseTable(table.id));
    group.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        chooseTable(table.id);
      }
    });
  }
  draw("g", { id: "guests" }, map);
  dots = new Map();
}

// Give everyone a chair. People who stay at their table keep the same chair.
function giveChairs(seats, old = {}) {
  const taken = {}, result = {}, waiting = [];
  for (const [guest, table] of Object.entries(seats)) {
    taken[table] ??= new Set();
    if (old[guest]?.table === table) {
      result[guest] = old[guest];
      taken[table].add(old[guest].slot);
    } else {
      waiting.push([guest, table]);
    }
  }
  for (const [guest, table] of waiting) {
    let slot = 0;
    while (taken[table].has(slot)) slot++;
    taken[table].add(slot);
    result[guest] = { table, slot };
  }
  return result;
}

const moveDot = (dot, { x, y }) => { dot.style.transform = `translate(${x}px, ${y}px)`; };

function showGuests(delayFor) {
  const layer = $("guests");
  const moved = new Set(plan.moved), late = new Set(plan.late_ids);
  const size = { child: 4.2, adult: 5.4, grandparent: 6.8 };
  for (const guest of plan.guests) {
    let dot = dots.get(guest.id);
    if (!dot) {
      dot = draw("g", {}, layer);
      if (guest.wheelchair) draw("rect", { x: -6, y: -6, width: 12, height: 12, rx: 2 }, dot);
      else draw("circle", { r: size[guest.age_group] }, dot);
      moveDot(dot, DOOR); // everyone walks in through the door
      dot.addEventListener("pointerenter", () => showTip(guest.id));
      dot.addEventListener("pointerleave", () => { $("tip").hidden = true; });
      dot.addEventListener("click", () => chooseTable(slots[guest.id].table));
      dots.set(guest.id, dot);
    }
    dot.setAttribute("class", ["guest", guest.age_group === "grandparent" && "old", guest.wheelchair && "chair",
      moved.has(guest.id) && "moved", late.has(guest.id) && "late"].filter(Boolean).join(" "));
  }
  layer.getBoundingClientRect(); // make the browser notice the starting spots
  for (const [guest, dot] of dots) {
    dot.style.transitionDelay = `${delayFor(guest)}ms`;
    moveDot(dot, chair(slots[guest]));
  }
}

function drawTrails() {
  const layer = $("trails");
  layer.replaceChildren();
  if (comparing || !before) return;
  for (const guest of plan.moved) {
    const from = chair(before[guest]), to = chair(slots[guest]);
    const bend = { x: (from.x + to.x) / 2 + 24, y: (from.y + to.y) / 2 - 24 };
    draw("path", { class: "trail", d: `M${from.x} ${from.y} Q ${bend.x} ${bend.y} ${to.x} ${to.y}` }, layer);
  }
}

function showTip(id) {
  const guest = plan.guests.find((g) => g.id === id);
  const tip = $("tip"), hall = tip.parentElement.getBoundingClientRect();
  const spot = dots.get(id).getBoundingClientRect();
  const facts = [guest.family, guest.age_group !== "adult" && guest.age_group, guest.wheelchair && "wheelchair user"];
  tip.replaceChildren(make("strong", guest.name), facts.filter(Boolean).join(", "));
  tip.style.left = `${spot.x - hall.x + spot.width / 2}px`;
  tip.style.top = `${spot.y - hall.y}px`;
  tip.hidden = false;
}

function chooseTable(id) {
  document.querySelectorAll(".chosen").forEach((n) => n.classList.remove("chosen"));
  $(`table-${id}`).classList.add("chosen");
  const section = $(`list-${id}`);
  section?.classList.add("chosen");
  section?.scrollIntoView({ behavior: "smooth", block: "center" });
}

// ---------- text on the page ----------

const people = (n) => `${n} guest${n === 1 ? "" : "s"}`;

function say(lead, number, text, detail) {
  $("headline").replaceChildren(`${lead} `, make("b", String(number)), ` ${text}`);
  $("detail").textContent = detail;
}

function sayResult() {
  const { score } = plan;
  if (!plan.moved) {
    say("", `${score.percent}%`, score.problems.length ? "of the rules kept." : "Every rule kept.",
      `${people(plan.guests.length)} seated. ${score.satisfied} of ${score.total} checks passed.`);
  } else if (comparing) {
    say("Starting over moves", plan.moved_if_started_over, "guests.", "Same wedding, but solved again from the beginning.");
  } else {
    const moved = plan.moved.length, arrived = plan.late_ids.length;
    const stay = plan.guests.length - arrived - moved;
    say("Moved only", moved, moved === 1 ? "guest." : "guests.",
      (arrived ? `${people(arrived)} arrived late and all have seats. ` : "Those two now sit apart. ") +
      `${stay} stay exactly where they are. Rules kept: ${score.percent}%.`);
  }
}

function showRules() {
  const box = $("rules");
  box.replaceChildren(...plan.score.rules.map((rule) => {
    const item = make("div", "", rule.satisfied < rule.total ? "broken" : "");
    item.append(make("b", `${rule.satisfied}/${rule.total}`), rule.label);
    return item;
  }));
  if (plan.score.problems.length) {
    const problems = make("ul");
    problems.append(...plan.score.problems.map((p) => make("li", p.message)));
    box.append(problems);
  }
  box.hidden = false;
}

function showMoves() {
  $("moves").hidden = !plan.moved;
  if (!plan.moved) return;
  const name = Object.fromEntries(plan.guests.map((g) => [g.id, g.name]));
  const row = (id, where, className) => {
    const item = make("li", name[id], className);
    item.append(make("span", where));
    return item;
  };
  $("move-list").replaceChildren(
    ...plan.late_ids.map((id) => row(id, `arrives, table ${plan.seats[id]}`, "arrives")),
    ...plan.moved.map((id) => row(id, `table ${before[id].table} → ${plan.seats[id]}`)));
}

function showList() {
  const moved = new Set(plan.moved), late = new Set(plan.late_ids);
  $("table-list").replaceChildren(...sample.tables.map((table) => {
    const seated = plan.guests.filter((g) => plan.seats[g.id] === table.id);
    const section = make("section", "", table.warm ? "warm" : "");
    section.id = `list-${table.id}`;
    const list = make("ul");
    list.append(...seated.map((g) => {
      const item = make("li", `${g.name} `, late.has(g.id) ? "late" : moved.has(g.id) ? "moved" : "");
      item.append(make("small", g.family));
      return item;
    }));
    section.append(make("h3", `Table ${table.id}, ${seated.length} of ${table.seats} seats`), list);
    return section;
  }));
  $("names").replaceChildren(...plan.guests.map((g) => new Option("", g.name)));
  $("list").hidden = false;
}

function showPlan(delayFor) {
  $("map").classList.toggle("replanned", Boolean(plan.moved));
  $("compare").hidden = !plan.moved;
  $("compare").textContent = "Show what starting over does";
  $("start-actions").hidden = true;
  $("plan-actions").hidden = false;
  showGuests(delayFor);
  drawTrails();
  sayResult();
  showRules();
  showMoves();
  showList();
  $("search").value = "";
  search();
}

function search() {
  const wanted = $("search").value.trim().toLowerCase();
  const found = new Set(plan.guests.filter((g) => `${g.name} ${g.family}`.toLowerCase().includes(wanted)).map((g) => g.id));
  $("map").classList.toggle("searching", wanted !== "");
  dots.forEach((dot, id) => dot.classList.toggle("found", found.has(id)));
  const tables = new Set([...found].map((id) => plan.seats[id]));
  for (const { id } of sample.tables) $(`list-${id}`).hidden = wanted !== "" && !tables.has(id);
}

// ---------- the three jobs ----------

const seatEveryone = (guests_csv) => busy("Trying thousands of seating plans…", async () => {
  plan = await ask("solve", { guests_csv });
  slots = giveChairs(plan.seats);
  before = null;
  comparing = false;
  drawHall();
  // Guests walk in table by table, the furthest (warmest) tables first.
  showPlan((guest) => slots[guest].table * 45);
});

const replan = (guests, late_csv) => busy("Finding the smallest change…", async () => {
  const answer = await ask("replan", { guests_csv: toCsv(guests), late_csv, seats: plan.seats });
  before = comparing ? giveChairs(plan.seats, before) : slots;
  plan = answer;
  comparing = false;
  slots = giveChairs(plan.seats, before);
  const late = new Set(plan.late_ids);
  // First the seated guests make room, then the late family walks in.
  showPlan((guest) => (late.has(guest) ? 1300 : 200));
});

function compare() {
  comparing = !comparing;
  const seats = comparing ? plan.fresh_seats : plan.seats;
  slots = giveChairs(seats, before);
  dots.forEach((dot, id) => {
    dot.style.transitionDelay = "0ms";
    dot.classList.toggle("moved", Boolean(before[id]) && before[id].table !== seats[id]);
    moveDot(dot, chair(slots[id]));
  });
  $("compare").textContent = comparing ? "Back to the small change" : "Show what starting over does";
  drawTrails();
  sayResult();
}

// ---------- pop-up forms ----------

function addPerson(person = { name: "", age_group: "adult", wheelchair: false }) {
  const row = make("div", "", "person");
  const name = Object.assign(make("input"), { value: person.name, required: true, maxLength: 60, placeholder: "Full name" });
  name.setAttribute("aria-label", "Name");
  const age = make("select");
  age.setAttribute("aria-label", "Age group");
  for (const [text, value] of [["Adult", "adult"], ["Child", "child"], ["Grandparent", "grandparent"]]) {
    age.append(new Option(text, value));
  }
  age.value = person.age_group;
  const label = make("label");
  label.append(Object.assign(make("input"), { type: "checkbox", checked: person.wheelchair }), "Wheelchair");
  const remove = Object.assign(make("button", "×", "remove"), { type: "button" });
  remove.setAttribute("aria-label", "Remove this person");
  remove.onclick = () => { if ($("late-rows").children.length > 1) row.remove(); };
  row.append(name, age, label, remove);
  $("late-rows").append(row);
}

function openLate() {
  // The sample late family has no commas inside its cells, so split() is enough.
  const family = sample.late_csv.trim().split("\n").slice(1).map((line) => line.split(","));
  $("late-family").value = family[0][1];
  $("late-rows").replaceChildren();
  for (const [name, , , age_group, wheelchair] of family) {
    addPerson({ name, age_group, wheelchair: wheelchair === "yes" });
  }
  $("late-dialog").showModal();
}

$("late-form").addEventListener("submit", () => {
  const family = $("late-family").value.trim();
  const late = [...$("late-rows").children].map((row) => {
    const [name, wheelchair] = row.querySelectorAll("input");
    return {
      name: name.value.trim(), family, side: "", age_group: row.querySelector("select").value,
      wheelchair: wheelchair.checked, keep_apart_from: [],
    };
  });
  replan(plan.guests, toCsv(late));
});

$("apart-form").addEventListener("submit", (event) => {
  const find = (id) => plan.guests.find((g) => g.name.toLowerCase() === $(id).value.trim().toLowerCase());
  const a = find("apart-a"), b = find("apart-b");
  if (!a || !b || a === b) {
    event.preventDefault();
    $("apart-message").textContent = "Choose two different people from the guest list.";
    return;
  }
  // Send a changed copy, so a failed request leaves the current plan alone.
  replan(plan.guests.map((g) => (g === a ? { ...g, keep_apart_from: [...g.keep_apart_from, b.name] } : g)), "");
});

// ---------- buttons ----------

$("use-sample").onclick = () => seatEveryone(sample.guests_csv);
$("upload").onchange = async (event) => {
  const file = event.target.files[0];
  if (file && sample) await seatEveryone(await file.text());
  event.target.value = "";
};
$("template").onclick = () => { if (sample) saveFile("guest-list-example.csv", sample.guests_csv); };
$("late").onclick = openLate;
$("add-person").onclick = () => addPerson();
$("compare").onclick = compare;
$("apart").onclick = () => {
  $("apart-form").reset();
  $("apart-message").textContent = "";
  $("apart-dialog").showModal();
};
$("download").onclick = () => {
  const rows = [...plan.guests].sort((a, b) => plan.seats[a.id] - plan.seats[b.id]);
  saveFile("seating-plan.csv", ["table,name,family",
    ...rows.map((g) => [String(plan.seats[g.id]), g.name, g.family].map(cell).join(","))].join("\n"));
};
$("restart").onclick = () => location.reload();
$("search").oninput = search;
document.querySelectorAll("[data-close]").forEach((b) => { b.onclick = () => b.closest("dialog").close(); });

// On opening: fetch the empty hall. This also wakes the Lambda function up.
busy("Opening the hall…", async () => {
  sample = await ask("sample");
  drawHall();
});
