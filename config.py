"""Configuration for the grievances study, voice-only.

ONE interview: the LSE grievances instrument, asking what people think has gone
wrong in the country, who they hold responsible and what they think would change
it. Delivered voice-only by an ElevenLabs agent with Claude behind it.

Derived from the Resolution Foundation / LSE "Cross-section of workers" platform.
See tag base-resolution for the fork point, and git history for the AI-at-work
instrument, the pre-interview question page and the firms and corporate waves.

Differences from the parent project that matter here:
  - No pre-interview questions. The interview opens cold, so WAVE["mcq"] is empty
    and CAPTURED_VARS renders as "(none captured)".
  - Region moved into the post-interview demographics, where it now also decides
    which ballot the vote-recall question shows.
  - Vote recall added. That is political-opinion data, so it is optional.

IMPORTANT: the instrument that ACTUALLY RUNS is the copy pasted into the
ElevenLabs dashboard. prompt_grievances_live_v0.1.md is this repo's record of it
and is NOT read at runtime, so the two can drift. The interviewer model,
temperature and first message live in the dashboard too and are likewise not
version controlled here.
"""

import re

# --- Demographics (asked AFTER the interview) ------------------------------
# UK-facing wording. Everything is asked after the interview: there is no
# pre-interview page, so nothing here is available to the agent and nothing
# here can prime what the respondent says.
# Prolific's demographic export also supplies age, sex, country of birth and
# country of residence by PROLIFIC_PID; the overlap below is kept only because
# the Conversations-at-Scale battery asks these directly.

DEMOG_YEARS = [str(y) for y in range(2008, 1929, -1)]

DEMOG_GENDER = ["Woman", "Man", "Other"]

# Asked before the vote question, because it decides which ballot to show.
DEMOG_REGIONS = ["North East", "North West", "Yorkshire & the Humber",
                 "East Midlands", "West Midlands", "East of England", "London",
                 "South East", "South West", "Scotland", "Wales",
                 "Northern Ireland"]

# --- Vote recall, 2024 general election -----------------------------------
# Reference election: the UK general election of 4 July 2024. The next is not
# due until 2029, so this stays the last one for the life of the study.
#
# Parties, not candidates: candidates are constituency-specific, and there were
# 650 ballots. Asking for a party is the standard BES / BSA vote-recall form.
#
# Order is descending 2024 GB vote share, held fixed rather than randomised so
# the pilot's responses stay comparable. Fixed order does carry a primacy effect
# towards Labour; randomising per respondent is the alternative if that matters
# more than comparability.
#
# Northern Ireland runs a separate party system and neither Labour nor the
# Conservatives stand there, so NI respondents get their own ballot. Showing the
# GB list to an NI respondent would force an inaccurate answer.
#
# SPECIAL CATEGORY DATA: vote choice is a political opinion under UK GDPR
# Article 9. Hence the explicit opt-out below, and the question must stay
# optional in app.py. Do not add it to the required list.
DEMOG_VOTE_GB = [
    "Labour",
    "Conservative",
    "Reform UK",
    "Liberal Democrat",
    "Green Party",
    "Scottish National Party (SNP)",
    "Plaid Cymru",
    "Another party",
    "An independent candidate",
    "I did not vote",
    "I was not eligible to vote",
    "I cannot remember",
    "Prefer not to say",
]

DEMOG_VOTE_NI = [
    "Sinn Féin",
    "Democratic Unionist Party (DUP)",
    "Social Democratic and Labour Party (SDLP)",
    "Alliance Party",
    "Ulster Unionist Party (UUP)",
    "Traditional Unionist Voice (TUV)",
    "Another party",
    "An independent candidate",
    "I did not vote",
    "I was not eligible to vote",
    "I cannot remember",
    "Prefer not to say",
]

# Answers that record something other than a party choice. Kept as a set so
# analysis can separate abstention and refusal from a vote without string
# matching on display labels.
DEMOG_VOTE_NON_ANSWERS = {"I did not vote", "I was not eligible to vote",
                          "I cannot remember", "Prefer not to say"}

DEMOG_EDUCATION = [
    "No formal qualifications",
    "GCSEs, National 5s or equivalent",
    "A-levels, Scottish Highers, BTEC or equivalent",
    "Apprenticeship or NVQ",
    "HNC, HND or foundation degree",
    "Bachelor's degree",
    "Master's degree or postgraduate diploma",
    "Doctorate",
    "Other",
]

