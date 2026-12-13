const [incidents, summary] = await Promise.all(["incidents.json", "summary.json"].map((f) => fetch(f).then((r) => r.json())));
const $ = (id) => document.getElementById(id);
const NS = "http://www.w3.org/2000/svg";

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k in node ? (node[k] = v) : node.setAttribute(k, v);
  node.append(...children.filter((c) => c !== null));
  return node;
}
const svg = (tag, attrs, text) => {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (text) n.textContent = text;
  return n;
};

function spark(values) {
  const W = 260, H = 54, x = (i) => (i / (values.length - 1)) * W, y = (v) => H - 4 - v * (H - 8);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, "aria-hidden": "true" });
  root.append(svg("line", { x1: W / 2, x2: W / 2, y1: 0, y2: H, stroke: "var(--soft)", "stroke-dasharray": "3 3" }));
  root.append(svg("polyline", { points: values.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" "), fill: "none", stroke: "var(--many)", "stroke-width": 1.6, "stroke-linejoin": "round" }));
  return root;
}

function show(index) {
  const incident = incidents[index];
  [...$("tasks").children].forEach((b, i) => b.setAttribute("aria-pressed", i === index));
  const verdict = el("p", { role: "status", textContent: "Five minutes before and after the fault. Pick the service you would blame." });
  const cards = incident.services.map((service) => {
    const card = el("button", { className: "run", type: "button", "aria-pressed": "false" },
      el("span", { className: "top" }, el("span", { textContent: service.name }), el("span", { className: "result" })));
    for (const s of service.series) card.append(el("div", { className: "mname", textContent: s.name }), spark(s.v));
    card.onclick = () => reveal(service, card);
    return card;
  });
  function reveal(choice, chosen) {
    chosen.setAttribute("aria-pressed", "true");
    incident.services.forEach((s, i) => {
      cards[i].disabled = true;
      if (s.cause) {
        const r = cards[i].querySelector(".result");
        r.textContent = "Broke";
        r.classList.add("failed");
      }
      cards[i].append(el("div", { className: "why", textContent: `This method ranks it ${s.ours} of ${incident.total}. By spike, ${s.spike}.` }));
    });
    const cause = incident.services.find((s) => s.cause);
    const tool = cause.ours === 1 ? `This method put it first: its ${cause.metric} moved by ${cause.shift > 100 ? "over 100" : cause.shift} times its normal range and stayed there.` : `This method got this one wrong and ranked it ${cause.ours}.`;
    const spike = cause.spike === 1 ? " The biggest spike was right too." : ` The biggest spike ranked it ${cause.spike}.`;
    verdict.textContent = `${choice.cause ? "Right." : "Not that one."} It was ${cause.name} (${incident.fault[0].toLowerCase() + incident.fault.slice(1)}). ${tool}${cause.ours === 1 || cause.spike === 1 ? spike : ""}`;
  }
  $("task").replaceChildren(el("p", { className: "note", textContent: `${incident.system}, ${incident.total} services. Showing ${incident.services.length} of them.` }), verdict, el("div", { className: "runs" }, ...cards));
}
incidents.forEach((x, i) => $("tasks").append(el("button", { type: "button", textContent: x.title, onclick: () => show(i) })));
show(0);

const pct = (v) => `${Math.round(v * 100)}%`;
const re2 = summary.suites.find((s) => s.suite === "RE2");
for (const [value, text] of [[pct(re2["this method"][0]), "this method names the cause first"], [pct(re2["biggest spike"][0]), "for the biggest spike, with a perfectly timed alert"], [pct(summary.late[1]["biggest spike"]), "for the biggest spike, with an alert one minute late"]])
  $("stats").append(el("div", { className: "stat" }, el("b", { textContent: value }), el("span", { textContent: text })));

const LINES = [["biggest spike, robust", "var(--third)"], ["biggest spike", "var(--one)"], ["this method", "var(--many)"]];
function draw() {
  const W = Math.max(320, $("chart").clientWidth - 20), H = 300, L = 48, R = 20, T = 14, B = 46, rows = summary.late;
  const x = (late) => L + (late / 180) * (W - L - R), y = (v) => T + (1 - v) * (H - T - B);
  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "As the alert gets later, this method stays near 93% while the biggest spike falls from 76% to 7%." });
  for (const v of [0, 0.25, 0.5, 0.75, 1]) root.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "var(--line)" }), svg("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end" }, pct(v)));
  for (const r of rows) root.append(svg("text", { x: x(r.late), y: H - 24, "text-anchor": r.late === 180 ? "end" : "middle" }, r.late ? `${r.late / 60} min` : "0"));
  root.append(svg("text", { x: (L + W - R) / 2, y: H - 5, "text-anchor": "middle" }, "How late the alert is"));
  for (const [name, color] of LINES) {
    root.append(svg("polyline", { points: rows.map((r) => `${x(r.late)},${y(r[name])}`).join(" "), fill: "none", stroke: color, "stroke-width": 2 }));
    for (const r of rows) root.append(svg("circle", { cx: x(r.late), cy: y(r[name]), r: 5, fill: color, stroke: "var(--surface)", "stroke-width": 2 }));
  }
  for (const r of rows) {
    const w = (W - L - R) / 3, hit = svg("rect", { x: x(r.late) - w / 2, y: 0, width: w, height: H, fill: "transparent" });
    hit.onpointermove = (e) => {
      const tip = $("tip");
      tip.hidden = false;
      tip.textContent = `${r.late ? r.late / 60 + " min late" : "On time"}: ` + [...LINES].reverse().map(([n]) => `${n} ${pct(r[n])}`).join(", ");
      tip.style.left = Math.min(e.clientX + 14, innerWidth - 290) + "px";
      tip.style.top = e.clientY + 16 + "px";
    };
    hit.onpointerleave = () => ($("tip").hidden = true);
    root.append(hit);
  }
  $("chart").replaceChildren(root);
}
draw();
addEventListener("resize", draw);

const NAMES = { RE1: "RE1, used to build it", RE2: "RE2, fair test", RE3: "RE3, fair test, code bugs" };
$("table").append(
  el("tr", {}, ...["Recordings", "Outages", "This method first", "This method top 3", "Spike first", "Spike top 3"].map((t) => el("th", { textContent: t }))),
  ...summary.suites.map((s) => el("tr", {}, ...[NAMES[s.suite], s.cases, pct(s["this method"][0]), pct(s["this method"][1]), pct(s["biggest spike"][0]), pct(s["biggest spike"][1])].map((t) => el("td", { textContent: t })))));
