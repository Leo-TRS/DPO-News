"use strict";
const SVG = "http://www.w3.org/2000/svg";
function svg(balise, attributs, ...enfants) {
  const e = document.createElementNS(SVG, balise);
  for (const [k, v] of Object.entries(attributs)) e.setAttribute(k, v);
  e.append(...enfants);
  return e;
}
let pas = "mois", donnees = null;

function nomPeriode(p, court = false) {
  const d = new Date(p + "T12:00");
  if (pas === "mois") return d.toLocaleDateString("fr-FR", court ? { month: "short", year: "2-digit" } : { month: "long", year: "numeric" });
  return (court ? "" : "semaine du ") + d.toLocaleDateString("fr-FR", { day: "numeric", month: court ? "short" : "long" });
}
function echelle(max) {
  const brut = Math.max(max, 4) / 4, base = 10 ** Math.floor(Math.log10(brut));
  const saut = (base >= 10 ? [1, 2, 2.5, 5, 10] : [1, 2, 5, 10]).map(m => m * base).find(m => m >= brut);
  return { saut: Math.max(1, saut), haut: Math.max(1, saut) * Math.ceil(Math.max(max, 1) / Math.max(1, saut)) };
}

// Courbes à axe unique ; la période en cours, incomplète, est en pointillés.
function courbes(cible, periodes, series, { hauteur, mini = false, haut, titre }) {
  const l = Math.max(cible.clientWidth, 200), g = mini ? 26 : 34, d = mini ? 10 : 14, h = 14, b = 24;
  const max = Math.max(...series.flatMap(s => s.valeurs));
  const e = haut || echelle(max), n = periodes.length;
  const x = i => g + i * (l - g - d) / (n - 1), y = v => h + (1 - v / e.haut) * (hauteur - h - b);
  const dessin = svg("svg", { width: l, height: hauteur, role: "img", "aria-label": titre, tabindex: 0 });
  for (let v = 0; v <= e.haut; v += mini ? e.haut : e.saut)
    dessin.append(svg("line", { x1: g, x2: l - d, y1: y(v), y2: y(v), class: "grille" }), svg("text", { x: g - 7, y: y(v) + 4, class: "axe fin" }, String(v)));
  const nb = mini ? 2 : Math.max(2, Math.min(n, Math.floor(l / 90))), marques = new Set(Array.from({ length: nb }, (_, k) => Math.round(k * (n - 1) / (nb - 1))));
  for (const i of marques)
    dessin.append(svg("text", { x: x(i), y: hauteur - 5, class: `axe ${i === 0 ? "debut" : i === n - 1 ? "fin" : "milieu"}` }, nomPeriode(periodes[i], true)));
  const repere = svg("line", { y1: h, y2: hauteur - b, class: "repere", visibility: "hidden" });
  dessin.append(repere);
  const points = series.map(s => {
    const pts = s.valeurs.map((v, i) => `${x(i)},${y(v)}`);
    dessin.append(svg("polyline", { points: pts.slice(0, -1).join(" "), class: `trace ${s.classe}` }),
      svg("polyline", { points: pts.slice(-2).join(" "), class: `trace encours ${s.classe}` }));
    const p = svg("circle", { r: 4, class: `point ${s.classe}`, cx: x(n - 1), cy: y(s.valeurs[n - 1]) });
    dessin.append(p);
    return p;
  });
  const bulle = el("div", "bulle");
  bulle.hidden = true;
  let actif = n - 1;
  function montrer(i) {
    actif = Math.max(0, Math.min(n - 1, i));
    repere.setAttribute("x1", x(actif)); repere.setAttribute("x2", x(actif)); repere.setAttribute("visibility", "visible");
    series.forEach((s, k) => { points[k].setAttribute("cx", x(actif)); points[k].setAttribute("cy", y(s.valeurs[actif])); });
    bulle.replaceChildren(el("strong", "", nomPeriode(periodes[actif]) + (actif === n - 1 ? " (en cours)" : "")),
      ...series.map(s => el("div", "", mini ? "" : el("i", `cle ${s.classe}`), mini ? "" : `${s.nom} : `, el("b", "", String(s.valeurs[actif])), mini ? " incidents" : "")));
    bulle.hidden = false;
    const w = bulle.offsetWidth;
    bulle.style.left = `${x(actif) + 12 + w > l ? Math.max(0, x(actif) - w - 12) : x(actif) + 12}px`;
  }
  function cacher() {
    bulle.hidden = true; repere.setAttribute("visibility", "hidden");
    series.forEach((s, k) => { points[k].setAttribute("cx", x(n - 1)); points[k].setAttribute("cy", y(s.valeurs[n - 1])); });
  }
  dessin.addEventListener("pointermove", ev => montrer(Math.round((ev.clientX - dessin.getBoundingClientRect().left - g) / ((l - g - d) / (n - 1)))));
  dessin.addEventListener("pointerleave", cacher);
  dessin.addEventListener("focus", () => { if (dessin.matches(":focus-visible")) montrer(n - 1); });
  dessin.addEventListener("blur", cacher);
  dessin.addEventListener("keydown", ev => {
    const delta = { ArrowLeft: -1, ArrowRight: 1 }[ev.key];
    if (delta) { ev.preventDefault(); montrer(actif + delta); }
  });
  cible.replaceChildren(dessin, bulle);
}

