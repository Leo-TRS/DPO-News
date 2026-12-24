"use strict";
const PAGE = 60;
const etat = { france: "1", genre: "", jours: "0", statut: "", sensible: "", banque: "", q: "" };
// --- Fil ---
let affichees = [], total = 0, demande = 0;

function nomJour(j) {
  const d = new Date(j + "T12:00"), midi = new Date(); midi.setHours(12, 0, 0, 0);
  const ecart = Math.round((midi - d) / 864e5);
  if (ecart === 0) return "Aujourd'hui";
  if (ecart === 1) return "Hier";
  return d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: d.getFullYear() === midi.getFullYear() ? undefined : "numeric" });
}

function ficheHtml(f, neuve) {
  const heure = f.publie.length > 10 ? new Date(f.publie).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }) : "";
  const genre = el("div", "genre", el("b", "", GENRES[f.genre] || CATEGORIES[f.categorie] || "Presse"), heure ? " " + heure : "");
  const corps = el("div", "corps", el("h3", "", f.genre === "article" ? lien(f.url, f.titre) : lienInterne(urlFiche(f.id), f.titre)));
  const details = [];
  if (f.genre === "rancon") {
    if (f.groupe) details.push(el("span", "", "Groupe ", el("b", "", f.groupe)));
    if (f.secteur) details.push(f.secteur);
    if (f.pays && !etat.france) details.push(pays(f.pays));
  } else if (f.genre === "fuite") {
    if (f.via) details.push(el("span", "", "Via ", el("b", "", f.via)));
    if (f.volume) details.push(el("b", "", f.volume));
    else if (f.comptes) details.push(el("b", "", `${nombre(f.comptes)} comptes`));
  } else if (f.extrait) details.push(f.extrait);
  if (details.length) corps.append(el("p", "detail", ...details.flatMap((d, i) => i ? [", ", d] : [d])));
  corps.append(...blocDonnees(f));
  if (f.aussi.length) {
    const p = el("p", "detail", "Aussi sur ");
    f.aussi.forEach((a, i) => p.append(i ? ", " : "", lien(a.url, a.source)));
    corps.append(p);
  }
  if (f.genre !== "article") {
    const p = el("p", "detail origine", f.sources.length > 1 ? "Sources : " : "Source : ");
    f.sources.forEach((s, i) => p.append(i ? ", " : "", lien(s.url, s.nom)));
    p.append(lienInterne(urlFiche(f.id), "Lire la fiche", "lire"));
    corps.append(p);
  }
  const statut = el("div", `statut ${f.statut || ""}`, STATUTS[f.statut], f.genre === "article" ? el("span", "", f.source) : "");
  return el("article", `fiche ${f.genre}${f.genre === "fuite" && f.donnees.some(d => SENSIBLE.test(d)) ? " grave" : ""}${f.via ? " tiers" : ""}${neuve ? " neuve" : ""}`, el("div", "marge", genre, statut), icone(f), corps);
}

function dessiner(neuves = new Set()) {
  const liste = $("liste");
  liste.replaceChildren();
  let jour = null, groupe;
  for (const f of affichees) {
    if (f.jour !== jour) {
      jour = f.jour;
      groupe = el("div", "groupe-jour");
      liste.append(el("h2", "jour", nomJour(jour)), groupe);
    }
    groupe.append(ficheHtml(f, neuves.has(f.id)));
  }
  if (!affichees.length) liste.append(el("p", "vide", "Aucun résultat. Élargissez la période ou retirez un filtre."));
  $("compte").textContent = `${nombre(total)} ${total > 1 ? "résultats" : "résultat"}`;
  $("plus").hidden = affichees.length >= total;
}

async function charger({ suite = false, direct = false } = {}) {
  const n = ++demande;
  try {
    const limite = direct ? Math.min(300, Math.max(PAGE, affichees.length)) : PAGE;
    const r = await api("fiches", { ...etat, france: etat.france ? "true" : "", limite, debut: suite ? affichees.length : 0 });
    if (n !== demande) return; // une demande plus récente est partie
    const connues = new Set(affichees.map(f => f.id));
    const neuves = new Set(direct && connues.size ? r.fiches.filter(f => !connues.has(f.id)).map(f => f.id) : []);
    affichees = suite ? affichees.concat(r.fiches.filter(f => !connues.has(f.id))) : r.fiches;
    total = r.total;
    $("nouveautes").hidden = true;
    dessiner(neuves);
  } catch (e) {
    if (n === demande) $("compte").textContent = `Chargement impossible (${e.message}). Vérifiez que DPO News est lancé.`;
  }
}