DEMOG_MARITAL = [
    "Single, never married",
    "Married or in a civil partnership",
    "Living with a partner",
    "Separated",
    "Divorced or civil partnership dissolved",
    "Widowed or surviving civil partner",
]

DEMOG_CHILDREN = ["0", "1", "2", "3", "4", "5 or more"]

DEMOG_INCOME = [
    "Under £15,000",
    "£15,000 to £24,999",
    "£25,000 to £34,999",
    "£35,000 to £49,999",
    "£50,000 to £74,999",
    "£75,000 to £99,999",
    "£100,000 or more",
    "Don't know",
]

# (name, ISO 3166-1 alpha-2 code). Codes are stored alongside the name in the
# saved record so country fields can be merged with external datasets without
# string matching on names.
# NO FLAG EMOJI: they are regional indicator pairs, and Windows fonts render
# those as the two letters rather than a flag, which most desktop participants
# would read as a bug.
# NOTE: the United Kingdom is GB, not UK. UK is not an ISO country code.
COUNTRY_CODES = {
    "Afghanistan": "AF", "Albania": "AL", "Algeria": "DZ", "Andorra": "AD",
    "Angola": "AO", "Antigua and Barbuda": "AG", "Argentina": "AR",
    "Armenia": "AM", "Australia": "AU", "Austria": "AT", "Azerbaijan": "AZ",
    "Bahamas": "BS", "Bahrain": "BH", "Bangladesh": "BD", "Barbados": "BB",
    "Belarus": "BY", "Belgium": "BE", "Belize": "BZ", "Benin": "BJ",
    "Bhutan": "BT", "Bolivia": "BO", "Bosnia and Herzegovina": "BA",
    "Botswana": "BW", "Brazil": "BR", "Brunei": "BN", "Bulgaria": "BG",
    "Burkina Faso": "BF", "Burundi": "BI", "Cabo Verde": "CV",
    "Cambodia": "KH", "Cameroon": "CM", "Canada": "CA",
    "Central African Republic": "CF", "Chad": "TD", "Chile": "CL",
    "China": "CN", "Colombia": "CO", "Comoros": "KM",
    "Congo (Democratic Republic)": "CD", "Congo (Republic)": "CG",
    "Costa Rica": "CR", "Côte d'Ivoire": "CI", "Croatia": "HR", "Cuba": "CU",
    "Cyprus": "CY", "Czechia": "CZ", "Denmark": "DK", "Djibouti": "DJ",
    "Dominica": "DM", "Dominican Republic": "DO", "Ecuador": "EC",
    "Egypt": "EG", "El Salvador": "SV", "Equatorial Guinea": "GQ",
    "Eritrea": "ER", "Estonia": "EE", "Eswatini": "SZ", "Ethiopia": "ET",
    "Fiji": "FJ", "Finland": "FI", "France": "FR", "Gabon": "GA",
    "Gambia": "GM", "Georgia": "GE", "Germany": "DE", "Ghana": "GH",
    "Greece": "GR", "Grenada": "GD", "Guatemala": "GT", "Guinea": "GN",
    "Guinea-Bissau": "GW", "Guyana": "GY", "Haiti": "HT", "Honduras": "HN",
    "Hong Kong": "HK", "Hungary": "HU", "Iceland": "IS", "India": "IN",
    "Indonesia": "ID", "Iran": "IR", "Iraq": "IQ", "Ireland": "IE",
    "Israel": "IL", "Italy": "IT", "Jamaica": "JM", "Japan": "JP",
    "Jordan": "JO", "Kazakhstan": "KZ", "Kenya": "KE", "Kiribati": "KI",
    "Kosovo": "", "Kuwait": "KW", "Kyrgyzstan": "KG", "Laos": "LA",
    "Latvia": "LV", "Lebanon": "LB", "Lesotho": "LS", "Liberia": "LR",
    "Libya": "LY", "Liechtenstein": "LI", "Lithuania": "LT",
    "Luxembourg": "LU", "Macao": "MO", "Madagascar": "MG", "Malawi": "MW",
    "Malaysia": "MY", "Maldives": "MV", "Mali": "ML", "Malta": "MT",
    "Marshall Islands": "MH", "Mauritania": "MR", "Mauritius": "MU",
    "Mexico": "MX", "Micronesia": "FM", "Moldova": "MD", "Monaco": "MC",
    "Mongolia": "MN", "Montenegro": "ME", "Morocco": "MA",
    "Mozambique": "MZ", "Myanmar": "MM", "Namibia": "NA", "Nauru": "NR",
    "Nepal": "NP", "Netherlands": "NL", "New Zealand": "NZ",
    "Nicaragua": "NI", "Niger": "NE", "Nigeria": "NG", "North Korea": "KP",
    "North Macedonia": "MK", "Norway": "NO", "Oman": "OM", "Pakistan": "PK",
    "Palau": "PW", "Palestine": "PS", "Panama": "PA",
    "Papua New Guinea": "PG", "Paraguay": "PY", "Peru": "PE",
    "Philippines": "PH", "Poland": "PL", "Portugal": "PT", "Qatar": "QA",
    "Romania": "RO", "Russia": "RU", "Rwanda": "RW",
    "Saint Kitts and Nevis": "KN", "Saint Lucia": "LC",
    "Saint Vincent and the Grenadines": "VC", "Samoa": "WS",
    "San Marino": "SM", "São Tomé and Príncipe": "ST", "Saudi Arabia": "SA",
    "Senegal": "SN", "Serbia": "RS", "Seychelles": "SC",
    "Sierra Leone": "SL", "Singapore": "SG", "Slovakia": "SK",
    "Slovenia": "SI", "Solomon Islands": "SB", "Somalia": "SO",
    "South Africa": "ZA", "South Korea": "KR", "South Sudan": "SS",
    "Spain": "ES", "Sri Lanka": "LK", "Sudan": "SD", "Suriname": "SR",
    "Sweden": "SE", "Switzerland": "CH", "Syria": "SY", "Taiwan": "TW",
    "Tajikistan": "TJ", "Tanzania": "TZ", "Thailand": "TH",
    "Timor-Leste": "TL", "Togo": "TG", "Tonga": "TO",
    "Trinidad and Tobago": "TT", "Tunisia": "TN", "Turkey": "TR",
    "Turkmenistan": "TM", "Tuvalu": "TV", "Uganda": "UG", "Ukraine": "UA",
    "United Arab Emirates": "AE", "United Kingdom": "GB",
    "United States": "US", "Uruguay": "UY", "Uzbekistan": "UZ",
    "Vanuatu": "VU", "Vatican City": "VA", "Venezuela": "VE",
    "Vietnam": "VN", "Yemen": "YE", "Zambia": "ZM", "Zimbabwe": "ZW",
    "Other": "",
}

