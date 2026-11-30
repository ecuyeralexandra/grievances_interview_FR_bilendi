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

import os
import random
import re
import unicodedata
from datetime import datetime

# app.py refuses to start when this does not match the version it expects, so a
# config.py and an app.py from different deliveries fail with a clear message
# instead of misbehaving (wrong quotas, a panel that cannot read).
CONFIG_VERSION = "2026-11-30-two-quotas"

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


# --- Screening, applied to the PROFILE answers before the interview ---------
# Each rule is (reason_code, test). test receives the profile dict (the keys
# asked on the pre-interview page: year_of_birth, gender, in_france,
# departement, country_of_residence, education, marital_status, children,
# country_of_birth, born_france) and returns True when the participant should be
# SCREENED OUT. The first rule that matches wins; its code is saved with the
# record and the participant is sent to the panel's "screen out" link.
#
# EMPTY ON PURPOSE: no one is screened out until the criteria are decided. Add
# rules here, for example:
#   ("not_in_france", lambda p: p.get("in_france") == "Non"),
#   ("under_age",     lambda p: int(p["year_of_birth"]) > 2008),
# Quotas (age, sex, region) are normally managed by the panel, not here.
SCREEN_OUT_RULES = [
]


def screen_out_reason(profile: dict):
    """The reason code of the first matching screening rule, or None."""
    for code, test in SCREEN_OUT_RULES:
        try:
            if test(profile):
                return code
        except Exception:
            continue          # a rule that cannot be evaluated never screens out
    return None


# Monthly NET household income, in euros, in seven bands (what households actually
# know). The panel (Bilendi) wants three ANNUAL groups for its quota: Low under
# 21 000 euros a year, Medium 21 000 to 39 000, High over 39 000, i.e. 1 750 and
# 3 250 euros a month. The bands below have those two limits as band edges, so
# every answer falls cleanly in one group (INCOME_GROUP_OF_ANSWER). The earlier
# limits at 1 800 and 3 500 euros would have split two bands between groups.
# Annual = 12 x monthly: a 13th month or bonuses are not counted. "Net" and
# "household" are our reading of the panel's "per year": to be confirmed.
# Optional-looking but required on the profile page (it is a quota variable).
DEMOG_INCOME = [
    "Moins de 1 200 €",
    "De 1 200 € à 1 749 €",
    "De 1 750 € à 2 599 €",
    "De 2 600 € à 3 249 €",
    "De 3 250 € à 4 999 €",
    "De 5 000 € à 7 499 €",
    "7 500 € ou plus",
    "Je ne sais pas",
]
INCOME_LOW = "Bas (moins de 21 000 € par an)"
INCOME_MEDIUM = "Moyen (de 21 000 € à 39 000 € par an)"
INCOME_HIGH = "Élevé (plus de 39 000 € par an)"
INCOME_GROUP_OF_ANSWER = {
    DEMOG_INCOME[0]: INCOME_LOW, DEMOG_INCOME[1]: INCOME_LOW,
    DEMOG_INCOME[2]: INCOME_MEDIUM, DEMOG_INCOME[3]: INCOME_MEDIUM,
    DEMOG_INCOME[4]: INCOME_HIGH, DEMOG_INCOME[5]: INCOME_HIGH,
    DEMOG_INCOME[6]: INCOME_HIGH,
}   # "Je ne sais pas" is in no group, so it is not limited

# --- Quotas ------------------------------------------------------------------
# Bilendi counts no quotas: this study does (see quota.py). Each variable is
# limited on its own (marginal quotas, not crossed): a participant is sent to
# "quota full" if ANY of their categories has reached its target.
#
# PARTY CLOSENESS: "the party you feel closest to, or least distant from", five
# families. Shares from the latest voting-intention poll for the 2027 presidential
# election: OpinionWay for CNews, fieldwork 25-26 November 2026, 912 registered
# voters, of whom 632 certain to vote and 596 expressing a vote; the published
# column (weighted on sociodemographics + 2022 presidential vote + 2024 legislative
# vote), in % of expressed votes:
#   LFI/Écologistes/PCF/LO      Arthaud 1 + Mélenchon 16 + Roussel 2 + Tondelier 1 = 20
#   PS/Place publique           Glucksmann 10 + Bouamrane <1                     = 10
#   Renaissance/Horizons        Attal 4 + Philippe 8                             = 12
#   LR/Nouvelle Énergie         Retailleau 4 + Lisnard 12                        = 16
#   RN/DLF/Reconquête           Le Pen 33 + Dupont-Aignan 2 + Zemmour 3          = 38
#   not in any family           Villepin 2 + Riner 2                             =  4
# The five families add up to 96, so they are rescaled to 100 (x 100/96): see
# MONITOR_PERCENT["party_closeness"]. Everyone admitted to the interview belongs to
# one of the five, because "Un autre parti", "Aucun parti", "Je préfère ne pas
# répondre" and a blank answer are all screened out (SCREEN_OUT_RULES below), so
# these are ordinary quotas on the whole sample. Voting intentions are not party
# closeness, so this is a proxy.
CL_1 = "La France insoumise, Les Écologistes, Parti communiste, Lutte ouvrière"
CL_2 = "Parti socialiste, Place publique"
CL_3 = "Renaissance, Horizons"
CL_4 = "Les Républicains, Nouvelle Énergie"
CL_5 = "Rassemblement national, Debout la France, Reconquête"
CL_OTHER = "Un autre parti"
CL_NONE = "Aucun parti"
CLOSENESS_Q = ("De quel parti ou courant politique vous sentez-vous le plus "
               "proche, ou le moins éloigné ?")
