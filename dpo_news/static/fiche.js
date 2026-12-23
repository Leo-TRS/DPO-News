"use strict";
const jourCourt = j => new Date(j + "T12:00").toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
const section = (titre, ...contenu) => el("section", "", el("h2", "", titre), ...contenu);
const incidents = (liste, max = 12) => el("ul", "liens", ...liste.slice(0, max).map(x => el("li", "", lienInterne(urlFiche(x.id), x.titre), el("span", "", jourCourt(x.jour)))),
  liste.length > max ? el("li", "", el("span", "", `et ${liste.length - max} autres`)) : "");

// --- Qui est l'organisation ---
const ligneFait = (nom, ...valeur) => el("div", "", el("dt", "", nom), el("dd", "", ...valeur));
const intitule = nom => /^(commune|ville|mairie|département|région|chu|ch|centre|hôpital|office|université|lycée|lpo|institut|fédération|direction|ministère|parti|association|assurance|commission) /i.test(nom) ? `Présentation : ${nom}` : `Qui est ${nom} ?`;
async function presenter(cible, id, prestataire, essai = 0) {
  let p;
  try { p = await api("presentation", { id, prestataire: prestataire ? "true" : "" }); } catch { p = { etat: "indisponible" }; }
  if (p.etat === "indisponible" && essai < 3) {
    cible.replaceChildren(el("p", "note", "Présentation en cours de recherche…"));
    return setTimeout(() => presenter(cible, id, prestataire, essai + 1), 30000);
  }
  if (p.etat !== "trouvee")
    return cible.replaceChildren(el("p", "note", p.etat === "aucune" ? "Aucune présentation fiable trouvée pour ce nom." : "Présentation indisponible pour le moment."));
  cible.replaceChildren(el("p", "", p.texte),
    p.faits.length ? el("dl", "faits", ...p.faits.map(([k, v]) => ligneFait(k, v))) : "",
    el("p", "note", p.origine === "site" ? "Texte de l'organisation elle-même. Source : " : p.origine === "resume" ? "Résumé en français. Source : " : "Source : ", lien(p.url, p.source), p.origine === "wikipedia" ? " (CC BY-SA)" : ""));
}

// --- Ce que l'on sait ---
const preuve = x => el("span", "preuve", `« ${x.phrase} » `, lien(x.url, x.source));
function savoir(f, p) {
  const absent = el("span", "absent", p ? "Non indiqué" : "Lecture des sources…");
  const vide = () => absent.cloneNode(true);
  const volume = f.volume || (f.comptes ? `${nombre(f.comptes)} comptes` : "");
  const cnil = [];
  if (p?.cnil_oui) cnil.push(el("b", "", "Oui, la CNIL a été informée"), preuve(p.cnil_oui));
  if (p?.cnil_non) cnil.push(el("b", "", p.cnil_oui ? "Mais une autre source dit le contraire" : "Non, d'après une source"), preuve(p.cnil_non));
  const volumes = [];
  if (volume) volumes.push(el("b", "", volume));
  if (p?.volume && p.volume.nombre !== volume) volumes.push(el("b", "", p.volume.nombre), preuve(p.volume));
  return el("dl", "savoir",
    ligneFait("Type d'incident", el("b", "", f.genre === "rancon" ? "Rançongiciel" : f.via ? "Fuite de données via un prestataire" : "Fuite de données")),
    ligneFait(f.genre === "rancon" ? "Revendiqué le" : "Recensé le", f.explication.date),
    ligneFait("Types de données", ...(f.donnees.length ? blocDonnees(f, Infinity) : [el("span", "absent", "Non connus")])),
    ligneFait("Volume", ...(volumes.length ? volumes : [vide()])),
    ligneFait("Notification à la CNIL", ...(cnil.length ? cnil : [vide()])),
    ligneFait("Plainte", ...(p?.plainte ? [el("b", "", "Déposée"), preuve(p.plainte)] : [vide()])),
    f.groupe ? ligneFait("Groupe attaquant", f.groupe) : "",
    f.secteur ? ligneFait("Secteur", f.secteur) : "",
    f.pays ? ligneFait("Pays", pays(f.pays)) : "");
}

function remarque(f, p) {
  if (p.cnil_oui || p.cnil_non) return "";
  const capture = f.sources.find(s => s.nom.startsWith("Capture"));
  return el("p", "note", p.lues ? "« Non indiqué » veut dire que les pages lues n'en parlent pas, pas que rien n'a été fait."
    : "Aucune page de texte à lire pour cet incident : « Non indiqué » ne veut pas dire que rien n'a été fait.",
    ...(capture ? [" L'avis publié est une image, à consulter ici : ", lien(capture.url, "capture de l'avis"), "."] : []));
}

