"""Configuration for the grievances study, voice-only, FRENCH version.

ONE interview: the LSE grievances instrument, asking what people think has gone
wrong in the country, who they hold responsible and what they think would change
it. Delivered voice-only by an ElevenLabs agent with Claude behind it.

Derived from the Resolution Foundation / LSE "Cross-section of workers" platform.
See tag base-resolution for the fork point, and git history for the AI-at-work
instrument, the pre-interview question page and the firms and corporate waves.

This is the French adaptation of the US build (v0.2-grievances-us). Everything a
participant sees is in French, and the demographics and political questions are
rewritten for France rather than translated word for word:
  - Location is the departement only (101, overseas included), not a ZIP code
    and a state: no postal code is collected, to keep location coarse.
  - Education uses the French diploma ladder (CAP/BEP, baccalaureat, bac+2...).
  - Household income is asked as MONTHLY NET income in euros, which is how
    French households think about it; the US build asked annual pre-tax income.
    Not directly comparable across the two samples.
  - Vote recall is the first round of the 2022 presidential election, plus the
    first round of the snap 2024 legislative elections (30 June 2024). The US
    "2026 midterms" block is gone: there is no French equivalent in the field
    window. It is replaced by a turnout INTENTION question for the 2027
    presidential election (first round 18 April 2027, second round 2 May 2027).
  - Party identification becomes "which party do you feel closest to", the
    usual French formulation, with the French parties listed left to right.

Stored values are now French labels, and keys that named the US have been renamed
(in_us -> in_france, zip_code dropped, state -> departement, vote_2024 ->
vote_2022, born_us -> born_france). Anything downstream that reads the saved
JSON, or the smoke test, needs the new names.

Differences from the parent project that matter here:
  - No pre-interview questions. The interview opens cold, so WAVE["mcq"] is empty
    and CAPTURED_VARS renders as "(aucune donnee recueillie)" (French, because
    the agent's prompt is French).
  - French participants only.
  - Vote recall and election-intention questions are political-opinion data, so
    they are optional.

IMPORTANT: the instrument that ACTUALLY RUNS is the copy pasted into the
ElevenLabs dashboard. prompt_grievances_live_v0.1.md is this repo's record of it
and is NOT read at runtime, so the two can drift. The interviewer model,
temperature and first message live in the dashboard too and are likewise not
version controlled here. For this build the dashboard agent must be set to
French (prompt, first message, language and a voice that speaks French well).
"""

import random
import re
import unicodedata

# --- Demographics (asked AFTER the interview) ------------------------------
# French wording. Everything is asked after the interview: there is no
# pre-interview page, so nothing here is available to the agent and nothing
# here can prime what the respondent says.
# Prolific's demographic export also supplies age, sex, country of birth and
# country of residence by PROLIFIC_PID; the overlap below is kept only because
# the Conversations-at-Scale battery asks these directly.

DEMOG_YEARS = [str(y) for y in range(2008, 1929, -1)]

DEMOG_GENDER = ["Femme", "Homme", "Autre"]

# What every optional question offers as an opt-out.
PREFER_NOT = "Je préfère ne pas répondre"