# The message shown with the question: it says plainly that the classification is
# rough and why the question is asked. It deliberately does NOT say that some
# answers end the participation (see SCREEN_OUT_RULES): announcing a screening
# criterion invites people to answer what qualifies rather than what is true.
CLOSENESS_NOTE = (
    "**À titre indicatif.** Cette question sert uniquement à situer, le plus "
    "justement possible, où vous vous placeriez sur l'échiquier politique. Nous "
    "savons que ces cinq regroupements sont grossiers : ils ne reflètent pas "
    "toute la diversité des sensibilités politiques, et il se peut que vous ne "
    "vous reconnaissiez pleinement dans aucun d'eux. Choisissez simplement celui "
    "dont vous vous sentez le plus proche, ou le moins éloigné.")
# Left to right, as the French election studies list parties; not randomised.
DEMOG_CLOSENESS = [CL_1, CL_2, CL_3, CL_4, CL_5, CL_OTHER, CL_NONE, PREFER_NOT]

# SCREENING: these three answers end the participation at the profile page (the
# participant is sent to the panel's "screen out" link). A blank answer is not
# allowed (app.step_profile asks for an answer), so no one gets past the question
# without one of the five families.
SCREEN_OUT_RULES.append(
    ("party_not_in_families",
     lambda p: p.get("party_closeness") in (CL_OTHER, CL_NONE, PREFER_NOT)))

# SWITCH: quotas are OFF until a sample size is set: the number of completed
# interviews wanted. Set it with the Azure setting QUOTA_SAMPLE_SIZE (no code
# change needed, and removing the setting switches the quotas off again), or put a
# number in SAMPLE_SIZE_DEFAULT here. The targets are the percentages below
# applied to it, rounded, with a minimum of 1.
SAMPLE_SIZE_DEFAULT = None


def _sample_size():
    try:
        return int(os.environ.get("QUOTA_SAMPLE_SIZE", "")) or SAMPLE_SIZE_DEFAULT
    except ValueError:
        return SAMPLE_SIZE_DEFAULT


SAMPLE_SIZE = _sample_size()

# SOFTNESS AT THE END. Strict targets on five variables at once can stall the last
# participants for ever (the few open cells are the rare ones). So the limits relax
# as the sample fills, and a total cap ends the recruitment. "Filled" counts
# participants who completed plus those doing the interview now.
#   from   0 % filled : targets are strict
#   from  75 % filled : each category may go 20 % above its target
#   from  95 % filled : no category limit; only the total counts
# and nobody is admitted once SAMPLE_SIZE places are held. Each entry is
# (share of the sample filled, tolerance); None means no category limit.
QUOTA_PHASES = [(0.0, 0.0), (0.75, 0.20), (0.95, None)]

# The population shares (percent of the sample) per variable.
#  gender_age: gender CROSSED with age (4 age groups, 7 panel bands merged), so
#      that each combination has its own target (Femme x 18-34, Homme x 75 et
#      plus, ...): 8 cells. The shares are INSEE's population at 1 January 2026
#      by sex and age (18 and over, 18-19 taken as 2/5 of the 15-19 group),
#      adjusted (iterative proportional fitting) so that their totals match the
#      panel's gender and age figures exactly: women 52.13 %, and 18-34 24.86 %,
#      35-54 31.79 %, 55-74 29.87 %, 75+ 13.47 %. Gender and age have no separate
#      quota: the cells add up to them.
#  region (13 regions merged into 5): the panel's population figures for France.
#  income: the panel's three annual groups (30 / 50 / 20); the seven monthly
#      answers are mapped onto them by INCOME_GROUP_OF_ANSWER.
#  party_closeness: the five families, rescaled to 100 % (see the block above);
#      MONITOR_PERCENT, not a limit, like income.
# Categories with no entry are NOT limited: gender "Autre" (so no gender_age
# cell), income "Je ne sais pas", overseas residents, and for the vote question anyone who answered "je ne
# m'en souviens pas", "je n'étais pas en droit de voter", "je préfère ne pas
# répondre", or left it blank.
# LIMITS: only these variables limit who is admitted.
QUOTA_PERCENT = {
    "gender_age": {
        "Femme × 18-34": 12.35, "Femme × 35-54": 16.20,
        "Femme × 55-74": 15.61, "Femme × 75 et plus": 7.97,
        "Homme × 18-34": 12.51, "Homme × 35-54": 15.59,
        "Homme × 55-74": 14.26, "Homme × 75 et plus": 5.50,
    },
    "region_group": {"Île-de-France": 17.96, "Nord-Est": 20.80, "Ouest": 19.47,
                     "Sud-Ouest": 18.43, "Sud-Est": 20.32},
}

