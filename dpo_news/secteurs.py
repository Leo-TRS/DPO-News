"""Secteur d'activité d'une organisation, d'après son nom ou l'étiquette de ransomware.live."""
import re
import unicodedata

RANSOMWARE = {
    "Financial Services": "Finance et assurance", "Healthcare": "Santé", "Government & Defense": "Secteur public",
    "Education": "Éducation et recherche", "Technology": "Technologie et télécoms", "Manufacturing": "Industrie et énergie",
    "Energy & Utilities": "Industrie et énergie", "Professional Services": "Services", "Retail & E-Commerce": "Commerce",
    "Transportation": "Transport et automobile", "Hospitality": "Tourisme et restauration",
    "Agriculture and Food Production": "Agroalimentaire",
}

# Mots du nom qui suffisent à conclure. Premier motif trouvé, premier retenu.
MOTIFS = [(s, re.compile(m)) for s, m in [
    ("Services", r"^mistertemp"),
    ("Associations et sport", r"federation (francaise|sportive)|syndicat|\bscouts?\b|eclaireu|secours (islamique|populaire|catholique)|restos du coeur|banque alimentaire|protection civile|olympique (de|lyonnais)|association (?!des maires)|diocese|\bugsel\b|\bufolep\b|sport scolaire|tdah france"),
    ("Santé", r"hopital|hospitalier|\bchu\b|\bchr\b|clinique|\bsante\b|medica|medecin|imagerie|laboratoire|pharma|ophtalmo|\bmsp\b|optic|opticien|cardiologie|\bcancer\b|veto|vaccin|\binovie\b|docteur"),
    ("Finance et assurance", r"\bbanques?\b|\bbank\b|mutuelle|assurance|credit |courtage|bourse|financement"),
    ("Éducation et recherche", r"universit|academie|\becole\b|\blycees?\b|\bcollege\b|education|alumni|polytechnique|\bens\b|\bensa|\biae\b|sciences po|enseignement|\bcrous\b|\bcnrs\b|\binria\b|\bcnam\b(?=.*metier)|institut (de recherche|superieur)|parcoursup|educonnect|formation"),
    ("Secteur public", r"^(commune|mairie|ville|departement|region|metropole|ministere|direction (generale|de la)|agences? (nationale|regionale|du|de services)|office (francais|public|de tourisme)|prefecture|chambres? d)|\bmairie\b|metropole|caisse (d.?allocations|des depots)|\bccas\b|communal|police|armee|gendarmerie|incendie|commission europeenne|conseil de l.?europe|service (public|civique)|\bmdph\b|finances publiques|collectivite|fonction publique|association des maires|centre national de"),
    ("Transport et automobile", r"\bauto|automobile|transport|\bcolis\b|\bvelo\b|cycle|pneus|peugeot|volkswagen|suzuki|\bsncf\b|chronopost"),
    ("Immobilier et logement", r"immo|habitat|locati|century 21|\borpi\b|laforet|logement"),
    ("Tourisme et restauration", r"hotel|camping|vacances|\bgites?\b|voyage|restaurant|sushi|pizza|\bcasino\b|\bresort\b|tourisme"),
    ("Médias et culture", r"musee|theatre|philharmonie|bibliotheque|mediatheque|\bpresse\b|journal|revue|monuments|festival"),
    ("Technologie et télécoms", r"telecom|\bmobile\b|hosting|\bcloud\b|software|logiciel|numerique|\bheberg"),
    ("Commerce", r"boutique|\bstore\b|\bshop\b|magasin|armurerie|parashop|outil"),
]]