# Metropolitan and overseas departements with their official codes. The code is
# stored alongside the name for merging, as with COUNTRY_CODES below. Corsica is
# 2A and 2B, so codes are strings. The label shown is "Name (code)".
_DEPARTEMENTS = [
    ("Ain", "01"), ("Aisne", "02"), ("Allier", "03"),
    ("Alpes-de-Haute-Provence", "04"), ("Hautes-Alpes", "05"),
    ("Alpes-Maritimes", "06"), ("Ardèche", "07"), ("Ardennes", "08"),
    ("Ariège", "09"), ("Aube", "10"), ("Aude", "11"), ("Aveyron", "12"),
    ("Bouches-du-Rhône", "13"), ("Calvados", "14"), ("Cantal", "15"),
    ("Charente", "16"), ("Charente-Maritime", "17"), ("Cher", "18"),
    ("Corrèze", "19"), ("Corse-du-Sud", "2A"), ("Haute-Corse", "2B"),
    ("Côte-d'Or", "21"), ("Côtes-d'Armor", "22"), ("Creuse", "23"),
    ("Dordogne", "24"), ("Doubs", "25"), ("Drôme", "26"), ("Eure", "27"),
    ("Eure-et-Loir", "28"), ("Finistère", "29"), ("Gard", "30"),
    ("Haute-Garonne", "31"), ("Gers", "32"), ("Gironde", "33"),
    ("Hérault", "34"), ("Ille-et-Vilaine", "35"), ("Indre", "36"),
    ("Indre-et-Loire", "37"), ("Isère", "38"), ("Jura", "39"),
    ("Landes", "40"), ("Loir-et-Cher", "41"), ("Loire", "42"),
    ("Haute-Loire", "43"), ("Loire-Atlantique", "44"), ("Loiret", "45"),
    ("Lot", "46"), ("Lot-et-Garonne", "47"), ("Lozère", "48"),
    ("Maine-et-Loire", "49"), ("Manche", "50"), ("Marne", "51"),
    ("Haute-Marne", "52"), ("Mayenne", "53"), ("Meurthe-et-Moselle", "54"),
    ("Meuse", "55"), ("Morbihan", "56"), ("Moselle", "57"), ("Nièvre", "58"),
    ("Nord", "59"), ("Oise", "60"), ("Orne", "61"), ("Pas-de-Calais", "62"),
    ("Puy-de-Dôme", "63"), ("Pyrénées-Atlantiques", "64"),
    ("Hautes-Pyrénées", "65"), ("Pyrénées-Orientales", "66"),
    ("Bas-Rhin", "67"), ("Haut-Rhin", "68"), ("Rhône", "69"),
    ("Haute-Saône", "70"), ("Saône-et-Loire", "71"), ("Sarthe", "72"),
    ("Savoie", "73"), ("Haute-Savoie", "74"), ("Paris", "75"),
    ("Seine-Maritime", "76"), ("Seine-et-Marne", "77"), ("Yvelines", "78"),
    ("Deux-Sèvres", "79"), ("Somme", "80"), ("Tarn", "81"),
    ("Tarn-et-Garonne", "82"), ("Var", "83"), ("Vaucluse", "84"),
    ("Vendée", "85"), ("Vienne", "86"), ("Haute-Vienne", "87"),
    ("Vosges", "88"), ("Yonne", "89"), ("Territoire de Belfort", "90"),
    ("Essonne", "91"), ("Hauts-de-Seine", "92"), ("Seine-Saint-Denis", "93"),
    ("Val-de-Marne", "94"), ("Val-d'Oise", "95"),
    ("Guadeloupe", "971"), ("Martinique", "972"), ("Guyane", "973"),
    ("La Réunion", "974"), ("Mayotte", "976"),
]

# The other overseas collectivities share one option and no code, as the US
# territories did: they are not departements.
DEPARTEMENT_OTHER = ("Autre collectivité d'outre-mer (Polynésie française, "
                     "Nouvelle-Calédonie, Saint-Pierre-et-Miquelon, etc.)")

DEPARTEMENT_CODES = {f"{name} ({code})": code for name, code in _DEPARTEMENTS}
DEPARTEMENT_CODES[DEPARTEMENT_OTHER] = ""

DEPARTEMENTS = list(DEPARTEMENT_CODES)


def departement_code(label: str) -> str:
    """Official code for a selected departement, or "" for the overseas
    collectivities option."""
    return DEPARTEMENT_CODES.get(label, "")


# --- Vote recall, 2022 presidential election, first round -------------------
# Reference election: the first round of the French presidential election of
# 10 April 2022. The next is on 18 April 2027 (second round 2 May); if fielding
# runs past it, this question needs updating.
#
# First round rather than second: the second round offered two candidates, and
# the first round is where the spread of opinion shows. Twelve candidates ran
# and all twelve are listed, so there is no "another candidate" catch-all.
#
# Listed here in descending first-round vote, but the candidates are shown in an
# order randomised per respondent (vote_order below), so that no candidate gets
# the primacy effect. The order shown is saved with the answer, as
# vote_2022_order.
#
# SPECIAL CATEGORY DATA: vote choice is a political opinion under Article 9 of
# the GDPR (UK and EU), which binds LSE as controller wherever the respondent
# lives. Hence the explicit opt-out below, and the question must stay optional
# in app.py. Do not add it to the required list.
DEMOG_VOTE = [
    "Emmanuel Macron (La République en Marche)",
    "Marine Le Pen (Rassemblement national)",
    "Jean-Luc Mélenchon (La France insoumise)",
    "Éric Zemmour (Reconquête)",
    "Valérie Pécresse (Les Républicains)",
    "Yannick Jadot (Europe Écologie Les Verts)",
    "Jean Lassalle (Résistons !)",
    "Fabien Roussel (Parti communiste français)",
    "Nicolas Dupont-Aignan (Debout la France)",
    "Anne Hidalgo (Parti socialiste)",
    "Philippe Poutou (Nouveau Parti anticapitaliste)",
    "Nathalie Arthaud (Lutte ouvrière)",
    "J'ai voté blanc ou nul",
    "Je n'ai pas voté",
    "Je n'étais pas en droit de voter",
    "Je ne m'en souviens pas",
    PREFER_NOT,
]

