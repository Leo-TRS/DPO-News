"use strict";
const $ = id => document.getElementById(id);
const PAGE = 60;
const etat = { france: "1", genre: "", jours: "0", statut: "", sensible: "", banque: "", q: "" };
const GENRES = { fuite: "Fuite", rancon: "Rançongiciel" };
const CATEGORIES = { fuite: "Fuite", attaque: "Attaque", faille: "Faille", sanction: "Sanction" };
const STATUTS = { confirmee: "✓ Confirmée", revendiquee: "⚠ Revendiquée", douteuse: "? Non vérifiée" };
// Doit rester proche de _SENSIBLE dans filtre.py : sert seulement à surligner l'étiquette concernée.
const SENSIBLE = /sant[ée]|m[ée]dica|handicap|biom[ée]tri|religi|syndical|politique|orientation sexuelle|sécurité sociale|\bnir\b|sécu\b|\biban\b|\brib\b|bancaire|carte (bleue|de cr[ée]dit)|mots? de passe|pi[èe]ces? d.identit|passeport|carte d.identit|revenus|solde|password|health|credit card|bank account|social security|government issued|passport|sexual|biometric/i;
const SECTEURS = { "Financial Services": "Finance", "Healthcare": "Santé", "Government & Defense": "Secteur public", "Education": "Éducation",
  "Technology": "Technologie", "Manufacturing": "Industrie", "Professional Services": "Services aux entreprises", "Retail & E-Commerce": "Commerce",
  "Transportation": "Transport", "Hospitality": "Hôtellerie et loisirs", "Energy & Utilities": "Énergie", "Agriculture and Food Production": "Agroalimentaire" };
const nombre = n => n.toLocaleString("fr-FR");
const pays = (() => { const d = new Intl.DisplayNames("fr", { type: "region" }); return c => { try { return d.of(c); } catch { return c; } }; })();

// Tout le texte passe par textContent : les flux sont du contenu non fiable.
function el(balise, classe, ...enfants) {
  const e = document.createElement(balise);
  if (classe) e.className = classe;
  e.append(...enfants.filter(x => x !== null && x !== undefined && x !== ""));
  return e;
}
function lien(url, texte) {
  if (!/^https?:\/\//i.test(url || "")) return document.createTextNode(texte);
  const a = el("a", "", texte);
  a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer";
  return a;
}
async function api(chemin, params = {}) {
  const r = await fetch(`/api/${chemin}?${new URLSearchParams(Object.entries(params).filter(([, v]) => v !== ""))}`);
  if (!r.ok) throw new Error(`Erreur ${r.status}`);
  return r.json();
}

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
  const corps = el("div", "corps", el("h3", "", lien(f.url, f.titre)));
  const details = [];
  if (f.genre === "rancon") {
    if (f.groupe) details.push(`Groupe ${f.groupe}`);
    if (f.secteur) details.push(SECTEURS[f.secteur] || f.secteur);
    if (f.pays && !etat.france) details.push(pays(f.pays));
  } else if (f.genre === "fuite") {
    if (f.via) details.push(`Via ${f.via}`);
    if (f.comptes) details.push(`${nombre(f.comptes)} comptes`);
  } else if (f.extrait) details.push(f.extrait);
  if (details.length) corps.append(el("p", "detail", details.join(" · ")));
  if (f.donnees.length) corps.append(el("ul", "donnees", ...f.donnees.map(d => el("li", SENSIBLE.test(d) ? "sensible" : "", d))));
  if (f.aussi.length) {
    const p = el("p", "detail", "Aussi sur ");
    f.aussi.forEach((a, i) => p.append(i ? ", " : "", lien(a.url, a.source)));
    corps.append(p);
  }
  const statut = el("div", `statut ${f.statut || ""}`, STATUTS[f.statut], el("span", "", f.source));
  return el("article", `fiche ${f.genre}${neuve ? " neuve" : ""}`, genre, corps, statut);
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

async function statistiques() {
  const s = await api("statistiques", { france: etat.france ? "true" : "false" });
  $("indicateurs").replaceChildren(...[["fuites", "Fuites confirmées"], ["sensibles", "Dont données sensibles"],
    ["rancons", "Rançongiciels revendiqués"], ["banque", "Incidents secteur bancaire"]].map(([k, nom]) =>
    el("div", "", el("div", "nom", nom), el("div", "valeur", nombre(s[k].valeur)),
      el("div", "evolution", `sur 30 jours, ${nombre(s[k].avant)} les 30 précédents`))));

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
$("theme").addEventListener("click", () => {
  const r = document.documentElement;
  r.dataset.theme = r.dataset.theme === "sombre" ? "clair" : "sombre";
  try { localStorage.setItem("theme", r.dataset.theme); } catch {}
});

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
