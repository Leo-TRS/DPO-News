"use strict";
let pas = "mois", donnees = null;

function nomPeriode(p, court = false) {
  const d = new Date(p + "T12:00");
  if (pas === "mois") return d.toLocaleDateString("fr-FR", court ? { month: "short", year: "2-digit" } : { month: "long", year: "numeric" });
  return (court ? "" : "semaine du ") + d.toLocaleDateString("fr-FR", { day: "numeric", month: court ? "short" : "long" });
}
const libelle = (p, i, n) => nomPeriode(p) + (i === n - 1 ? " (en cours)" : "");
function placer(bulle, x, l) {
  bulle.hidden = false;
  const w = bulle.offsetWidth;
  bulle.style.left = `${Math.max(0, x + 14 + w > l ? x - w - 14 : x + 14)}px`;
}

// Barres empilées : la hauteur donne la fréquence, les couleurs le type. La période en cours est pâle.
function barres(cible, periodes, series) {
  const l = Math.max(cible.clientWidth, 260), h = innerWidth > 960 ? 440 : 320, g = 34, b = 28, n = periodes.length;
  const x = d3.scaleBand(d3.range(n), [g, l]).paddingInner(.22), totaux = periodes.map((_, i) => d3.sum(series, s => s.valeurs[i]));
  const y = d3.scaleLinear([0, d3.max(totaux) || 1], [h - b, 26]).nice(5);
  const dessin = d3.create("svg").attr("width", l).attr("height", h).attr("role", "img").attr("tabindex", 0)
    .attr("aria-label", "Nombre d'incidents par période et par type. Les flèches parcourent les périodes.");
  dessin.append("g").selectAll("g").data(y.ticks(5).filter(Number.isInteger)).join("g").attr("transform", v => `translate(0,${y(v)})`)
    .call(e => e.append("line").attr("class", "grille").attr("x1", g).attr("x2", l)).call(e => e.append("text").attr("class", "axe fin").attr("x", g - 8).attr("y", 4).text(v => v));
  const lignes = d3.range(n).map(i => Object.fromEntries(series.map(s => [s.cle, s.valeurs[i]])));
  const couches = d3.stack().keys(series.map(s => s.cle))(lignes);
  const colonnes = dessin.append("g").selectAll("g").data(d3.range(n)).join("g").attr("class", i => `colonne${i === n - 1 ? " encours" : ""}`);
  colonnes.selectAll("rect").data(i => couches.map(c => ({ cle: c.key, bas: c[i][0], haut: c[i][1], i })).filter(d => d.haut > d.bas)).join("rect")
    .attr("class", d => `s-${d.cle}`).attr("x", d => x(d.i)).attr("width", x.bandwidth())
    .attr("y", d => y(d.haut)).attr("height", d => Math.max(1, y(d.bas) - y(d.haut) - (d.bas ? 2 : 0)));
  const serre = x.step() < 30, pic = d3.greatestIndex(totaux);
  colonnes.filter(i => !serre || i === pic || i === n - 1).append("text").attr("class", i => serre && i === n - 1 ? "total fin" : "total").attr("x", i => serre && i === n - 1 ? l : x(i) + x.bandwidth() / 2).attr("y", i => y(totaux[i]) - 7).text(i => totaux[i]);
  const saut = Math.ceil(64 / x.step());
  dessin.append("g").selectAll("text").data(d3.range(n).filter(i => (n - 1 - i) % saut === 0)).join("text").attr("class", i => `axe ${i === n - 1 ? "fin" : "milieu"}`)
    .attr("x", i => i === n - 1 ? l : x(i) + x.bandwidth() / 2).attr("y", h - 7).text(i => nomPeriode(periodes[i], true));
  const bulle = el("div", "bulle"); bulle.hidden = true;
  let actif = n - 1;
  const montrer = i => {
    actif = Math.max(0, Math.min(n - 1, i));
    colonnes.classed("vise", j => j === actif); dessin.classed("survol", true);
    bulle.replaceChildren(el("strong", "", libelle(periodes[actif], actif, n)), ...series.map(s => el("div", `s-${s.cle}`, el("i", "cle"), `${s.nom} : `, el("b", "", String(s.valeurs[actif])))),
      el("div", "", "Total : ", el("b", "", String(totaux[actif]))));
    placer(bulle, x(actif) + x.bandwidth(), l);
  };
  const cacher = () => { bulle.hidden = true; dessin.classed("survol", false); };
  dessin.on("pointermove", ev => montrer(Math.floor((d3.pointer(ev)[0] - g) / x.step()))).on("pointerleave", cacher).on("blur", cacher)
    .on("focus", () => { if (dessin.node().matches(":focus-visible")) montrer(n - 1); })
    .on("keydown", ev => { const d = { ArrowLeft: -1, ArrowRight: 1 }[ev.key]; if (d) { ev.preventDefault(); montrer(actif + d); } });
  cible.replaceChildren(dessin.node(), bulle);
}