# Answers that record something other than a candidate choice. Kept as a set so
# analysis can separate abstention and refusal from a vote without string
# matching on display labels.
DEMOG_VOTE_NON_ANSWERS = {"J'ai voté blanc ou nul", "Je n'ai pas voté",
                          "Je n'étais pas en droit de voter",
                          "Je ne m'en souviens pas", PREFER_NOT}

# Options that always stay at the bottom of the ballot, in their listed order.
DEMOG_VOTE_FIXED_TAIL = set(DEMOG_VOTE_NON_ANSWERS)


def _ballot_order(options: list, fixed_tail: set, seed: str) -> list:
    """options in the order one respondent sees them: everything outside
    fixed_tail shuffled, the tail last in its listed order. Deterministic in
    seed, so the order holds across Streamlit reruns."""
    named = [o for o in options if o not in fixed_tail]
    tail = [o for o in options if o in fixed_tail]
    random.Random(seed).shuffle(named)
    return named + tail


def vote_order(seed: str) -> list:
    """DEMOG_VOTE in the order one respondent sees it: candidates shuffled,
    non-answers last. Deterministic in seed, so the order holds across
    Streamlit reruns and can be recomputed from the session id; the
    vote_2022_order saved with the answer remains the record. Lives here rather
    than in app.py so the smoke test can exercise it."""
    return _ballot_order(DEMOG_VOTE, DEMOG_VOTE_FIXED_TAIL, seed)


# --- Vote recall, 2024 legislative elections, first round -------------------
# The snap legislative elections of 30 June 2024 (second round 7 July), the most
# recent national vote for the Assemblee nationale. Asked by political bloc, not
# by candidate: the ballot is local, and candidates differ by circonscription.
# Blocs follow the labels in use at the time. Known gap, left to the analysis:
# local candidates outside any bloc (divers) fall under "Another list".
#
# SPECIAL CATEGORY DATA, like DEMOG_VOTE: optional in app.py, explicit opt-out.
LEG_NFP = "Nouveau Front populaire"
LEG_ENSEMBLE = "Ensemble pour la République"
LEG_LR = "Les Républicains et divers droite"
LEG_RN = "Rassemblement national et ses alliés"
LEG_RECONQUETE = "Reconquête"
LEG_OTHER = "Une autre liste ou un autre candidat"
DEMOG_LEGISLATIVE = [
    LEG_NFP, LEG_ENSEMBLE, LEG_LR, LEG_RN, LEG_RECONQUETE, LEG_OTHER,
    "J'ai voté blanc ou nul", "Je n'ai pas voté",
    "Je n'étais pas en droit de voter", "Je ne m'en souviens pas", PREFER_NOT,
]
DEMOG_LEGISLATIVE_FIXED_TAIL = {LEG_OTHER} | DEMOG_VOTE_NON_ANSWERS


def legislative_order(seed: str) -> list:
    """DEMOG_LEGISLATIVE for one respondent: the five blocs shuffled (a
    different shuffle from vote_order), then the catch-all and non-answers."""
    return _ballot_order(DEMOG_LEGISLATIVE, DEMOG_LEGISLATIVE_FIXED_TAIL,
                         "legislative" + seed)


# --- 2027 presidential election: turnout intention --------------------------
# Replaces the US midterm block. First round 18 April 2027, second round 2 May.
# There is no pre/post phase logic: the question is an intention for an election
# that is months away throughout fielding. Asked AFTER the interview, so it
# cannot steer the conversation towards the election. Optional (Article 9).
TURNOUT_2027 = [
    "Oui, certainement",
    "Oui, probablement",
    "Non, probablement pas",
    "Non, certainement pas",
    "Je ne sais pas encore",
    "Je ne pourrai pas voter (non inscrit ou pas en droit de voter)",
    PREFER_NOT,
]