// --- À retenir : dernières fuites sensibles, hors mots de passe chiffrés ou hachés (moins exploitables) ---
const gravesDe = f => f.donnees.filter(d => SENSIBLE.test(d) && !/chiffr|hach|hash/i.test(d));
async function retenir() {
  const r = await api("fiches", { france: etat.france ? "true" : "", genre: "fuite", sensible: "true", limite: 40 });
  const cas = r.fiches.filter(f => gravesDe(f).length).slice(0, 3);
  $("retenir").hidden = !cas.length;
  $("retenir-cas").replaceChildren(...cas.map(f => {
    const graves = gravesDe(f);
    return el("article", "cas", icone(f), el("div", "",
      el("h3", "", lienInterne(urlFiche(f.id), f.titre)),
      el("p", "grave-texte", graves.slice(0, 3).map((d, i) => i ? minuscule(propre(d)) : propre(d)).join(", ") + (graves.length > 3 ? ` et ${graves.length - 3} de plus` : "")),
      el("p", "detail", nomJour(f.jour).replace(/^./, c => c.toUpperCase()), f.via ? `, via ${f.via}` : "")));
  }));
}

// --- Panneau latéral ---
function rangs(cible, lignes, titre = x => x.n) {
  const max = Math.max(1, ...lignes.map(l => l.n));
  $(cible).replaceChildren(...lignes.map(l => {
    const barre = el("span"); barre.style.width = `${100 * l.n / max}%`;
    const nom = el("span", "nom", l.nom); nom.title = l.nom;
    return el("div", "rang", el("div", "", nom, el("span", "", titre(l))), el("span", "piste", barre));
  }));
  if (!lignes.length) $(cible).append(el("p", "note", "Aucune donnée sur la période."));
}

const jourMois = j => new Date(j + "T12:00").toLocaleDateString("fr-FR", { day: "numeric", month: "long" });
const typeDe = f => f.genre === "rancon" ? "rancon" : f.via ? "prestataire" : "directe";
const TYPES = { directe: "chez l'organisation", prestataire: "via un prestataire", rancon: "rançongiciels revendiqués" };
function compare(nom, n, avant) {
  if (avant < 10) return `${nom} : ${nombre(n)}, contre ${nombre(avant)} sur les 30 jours précédents. `;
  const p = Math.round(100 * (n - avant) / avant);
  return p ? `${nom} en ${p > 0 ? "hausse" : "baisse"} de ${nombre(Math.abs(p))}\u00a0% (${nombre(avant)} sur les 30 jours précédents). ` : `${nom} : nombre stable sur 30 jours. `;
}

