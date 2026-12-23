"use strict";
// Partagé par les trois pages.
const $ = id => document.getElementById(id);
const GENRES = { fuite: "Fuite", rancon: "Rançongiciel" };
const CATEGORIES = { fuite: "Fuite", attaque: "Attaque", faille: "Faille", sanction: "Sanction" };
const STATUTS = { confirmee: "✓ Confirmée", revendiquee: "⚠ Revendiquée", douteuse: "? Non vérifiée" };
// Doit rester proche de _SENSIBLE dans filtre.py : sert seulement à surligner l'étiquette concernée.
const SENSIBLE = /sant[ée]|m[ée]dica|handicap|biom[ée]tri|religi|syndical|politique|orientation sexuelle|sécurité sociale|\bnir\b|sécu\b|\biban\b|\brib\b|bancaire|carte (bleue|de cr[ée]dit)|mots? de passe|pi[èe]ces? d.identit|passeport|carte d.identit|revenus|solde|password|health|credit card|bank account|social security|government issued|passport|sexual|biometric/i;
// Les données sensibles d'abord, en évidence ; le reste en texte simple.
const minuscule = t => /^\p{Lu}\p{Ll}/u.test(t) ? t[0].toLowerCase() + t.slice(1) : t; // garde IBAN, SIRET…
const propre = d => d.replace(/\s*\(?\p{Extended_Pictographic}[\p{Extended_Pictographic}\p{Emoji_Modifier}\u200d\ufe0f\u2640\u2642]*\)?/gu, "").trim() || d;
function blocDonnees(f, max = 5) {
  const graves = f.donnees.filter(d => SENSIBLE.test(d)), autres = f.donnees.filter(d => !SENSIBLE.test(d));
  const bloc = [];
  if (graves.length) bloc.push(el("ul", "donnees", ...graves.map(d => el("li", "sensible", propre(d)))));
  if (autres.length) bloc.push(el("p", "courantes", autres.slice(0, max).map((d, i) => i ? minuscule(propre(d)) : propre(d)).join(", ") + (autres.length > max ? ` et ${autres.length - max} de plus` : "")));
  return bloc;
}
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

function icone(f) {
  const nom = f.genre === "article" ? f.source : f.titre;
  const mots = nom.replace(/^(commune|ville|mairie|département|région) (de la |de |du |des |d['’])?/i, "").split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  const boite = el("div", "icone", (mots.length > 1 ? mots[0][0] + mots[1][0] : (mots[0] || "?").slice(0, 2)).toUpperCase());
  boite.setAttribute("aria-hidden", "true");
  const img = new Image();
  img.alt = "";
  img.loading = "lazy";
  img.addEventListener("load", () => boite.classList.add("image"));
  img.addEventListener("error", () => img.remove());
  img.src = `/api/icone?id=${encodeURIComponent(f.id)}`;
  boite.append(img);
  return boite;
}

$("theme").addEventListener("click", () => {
  const r = document.documentElement;
  r.dataset.theme = r.dataset.theme === "sombre" ? "clair" : "sombre";
  try { localStorage.setItem("theme", r.dataset.theme); } catch {}
});

const urlFiche = id => `/fiche?id=${encodeURIComponent(id)}`;
function lienInterne(url, texte, classe = "") {
  const a = el("a", classe, texte);
  a.href = url;
  return a;
}