# --- Education --------------------------------------------------------------
# French diploma ladder, close to the INSEE categories, plus "Autre" for
# qualifications gained abroad.
DEMOG_EDUCATION = [
    "Aucun diplôme",
    "Certificat d'études ou brevet des collèges",
    "CAP, BEP ou équivalent",
    "Baccalauréat (général, technologique ou professionnel)",
    "Bac +2 (BTS, DUT, DEUG, etc.)",
    "Bac +3 ou +4 (licence, BUT, maîtrise, etc.)",
    "Bac +5 (master, diplôme d'ingénieur, école de commerce, etc.)",
    "Doctorat",
    "Autre (par exemple un diplôme obtenu à l'étranger)",
]

DEMOG_MARITAL = [
    "Célibataire",
    "Marié(e)",
    "Pacsé(e)",
    "En couple, vivant ensemble sans être marié(e) ni pacsé(e)",
    "Séparé(e)",
    "Divorcé(e)",
    "Veuf ou veuve",
]

DEMOG_CHILDREN = ["0", "1", "2", "3", "4", "5 ou plus"]

# Monthly NET household income, in euros. The US build asked annual pre-tax
# income; monthly net is the figure French households actually know. Bands are
# spread around the national median household income (roughly 2 500 euros a
# month, net). Optional, no explicit opt-out label beyond "Je ne sais pas".
DEMOG_INCOME = [
    "Moins de 1 200 €",
    "De 1 200 € à 1 799 €",
    "De 1 800 € à 2 599 €",
    "De 2 600 € à 3 499 €",
    "De 3 500 € à 4 999 €",
    "De 5 000 € à 7 499 €",
    "7 500 € ou plus",
    "Je ne sais pas",
]

# --- Countries --------------------------------------------------------------
# (French name, ISO 3166-1 alpha-2 code). Codes are stored alongside the name in
# the saved record so country fields can be merged with external datasets
# without string matching on names.
# NO FLAG EMOJI: they are regional indicator pairs, and Windows fonts render
# those as the two letters rather than a flag, which most desktop participants
# would read as a bug.
# NOTE: the United Kingdom is GB, not UK. UK is not an ISO country code.
FRANCE = "France"