// --- Sociétés liées à l'incident ---
function societes(f) {
  const s = f.societes;
  if (!s.prestataire) return [];
  const nom = s.prestataire_id ? lienInterne(urlFiche(s.prestataire_id), s.prestataire) : s.prestataire;
  const clients = f.via ? [{ titre: f.titre, jour: f.jour }, ...s.clients] : s.clients;
  return [section("Sociétés potentiellement touchées", el("dl", "savoir",
    ligneFait("Prestataire ou sous-traitant", el("b", "", nom)),
    ligneFait(clients.length > 1 ? `Responsables de traitement (${clients.length})` : "Responsable de traitement",
      el("ul", "puces societes", ...clients.map(c => el("li", "", c.id ? lienInterne(urlFiche(c.id), c.titre) : el("b", "", c.titre), " ", el("span", "absent", jourCourt(c.jour))))))),
    el("p", "note", `Organisations recensées avec ce prestataire à 60 jours près. D'autres clients de ${s.prestataire} peuvent être touchés sans être connus. Les rôles sont déduits de l'incident : seul le contrat les établit.`))];
}

function afficher(f) {
  const e = f.explication;
  document.title = `${f.titre} : DPO News`;
  const [accroche, ...suite] = e.chapo;
  const qui = el("div", "", el("p", "note", "Recherche de la présentation…")), quiVia = el("div", "", el("p", "note", "Recherche de la présentation…"));
  const connu = el("div", "", savoir(f, null));
  presenter(qui, f.id, false);
  if (f.via) presenter(quiVia, f.id, true);
  api("precisions", { id: f.id }).catch(() => ({ lues: 0 })).then(p => connu.replaceChildren(savoir(f, p), remarque(f, p)));
  const page = [
    el("p", "surtitre", e.date, " · ", GENRES[f.genre], " · ", el("span", `statut ${f.statut}`, STATUTS[f.statut])),
    el("div", "tete", icone(f), el("h1", "", f.titre)),
    el("p", "chapo", accroche, " ", el("strong", "", suite.join(" "))),
    section(intitule(f.titre), qui),
    ...(f.via ? [section(`Et ${f.via}, le prestataire ?`, quiVia)] : []),
    section("Ce que l'on sait", connu),
    ...societes(f),
    ...(f.donnees.length ? [] : [section("Données concernées", el("p", "", e.risques_note))]),
  ];
  if (e.risques.length) page.push(section("Ce que risquent les personnes", el("dl", "risques", ...e.risques.map(r => el("div", "", el("dt", "", r.titre), el("dd", "", r.texte))))));
  if (e.gestes.length) page.push(section("Si vous êtes concerné", el("ul", "puces", ...e.gestes.map(g => el("li", "", g)),
    el("li", "", "En cas d'arnaque ou de piratage, demandez de l'aide sur ", lien("https://17cyber.gouv.fr", "17Cyber"), "."))));
  page.push(section("Points à vérifier pour le DPO", ...e.points.map(p => el("div", "point-dpo", el("h3", "", p.titre, p.ref ? el("span", "", p.ref) : ""), el("p", "", p.texte)))));
  if (f.liees.length && !f.via) page.push(section(`Autres victimes revendiquées par ${f.groupe}`, incidents(f.liees)));
  if (f.autres.length) page.push(section(`Autres incidents concernant ${f.titre}`, incidents(f.autres)));
  if (f.presse.length) page.push(section("Dans la presse", el("ul", "presse", ...f.presse.map(a => el("li", "", lien(a.url, a.titre), el("span", "", `${a.source}, ${jourCourt(a.jour)}`))))));
  page.push(section("Sources", el("ul", "liens", ...f.sources.map(s => el("li", "", lien(s.url, s.nom)))),
    el("p", "note", "Fiche rédigée automatiquement à partir de ces sources. Elle ne constitue pas un conseil juridique.")));
  $("article").replaceChildren(...page);
}
api("fiche", { id: new URLSearchParams(location.search).get("id") || "" }).then(afficher).catch(e =>
  $("article").replaceChildren(el("p", "vide", e.message.includes("404") ? "Cette fiche n'existe pas ou plus. " : `Chargement impossible (${e.message}). `, lienInterne("/", "Retour au fil"))));