# MONITORING ONLY: income and party closeness limit NOBODY (too many quotas for
# 300 interviews), but the admin panel shows how each fills against these
# reference shares, so the sample can be checked and weighted afterwards. To make
# one of them a limit again, move its entry into QUOTA_PERCENT above.
MONITOR_PERCENT = {
    "income": {INCOME_LOW: 30.0, INCOME_MEDIUM: 50.0, INCOME_HIGH: 20.0},
    "party_closeness": {CL_1: 20.83, CL_2: 10.42, CL_3: 12.50, CL_4: 16.67,
                        CL_5: 39.58},
}

# Share-based quotas for variables only part of the sample answers: not used now,
# kept for quota.py.
RELATIVE_MIN_STATED = 30
QUOTA_RELATIVE = {}

AGE_GROUPS = [("18-34", 18, 34), ("35-54", 35, 54), ("55-74", 55, 74),
              ("75 et plus", 75, 150)]

# Five regional groups, by departement code. Metropolitan regions grouped as:
#   Île-de-France
#   Nord-Est   = Hauts-de-France + Grand Est + Bourgogne-Franche-Comté
#   Ouest      = Bretagne + Pays de la Loire + Normandie + Centre-Val de Loire
#   Sud-Ouest  = Nouvelle-Aquitaine + Occitanie
#   Sud-Est    = Auvergne-Rhône-Alpes + Provence-Alpes-Côte d'Azur + Corse
# The overseas departements (3.01 % of the panel's population) belong to no group
# and are not limited.
_REGIONS = {
    "Île-de-France": ["75", "77", "78", "91", "92", "93", "94", "95"],
    "Nord-Est": ["02", "59", "60", "62", "80",                       # Hauts-de-France
                 "08", "10", "51", "52", "54", "55", "57", "67", "68", "88",  # Grand Est
                 "21", "25", "39", "58", "70", "71", "89", "90"],    # Bourgogne-FC
    "Ouest": ["22", "29", "35", "56",                                # Bretagne
              "44", "49", "53", "72", "85",                          # Pays de la Loire
              "14", "27", "50", "61", "76",                          # Normandie
              "18", "28", "36", "37", "41", "45"],                   # Centre-VdL
    "Sud-Ouest": ["16", "17", "19", "23", "24", "33", "40", "47", "64", "79",
                  "86", "87",                                        # Nouvelle-Aquitaine
                  "09", "11", "12", "30", "31", "32", "34", "46", "48", "65",
                  "66", "81", "82"],                                 # Occitanie
    "Sud-Est": ["01", "03", "07", "15", "26", "38", "42", "43", "63", "69",
                "73", "74",                                          # Auvergne-Rhône-Alpes
                "04", "05", "06", "13", "83", "84",                  # PACA
                "2A", "2B"],                                         # Corse
}
REGION_GROUP_OF_DEPARTEMENT = {code: group for group, codes in _REGIONS.items()
                               for code in codes}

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


# --- Quota helpers -----------------------------------------------------------
def quota_targets(sample_size):
    """{variable: {category: maximum completes}} from QUOTA_PERCENT and the
    wanted sample size: rounded, never below 1. Empty when no size is set,
    which switches the quotas off."""
    if not sample_size:
        return {}
    return {var: {cat: max(1, round(pct * sample_size / 100)) for cat, pct in table.items()}
            for var, table in QUOTA_PERCENT.items()}


QUOTA_TARGETS = quota_targets(SAMPLE_SIZE)


def age_group(year_of_birth):
    """Age band label for a birth year, or None. Age is computed as this year
    minus the birth year, so it can be one year too high before the birthday."""
    try:
        age = datetime.now().year - int(year_of_birth)
    except (TypeError, ValueError):
        return None
    for label, low, high in AGE_GROUPS:
        if low <= age <= high:
            return label
    return None


def _gender_age(gender, age_grp):
    """The crossed gender x age cell, or None when either is missing or the
    gender is not Femme or Homme (such participants are not limited)."""
    if gender in ("Femme", "Homme") and age_grp:
        return f"{gender} × {age_grp}"
    return None


def quota_categories(profile: dict) -> dict:
    """The quota variables for one participant, from their profile answers."""
    return {
        "gender": profile.get("gender"),
        "age_group": age_group(profile.get("year_of_birth")),
        "gender_age": _gender_age(profile.get("gender"),
                                  age_group(profile.get("year_of_birth"))),
        "region_group": REGION_GROUP_OF_DEPARTEMENT.get(
            profile.get("departement_code")),
        "income": INCOME_GROUP_OF_ANSWER.get(profile.get("household_income")),
        "party_closeness": (profile.get("party_closeness")
                            if profile.get("party_closeness")
                            in MONITOR_PERCENT["party_closeness"] else None),
    }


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