# Display and stored value are both the plain name.
COUNTRIES = list(COUNTRY_CODES)


def country_code(name: str) -> str:
    """ISO alpha-2 for a selected country name, or "" for Kosovo and Other."""
    return COUNTRY_CODES.get(name, "")

# UK outward code only (e.g. SW1A, M1) — never the full postcode. Lives here
# rather than in app.py so the smoke test can exercise it.
POSTCODE_OUTWARD = re.compile(r"^[A-Z]{1,2}[0-9][A-Z0-9]?$")

# --- The wave -------------------------------------------------------------
# Kept as a dict rather than flat constants so live_voice.py needs no changes.
WAVE = {
    "label": "Grievances and politics",
    # Consumed by live_voice._dynamic_variables as {{PARTNER}} / {{INSTRUMENT}}.
    # No partner is named to respondents.
    "partner": None,
    "partner_short": "the research team",
    "prompt_version": "grievances_live v0.1",
    # Deliberately empty: this study has no pre-interview questions, so the
    # agent receives "(none captured)" for CAPTURED_VARS. Kept as a key so
    # live_voice and render_captured_vars need no special-casing.
    "mcq": [],
    "page_title": "Politics and the country",
    "banner": ("A research interview for an LSE study on how people see politics "
               "and what they think has gone wrong in this country. There are no "
               "right or wrong answers. Please avoid naming other people."),
}


def render_captured_vars(wave: dict, mcq: dict) -> str:
    """Renders as "- (none captured)" for this study, which has no pre-interview
    page. The variable is still sent: ElevenLabs fails a conversation outright if
    the dashboard prompt references a variable that was not supplied."""
    lines = []
    for key, label, _opts, _kind in (wave.get("mcq") or []):
        val = mcq.get(key)
        if isinstance(val, list):
            val = ", ".join(val) if val else "none"
        if val:
            lines.append(f"- {label}: {val}")
    return "\n".join(lines) if lines else "- (none captured)"
