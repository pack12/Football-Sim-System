// The game's own screens. This runs after the league page's script and uses its tables and helpers.
let HOME = null, report = null, job = null, order = "rank", busy = false, VIEWING = null;      // VIEWING: how the save being played wants its games shown
const LEAGUE = () => [...(S ? [["standings", "Standings"], ["scores", "Scores"], ["leaders", "Leaders"], ...(S.lastWeek > S.weeks || S.past.length ? [["playoffs", "Playoffs"]] : [])] : []),
  ["moves", "Moves"], ["history", "History"], ["weapons", "All Weapons"]];
const on = c => {        // whichever text is easier to read on a team's color
  const [r, g, b] = [1, 3, 5].map(i => { const v = parseInt(c.slice(i, i + 2), 16) / 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.24 ? "#14181a" : "#fff";
};
const button = (text, cls, act) => { const b = make("button", text, cls); b.type = "button"; b.onclick = act; return b; };
const row = (...items) => { const d = make("div", undefined, "buttons"); d.append(...items.filter(Boolean)); return d; };
const mineAt = () => DATA.teams.findIndex(t => t.name === DATA.mine);
const full = n => `${team(n).city} ${n}`;

// --- talking to the game ----------------------------------------------------
async function ask(path, body) {
  const how = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json", "X-Footballsim": "1" }, body: JSON.stringify(body) };
  let answer;
  try { answer = await fetch(path, how); } catch { throw new Error("The game is not running any more. Start it again with: python3 -m footballsim play"); }
  const data = await answer.json();
  if (!answer.ok) throw new Error(data.error);
  return data;
}
let sayTimer;
function say(text, bad = false) {
  const box = $("say"); box.textContent = text; box.className = bad ? "bad" : ""; clearTimeout(sayTimer);
  // A popover, so that it is not hidden behind an open window.
  if (box.matches(":popover-open")) box.hidePopover();
  if (text) { box.showPopover(); sayTimer = setTimeout(() => { box.hidePopover(); box.textContent = ""; }, bad ? 9000 : 5000); }
}
function take(state) {
  DATA = state.league; S = DATA.season; O = DATA.office; HOME = state.home; report = state.report; job = state.job; VIEWING = state.viewing || null; told = false;
  week = S ? Math.max(1, Math.min(S.week - 1, S.lastWeek)) : 1;
  document.title = DATA.mine ? `${full(DATA.mine)}` : "Choose your team";
  const c = DATA.mine ? team(DATA.mine).colors[0] : "#245c3a", root = document.documentElement.style;
  root.setProperty("--team", c); root.setProperty("--on-team", on(c));
}
async function act(path, body = {}, then = "home") {
  if (busy) return; busy = true;
  try { const state = await ask(path, body); take(state); if (state.said) say(state.said); go(then); }
  catch (e) { say(e.message, true); }
  busy = false;
}
async function start(path) {       // something that takes a while
  if (busy) return; busy = true;
  try { job = (await ask(path, {})).job; showJob(); await follow(); }
  catch (e) { say(e.message, true); }
  busy = false;
}
// Your game opens as soon as it is there. The rest of the league plays behind it.
let behind = null;        // settles when the week is saved
async function watchWeek() {
  if (busy) return; busy = true;
  const box = $("watching"), wait = make("div", "Your game is about to start...", "wait");
  try {
    try { job = (await ask("/api/watch", {})).job; }
    catch (e) { if (e.message !== "There is nothing here.") throw e; busy = false; return start("/api/play"); }      // an older program is still running
    box.replaceChildren(wait); box.hidden = false; document.body.style.overflow = "hidden";
    while (job && !job.ready) { await new Promise(r => setTimeout(r, 150)); job = (await ask("/api/job")).job; }
    if (!job) { box.hidden = true; document.body.style.overflow = ""; await follow(); busy = false; return HOME.last ? watch(HOME.last.week, true) : undefined; }
    behind = (async () => { while (job) { await new Promise(r => setTimeout(r, 500)); job = (await ask("/api/job")).job; } take(await ask("/api/state")); go("home"); })();
    behind.catch(() => {}); watch(job.ready, true);
  } catch (e) { box.hidden = true; document.body.style.overflow = ""; say(e.message, true); }
  busy = false;
}
async function settled() {      // before anything that needs the finished week
  if (!behind) return true;
  const showing = setInterval(() => job && showJob(), 200);
  try { await behind; } catch (e) { say(e.message, true); return false; } finally { clearInterval(showing); behind = null; $("job").close(); }
  if (report && report.error) { say(report.error, true); return false; }
  return true;
}
async function skipWeek() {
  await start("/api/play"); if (report && !report.error && report.yours && HOME.last) unveil(HOME.last.week);
}
async function follow() {
  while (job) { await new Promise(r => setTimeout(r, 350)); job = (await ask("/api/job")).job; showJob(); }
  take(await ask("/api/state")); go("home");
  if (report && report.error) say(report.error, true);
}
function showJob() {
  const d = $("job"); if (!job) return d.close();
  const bar = make("progress"); bar.setAttribute("aria-label", job.text); if (job.total) { bar.max = job.total; bar.value = job.done; }
  d.replaceChildren(make("h2", job.text), bar, make("p", job.total ? `${job.done} of ${job.total} games finished` : "Every team is making its moves.", "muted"));
  if (!d.open) d.showModal();
}
function confirmThen(title, parts, yes, action) {
  const d = $("ask"), close = button("Cancel", "plain", () => d.close());
  d.replaceChildren(make("h2", title), ...parts.map(p => p instanceof Node ? p : make("p", p)), row(yes && button(yes, "big", () => { d.close(); action(); }), close));
  if (!yes) close.textContent = "Close";
  d.showModal(); close.focus();
}

// --- getting around ---------------------------------------------------------
function go(where) {
  if (!DATA.mine && ["home", "office", "season"].includes(where)) where = "teams";
  if (where === "season") where = "home";
  if (["standings", "scores", "leaders", "playoffs"].includes(where) && !LEAGUE().some(v => v[0] === where)) where = LEAGUE()[0][0];
  now = where; const spot = typeof where === "number" ? `team-${where}` : where;
  if (location.hash.slice(1) !== spot) history.pushState(null, "", `#${spot}`);
  drawTop();
  ({ home: drawHome, teams: drawCards, standings: drawStandings, scores: drawScores, leaders: drawLeaders, playoffs: drawPlayoffs, weapons: drawWeapons,
     office: drawOffice, free: drawFree, moves: drawMoves, history: drawHistory, saves: drawSaves, "new-save": drawNewSave, viewing: drawViewing }[where] || drawOneTeam)();
  scrollTo(0, 0);
}
function route() {
  const h = location.hash.slice(1), n = h.startsWith("team-") ? +h.slice(5) : NaN;
  go(n >= 0 && n < DATA.teams.length ? n : ["teams", "standings", "scores", "leaders", "playoffs", "weapons", "office", "free", "moves", "history", "saves", "new-save", "viewing"].includes(h) ? h : "home");
}
drawTeams = () => {};
function drawTop() {
  const who = $("who"), tabs = $("tabs"), sub = $("sub"), me = mineAt(); who.replaceChildren(); tabs.replaceChildren(); sub.replaceChildren();
  const inLeague = LEAGUE().some(v => v[0] === now);
  if (DATA.mine) who.append(make("b", full(DATA.mine)), make("span", `${S && S.year === DATA.year ? view().records[DATA.mine][0] + " · " : ""}${DATA.year} · ${money(DATA.teams[me].space)} cap space`));
  else who.append(make("b", "Choose your team"));
  const files = button("Saves", "files", () => go("saves")); if (["saves", "new-save", "viewing"].includes(now)) files.setAttribute("aria-current", "page"); who.append(files);
  const main = DATA.mine ? [["home", "Home"], [me, "Roster"], ["office", "Front office"], ["free", "Free agents"], [LEAGUE()[0][0], "League"], ["teams", "All teams"]]
    : [["teams", "All teams"], ["free", "Free agents"], [LEAGUE()[0][0], "League"]];
  for (const [key, title] of main) {
    const b = button(title, "", () => go(key)), here = title === "League" ? inLeague : title === "All teams" ? now === "teams" || (typeof now === "number" && now !== me) : now === key;
    if (here) b.setAttribute("aria-current", "page");
    if (key === "home" && HOME.inbox && HOME.inbox.length) b.append(make("i", HOME.inbox.length));
    tabs.append(b);
  }
  if (inLeague) for (const [key, title] of LEAGUE()) { const b = button(title, "", () => go(key)); if (now === key) b.setAttribute("aria-current", "page"); sub.append(b); }
}

// --- choosing a team --------------------------------------------------------
function choose(t) {
  if (!DATA.mine) return take_office(t.name);
  confirmThen(`Take over the ${t.name}?`, [`A computer GM takes over the ${DATA.mine}. The league carries on from where it is, and you can come back later.`],
    `Run the ${t.name}`, () => take_office(t.name));
}
const SORTS = { rank: ["Best first", (a, b) => a.ranks[0] - b.ranks[0]], worst: ["Biggest rebuild first", (a, b) => b.ranks[0] - a.ranks[0]],
  space: ["Most cap space first", (a, b) => b.space - a.space], place: ["By division", () => 0] };
function drawCards() {
  const box = $("team"), cards = make("div"); cards.id = "cards";
  box.replaceChildren(make("h1", DATA.mine ? "All teams" : "Which team do you want to run?"),
    make("p", "75 is an average starter and 90 is a star. A good team wins sooner; a weak one is yours to build.", "note"));
  const pick = make("select"), bar = make("label", "Show ", "toolbar"); for (const [k, [title]] of Object.entries(SORTS)) { const o = make("option", title); o.value = k; pick.append(o); }
  pick.value = order; pick.onchange = () => { order = pick.value; drawCards(); }; bar.append(pick); box.append(bar, cards);
  for (const t of [...DATA.teams].sort(SORTS[order][1])) {
    const c = make("article", undefined, `card${t.name === DATA.mine ? " yours" : ""}`), top = make("div", undefined, "top"), inside = make("div", undefined, "in"), facts = make("dl");
    c.style.setProperty("--c", t.colors[0]); c.style.setProperty("--on", on(t.colors[0]));
    top.append(make("h3", `${t.city} ${t.name}`), make("small", `${t.place.join(" ")} · ranked ${t.ranks[0]} of ${DATA.teams.length}${S ? ` · ${view().records[t.name][0]}` : ""}`));
    for (const [k, v] of [["Offense", t.offense], ["Defense", t.defense], ["Cap space", `$${Math.round(t.space)}M`]]) { const d = make("div"); d.append(make("dt", k), make("dd", v)); facts.append(d); }
    const best = [...t.men].sort((a, b) => b.overall - a.overall).slice(0, 3), stars = make("p"), armed = t.men.filter(m => m.weapon);
    stars.append(make("strong", "Best players: "), best.map(m => `${m.name} (${m.group} ${m.overall})`).join(", "));
    inside.append(facts, stars);
    if (armed.length) { const w = make("p"); w.append(make("strong", armed.length > 1 ? "Weapons: " : "Weapon: "), armed.map(m => `${m.weapon} (${m.group})`).join(", ")); inside.append(w); }
    const i = DATA.teams.indexOf(t), look = button("See roster", "plain", () => go(i)), run = button("Run this team", "big", () => choose(t));
    run.style.setProperty("--team", t.colors[0]); run.style.setProperty("--on-team", on(t.colors[0]));
    look.setAttribute("aria-label", `See the ${t.name} roster`); run.setAttribute("aria-label", `Run the ${t.name}`);
    inside.append(t.name === DATA.mine ? row(look, make("strong", "Your team")) : row(run, look)); c.append(top, inside); cards.append(c);
  }
}
function drawOneTeam() {
  drawTeam(); const t = DATA.teams[now];
  if (t.name !== DATA.mine) $("team").firstChild.after(row(button(`Run the ${t.name}`, "big", () => choose(t)), button("Back to all teams", "plain", () => go("teams"))));
}

// --- home -------------------------------------------------------------------
function side(n, right) {
  const t = team(n), d = make("div", undefined, `side${right ? " right" : ""}`); d.style.setProperty("--c", t.colors[0]);
  d.append(make("small", t.city), make("b", n), make("small", `${S ? view().records[n][0] + " · " : ""}offense ${t.offense}, defense ${t.defense}`)); return d;
}
function match(left, word, right) { const m = make("div", undefined, "match"); m.append(side(left), make("em", word), side(right, true)); return m; }
function hero() {
  const h = make("section", undefined, "panel"), H = HOME, title = t => h.append(make("h2", t)), p = (t, cls) => h.append(make("p", t, cls)); h.id = "hero";
  const next = H.next, when = next && next.name.replace("Week", "week"), playText = "Continue";
  const playOn = () => next && next.yours ? watchWeek() : start("/api/play");
  const blocked = H.wrong && [make("p", H.wrong, "warn"), row(button("Fill the roster with inexpensive players", "big", () => act("/api/fill")), button("Front office", "plain", () => go("office")))];
  if (H.phase === "unseen") {
    title(`${H.last.name}: your game is ready`); h.append(match(H.last.away, "at", H.last.home));
    h.append(row(button("Watch the game", "big", () => watch(H.last.week, true)), button("Just tell me the result", "plain", () => unveil(H.last.week)), !H.wrong && next && button(`Continue to ${when}`, "plain", playOn)));
    if (blocked) h.append(...blocked);
  } else if (H.phase === "market") {
    title(`Spring ${DATA.year}: free agency, round ${H.round} of ${H.rounds}`); p(H.text); if (H.needs) p(`You are short or thin at ${H.needs}.`);
    p(H.offers ? `You have ${H.offers} offer${H.offers > 1 ? "s" : ""} out. Players choose once every team has bid.` : "You have no offers out this round.", "muted");
    h.append(row(button(H.round === H.rounds ? "Finish free agency" : "Play this round", "big", () => start("/api/spring")), button("See free agents", "plain", () => go("free"))));
  } else if (H.phase === "over") {
    title(`The ${DATA.year} season is over`); h.append(make("strong", H.champion === DATA.mine ? "You are the champions!" : `The ${full(H.champion)} are the champions.`, "lead"));
    h.append(row(button("Look back on your season", "big", () => showReview(true))));
    if (H.ending.length) p(`${H.ending.length} of your deals end now. Those players become free agents when the new year starts.`);
    h.append(row(button("Start the offseason", "plain", () => confirmThen("Close the year?", [
      H.ending.length ? `These players leave unless you extend them first: ${H.ending.slice(0, 8).map(m => `${m.name} (${m.group} ${m.overall})`).join(", ")}${H.ending.length > 8 ? ` and ${H.ending.length - 8} more` : ""}.` : "None of your deals end this year.",
      "You can bid to bring them back in free agency."], "Start the offseason", () => start("/api/spring"))), button("Front office", "plain", () => go("office"))));
  } else {
    title(next.name); next.opponent ? h.append(match(DATA.mine, next.where, next.opponent)) : p(next.start ? "A new season. Week 1 draws up the schedule and starts it." : next.playoffs ? "You are not in this round. The playoffs go on without you." : "Your week off. The rest of the league plays.");
    blocked ? h.append(...blocked) : h.append(row(button(playText, "big", playOn), next.yours && button("Skip to the result", "plain", skipWeek)));
  }
  return h;
}
function news() {
  if (!report || report.error) return null;
  const lines = [...(report.yours instanceof Array ? report.yours : []), ...report.news]; if (!lines.length && !report.round) return null;
  const box = make("section", undefined, "panel"), list = make("ul"); box.append(make("h3", report.round ? `Round ${report.round}: ${report.signed} players signed` : "Around the league"));
  for (const l of lines) list.append(make("li", l)); box.append(list); return box;
}
function offers() {
  if (!HOME.inbox.length) return null;
  const box = make("section", undefined, "panel"); box.append(make("h3", "Trades offered to you"));
  const names = l => l.map(m => `${m.name} (${m.group} ${m.overall})`).join(" and ");
  for (const o of HOME.inbox) {
    const line = make("div", undefined, "offer"), text = make("div"); text.append(make("strong", `The ${o.team}`), ` offer ${names(o.get)} for ${names(o.send)}.`);
    line.append(text, button("Look closer", "small", () => {
      const sides = make("div", undefined, "sides");
      for (const [title, men] of [["You send", o.send], ["You get", o.get]]) {
        const d = make("div"); d.append(make("h3", title));
        for (const m of men) { const x = make("div"); x.append(make("strong", m.name), make("small", `${m.group}, rated ${m.overall}, age ${m.age}`), make("small", `Owed ${money(m.owed)} through ${m.until}`)); if (m.weapon) x.append(label(m.weapon)); d.append(x); }
        sides.append(d);
      }
      confirmThen(`Trade with the ${o.team}`, [sides, o.problem || o.cap], o.problem ? "" : "Make this trade", () => act("/api/accept", { offer: { team: o.team, gives: o.gives, wants: o.wants } }));
    })); box.append(line);
  }
  box.append(make("p", "Offers last until you play on.", "note")); return box;
}
function schedule() {
  const me = DATA.mine, rows = [];
  for (let w = 1; w <= S.lastWeek; w++) {
    const g = S.games.find(x => x[0] === w && (x[1] === me || x[2] === me));
    if (g && w > S.weeks && S.games.some(x => hidden(x) && x[0] < w)) break;      // would give away a hidden result
    if (!g) { if (w <= S.weeks) rows.push([[weekName(w), make("span", "Week off", "muted"), "", ""]]); continue; }
    const other = g[1] === me ? g[2] : g[1], line = make("span", g[1] === me ? "vs " : "at "), done = g.length > 4; line.append(name(other));
    const b = done ? make("span", undefined, "pair") : ""; if (b) { const see = button("Watch", "small", () => watch(w, hidden(g))); see.setAttribute("aria-label", `Watch ${weekName(w)}`); if (!hidden(g)) { const tell = button("Report", "small", () => showReport(w)); tell.setAttribute("aria-label", `Report of ${weekName(w)}`); b.append(tell); } b.append(see); }
    rows.push([[weekName(w), line, hidden(g) ? "Ready to watch" : played(g) ? result(g, me) : w === S.week ? "Next" : "", b], w === S.week ? "mine" : ""]);
  }
  return sheet(["Week", "Opponent", "Result", ""], rows, "Your schedule");
}
function drawHome() {
  const box = $("team"); box.replaceChildren(hero()); const left = make("div"), right = make("div"), grid = make("div", undefined, "columns");
  left.append(...[lastGame(), offers(), news(), S && HOME.phase !== "market" && schedule()].filter(Boolean));
  if (S) {
    right.append(standing(view().divisions.find(d => d[2].includes(DATA.mine))));
    const l = leadersOf(team(DATA.mine)); if (l.querySelector("tbody tr")) right.append(l);
  } else right.append(sheet(["", "Player", ">Age", ">Rating"], [...team(DATA.mine).men].sort((a, b) => b.overall - a.overall).slice(0, 10).map(m => [[m.group, person(m), m.age, m.overall]]), "Your best players"));
  const chase = S && HOME.phase !== "market" && view().race ? view().race.mine : [];
  if (chase.length) {
    const box = make("section", undefined, "panel"), list = make("ul"); box.append(make("h3", "Chasing a Weapon"));
    for (const [id, who, weapon, value, pace, mark, what, place] of chase) {
      const li = make("li"); li.append(id ? openPlayer.link({ id, name: who }) : who, make("strong", ` ${weapon}: `), `${value} ${what}${pace ? `, on pace for ${pace}` : ""}. The mark is ${mark}, and he is ${place === 1 ? "first" : `number ${place}`} in line.`); list.append(li);
    }
    box.append(list, button("See every race", "small", () => go("weapons"))); right.append(box);
  }
  grid.append(left, right); if (!left.children.length) grid.style.gridTemplateColumns = "minmax(0, 1fr)"; box.append(grid);
}
reveal = () => row(button("Show my last result", "plain", () => unveil(HOME.last.week)), make("span", "Your last game is left out here until you ask.", "muted"));

// --- one player ---------------------------------------------------------------
async function openPlayer(id) {
  let P;
  try { P = await ask(`/api/player?player=${id}`); }
  catch (e) { return say(e.message === "There is nothing here." ? "This needs the newest version. Stop the game with Ctrl+C in its terminal, then start it again." : e.message, true); }
  const d = $("player"), club = P.team && team(P.team), color = club ? club.colors[0] : "#3b443e", again = () => openPlayer(id);
  const head = make("header"), title = make("div"), rating = make("div", undefined, "rating"), body = make("div", undefined, "sheet"); head.style.setProperty("--c", color); head.style.setProperty("--on", on(color));
  title.append(make("h2", P.name), make("p", [P.group + (P.spot && P.spot !== P.group ? ` (${P.spot})` : ""), P.number ? `No. ${P.number}` : "", `age ${P.age}`, `${P.weight} lb`, club ? `${club.city} ${P.team}` : "free agent"].filter(Boolean).join(" · ")));
  rating.append(make("b", P.overall), make("small", "overall")); const x = button("Close", "plain", () => d.close()); head.append(title, rating, x);
  const told = view && S && view().lines[P.id];
  if (P.weapon) { const w = make("p"); w.append(label(P.weapon)); if (P.earned) w.append(make("small", `Earned in ${P.earned[0]}: ${P.earned[2]}`, "muted")); body.append(w); }
  if (told) body.append(make("h3", "This season"), make("p", told));
  if (P.mine) body.append(actions(P, again));
  const bars = list => { const g = make("div", undefined, "bars"); for (const s of list) {
    const bar = make("div", undefined, "meter"), fill = make("i"), tick = make("em"); fill.style.width = `${s.value}%`; tick.style.left = `${s.usual}%`; bar.append(fill, tick);
    bar.setAttribute("aria-hidden", "true"); const n = make("b", s.value); n.title = `Average starter: ${s.usual}`; g.append(make("span", s.name), bar, n, make("small", `avg ${s.usual}`, "muted"));
  } return g; };
  const columns = make("div", undefined, "halves"), one = make("div"), two = make("div");
  one.append(make("h3", "Skills behind his overall rating"), bars(P.skills.filter(s => s.counts))); two.append(make("h3", "Other skills, also used in games"), bars(P.skills.filter(s => !s.counts)));
  columns.append(one, two); body.append(columns, make("p", `The line on each bar is the average starting ${P.group} in the league.`, "muted"));
  if (P.contract) body.append(sheet(["Year", ">Salary", ">Bonus share", ">Guaranteed", ">Counts"], P.contract.years.map(y => [[y.year, money(y.salary), money(y.bonus), money(y.safe), money(y.hit)]]), `Contract, through ${P.contract.until}`));
  if (P.career && P.career.length) body.append(sheet(["Season", "Team", ">Rating", "What he did"], P.career.map(([y, club, r, line]) => [[y, name(club), r, line]]), "Career"));
  if (P.news && P.news.length) { const l = make("ul"); body.append(make("h3", "In the news"), l); for (const [y, w, text] of P.news) l.append(make("li", `${w > 22 ? `${y}, season over` : w ? `${y}, week ${w}` : `Spring ${y}`}: ${text}`)); }
  if (P.chase.length) {
    const list = make("ul"); body.append(make("h3", "Weapons he could earn"), list);
    for (const c of P.chase) { const li = make("li"); li.append(make("strong", `${c.weapon}: `), c.value ? `${c.value} so far (${c.what})${c.pace ? `, on pace for ${c.pace}` : ""}. The mark is ${c.mark}, and he is ${c.place === 1 ? "first" : `number ${c.place}`} in line.` : `the mark is ${c.mark} ${c.what}.${S ? " He is not in the race so far." : ""}`); list.append(li); }
  }
  d.replaceChildren(head, body); d.className = "wide"; if (!d.open) d.showModal(); d.scrollTop = 0; x.focus();
}
openPlayer.link = m => button(m.name, "who", () => openPlayer(m.id));
async function change(path, body, then) {      // like act, but stays where you are
  if (busy) return null; busy = true;
  try { const state = await ask(path, body), here = now; take(state); if (state.said && state.accepted !== false) say(state.said); go(here); if (then) await then(state); return state; }
  catch (e) { say(e.message, true); return null; }
  finally { busy = false; }
}
function actions(P, again) {
  const M = P.mine, box = make("div", undefined, "acts"), close = () => $("player").close(), line = row(
    button("Extend", "big", () => extend(P, again)), button("Shop", "plain", () => shop(P)),
    button("Restructure", "plain", () => confirmThen(`Restructure ${P.name}'s deal?`, [M.restructure.text], M.restructure.amount ? "Restructure" : "", () => change("/api/restructure", { player: P.id }, again))),
    button("Cut", "plain", () => confirmThen(`Cut ${P.name}?`, [M.cut, "He becomes a free agent, open to anyone, and cannot come back to you this year."], "Cut him", () => change("/api/cut", { player: P.id }, close))));
  const [ext, sh] = line.children; if (M.extend) { ext.disabled = true; } if (!M.trades) sh.disabled = true;
  box.append(line); if (M.extend) box.append(make("p", M.extend, "muted")); if (!M.trades) box.append(make("p", "Trades are closed until the spring.", "muted")); return box;
}
function extend(P, again) {
  const M = P.mine, d = $("ask"), form = make("div", undefined, "form"), years = make("select"), pay = make("input"), safe = make("input"), cost = make("p", "", "muted"), says = make("p"), offer = button("Make this offer", "big", send);
  for (let n = 1; n <= M.asks.length; n++) { const o = make("option", `${n} year${n > 1 ? "s" : ""}`); o.value = n; years.append(o); } years.value = 3;
  for (const [e, step, min, max] of [[pay, 0.1, 1, 100], [safe, 5, 0, 100]]) { e.type = "number"; e.step = step; e.min = min; e.max = max; }
  safe.value = M.guaranteed; const fill = () => { const a = M.asks[years.value - 1]; says.textContent = `He asks ${money(a)} a year for that. There is some room to talk.`; pay.value = a.toFixed(1); }; fill();
  const terms = () => ({ player: P.id, years: +years.value, pay: +pay.value, guaranteed: +safe.value });
  let turn = 0; const look = async () => { const mine = ++turn; try { const r = await ask(`/api/preview?${new URLSearchParams(terms())}`); if (mine === turn) { cost.textContent = r.text; cost.className = r.ok ? "muted" : "warn"; offer.disabled = !r.ok; } } catch (e) { if (mine === turn) { cost.textContent = e.message; cost.className = "warn"; offer.disabled = true; } } };
  years.onchange = () => { fill(); look(); }; pay.oninput = safe.oninput = look;
  for (const [t, e] of [["Length", years], ["Pay a year, in millions", pay], ["Guaranteed, in percent", safe]]) { const l = make("label", t); l.append(e); form.append(l); }
  const tries = make("p", `You can make ${M.tries} offer${M.tries === 1 ? "" : "s"} before his agent walks away.`, "muted");
  async function send() {
    const state = await change("/api/extend", terms()); if (!state) return;
    if (state.accepted) { d.close(); return again(); }
    const now = await ask(`/api/player?player=${P.id}`); if (!now.mine || now.mine.extend) { d.close(); return again(); }
    says.textContent = state.said; tries.textContent = `${now.mine.tries} offer${now.mine.tries === 1 ? "" : "s"} left.`; look();
  }
  d.replaceChildren(make("h2", `Extend ${P.name}`), make("p", `He ${M.wants}. New years come after ${P.contract.until}.`), form, says, cost, tries, row(offer, button("Cancel", "plain", () => d.close()))); d.showModal(); look();
}
async function shop(P) {
  const d = $("ask"); d.replaceChildren(make("h2", `Shopping ${P.name}`), make("p", "Asking every team...")); d.showModal();
  let r; try { r = await ask(`/api/shop?player=${P.id}`); } catch (e) { d.close(); return say(e.message, true); }
  const rows = r.offers.map(o => { const b = button("Trade", "small", () => confirmThen(`Trade ${P.name} to the ${o.team}?`, [`You get ${o.name} (${o.group} ${o.overall}), age ${o.age}, signed through ${o.until}.${o.weapon ? ` He has a Weapon: ${o.weapon}.` : ""}`, o.cap], "Make this trade", () => change("/api/trade", { sends: [P.id], gets: [o.id] }, () => $("player").close()))); b.setAttribute("aria-label", `Trade for ${o.name}`); return [[o.group, o.name, o.age, o.overall, name(o.team), b]]; });
  d.replaceChildren(make("h2", `Shopping ${P.name}`), rows.length ? make("p", "The best player each team would give for him, best for you first. Nothing happens until you confirm.") : make("p", "Nobody gives a player you would want."), ...(rows.length ? [sheet(["", "Player", ">Age", ">Rating", "Team", ""], rows)] : []), row(button("Close", "plain", () => d.close())));
}

// --- saves ------------------------------------------------------------------
function ago(seconds) {
  const then = new Date(seconds * 1000), today = new Date(), days = Math.round((new Date(today.toDateString()) - new Date(then.toDateString())) / 864e5), clock = then.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return days === 0 ? `today at ${clock}` : days === 1 ? `yesterday at ${clock}` : then.toLocaleDateString([], { month: "long", day: "numeric", year: "numeric" });
}
async function drawSaves(known) {
  const box = $("team"); box.replaceChildren(make("h1", "Your saves"), make("p", "Every league is a save of its own, and is saved as you play. Loading one never changes the others.", "note"), row(button("Start New Save", "big", () => { fresh = null; VIEWING ? go("new-save") : nameSave(); })));
  let list = known; if (!list) try { list = (await ask("/api/saves")).saves; } catch (e) { return box.append(make("p", "This needs the newest version. Stop the game with Ctrl+C in its terminal, then start it again.", "note")); }
  if (now !== "saves") return;
  const cards = make("div", undefined, "saves");
  for (const s of list) {
    const c = make("article", undefined, `save${s.current ? " yours" : ""}`), text = make("div"), acts = make("div", undefined, "buttons"); c.style.setProperty("--c", s.color || "#9b2c1f");
    text.append(make("h3", s.name));
    text.append(make("p", s.broken || [s.team || "No team yet", `${s.year}, ${s.when}`, s.record].filter(Boolean).join(" · ")));
    text.append(make("p", [s.titles ? `${s.titles} title${s.titles > 1 ? "s" : ""} in ${s.seasons} season${s.seasons > 1 ? "s" : ""}` : s.seasons ? `${s.seasons} season${s.seasons > 1 ? "s" : ""} finished` : "", s.seed === undefined ? "" : `seed ${s.seed}`, `saved ${ago(s.saved)}`].filter(Boolean).join(" · "), "muted"));
    const add = (word, act) => { const b = button(word, "small", act); b.setAttribute("aria-label", `${word} ${s.name}`); acts.append(b); };
    if (s.current) acts.append(make("strong", "Playing now")); else if (!s.broken) { const b = button("Load", "big", () => saves("load", { name: s.name }, "home")); b.setAttribute("aria-label", `Load ${s.name}`); acts.append(b); }
    if (!s.broken) add("Copy", () => saves("copy", { name: s.name }));
    add("Rename", () => askName(`Rename ${s.name}`, "Rename", s.name, [], v => saves("rename", { name: s.name, to: v.name })));
    if (s.current && VIEWING) acts.append(button("Viewing settings", "small", () => go("viewing")));
    if (!s.current) add("Delete", () => confirmThen(`Delete ${s.name}?`, ["It disappears from this list. The file is moved to the folder saves/deleted, in case you change your mind."], "Delete it", () => saves("delete", { name: s.name })));
    c.append(text, acts); cards.append(c);
  }
  box.append(cards);
}
async function saves(what, body, then) {
  if (busy) return; busy = true;
  try { const state = await ask(`/api/saves/${what}`, body); take(state); say(state.said); if (then) go(then); else { drawTop(); drawSaves(state.saves); } return true; }
  catch (e) { say(e.message, true); return false; } finally { busy = false; }
}
function askName(title, yes, start, more, act) {      // more: [[label, key, placeholder]]
  const d = $("ask"), form = make("form", undefined, "names"), fields = {}, ok = make("button", yes, "big"); ok.type = "submit";
  for (const [label, key, value, hint] of [["Name", "name", start, ""], ...more]) { const l = make("label", label), i = make("input"); i.type = "text"; i.value = value; i.placeholder = hint; i.maxLength = 40; i.autocomplete = "off"; l.append(i); form.append(l); fields[key] = i; }
  form.append(row(ok, button("Cancel", "plain", () => d.close())));
  form.onsubmit = e => { e.preventDefault(); d.close(); act(Object.fromEntries(Object.entries(fields).map(([k, i]) => [k, i.value.trim()]))); };
  d.replaceChildren(make("h2", title), form); d.showModal(); fields.name.focus(); fields.name.select();
}

// --- how to watch -----------------------------------------------------------
// The dropdowns of the game page, by their id, in the same words.
const VIEWS = [
  ["talk", "Commentary", [["on", "Commentary", "A commentator tells the story. Teams wait a moment before some snaps while he talks."], ["off", "No Commentary", "Short captions only, and a quicker game."]]],
  ["only", "Highlights", [["full", "Full Game", "Every play, from the kickoff to the final whistle."], ["key", "Key Highlights", "The opening kickoff, then only points, turnovers, long gains and other big moments."]]],
  ["speed", "Speed", [["0.5", "Half speed", "Slow motion, to follow every block and route."], ["1", "Full speed", "As fast as real players move."], ["2", "Double speed", "Twice as fast, and still easy to follow."], ["4", "4x speed", "Four times as fast, to get through a game quickly."]]],
  ["tags", "Player circles", [["spot", "Positions", "The position, inside the circle.", "QB"], ["number", "Numbers", "The jersey number, inside the circle.", "12"], ["name", "Names", "The last name, written just below the circle.", "", "Smith"]]]];
function viewingForm(title, note, chosen, yes, act, no) {      // writes every choice into `chosen` right away
  const form = make("form", undefined, "viewing"), ok = make("button", yes, "big"); ok.type = "submit";
  form.append(make("h1", title), make("p", note, "note"));
  for (const [key, name, options] of VIEWS) {
    const set = make("fieldset"), picks = make("div", undefined, "picks"); set.append(make("legend", name), picks);
    for (const [value, word, what, inside, below] of options) {
      const l = make("label", undefined, "pick"), i = make("input"), text = make("span"); i.type = "radio"; i.name = key; i.value = value; i.checked = chosen[key] === value; i.onchange = () => { chosen[key] = value; };
      text.append(make("b", word), make("small", what)); l.append(i, text);
      if (inside !== undefined) { const man = make("span", undefined, "man"); man.setAttribute("aria-hidden", "true"); man.append(make("i", inside)); if (below) man.append(below); l.append(man); }
      picks.append(l);
    }
    form.append(set);
  }
  form.append(row(ok, button(no, "plain", () => go("saves")))); form.onsubmit = e => { e.preventDefault(); act(); };
  $("team").replaceChildren(form);
}
let fresh = null;       // the save being made: { viewing, name, seed }. Kept until it exists, so a name that is taken costs nothing.
function drawNewSave() {
  if (!VIEWING) return go("saves");
  fresh ||= { viewing: { ...VIEWING } };
  viewingForm("How do you want to watch?", "Every game of your new save starts this way. You can change it later under Saves, or during a game for that game only.", fresh.viewing, "Next", nameSave, "Cancel");
}
function drawViewing() {
  if (!VIEWING) return go("saves");
  const chosen = { ...VIEWING };
  viewingForm("Viewing settings", "Every game of the save you are playing starts this way. During a game you can still change it for that game only.", chosen, "Save", () => act("/api/viewing", { viewing: chosen }, "saves"), "Cancel");
}
function nameSave() {
  const start = fresh || {};
  askName("Start New Save", "Create it", start.name || "", [["Seed, if you want a certain league again", "seed", start.seed || "", "Leave empty for a random one"]], async v => {
    if (fresh) Object.assign(fresh, v);
    if (v.seed && !/^\d{1,9}$/.test(v.seed)) say("A seed is a whole number.", true);
    else if (await saves("new", { ...v, viewing: start.viewing }, "teams")) { fresh = null; return; }
    if (now === "new-save") { const why = $("say").textContent; nameSave(); say(why, true); }       // the same form again, with what he typed
  });
  $("ask").querySelector("h2").after(make("p", "32 new teams with new players. Your other saves stay as they are."));
  if (!VIEWING) $("ask").querySelector("form").before(make("p", "To choose how you want to watch first, stop the game with Ctrl+C in its terminal, then start it again.", "muted"));
}

// --- the big moments --------------------------------------------------------
let overs = null; addEventListener("message", e => overs && overs(e));
const calm = matchMedia("(prefers-reduced-motion: reduce)");
// Everything else goes away, the parts appear one after another, and a click or a key shows the rest at once.
function stage(color, parts, buttons, slow) {
  const d = $("stage"), inside = make("div", undefined, "inside"), foot = row(...buttons); d.style.setProperty("--c", color); d.style.setProperty("--on", on(color));
  inside.append(...parts.filter(Boolean), foot); d.replaceChildren(inside); if (!d.open) d.showModal(); d.scrollTop = 0;
  const all = [...inside.children], ready = () => { clearTimeout(timer); all.forEach(e => e.classList.remove("wait")); d.onclick = d.onkeydown = null; const b = foot.querySelector("button"); if (b) b.focus({ preventScroll: true }); };
  let timer, i = 1; if (!slow || calm.matches) return ready();
  all.slice(1).forEach(e => e.classList.add("wait")); d.focus();
  const next = () => { if (i >= all.length) return ready(); all[i++].classList.remove("wait"); timer = setTimeout(next, i === 2 ? 1100 : 650); };
  timer = setTimeout(next, 1000); d.onclick = ready; d.onkeydown = e => { if (e.key !== "Tab") { e.preventDefault(); ready(); } };
}
const leave = (then) => { $("stage").close(); if (then) then(); };
async function take_office(name) {
  if (busy) return; busy = true;
  try { take(await ask("/api/pick", { team: name })); go("home"); }
  catch (e) { say(e.message, true); return; } finally { busy = false; }
  const t = team(name), best = [...t.men].sort((a, b) => b.overall - a.overall)[0], ending = t.men.filter(m => m.until === DATA.year).length;
  stage(t.colors[0], [make("p", `${DATA.year}`, "over"), make("h1", `${t.city} ${name}`), make("p", "are yours to run.", "lead"),
    make("p", `They rank ${t.ranks[0]} of ${DATA.teams.length}. ${best.name} (${best.group} ${best.overall}) is their best player, and ${t.coach} is the coach.`),
    make("p", `You have ${money(t.space)} of cap space, and ${ending} players whose deals end this year.`)], [button("Go to your office", "big", () => leave())], true);
}
async function unveil(w) {        // the result of a game he has not seen
  if (busy) return; busy = true;
  try { take(await ask("/api/seen", {})); go("home"); }
  catch (e) { say(e.message, true); return; } finally { busy = false; }
  await showReport(w, true);
}
function big(r) {
  const s = make("div", undefined, "final"), side = (n, v, won) => { const d = make("div", undefined, won ? "won" : ""); d.style.setProperty("--c", team(n).colors[0]); d.append(make("span", team(n).city), make("b", n), make("strong", v)); return d; };
  s.append(side(r.away, r.score[1], r.score[1] > r.score[0]), side(r.home, r.score[0], r.score[0] > r.score[1])); return s;
}
async function showReport(w, slow = false, year = null) {
  let r; const d = $("stage");
  if (!slow) { d.replaceChildren(make("p", "Opening the report...", "wait2")); d.style.setProperty("--c", "#3b443e"); if (!d.open) d.showModal(); }
  try { r = await ask(`/api/result?week=${w}${year ? `&year=${year}` : ""}`); }
  catch (e) { if (d.open) d.close(); return say(e.message === "There is nothing here." ? "The game report needs the newest version. Stop the game with Ctrl+C in its terminal, then start it again." : e.message, true); }
  const b = r.book, mine = [r.home, r.away].includes(DATA.mine) ? DATA.mine : r.home, parts = [make("p", `${r.name}, ${r.year}`, "over"), big(r), make("h1", r.story.headline), make("p", [r.overtime ? "It took overtime." : "", ...r.story.lines].filter(Boolean).join(" "), "lead")];
  if (b) {
    if (b.turning) { const t = b.turning, x = make("section", undefined, "turn"); x.append(make("h2", "The play that mattered most"), make("p", `${t.when}. ${t.text}.`), make("p", `The ${t.team} went from a ${t.before}% to a ${t.after}% chance to win.`, "soft")); parts.push(x); }
    const stars = make("section"); stars.append(make("h2", "Best on the day")); const g = make("div", undefined, "stars");
    for (const [club, id, who, group, line] of b.stars) { const s = make("div"); s.style.setProperty("--c", team(club).colors[0]); s.append(openPlayer.link({ id, name: who }), make("small", `${group}, ${club}`), make("span", line)); g.append(s); }
    stars.append(g); parts.push(stars);
    const more = make("section", undefined, "tables"), n = b.quarters.length;
    more.append(sheet(["", ...b.quarters.map((_, i) => i === 4 ? ">OT" : `>${i + 1}`), ">Final"], [[[r.away, ...b.quarters.map(q => q[1]), r.score[1]]], [[r.home, ...b.quarters.map(q => q[0]), r.score[0]]]]),
      sheet(["When", "Score", `>${r.away}`, `>${r.home}`], b.scoring.map(([when, , text, h, a]) => [[when, text, a, h]]), "How the points came"),
      sheet(["", `>${r.away}`, `>${r.home}`], b.stats.map(([k, h, a]) => [[k, a, h]]), "Team statistics")); parts.push(more);
  } else parts.push(make("p", "The details of this game were not kept, because it was played by an older version.", "soft"));
  const current = S && r.year === S.year && DATA.year === S.year, title = slow && r.story.title;
  stage(team(mine).colors[0], parts, [title ? button("Raise the trophy", "big", () => trophy(r)) : button("Continue", "big", () => leave()), current && button("Watch it again", "plain", () => leave(() => watch(w, false)))].filter(Boolean), slow);
}
function trophy(r) {
  const t = team(DATA.mine);
  stage("#8a6a1f", [make("p", `${r.year}`, "over"), make("h1", `${t.city} ${t.name}`, "huge"), make("p", "Champions", "gold"), make("p", `${view().records[t.name][0]} in the season, and nobody could stop them after it.`, "lead"),
    make("p", "Their name stays in the league's history from now on.")], [button("Look back on the season", "big", () => showReview(true)), button("Back to the office", "plain", () => leave())], true);
}
async function showReview(slow, year = null) {
  let R; try { R = year ? (await ask(`/api/history?year=${year}`)).review : await ask("/api/review"); } catch (e) { return say(e.message, true); }
  if (!R) return;
  const mine = slow ? R.weapons.filter(w => w[2] === R.team) : [], color = team(R.team).colors[0];
  const next = () => {       // one of yours who earned a Weapon has the stage to himself first
    const w = mine.shift(); if (!w) return page();
    const what = DATA.weapons[w[3]], known = team(R.team).men.find(m => m.name === w[0]);
    stage(color, [make("p", `${R.year}`, "over"), make("h1", w[0]), make("p", `has earned ${w[3]}`, "gold"), make("p", `${w[4]}.`, "lead"), make("p", `${what.what}. ${known && known.until === DATA.year ? "His deal ends this year." : ""}`)], [button("Continue", "big", next)], true);
  };
  const page = () => {
    const parts = [make("p", `The ${R.year} season`, "over"), make("h1", R.record, "huge"), make("p", `${R.ending}. The ${R.team} finished ${R.place}.`, "lead"),
      make("p", `${R.scored} points scored, ranked ${R.offense_rank} of ${DATA.teams.length}. ${R.allowed} allowed, ranked ${R.defense_rank}.`)];
    const box = make("div", undefined, "stars");
    if (R.best) { const s = make("div"); s.style.setProperty("--c", color); s.append(make("small", "Player of your season"), openPlayer.link(R.best), make("span", `${R.best.group}. ${R.best.line}`)); box.append(s); }
    if (R.game) { const s = make("div"); s.style.setProperty("--c", color); s.append(make("small", "The game to remember"), button(R.game.headline, "who", () => showReport(R.game.week, false, R.year)), make("span", `${R.game.name}, ${R.game.score.join("–")} against the ${R.game.opponent}`)); box.append(s); }
    if (box.children.length) parts.push(box);
    if (R.path.length) { const x = make("section"); x.append(sheet(["Round", "Opponent", ">Score"], R.path.map(([round, o, a, b, ot]) => [[round, name(o), `${a}–${b}${ot ? " OT" : ""}`]]), `How the ${R.champion} won the title`)); parts.push(x); }
    if (R.weapons.length) { const x = make("section"), l = make("ul"); x.append(make("h2", "Weapons earned"), l); for (const [who, g, club, w, why] of R.weapons) l.append(make("li", `${who} (${g}, ${club}): ${w}, for ${why}`)); parts.push(x); }
    if (R.moves.length) { const x = make("section"), l = make("ul"); x.append(make("h2", "What you did"), l); for (const m of R.moves) l.append(make("li", m)); parts.push(x); }
    stage(color, parts, [button("Continue", "big", () => leave())], slow);
  };
  next();
}
function lastGame() {
  const r = HOME.recent; if (!r) return null;
  const box = make("section", undefined, "panel"), line = make("div", undefined, "offer"), text = make("div"), [a, b] = r.score; text.append(make("strong", r.headline), make("div", `${r.name}: ${a > b ? "won" : a < b ? "lost" : "tied"} ${a}–${b} ${a === b ? "with" : "against"} the ${r.opponent}`, "muted"));
  line.append(text, button("Read the report", "small", () => showReport(r.week))); box.append(make("h3", "Your last game"), line); return box;
}
async function drawHistory() {
  const box = $("team"); box.replaceChildren(heading("History", "Every season is written down for good when its offseason starts."));
  let H; try { H = await ask("/api/history"); } catch (e) { return box.append(make("p", "History needs the newest version. Stop the game with Ctrl+C in its terminal, then start it again.", "note")); }
  if (now !== "history") return;
  if (!H.seasons.length) return box.append(make("p", `Nothing yet. ${H.current ? `The ${H.current} season will be the first.` : ""}`, "note"));
  const s = sheet(["Year", "Champion", "You ran", "Record", "How it ended", ""], H.seasons.map(h => { const b = button("Open", "small", () => drawYear(h.year)); b.setAttribute("aria-label", `Open ${h.year}`); return [[h.year, name(h.champion), h.mine ? name(h.mine) : "", h.review ? h.review.record : "", h.review ? h.review.ending : "", b]]; })); s.style.marginTop = "14px"; box.append(s);
}
async function drawYear(year) {
  let h; try { h = await ask(`/api/history?year=${year}`); } catch (e) { return say(e.message, true); }
  const box = $("team"), grid = make("div", undefined, "grid"), W = 18; box.replaceChildren(heading(`${year}`, `The ${full(h.champion)} were the champions.`, team(h.champion).colors[0]), row(h.review && button("Your season in review", "big", () => showReview(false, year)), button("Back to all seasons", "plain", () => go("history"))));
  if (h.games.length) box.append(make("h2", `Games of the ${h.mine}`, "part"), sheet(["Week", "Game", "Story", ""], h.games.map(g => { const b = button("Report", "small", () => showReport(g.week, false, year)); b.setAttribute("aria-label", `Report of ${g.name}`); return [[g.name, `${g.away} ${g.score[1]}, ${g.home} ${g.score[0]}${g.overtime ? " (OT)" : ""}`, g.headline, b]]; })));
  box.append(make("h2", "Final standings", "part"));
  for (const [c, d, teams] of h.divisions) grid.append(sheet([`${c} ${d}`, ">W-L", ">For", ">Against"], teams.map(t => [[name(t), ...h.records[t]], t === h.mine ? "mine" : ""])));
  const post = h.results.filter(r => r[0] > W), best = make("div", undefined, "grid"); box.append(grid, make("h2", "Playoffs", "part"), sheet(["Round", "Away", ">", "Home", ">"], post.map(([, home, away, a, b, , round]) => [[round, name(away, b > a ? "won" : ""), b, name(home, a > b ? "won" : ""), a]])), make("h2", "Leaders", "part"), best);
  for (const [title, men] of h.leaders) best.append(sheet(["Player", "Team", ">"], men.map(([who, club, v, id]) => [[openPlayer.link({ id, name: who }), name(club), v], club === h.mine ? "mine" : ""]), title));
  scrollTo(0, 0);
}

// --- watching ---------------------------------------------------------------
function setUp(frame) {      // the way this save wants it. The page itself may have been made long before.
  if (!VIEWING) return;
  const game = frame.contentWindow;
  for (const [key, value] of Object.entries(VIEWING)) { const s = frame.contentDocument.getElementById(key); if (s) s.value = value; }
  game.show(game.following(-1));       // the first play again: which one it is, and the wait before it, depend on the choices
}
function watch(w, secret) {
  const box = $("watching"), frame = make("iframe"), wait = make("div", "Getting the game ready...", "wait"); frame.title = `${weekName(w)} replay`; frame.style.visibility = "hidden";      // it measures itself while loading, so it has to have its size
  const close = () => { overs = null; box.hidden = true; box.replaceChildren(); document.body.style.overflow = ""; };
  const bar = row(make("strong", weekName(w)), secret && button("Done watching: show the result", "plain", () => done()), button("Back", "plain", async () => { close(); await settled(); }));
  const done = async () => { close(); if (!await settled()) return; secret ? unveil(w) : showReport(w); };
  const goOn = async () => {      // back to work, without the report. A title is still celebrated.
    close(); if (!await settled() || !secret || busy) return; busy = true;
    try { take(await ask("/api/seen", {})); go("home"); } catch (e) { return say(e.message, true); } finally { busy = false; }
    if (HOME.phase === "over" && HOME.champion === DATA.mine) trophy({ year: S.year });
  };
  overs = e => { if (e.source !== frame.contentWindow || e.origin !== location.origin) return; if (e.data === "footballsim: continue") goOn(); else if (e.data === "footballsim: game over") done(); };
  fetch(`/game?week=${w}`).then(async r => {
    if (!r.ok) throw new Error((await r.json()).error);
    frame.src = `/game?week=${w}`; frame.onload = () => { wait.remove(); frame.style.visibility = ""; frame.contentWindow.focus(); setUp(frame); frame.contentDocument.getElementById("play").click(); };      // he asked to watch, so it starts
  }).catch(e => { close(); say(e.message, true); });
  box.replaceChildren(bar, wait, frame); box.hidden = false; document.body.style.overflow = "hidden";
}

// --- start ------------------------------------------------------------------
{
  const top = make("div"), inner = make("div", undefined, "inner"), who = make("div"), tabs = make("nav"), sub = make("nav"), said = make("div"), film = make("div"); top.id = "top"; who.id = "who"; tabs.id = "tabs"; sub.id = "sub"; said.id = "say"; film.id = "watching"; film.hidden = true;
  tabs.setAttribute("aria-label", "Main"); sub.setAttribute("aria-label", "League"); said.setAttribute("role", "status"); said.popover = "manual"; inner.append(who, tabs); top.append(inner); document.body.prepend(top, sub);
  for (const id of ["stage", "player", "ask", "job"]) { const d = make("dialog"); d.id = id; document.body.append(d); }
  $("job").addEventListener("cancel", e => e.preventDefault()); document.body.append(said, film);
  addEventListener("popstate", route);
  ask("/api/state").then(async s => { take(s); route(); if (job) { showJob(); await follow(); } }).catch(e => say(e.message, true));
}