// Un carré par incident, empilé sur son jour. Un carré percé signale des données sensibles.
let incidents = [], partiel = false;
function frise() {
  const cible = $("frise"), l = Math.max(cible.clientWidth, 280), jours = l < 560 ? 30 : 60;
  const debut = d3.timeDay.offset(d3.timeDay.floor(new Date()), 1 - jours);
  const rang = j => d3.timeDay.count(debut, new Date(j + "T12:00"));
  const parJour = d3.groups(incidents.filter(f => rang(f.jour) >= 0), f => rang(f.jour));
  const max = d3.max(parJour, d => d[1].length) || 1, col = l / jours, haut = 62;
  let k = 1, c;
  for (; k < 7; k++) { c = Math.min(15, (col - 3) / k); if (Math.ceil(max / k) * c <= 240) break; }
  const pile = Math.ceil(max / k) * c, sol = haut + pile, h = sol + 26;
  const marques = parJour.flatMap(([i, liste]) => liste.map((f, n) => ({ f, x: i * col + (n % k) * c, y: sol - (Math.floor(n / k) + 1) * c })));
  const dessin = d3.create("svg").attr("width", l).attr("height", h).attr("tabindex", 0).attr("role", "img")
    .attr("aria-label", `${incidents.length} incidents sur ${jours} jours, un carré par incident. Les flèches parcourent les incidents, Entrée ouvre la fiche.`);
  dessin.append("line").attr("class", "sol").attr("x2", l).attr("y1", sol + 1).attr("y2", sol + 1);
  const cote = c - Math.min(2, c * .2);
  const g = dessin.selectAll("g").data(marques).join("g").attr("class", d => `s-${typeDe(d.f)}`).attr("transform", d => `translate(${d.x},${d.y})`);
  g.append("rect").attr("class", "carre").attr("width", cote).attr("height", cote);
  g.filter(d => d.f.sensible).append("rect").attr("class", "coeur").attr("x", cote * .25).attr("y", cote * .25).attr("width", cote * .5).attr("height", cote * .5);
  const pas = Math.ceil(96 / col);
  for (let i = jours - 1; i >= 0; i -= pas) dessin.append("text").attr("class", `axe ${i === jours - 1 ? "fin" : ""}`).attr("x", i === jours - 1 ? l : i * col).attr("y", h - 6)
    .text(i === jours - 1 ? "aujourd'hui" : d3.timeDay.offset(debut, i).toLocaleDateString("fr-FR", { day: "numeric", month: "short" }));
  if (jours === 60) for (const [i, nom] of [[0, "30 jours précédents"], [30, "30 derniers jours"]]) {
    dessin.append("line").attr("class", "moitie").attr("x1", i * col).attr("x2", (i + 30) * col - 12).attr("y1", 22).attr("y2", 22);
    const n = marques.filter(m => rang(m.f.jour) >= i && rang(m.f.jour) < i + 30).length;
    dessin.append("text").attr("class", "moitie-nom").attr("x", i * col).attr("y", 14).text(partiel ? nom : `${nom} : ${nombre(n)} incidents`);
  }
  const [pic, duPic] = d3.greatest(parJour, d => d[1].length) || [];
  if (duPic?.length > 9) {
    const [via, n] = d3.greatest(d3.rollups(duPic.filter(f => f.via), v => v.length, f => f.via), d => d[1]) || ["", 0];
    dessin.append("text").attr("class", `pic ${pic > jours / 2 ? "fin" : ""}`).attr("x", pic > jours / 2 ? (pic + 1) * col - 3 : pic * col).attr("y", haut - 9)
      .text(`${duPic.length} le ${jourMois(duPic[0].jour)}${n > 2 ? `, dont ${n} via ${via}` : ""}`);
  }
  const bulle = el("div", "bulle"); bulle.hidden = true; bulle.setAttribute("aria-live", "polite");
  const arbre = d3.quadtree(marques, d => d.x + cote / 2, d => d.y + cote / 2);
  let actif = null, tactile = false;
  function montrer(m) {
    actif = m; g.classed("vise", d => d === m); bulle.hidden = !m; dessin.classed("pret", !!m);
    if (!m) return;
    const { f } = m;
    bulle.replaceChildren(el("strong", "", lienInterne(urlFiche(f.id), f.titre)),
      el("div", "", f.genre === "rancon" ? `Rançongiciel revendiqué${f.groupe ? ` par ${f.groupe}` : ""}` : f.via ? `Fuite via ${f.via}` : "Fuite confirmée"),
      el("div", "", jourMois(f.jour), f.sensible ? ", données sensibles" : ""));
    bulle.style.left = `${Math.max(0, Math.min(l - bulle.offsetWidth, m.x + c + 8 + bulle.offsetWidth > l ? m.x - bulle.offsetWidth - 8 : m.x + c + 8))}px`;
    bulle.style.top = `${Math.max(0, Math.min(h - bulle.offsetHeight, m.y - 20))}px`;
  }
  const ouvrir = () => { if (actif) location.href = urlFiche(actif.f.id); };
  dessin.on("pointermove pointerdown", ev => { tactile = ev.pointerType === "touch"; montrer(arbre.find(...d3.pointer(ev, dessin.node()), Math.max(14, col)) || null); })
    .on("pointerleave", ev => { if (ev.pointerType !== "touch") montrer(null); })
    .on("click", () => { if (!tactile) ouvrir(); }) // au doigt, on lit d'abord la bulle, qui contient le lien
    .on("blur", ev => { if (!bulle.contains(ev.relatedTarget)) montrer(null); })
    .on("keydown", ev => {
      if (ev.key === "Enter") return ouvrir();
      if (ev.key === "Escape") return montrer(null);
      const delta = { ArrowLeft: -1, ArrowRight: 1 }[ev.key];
      if (!delta || !marques.length) return;
      ev.preventDefault();
      montrer(marques[actif ? Math.max(0, Math.min(marques.length - 1, marques.indexOf(actif) + delta)) : marques.length - 1]);
    });
  cible.replaceChildren(dessin.node(), bulle);
}

