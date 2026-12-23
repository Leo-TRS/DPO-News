"use strict";
const jourCourt = j => new Date(j + "T12:00").toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
const section = (titre, ...contenu) => el("section", "", el("h2", "", titre), ...contenu);
const incidents = (liste, max = 12) => el("ul", "liens", ...liste.slice(0, max).map(x => el("li", "", lienInterne(urlFiche(x.id), x.titre), el("span", "", jourCourt(x.jour)))),
  liste.length > max ? el("li", "", el("span", "", `et ${liste.length - max} autres`)) : "");

function afficher(f) {
  const e = f.explication;
  document.title = `${f.titre} : DPO News`;
  const [accroche, ...suite] = e.chapo;
  const faits = [["Organisation", f.titre], ["Secteur", f.secteur], ["Type", f.genre === "rancon" ? "Rançongiciel" : "Fuite de données"],
    ["Prestataire en cause", f.via], ["Groupe", f.groupe], ["Comptes touchés", f.comptes ? nombre(f.comptes) : ""],
    ["Pays", f.pays ? pays(f.pays) : ""], [f.genre === "rancon" ? "Revendiqué le" : "Recensé le", e.date]].filter(([, v]) => v);
  const page = [
    el("p", "surtitre", e.date, " · ", GENRES[f.genre], " · ", el("span", `statut ${f.statut}`, STATUTS[f.statut])),
    el("div", "tete", icone(f), el("h1", "", f.titre)),
    el("p", "chapo", accroche, " ", el("strong", "", suite.join(" "))),
    el("dl", "faits", ...faits.map(([k, v]) => el("div", "", el("dt", "", k), el("dd", "", v)))),
    section("Données concernées", f.donnees.length ? el("ul", "donnees", ...f.donnees.map(d => el("li", SENSIBLE.test(d) ? "sensible" : "", d))) : el("p", "", e.risques_note)),
  ];
  if (e.risques.length) page.push(section("Ce que risquent les personnes", el("dl", "risques", ...e.risques.map(r => el("div", "", el("dt", "", r.titre), el("dd", "", r.texte))))));
  if (e.gestes.length) page.push(section("Si vous êtes concerné", el("ul", "puces", ...e.gestes.map(g => el("li", "", g)),
    el("li", "", "En cas d'arnaque ou de piratage, demandez de l'aide sur ", lien("https://17cyber.gouv.fr", "17Cyber"), "."))));
  page.push(section("Points à vérifier pour le DPO", ...e.points.map(p => el("div", "point-dpo", el("h3", "", p.titre, p.ref ? el("span", "", p.ref) : ""), el("p", "", p.texte)))));
  if (f.liees.length) page.push(section(f.via ? `Autres organisations touchées via ${f.via}` : `Autres victimes revendiquées par ${f.groupe}`, incidents(f.liees)));
  if (f.autres.length) page.push(section(`Autres incidents concernant ${f.titre}`, incidents(f.autres)));
  if (f.presse.length) page.push(section("Dans la presse", el("ul", "presse", ...f.presse.map(a => el("li", "", lien(a.url, a.titre), el("span", "", `${a.source}, ${jourCourt(a.jour)}`))))));
  page.push(section("Sources", el("ul", "liens", ...f.sources.map(s => el("li", "", lien(s.url, s.nom)))),
    el("p", "note", "Fiche rédigée automatiquement à partir de ces sources. Elle ne constitue pas un conseil juridique.")));
  $("article").replaceChildren(...page);
}
api("fiche", { id: new URLSearchParams(location.search).get("id") || "" }).then(afficher).catch(e =>
  $("article").replaceChildren(el("p", "vide", e.message.includes("404") ? "Cette fiche n'existe pas ou plus. " : `Chargement impossible (${e.message}). `, lienInterne("/", "Retour au fil"))));
