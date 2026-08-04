"""Configuration — worker wave only, voice-only.

ONE interview: the Resolution Foundation / LSE "Cross-section of workers"
instrument, delivered voice-only by an ElevenLabs agent with Claude behind it.

Removed for the Prolific pilot (all recoverable from git history):
  - the firms and corporate waves, and the wave-selection menu
  - the text arm (interview.py) and the record-transcribe-play voice arm
    (voice.py), so nothing here calls Anthropic or OpenAI directly any more
  - the personalised snapshot (snapshot.py) and the Companies House capture

IMPORTANT: the instrument that ACTUALLY RUNS is the copy pasted into the
ElevenLabs dashboard. prompt_worker_live_v0.1.md is this repo's record of it and
is NOT read at runtime, so the two can drift. The interviewer model, temperature
and first message live in the dashboard too and are likewise not version
controlled here. Both are open issue 5.
"""

import re

# --- Shared option lists ---------------------------------------------------
SECTORS = ["Agriculture", "Manufacturing", "Construction", "Retail / wholesale",
           "Hospitality", "Transport / logistics", "Information / communication / tech",
           "Finance / insurance", "Professional / business services", "Health / care",
           "Education", "Other services"]
REGIONS = ["North East", "North West", "Yorkshire & the Humber", "East Midlands",
           "West Midlands", "East of England", "London", "South East", "South West",
           "Scotland", "Wales", "Northern Ireland"]
AI_USE_WORKER = ["Yes, regularly", "Yes, occasionally", "Tried it, don't really now",
                 "No", "Not sure"]
AI_TOOLS = ["ChatGPT", "Copilot", "Gemini", "Claude", "AI features in work software",
            "Other", "None"]
TENURE = ["Under 1 year", "1–2 years", "3–5 years", "6–10 years", "10+ years"]

# --- Pre-interview questions ----------------------------------------------
# Asked BEFORE the interview because the instrument depends on them: they are
# injected into the agent as {{CAPTURED_VARS}} and the prompt instructs it never
# to re-ask them.
# MCQ field tuple: (key, label, options, kind)  kind in {"radio","multiselect","text"}
WORKER_MCQ = [
    ("job_title", "Your job title", None, "text"),
    ("sector", "Your employer's sector", SECTORS, "radio"),
    ("employer_size", "Employer size (number of staff)",
     ["1–9", "10–49", "50–249", "250–999", "1,000+"], "radio"),
    ("region", "UK region / nation", REGIONS, "radio"),
    ("tenure", "How long you've been in your current role", TENURE, "radio"),
    ("employment_status", "Employment status",
     ["Employee, full-time", "Employee, part-time", "Self-employed",
      "Agency / fixed-term / zero-hours"], "radio"),
    ("ai_use", "Do you use AI tools in your work?", AI_USE_WORKER, "radio"),
    ("ai_tools", "Which AI tools (tick all that apply)", AI_TOOLS, "multiselect"),
]

# --- Demographics (asked AFTER the interview) ------------------------------
# UK-facing wording. Occupational situation is deliberately NOT here: WORKER_MCQ
# above already captures job_title and employment_status, and the Prolific
# screener restricts the sample to people in work.
# Prolific's demographic export also supplies age, sex, country of birth and
# country of residence by PROLIFIC_PID; the overlap below is kept only because
# the Conversations-at-Scale battery asks these directly.

DEMOG_YEARS = [str(y) for y in range(2008, 1929, -1)]

DEMOG_GENDER = ["Woman", "Man", "Other"]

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
    "label": "Cross-section of workers",
    # Consumed by live_voice._dynamic_variables as {{PARTNER}} / {{INSTRUMENT}}.
    # No partner is named to respondents.
    "partner": None,
    "partner_short": "the research team",
    "prompt_version": "worker_live v0.1",
    "mcq": WORKER_MCQ,
    "page_title": "AI & your work — a short conversation",
    "banner": ("A research interview for the Resolution Foundation and LSE study "
               "on AI at work. Please avoid naming yourself, colleagues, clients "
               "or customers, or sharing anything confidential."),
}


# --- Test fixtures ---------------------------------------------------------
# Used only by the ?test=<TEST_TOKEN> shortcuts, so a developer doesn't have to
# fill both forms on every pass. Sessions using them are flagged test_mode in the
# saved record and must be excluded from analysis.
TEST_MCQ = {
    "job_title": "TEST data analyst",
    "sector": "Finance / insurance",
    "employer_size": "250–999",
    "region": "London",
    "tenure": "3–5 years",
    "employment_status": "Employee, full-time",
    "ai_use": "Yes, regularly",
    "ai_tools": ["ChatGPT", "Copilot"],
}

TEST_DEMOGRAPHICS = {
    "year_of_birth": "1990",
    "gender": "Woman",
    "in_uk": "Yes",
    "postcode_outward": "SW1A",
    "country_of_residence": "United Kingdom",
    "country_of_residence_iso": "GB",
    "education": "Bachelor's degree",
    "marital_status": "Single, never married",
    "children": "0",
    "country_of_birth": "United Kingdom",
    "country_of_birth_iso": "GB",
    "born_uk": "Yes",
    "household_income": "£35,000 to £49,999",
}


def render_captured_vars(wave: dict, mcq: dict) -> str:
    lines = []
    for key, label, _opts, _kind in wave["mcq"]:
        val = mcq.get(key)
        if isinstance(val, list):
            val = ", ".join(val) if val else "none"
        if val:
            lines.append(f"- {label}: {val}")
    return "\n".join(lines) if lines else "- (none captured)"