async function statistiques() {
  retenir().catch(() => {});
  const france = etat.france ? "true" : "false";
  const [s, liste] = await Promise.all([api("statistiques", { france }), api("frise", { france })]);
  if (france !== (etat.france ? "true" : "false")) return; // le périmètre a changé entre-temps
  incidents = liste;
  partiel = !!s.rancons.depuis;
  $("titre").textContent = `${nombre(s.fuites.valeur)} fuites confirmées et ${nombre(s.rancons.valeur)} rançongiciels revendiqués en 30 jours`;
  $("resume").textContent = compare("Fuites", s.fuites.valeur, s.fuites.avant)
    + (s.rancons.depuis ? `Rançongiciels : relevés seulement depuis le ${jourMois(s.rancons.depuis)}. ` : compare("Rançongiciels", s.rancons.valeur, s.rancons.avant))
    + `${nombre(s.banque.valeur)} ${s.banque.valeur > 1 ? "incidents touchent" : "incident touche"} le secteur bancaire.`;
  const seuil = d3.timeDay.offset(d3.timeDay.floor(new Date()), -29), recents = liste.filter(f => new Date(f.jour + "T12:00") >= seuil);
  $("legende").replaceChildren(...Object.entries(TYPES).map(([cle, nom]) =>
    el("li", `s-${cle}`, el("i", "cle"), el("b", "", nombre(recents.filter(f => typeDe(f) === cle).length)), ` ${nom}`)),
    el("li", "", el("i", "cle sensible"), el("b", "", nombre(s.sensibles.valeur)), " fuites avec données sensibles"));
  frise();

  const max = Math.max(1, ...s.mois.map(m => m.n)), pic = s.mois.findIndex(m => m.n === max);
  $("mois").replaceChildren(...s.mois.map((m, i) => {
    const d = new Date(m.mois + "-15"), long = d.toLocaleDateString("fr-FR", { month: "long", year: "numeric" });
    const encours = i === s.mois.length - 1;
    const barre = el("span", `barre${encours ? " partiel" : ""}`); barre.style.height = `${Math.round(120 * m.n / max)}px`;
    const b = el("button", i === pic || encours ? "fort" : "", el("span", "n", String(m.n)), barre,
      el("span", "lettre", d.toLocaleDateString("fr-FR", { month: "narrow" })));
    b.title = `${long}${encours ? " (en cours)" : ""} : ${m.n}`;
    b.setAttribute("aria-label", b.title);
    return b;
  }));
  $("types-note").textContent = `Part des ${nombre(s.fuites_90j)} fuites confirmées sur 90 jours`;
  rangs("types", s.types, l => `${Math.round(100 * l.n / s.fuites_90j)} %`);
  rangs("groupes", s.groupes);
}

function ilYA(secondes) {
  const m = Math.floor((Date.now() / 1000 - secondes) / 60);
  return m < 1 ? "à l'instant" : m < 60 ? `il y a ${m} min` : `il y a ${Math.floor(m / 60)} h`;
}
let connecte = false;
async function sources() {
  let liste = [];
  try { liste = await api("sources"); } catch { connecte = false; }
  const dernier = Math.max(0, ...liste.map(s => s.dernier || 0));
  $("direct").className = `direct ${connecte ? "actif" : "coupe"}`;
  $("direct-texte").textContent = connecte ? `En direct${dernier ? `, dernière collecte ${ilYA(dernier)}` : ""}` : "Connexion perdue, nouvelle tentative…";
  if (liste.length) $("sources").replaceChildren(...liste.map(s => {
    const info = el("span", s.ok === false ? "panne" : "", s.ok === null ? "en attente" : s.ok ? ilYA(s.dernier) : "indisponible");
    info.title = s.erreur || `Interrogée toutes les ${s.minutes} min`;
    return el("li", "", lien(s.site, s.nom), info);
  }));
}

// --- Commandes ---
for (const cle of ["genre", "france"])
  document.querySelectorAll(`[data-${cle}]`).forEach(b => b.addEventListener("click", () => {
    etat[cle] = b.dataset[cle];
    document.querySelectorAll(`[data-${cle}]`).forEach(x => x.setAttribute("aria-pressed", x === b));
    charger();
    if (cle === "france") statistiques().catch(() => {});
  }));
for (const id of ["jours", "statut"]) $(id).addEventListener("change", e => { etat[id] = e.target.value; charger(); });
for (const id of ["sensible", "banque"]) $(id).addEventListener("change", e => { etat[id] = e.target.checked ? "true" : ""; charger(); });
let attente;
$("q").addEventListener("input", e => { clearTimeout(attente); attente = setTimeout(() => { etat.q = e.target.value.trim(); charger(); }, 250); });
$("plus").addEventListener("click", () => charger({ suite: true }));
$("nouveautes").addEventListener("click", () => { scrollTo({ top: 0 }); charger({ direct: true }); });
// --- Temps réel ---
async function arrivage() {
  statistiques().catch(() => {});
  sources();
  if (scrollY < 300) return charger({ direct: true });
  // En pleine lecture, on prévient sans déplacer la page.
  $("nouveautes").textContent = "Nouvelles entrées, afficher";
  $("nouveautes").hidden = false;
}
const flux = new EventSource("/api/flux");
flux.addEventListener("nouveau", arrivage);
let dejaOuvert = false;
flux.onopen = () => { connecte = true; if (dejaOuvert) arrivage(); else sources(); dejaOuvert = true; };
flux.onerror = () => { connecte = false; sources(); };
charger();
statistiques().catch(() => {});
setInterval(sources, 30000);
let largeur = innerWidth, redessin;
addEventListener("resize", () => { if (innerWidth === largeur) return; largeur = innerWidth; clearTimeout(redessin); redessin = setTimeout(frise, 150); });