# Marques connues dont le nom ne dit rien du secteur.
MARQUES = {
    "Commerce": """afflelou alltricks allobebe asos atol auchan auchanoptique auvieuxcampeur aquastore aquatechnique arntreal arsenevalentin
        babyvista bebe9 bazardumanga beautysuccess birkenstock blackstore bonsoirs boulanger bricodepot bureauvallee carrefour cartier cdiscount
        cdjapan celinni clarins cooperativeu cotrallab coucousuzette craftok cuisinella cultura cybertek darjeeling darty decathlon decoclim dedoles
        delcampe dior easycash easypara eleclerc electrodepot emma etoffe euroguitar florajet folliot gedimat gosport gotronic graindemalice
        guydemarle haix heelys ikea intermarche intersport itelis jeujouet jimmyfairly kiabi kingjouet kubii krys latexbio ldlc leclerc
        lepetitvapoteur leroymerlin leslipfrancais linvosges louisvuitton luminairefr madeinbebe madeindesign madecostore magasinsu
        mango manomano montbell moulinroty murano murfy myvariations mypiscine naturabuy natureetdecouvertes norauto nuxe ohmycream otterbox
        pandora patagonia picard poltronesofa quadlock rituals rolex rueducommerce schmidt screwfix serverpartdeals simoneperele snipes
        snowleader sonvideocom speedo sport2000 starsmusic storepascher systemeu tailleurauto thule topachat tsumeart ultrapremiumdirect
        underarmour vestiairecollective verychic westfieldclub youvape allegromusique crosscall couponnetwork ledger trezor largo airsoftentrepot batteriedeportable
        cuisineaddict lafabriqueafilets lahalledusommeil lecyclo passagedudesir printerpix ceramdecor grandfroid lacompagniedessens
        bouteillesetbocaux espaceproduitsbio ioburo""",
    "Finance et assurance": """aesio ag2r ag2rlamondiale alan almerys almerysviamedis apivia bred boursedirect delubac entoria floa generali
        gnosispay goodvest harvest interiale lanef leocare lendahand linxo lmde lovys macif maifbpce malakoffhumanis meilleurtaux
        mgel nalo paymium paypal protexiafrance qonto revolut sofinco sollyazar solimut spiko sumeria sumsub tudigo utwin vivinter waltio
        changevivienne camieg paytrip""",
    "Santé": """alaxione atida biopathlaboratoires cegedim cerballiance cettefamille doctolib lasantenet lencephaleonline medoucine mediboard orkyn
        pointvision qare sosoxygene softwaymedical syadem vitalaire weda ymed aides admr westpharmaceutical""",
    "Secteur public": """anssi ants francetravail francetitreants insee urssaf dinum justicefr pajemploi bloctel domifa assuranceretraite
        reservecivique resana grist cnam caissedesdepots icad agenceduservicecivique devesset laclusaz lessaisies
        saintagreve saintbauzile saintbarthelemydevals saintandreenvivarais saintlaurentlesbains girondenumerique decoset europa fulli
        europacommissioneuropeenne larochelle grandparisgrandest entrebievreetrhone""",
    "Technologie et télécoms": """1password akkodis alinto alwaysdata altitudeinfra atos bleu brandshelter brevo contabo coriolis cyberhaven dailymotion
        discord eurofiber flickr fortigate framework free google infomaniak instagram kodekloud luanti lws msi nocodb notion opquast oraclecloud
        orange ouiheberg plex primotexto redbysfr remarkable scalingo septeo sfr solutions30 steam substack syma telecoop todoist trmnl w3c
        snexi jvs agiris alumnforce maccomptafr legalstart scribd corsegsm hey tactis maileva itchio innovorder resamania""",
    "Transport et automobile": """airfrance alpine autosur avatacar bymycar chargemap colisprive distinxion eurail fulli hertz indigo interrail
        michelin mondialrelay naolib laposte relaiscolis tisseo trenitalia zephir coderousseau ornikar lepermislibre delko cts tpg movida
        alphatango livetrail carvivo mingat securitest digitalchargingsolutions francecasse""",
    "Tourisme et restauration": """appartcity belambra bestwestern booking buffalogrill clubmed disneyland eklo homair huttopia hippopotamus kfc
        lafrancedunordausudmaeva maeva mcdonaldsfrance mileade ninkasi nemea otacos pierreetvacancescenterparcs quick samboat frichti
        cotesushi frerestoque hesperide atoutfrance delicity seazon julesverne greengo""",
    "Industrie et énergie": """edfdpih effy enercoop eni engie suez totalenergies soulet zurfluhfeller lisi trescal rese garanka proxiserve kpark
        reparstores eaucoeurdessonne """,
    "Médias et culture": """acrimed alternativeseconomiques artevod backloggd burdastyle charliehebdo cieletespace crunchyroll indiegala larevuedessinee
        lepoint lesjours lhumanite molotov nativeinstruments playbacpresse pourlascience reporterre socialter soundcloud ticketmaster vivaticket
        wakanim ankama eveonline cloudimperiumgames panoramabanques palaisdelaportedoree leschampslibres 9gag y8 commissiondelacartedidentitedesjournalistes""",
    "Associations et sport": """cfdt forceouvriere lalicra lafranceinsoumise particommunistefrancais ffcketsportsdepagaie rassemblementnational ordredemalte basicfit
        keepcool onairfitness swedishfit climbup fitnessboutique agirpourlenvironnement alliancepolicenationale uniscite monclub""",
    "Services": """adecco actislocation deloitte hellowork ipsos loxam plurelya smartbox technicontact axeoservices groupe5asec""",
    "Éducation et recherche": """agroparistech espci penninghen skolae lecnam pronote""",
    "Agroalimentaire": """nestle kaviari pierreherme maisonthiriet croqvacances laquiberonnaise""",
    "Immobilier et logement": """capifrance espacesatypiques valorissimo lamaisondestravaux partnerimmo""",
}
_MARQUES = {nom: secteur for secteur, noms in MARQUES.items() for nom in noms.lower().split()}


def ascii_(texte):
    return unicodedata.normalize("NFKD", texte.replace("’", "'").replace("œ", "oe")).encode("ascii", "ignore").decode()


def sans_accents(texte):
    return ascii_(texte.lower())


def simplifier(nom):
    return re.sub(r"[^a-z0-9]", "", sans_accents(nom))


def secteur(nom):
    """Secteur probable, ou '' : mieux vaut « non déterminé » qu'une étiquette au hasard."""
    if connu := _MARQUES.get(simplifier(nom)):
        return connu
    texte = sans_accents(nom)
    return next((s for s, motif in MOTIFS if motif.search(texte)), "")