function tableau(cible, periodes, series) {
  const t = el("table", "", el("thead", "", el("tr", "", el("th", "", pas === "mois" ? "Mois" : "Semaine"), ...series.map(s => el("th", "", s.nom)))),
    el("tbody", "", ...periodes.map((p, i) => el("tr", "", el("th", "", nomPeriode(p)), ...series.map(s => el("td", "", String(s.valeurs[i]))))).reverse()));
  $(cible).replaceChildren(t);
}

function dessiner() {
  const { periodes, types, secteurs } = donnees;
  const series = types.map(t => ({ ...t, classe: `s-${t.cle}` }));
  $("legende-types").replaceChildren(...series.map(s => el("span", "legende", el("i", `cle ${s.classe}`), s.nom)));
  courbes($("types"), periodes, series, { hauteur: innerWidth > 960 ? 440 : 300, titre: "Nombre d'incidents par période et par type" });
  // Même échelle pour tous les secteurs, sinon leurs courbes ne se comparent pas.
  const haut = echelle(Math.max(1, ...secteurs.flatMap(s => s.valeurs)));
  const boites = secteurs.map(s => {
    const zone = el("div", "graphe");
    return { s, zone, boite: el("div", "petit", el("h3", "", s.nom, el("span", "", nombre(s.valeurs.reduce((a, b) => a + b, 0)))), zone) };
  });
  $("secteurs").replaceChildren(...boites.map(b => b.boite));
  for (const { s, zone } of boites) courbes(zone, periodes, [{ ...s, classe: "s-directe" }], { hauteur: 120, mini: true, haut, titre: `${s.nom} : incidents par période` });
}

async function charger() {
  try { donnees = await api("analyse", { pas }); } catch (e) { $("portee").textContent = `Chargement impossible (${e.message}).`; return; }
  const { periodes, secteurs, types, total, sans_secteur } = donnees;
  $("portee").textContent = `${nombre(total)} incidents depuis ${pas === "mois" ? "" : "la "}${nomPeriode(periodes[0])}. La période en cours, incomplète, est en pointillés.`;
  $("note-secteurs").textContent = `Les ${secteurs.length} secteurs les plus touchés, à la même échelle. Secteur non déterminé pour ${nombre(sans_secteur)} incidents sur ${nombre(total)}.`;
  $("constats").replaceChildren(...donnees.constats.map(c => el("div", "constat", el("h3", "", c.titre), el("p", "", c.texte))));
  dessiner();
  tableau("table-types", periodes, types);
  tableau("table-secteurs", periodes, secteurs);
}
document.querySelectorAll("[data-pas]").forEach(b => b.addEventListener("click", () => {
  pas = b.dataset.pas;
  document.querySelectorAll("[data-pas]").forEach(x => x.setAttribute("aria-pressed", x === b));
  charger();
}));
let largeur = innerWidth, attente;
addEventListener("resize", () => { if (innerWidth === largeur) return; largeur = innerWidth; clearTimeout(attente); attente = setTimeout(() => donnees && dessiner(), 150); });
new EventSource("/api/flux").addEventListener("nouveau", charger);
charger();