_COUNTRY_CODES_UNSORTED = {
    "Afghanistan": "AF", "Afrique du Sud": "ZA", "Albanie": "AL",
    "Algérie": "DZ", "Allemagne": "DE", "Andorre": "AD", "Angola": "AO",
    "Antigua-et-Barbuda": "AG", "Arabie saoudite": "SA", "Argentine": "AR",
    "Arménie": "AM", "Australie": "AU", "Autriche": "AT",
    "Azerbaïdjan": "AZ", "Bahamas": "BS", "Bahreïn": "BH",
    "Bangladesh": "BD", "Barbade": "BB", "Belgique": "BE", "Belize": "BZ",
    "Bénin": "BJ", "Bhoutan": "BT", "Biélorussie": "BY",
    "Birmanie (Myanmar)": "MM", "Bolivie": "BO", "Bosnie-Herzégovine": "BA",
    "Botswana": "BW", "Brésil": "BR", "Brunei": "BN", "Bulgarie": "BG",
    "Burkina Faso": "BF", "Burundi": "BI", "Cambodge": "KH",
    "Cameroun": "CM", "Canada": "CA", "Cap-Vert": "CV", "Chili": "CL",
    "Chine": "CN", "Chypre": "CY", "Colombie": "CO", "Comores": "KM",
    "Congo (République du)": "CG",
    "Congo (République démocratique du)": "CD", "Corée du Nord": "KP",
    "Corée du Sud": "KR", "Costa Rica": "CR", "Côte d'Ivoire": "CI",
    "Croatie": "HR", "Cuba": "CU", "Danemark": "DK", "Djibouti": "DJ",
    "Dominique": "DM", "Égypte": "EG", "Émirats arabes unis": "AE",
    "Équateur": "EC", "Érythrée": "ER", "Espagne": "ES", "Estonie": "EE",
    "Eswatini": "SZ", "États-Unis": "US", "Éthiopie": "ET", "Fidji": "FJ",
    "Finlande": "FI", "France": "FR", "Gabon": "GA", "Gambie": "GM",
    "Géorgie": "GE", "Ghana": "GH", "Grèce": "GR", "Grenade": "GD",
    "Guatemala": "GT", "Guinée": "GN", "Guinée-Bissau": "GW",
    "Guinée équatoriale": "GQ", "Guyana": "GY", "Haïti": "HT",
    "Honduras": "HN", "Hong Kong": "HK", "Hongrie": "HU",
    "Îles Marshall": "MH", "Îles Salomon": "SB", "Inde": "IN",
    "Indonésie": "ID", "Irak": "IQ", "Iran": "IR", "Irlande": "IE",
    "Islande": "IS", "Israël": "IL", "Italie": "IT", "Jamaïque": "JM",
    "Japon": "JP", "Jordanie": "JO", "Kazakhstan": "KZ", "Kenya": "KE",
    "Kirghizistan": "KG", "Kiribati": "KI", "Kosovo": "", "Koweït": "KW",
    "Laos": "LA", "Lesotho": "LS", "Lettonie": "LV", "Liban": "LB",
    "Liberia": "LR", "Libye": "LY", "Liechtenstein": "LI", "Lituanie": "LT",
    "Luxembourg": "LU", "Macao": "MO", "Macédoine du Nord": "MK",
    "Madagascar": "MG", "Malaisie": "MY", "Malawi": "MW", "Maldives": "MV",
    "Mali": "ML", "Malte": "MT", "Maroc": "MA", "Maurice": "MU",
    "Mauritanie": "MR", "Mexique": "MX", "Micronésie": "FM",
    "Moldavie": "MD", "Monaco": "MC", "Mongolie": "MN", "Monténégro": "ME",
    "Mozambique": "MZ", "Namibie": "NA", "Nauru": "NR", "Népal": "NP",
    "Nicaragua": "NI", "Niger": "NE", "Nigeria": "NG", "Norvège": "NO",
    "Nouvelle-Zélande": "NZ", "Oman": "OM", "Ouganda": "UG",
    "Ouzbékistan": "UZ", "Pakistan": "PK", "Palaos": "PW", "Palestine": "PS",
    "Panama": "PA", "Papouasie-Nouvelle-Guinée": "PG", "Paraguay": "PY",
    "Pays-Bas": "NL", "Pérou": "PE", "Philippines": "PH", "Pologne": "PL",
    "Portugal": "PT", "Qatar": "QA", "République centrafricaine": "CF",
    "République dominicaine": "DO", "République tchèque": "CZ",
    "Roumanie": "RO", "Royaume-Uni": "GB", "Russie": "RU", "Rwanda": "RW",
    "Saint-Christophe-et-Niévès": "KN", "Sainte-Lucie": "LC",
    "Saint-Marin": "SM", "Saint-Vincent-et-les-Grenadines": "VC",
    "Salvador": "SV", "Samoa": "WS", "Sao Tomé-et-Principe": "ST",
    "Sénégal": "SN", "Serbie": "RS", "Seychelles": "SC",
    "Sierra Leone": "SL", "Singapour": "SG", "Slovaquie": "SK",
    "Slovénie": "SI", "Somalie": "SO", "Soudan": "SD",
    "Soudan du Sud": "SS", "Sri Lanka": "LK", "Suède": "SE", "Suisse": "CH",
    "Suriname": "SR", "Syrie": "SY", "Tadjikistan": "TJ", "Taïwan": "TW",
    "Tanzanie": "TZ", "Tchad": "TD", "Thaïlande": "TH",
    "Timor oriental": "TL", "Togo": "TG", "Tonga": "TO",
    "Trinité-et-Tobago": "TT", "Tunisie": "TN", "Turkménistan": "TM",
    "Turquie": "TR", "Tuvalu": "TV", "Ukraine": "UA", "Uruguay": "UY",
    "Vanuatu": "VU", "Vatican": "VA", "Venezuela": "VE", "Viêt Nam": "VN",
    "Yémen": "YE", "Zambie": "ZM", "Zimbabwe": "ZW",
}


def _sort_key(name: str) -> str:
    """French alphabetical order, ignoring accents ("Égypte" sorts under E)."""
    return (unicodedata.normalize("NFD", name)
            .encode("ascii", "ignore").decode().lower())


# France first (most respondents are born and live there, and the lists are long),
# then the rest in alphabetical order, then "Autre".
COUNTRY_CODES = {FRANCE: "FR"}
COUNTRY_CODES.update({n: _COUNTRY_CODES_UNSORTED[n]
                      for n in sorted(_COUNTRY_CODES_UNSORTED, key=_sort_key)
                      if n != FRANCE})
COUNTRY_CODES["Autre"] = ""

