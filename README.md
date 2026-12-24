<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.png">
  <img src="assets/logo.png" alt="DPO News - L'outil pour rester à la page" width="460">
</picture>

**Le dashboard de veille des DPO : toute l'actualité, seulement ce qui compte**

![Python](https://img.shields.io/badge/Python-3.11+-1D4ED8?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![RSS](https://img.shields.io/badge/RSS-feedparser-F26522?style=flat-square&logo=rss&logoColor=white)
![IA](https://img.shields.io/badge/IA-locale%20(Ollama)-1E3A5F?style=flat-square)
![Dashboard](https://img.shields.io/badge/Dashboard-web-1E3A5F?style=flat-square)
![Telegram](https://img.shields.io/badge/Telegram-Bot-26A5E4?style=flat-square&logo=telegram&logoColor=white)
![Statut](https://img.shields.io/badge/Statut-En%20d%C3%A9veloppement-4A6FA5?style=flat-square)

[Présentation](#présentation) ·
[Installation](#installation) ·
[Sources](#sources) ·
[Filtrage](#filtrage) ·
[Profils d'organisation](#profils-dorganisation) ·
[Dashboard](#dashboard) ·
[Feuille de route](#feuille-de-route)

</div>

---

## Présentation

Un DPO doit suivre des dizaines de sources : sites spécialisés en cybersécurité, presse généraliste, médias juridiques, autorités de contrôle. La plupart des articles ne le concernent pas, et les quelques actualités importantes se perdent dans le bruit.

**DPO News** est un **dashboard de news** qui se connecte à toutes ces sources, applique un **filtre** et ne fait ressortir **que les actualités intéressantes** pour un DPO : fuites de données, sanctions, nouvelles règles, décisions de justice, régulation de l'IA.

Ce qui est intéressant dépend de l'organisation : un DPO de banque et un DPO de collectivité ne surveillent pas les mêmes sujets. Le filtre est donc **personnalisable** : on le règle selon le **profil de l'organisation** pour laquelle on travaille.

L'outil tourne **24 h/24 sur un serveur auto-hébergé** : la veille se met à jour en continu, sans action de l'utilisateur.

---

## Installation

Python 3.11 ou plus récent.

```bash
git clone https://github.com/Leo-TRS/DPO-News.git
cd DPO-News
pip install -r requirements.txt
python -m dpo_news
```

Le dashboard est sur <http://127.0.0.1:8000>. La base se remplit au premier lancement, en une minute environ.

| Variable | Rôle | Défaut |
|---|---|---|
| `DPO_HOTE` | Adresse d'écoute (`0.0.0.0` pour ouvrir au réseau local ; il n'y a pas d'authentification) | `127.0.0.1` |
| `DPO_PORT` | Port | `8000` |
| `DPO_BASE` | Fichier SQLite | `data/dpo_news.db` |

Tests : `python -m unittest discover -s tests`

---

## Fonctionnement

Le schéma décrit la cible. Le résumé par IA et Telegram ne sont pas encore branchés (voir la [feuille de route](#feuille-de-route)).

```mermaid
flowchart LR
    S1[Sites hackers<br>et cybersécurité] --> C[Collecte]
    S2[Presse<br>grand public] --> C
    S3[Presse et sites<br>spécialisés] --> C
    C --> F{Filtre}
    F -- "intéressant" --> R["Résumé TL;DR<br>IA locale"]
    F -- "bruit" --> X[Écarté]
    R --> D[(Base d'articles)]
    D --> DB[Dashboard]
    D --> T[Bot Telegram]
```

| Étape | Rôle |
|---|---|
| Collecte | Lecture des flux RSS de chaque source (titre, lien, chapô, date) |
| Filtrage | Suppression des doublons et sélection des seules actualités pertinentes, selon le profil de l'organisation |
| Résumé | Brève de 2 à 4 phrases en style *flash news*, rédigée **uniquement** à partir du texte de l'article : aucune décision, date ou référence inventée |
| Diffusion | Affichage sur le dashboard et, en option, notification Telegram |

Les résumés sont générés par un **modèle de langage local** (Ollama) : aucun article n'est envoyé à une API externe.

---

## Sources

DPO News croise trois familles de sources, pour ne rien rater et recouper l'information :

| Famille | Ce qu'elle apporte |
|---|---|
| **Sites hackers et cybersécurité** | Fuites de données, cyberattaques, failles, rançongiciels : souvent les premiers à sortir l'information |
| **Presse grand public** | Les affaires qui font l'actualité et leur retentissement auprès du public |
| **Presse et sites spécialisés** | Analyse juridique, textes officiels, décisions des autorités (CNIL, CEPD) et des juridictions |

---

Sources connectées aujourd'hui :

| Source | Contenu | Fréquence |
|---|---|---|
| [Bonjour la fuite](https://bonjourlafuite.eu.org/) | Fuites touchant la France : organisation, statut, données concernées, sous-traitant | 5 min |
| [ransomware.live](https://www.ransomware.live) | Victimes revendiquées par les groupes de rançongiciel | 10 min |
| [Have I Been Pwned](https://haveibeenpwned.com) | Fuites mondiales et nombre de comptes touchés | 1 h |
| [Cyberattaque.org](https://www.cyberattaque.org), ZATAZ, Next, Le Monde Informatique | Presse francophone | 5 à 10 min |
| BleepingComputer, The Record, The Hacker News, DataBreaches.net | Presse internationale | 5 à 10 min |
| CERT-FR, CNIL | Alertes et actualités officielles | 15 min |

Une revendication de rançongiciel est une affirmation de l'attaquant, pas une preuve : elle est toujours affichée comme telle. Ni les liens `.onion` ni les descriptifs rédigés par les attaquants ne sont conservés.

---

Les **icônes des organisations** sont récupérées par le serveur puis gardées en base : le navigateur ne contacte aucun service tiers. Pour cela, le nom ou le site de l'organisation touchée, déjà public, est envoyé à l'annuaire Clearbit, à l'annuaire de l'administration (mairies) et aux services d'icônes de DuckDuckGo et de Google. Sans correspondance exacte, le dashboard affiche les initiales.

Les **présentations** viennent de Wikipédia et Wikidata, seulement si le nom correspond exactement à une organisation, sinon du site officiel. Le volume, la CNIL et la plainte sont cherchés dans les pages citées en source. Quand rien n'est trouvé, la fiche écrit « Non indiqué » : cela ne veut pas dire que rien n'a été fait.

---

## Filtrage

C'est le cœur de l'outil : sur l'ensemble des articles collectés, seule une petite partie arrive sur le dashboard.

Le filtre :

- **supprime les doublons**, quand plusieurs sources traitent du même sujet ;
- **écarte le bruit** : articles sans lien avec la protection des données, contenus promotionnels, actualités trop générales ;
- **garde les actualités utiles à un DPO** : RGPD et données personnelles, sanctions et décisions, fuites et incidents de sécurité, régulation de l'IA (AI Act) ;
- **met en avant les sujets propres à l'organisation**, définis dans son profil (voir ci-dessous).

---

## Profils d'organisation

Le filtre s'adapte au secteur de l'organisation. Chaque profil définit :

- les **thèmes prioritaires** à faire remonter ;
- les **autorités et textes** propres au secteur ;
- les **thèmes à écarter**, sans intérêt pour cette organisation.

> **Seul le profil banque est développé pour l'instant.** Je travaille pour Nickel : DPO News est d'abord conçu pour mes propres besoins de veille dans le secteur bancaire. Les autres profils ci-dessous sont des exemples qui montrent comment l'outil peut s'adapter à d'autres organisations.

Exemples de profils :

| Profil | Statut | Sujets mis en avant |
|---|---|---|
| **Banque, néobanque, établissement de paiement** | En développement | Fuites de données bancaires, fraude et hameçonnage visant les clients, LCB-FT et KYC, DSP2, DORA, décisions de l'ACPR et de la CNIL sur le secteur financier |
| **Collectivité territoriale** | Exemple | Cyberattaques contre les mairies et services publics, vidéoprotection, open data et accès aux documents administratifs (CADA), données des usagers et des agents |
| **Santé** | Exemple | Données de santé, hébergement HDS, cyberattaques contre les hôpitaux, recherche médicale |

Le profil se règle une fois à l'installation et peut être ajusté à tout moment.

---

## Dashboard

L'interface web où consulter la veille filtrée, en thème sombre ou clair.

![Page d'accueil du dashboard : frise des incidents et dernières fuites sensibles](assets/dashboard.png)

Une couleur par type d'incident : **vert** pour une fuite, **vert clair** (vert foncé en thème clair) pour une fuite via un prestataire, **rouge** pour un rançongiciel revendiqué.

- **en direct** : les nouvelles fiches apparaissent sans recharger la page (Server-Sent Events) ;
- **frise des 60 derniers jours** : un carré par incident, cliquable pour ouvrir sa fiche ; un carré percé signale des données sensibles ;
- **dernières fuites de données sensibles** mises en avant ;
- **fil des incidents** par jour : fuites, rançongiciels et presse, avec statut (confirmée, revendiquée, non vérifiée), données touchées et lien vers la source ;
- **filtres** : France ou monde, type, période, statut, données sensibles, secteur bancaire ;
- **recherche** par organisation, sous-traitant, groupe ou type de donnée ;
- **chiffres clés** : fuites par mois, données les plus touchées, groupes de rançongiciel actifs ;
- **page Analyse** : évolution par mois ou par semaine de la fréquence, du type d'incident et des secteurs, prestataires à l'origine de plusieurs fuites, et constats calculés sur les chiffres ;
- **fiche explicative** par incident : présentation de l'organisation et de son prestataire, types de données, volume, notification à la CNIL et plainte (avec la phrase citée et son lien), sociétés potentiellement touchées et leur rôle probable, risques, points à vérifier pour le DPO (RGPD, DORA), presse et sources ;
- **état des sources**, pour repérer un flux en panne.

![Page Analyse : incidents par mois et par type](assets/analyse.png)

Les graphiques utilisent [D3](https://d3js.org). D3 et les polices (Familjen Grotesk, Public Sans) sont inclus dans le projet avec leurs licences : le navigateur ne charge rien depuis Internet.

---

## Hébergement

DPO News est conçu pour tourner **en continu, 24 h/24, sur un serveur auto-hébergé** (serveur maison) :

- la collecte se lance automatiquement à intervalle régulier ;
- le dashboard reste accessible à tout moment ;
- les articles et les résumés restent sur le serveur : seuls les noms publics des organisations touchées sont envoyés à des services tiers, pour trouver leur icône, et le résumé par IA se fait localement.

---

## Notifications Telegram

En complément du dashboard, le bot peut envoyer chaque actualité retenue sur un canal Telegram :

> **📰 Titre de l'article**
> Résumé en 2 à 4 phrases.
> 🔗 Lien vers la source

L'avatar du bot est fourni dans [`assets/avatar.png`](assets/avatar.png) (512 × 512 px).

---

## Feuille de route

- [x] Collecte des articles depuis les flux RSS
- [x] Résumé des articles par une IA locale
- [x] Sources cybersécurité et spécialisées
- [ ] Sources grand public
- [x] Filtre : suppression des doublons et sélection des actualités intéressantes
- [x] Filtre secteur bancaire
- [ ] Profil banque complet (LCB-FT, DSP2, DORA, ACPR)
- [ ] Profils d'organisation : filtre personnalisable pour d'autres secteurs
- [x] Stockage des articles et des incidents
- [ ] Affichage des résumés IA dans le dashboard
- [x] Dashboard temps réel : fil d'actualité, filtres et recherche
- [ ] Notifications Telegram
- [x] Analyse des tendances et fiches explicatives
- [x] Exécution planifiée (collecte automatique à intervalle régulier)
- [ ] Déploiement 24 h/24 sur le serveur auto-hébergé

---

## Identité visuelle

| Fichier | Usage |
|---|---|
| [`assets/logo.png`](assets/logo.png) | Logo complet sur fond transparent (README, en-tête du dashboard) |
| [`assets/logo-dark.png`](assets/logo-dark.png) | Variante à texte clair pour les fonds sombres |
| [`assets/icon.png`](assets/icon.png) | Symbole seul, 512 × 512 px (icône du dashboard) |
| [`assets/favicon.svg`](assets/favicon.svg) | Symbole simplifié (3 relais, traits épais) sur fond blanc arrondi, pour l'onglet du navigateur |
| [`assets/favicon.ico`](assets/favicon.ico), [`favicon-32.png`](assets/favicon-32.png), [`apple-touch-icon.png`](assets/apple-touch-icon.png) | Exports du favicon (16/32/48 px, 32 px, 180 px) |
| [`assets/avatar.png`](assets/avatar.png) | Photo de profil du bot et du canal Telegram |

Le symbole représente un réseau de diffusion : l'actualité part d'une source centrale et rayonne vers ses lecteurs.

---

## Avertissement

Les résumés et les fiches explicatives sont générés automatiquement et peuvent contenir des imprécisions. Ils ne constituent **pas un conseil juridique** : reportez-vous toujours à l'article source.