// Force à partir de laquelle le chiffre s'inverse pour garder 4,5:1 ; elle dépend du thème.
const INVERSE_SOMBRE = 54, INVERSE_CLAIR = 64;
// Secteurs × périodes : plus la case est marquée, plus il y a d'incidents. Même échelle pour tous.
function chaleur(cible, periodes, secteurs) {
  const l = Math.max(cible.clientWidth, 260), n = periodes.length, etroit = l < 700, g = etroit ? 0 : 200, d = etroit ? 0 : 48;
  const ligne = etroit ? 46 : 36, tete = etroit ? 20 : 0, h = secteurs.length * ligne + 26;
  const x = d3.scaleBand(d3.range(n), [g, l - d]).paddingInner(.06), max = d3.max(secteurs, s => d3.max(s.valeurs)) || 1;
  const force = d3.scalePow([0, max], [0, 100]).exponent(.6); // racine adoucie : un pic n'écrase pas les autres mois
  const dessin = d3.create("svg").attr("width", l).attr("height", h).attr("role", "img").attr("aria-label", "Incidents par secteur et par période ; les valeurs sont dans le tableau dessous.");
  const rang = dessin.selectAll("g").data(secteurs).join("g").attr("transform", (_, i) => `translate(0,${i * ligne})`);
  rang.append("text").attr("class", "secteur-nom").attr("y", etroit ? 14 : 21).text(s => s.nom);
  rang.append("text").attr("class", "secteur-total").attr("x", l).attr("y", etroit ? 14 : 21).text(s => nombre(d3.sum(s.valeurs)));
  const cases = rang.selectAll("g").data(s => s.valeurs.map((v, i) => ({ v, i, s }))).join("g").attr("class", "case-chaleur").attr("transform", c => `translate(${x(c.i)},${tete})`);
  cases.append("rect").attr("width", x.bandwidth()).attr("height", ligne - tete - 3).style("fill", c => `color-mix(in oklab, var(--secteur) ${force(c.v)}%, var(--vide))`);
  if (x.bandwidth() > 24) cases.filter(c => c.v).append("text").attr("class", c => `${force(c.v) > INVERSE_SOMBRE ? "inv-sombre" : ""} ${force(c.v) > INVERSE_CLAIR ? "inv-clair" : ""}`).attr("x", x.bandwidth() / 2).attr("y", 21).text(c => c.v);
  const saut = Math.ceil(64 / x.step());
  dessin.append("g").selectAll("text").data(d3.range(n).filter(i => (n - 1 - i) % saut === 0)).join("text").attr("class", i => `axe ${i === n - 1 ? "fin" : "milieu"}`)
    .attr("x", i => i === n - 1 ? l - d : x(i) + x.bandwidth() / 2).attr("y", h - 6).text(i => nomPeriode(periodes[i], true));
  const bulle = el("div", "bulle"); bulle.hidden = true;
  cases.on("pointerenter", (_, c) => {
    bulle.replaceChildren(el("strong", "", c.s.nom), el("div", "", `${libelle(periodes[c.i], c.i, n)} : `, el("b", "", `${c.v} ${c.v > 1 ? "incidents" : "incident"}`)));
    bulle.style.top = `${secteurs.indexOf(c.s) * ligne}px`;
    placer(bulle, x(c.i) + x.bandwidth(), l);
  });
  dessin.on("pointerleave", () => { bulle.hidden = true; });
  cible.replaceChildren(dessin.node(), bulle);
}

function listePrestataires(liste) {
  $("prestataires").replaceChildren(...liste.map(p => {
    const n = p.victimes.length, c = 14;
    const carres = d3.create("svg").attr("width", n * c).attr("height", 11).attr("aria-hidden", "true").attr("class", "s-prestataire");
    carres.selectAll("rect").data(p.victimes).join("rect").attr("class", "carre").attr("x", (_, i) => i * c).attr("width", 11).attr("height", 11);
    const noms = v => v.flatMap((f, i) => [i ? ", " : "", lienInterne(urlFiche(f.id), f.titre)]);
    const suite = p.victimes.slice(6);
    return el("div", "prestataire", el("h3", "", p.nom, el("span", "", `${n} organisations`)), el("div", "", carres.node(), el("p", "", ...noms(p.victimes.slice(0, 6))),
      suite.length ? el("details", "", el("summary", "", `Voir ${suite.length} de plus`), el("p", "", ...noms(suite))) : ""));
  }));
  if (!liste.length) $("prestataires").append(el("p", "note", "Aucun prestataire en cause dans plusieurs fuites sur la période."));
}

function tableau(cible, periodes, series) {
  const t = el("table", "", el("thead", "", el("tr", "", el("th", "", pas === "mois" ? "Mois" : "Semaine"), ...series.map(s => el("th", "", s.nom)))),
    el("tbody", "", ...periodes.map((p, i) => el("tr", "", el("th", "", nomPeriode(p)), ...series.map(s => el("td", "", String(s.valeurs[i]))))).reverse()));
  $(cible).replaceChildren(t);
}

function dessiner() {
  const { periodes, types, secteurs } = donnees;
  $("legende-types").replaceChildren(...types.map(s => el("li", `s-${s.cle}`, el("i", "cle"), s.nom)));
  barres($("types"), periodes, types);
  chaleur($("secteurs"), periodes, secteurs);
}

async function charger() {
  try { donnees = await api("analyse", { pas }); } catch (e) { $("portee").textContent = `Chargement impossible (${e.message}).`; return; }
  const { periodes, secteurs, types, total, sans_secteur } = donnees;
  $("portee").textContent = `${nombre(total)} incidents depuis ${pas === "mois" ? "" : "la "}${nomPeriode(periodes[0])}. La période en cours, incomplète, est plus pâle.`;
  $("note-secteurs").textContent = `Les ${secteurs.length} secteurs les plus touchés, à la même échelle : plus la case est marquée, plus il y a d'incidents. Secteur non déterminé pour ${nombre(sans_secteur)} incidents sur ${nombre(total)}.`;
  $("constats").replaceChildren(...donnees.constats.map(c => el("div", "constat", el("h3", "", c.titre), el("p", "", c.texte.replaceAll(" %", "\u00a0%")))));
  dessiner();
  listePrestataires(donnees.prestataires);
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