# Display and stored value are both the plain name.
COUNTRIES = list(COUNTRY_CODES)


def country_code(name: str) -> str:
    """ISO alpha-2 for a selected country name, or "" for Kosovo and Autre."""
    return COUNTRY_CODES.get(name, "")


# --- Election-season attitudes (asked after the interview) ------------------
# Five short items, worded after the French election studies (ENEF, CEVIPOF's
# Baromètre de la confiance politique). Economy and interest come BEFORE the vote
# questions so that stating a vote cannot colour the economic judgement. Party
# closeness, trust in the count and expected difference come AFTER them.
# Political opinions (Article 9): all optional, all with an opt-out.
# CAUTION: the economy and interest items are French renderings of wording that
# the UK and US apps ask in English, so they support comparison across samples
# only roughly: scale labels do not translate one for one.
ATT_ECONOMY_Q = ("En pensant à l'économie du pays dans son ensemble, diriez-vous "
                 "qu'au cours de l'année écoulée elle s'est améliorée, est "
                 "restée à peu près la même, ou s'est dégradée ?")
ATT_ECONOMY = ["Nettement améliorée", "Plutôt améliorée",
               "Restée à peu près la même", "Plutôt dégradée",
               "Nettement dégradée", PREFER_NOT]

ATT_INTEREST_Q = "Dans quelle mesure vous intéressez-vous à la politique ?"
ATT_INTEREST = ["Beaucoup", "Assez", "Peu", "Pas du tout", PREFER_NOT]

# The usual French formulation is closeness to a party, not identification with
# one. Listed left to right, as the French election studies do; unlike the
# ballots above this list is NOT randomised.
ATT_PARTY_ID_Q = ("De quel parti vous sentez-vous le plus proche, ou le moins "
                  "éloigné ?")
ATT_PARTY_ID = ["Lutte ouvrière",
                "Nouveau Parti Anticapitaliste",
                "La France insoumise",
                "Parti Communiste Français",
                "Parti Socialiste",
                "Les Écologistes",
                "Renaissance",
                "MoDem",
                "Horizons",
                "Les Républicains",
                "Rassemblement National",
                "Reconquête",
                "Un autre parti",
                "Aucun parti",
                PREFER_NOT]


# Ties the election to the interview's own content without the agent ever
# raising it: asked only here, after the call.
ATT_DIFFERENCE_Q = ("Selon vous, dans quelle mesure les résultats de l'élection "
                    "présidentielle de 2027 changeront-ils les problèmes que "
                    "vous avez évoqués pendant l'entretien ?")
ATT_DIFFERENCE = ["Beaucoup", "Un peu", "Très peu", "Pas du tout", PREFER_NOT]

# --- The wave -------------------------------------------------------------
# Kept as a dict rather than flat constants so live_voice.py needs no changes.
WAVE = {
    "label": "Grievances and politics (France)",
    # Consumed by live_voice._dynamic_variables as {{PARTNER}} / {{INSTRUMENT}}.
    # No partner is named to respondents. These two reach the agent, whose
    # prompt is French, so they are French.
    "partner": None,
    "partner_short": "l'équipe de recherche",
    "prompt_version": "grievances_live_fr v0.1",
    # Deliberately empty: this study has no pre-interview questions, so the
    # agent receives "(aucune donnée recueillie)" for CAPTURED_VARS. Kept as a
    # key so live_voice and render_captured_vars need no special-casing.
    "mcq": [],
    "page_title": "La politique et le pays",
    "banner": ("Un entretien de recherche pour une étude de la LSE sur la "
               "façon dont les gens voient la politique et sur ce qui, selon "
               "eux, ne va pas en France. Il n'y a ni bonnes ni mauvaises "
               "réponses. Merci d'éviter de nommer d'autres personnes."),
}


def render_captured_vars(wave: dict, mcq: dict) -> str:
    """Renders as "- (aucune donnée recueillie)" for this study, which has no
    pre-interview page. The variable is still sent: ElevenLabs fails a
    conversation outright if the dashboard prompt references a variable that was
    not supplied. French, because the agent's prompt is French."""
    lines = []
    for key, label, _opts, _kind in (wave.get("mcq") or []):
        val = mcq.get(key)
        if isinstance(val, list):
            val = ", ".join(val) if val else "aucun"
        if val:
            lines.append(f"- {label} : {val}")
    return "\n".join(lines) if lines else "- (aucune donnée recueillie)"