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

# ISO 3166 short names, plus "Other" as a safety valve for territories not
# listed. Used for country of residence (non-UK) and country of birth.
COUNTRIES = [
    "Afghanistan", "Albania", "Algeria", "Andorra", "Angola",
    "Antigua and Barbuda", "Argentina", "Armenia", "Australia", "Austria",
    "Azerbaijan", "Bahamas", "Bahrain", "Bangladesh", "Barbados", "Belarus",
    "Belgium", "Belize", "Benin", "Bhutan", "Bolivia",
    "Bosnia and Herzegovina", "Botswana", "Brazil", "Brunei", "Bulgaria",
    "Burkina Faso", "Burundi", "Cabo Verde", "Cambodia", "Cameroon", "Canada",
    "Central African Republic", "Chad", "Chile", "China", "Colombia",
    "Comoros", "Congo (Democratic Republic)", "Congo (Republic)",
    "Costa Rica", "Côte d'Ivoire", "Croatia", "Cuba", "Cyprus", "Czechia",
    "Denmark", "Djibouti", "Dominica", "Dominican Republic", "Ecuador",
    "Egypt", "El Salvador", "Equatorial Guinea", "Eritrea", "Estonia",
    "Eswatini", "Ethiopia", "Fiji", "Finland", "France", "Gabon", "Gambia",
    "Georgia", "Germany", "Ghana", "Greece", "Grenada", "Guatemala", "Guinea",
    "Guinea-Bissau", "Guyana", "Haiti", "Honduras", "Hong Kong", "Hungary",
    "Iceland", "India", "Indonesia", "Iran", "Iraq", "Ireland", "Israel",
    "Italy", "Jamaica", "Japan", "Jordan", "Kazakhstan", "Kenya", "Kiribati",
    "Kosovo", "Kuwait", "Kyrgyzstan", "Laos", "Latvia", "Lebanon", "Lesotho",
    "Liberia", "Libya", "Liechtenstein", "Lithuania", "Luxembourg", "Macao",
    "Madagascar", "Malawi", "Malaysia", "Maldives", "Mali", "Malta",
    "Marshall Islands", "Mauritania", "Mauritius", "Mexico", "Micronesia",
    "Moldova", "Monaco", "Mongolia", "Montenegro", "Morocco", "Mozambique",
    "Myanmar", "Namibia", "Nauru", "Nepal", "Netherlands", "New Zealand",
    "Nicaragua", "Niger", "Nigeria", "North Korea", "North Macedonia",
    "Norway", "Oman", "Pakistan", "Palau", "Palestine", "Panama",
    "Papua New Guinea", "Paraguay", "Peru", "Philippines", "Poland",
    "Portugal", "Qatar", "Romania", "Russia", "Rwanda",
    "Saint Kitts and Nevis", "Saint Lucia",
    "Saint Vincent and the Grenadines", "Samoa", "San Marino",
    "São Tomé and Príncipe", "Saudi Arabia", "Senegal", "Serbia", "Seychelles",
    "Sierra Leone", "Singapore", "Slovakia", "Slovenia", "Solomon Islands",
    "Somalia", "South Africa", "South Korea", "South Sudan", "Spain",
    "Sri Lanka", "Sudan", "Suriname", "Sweden", "Switzerland", "Syria",
    "Taiwan", "Tajikistan", "Tanzania", "Thailand", "Timor-Leste", "Togo",
    "Tonga", "Trinidad and Tobago", "Tunisia", "Turkey", "Turkmenistan",
    "Tuvalu", "Uganda", "Ukraine", "United Arab Emirates", "United Kingdom",
    "United States", "Uruguay", "Uzbekistan", "Vanuatu", "Vatican City",
    "Venezuela", "Vietnam", "Yemen", "Zambia", "Zimbabwe", "Other",
]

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


def render_captured_vars(wave: dict, mcq: dict) -> str:
    lines = []
    for key, label, _opts, _kind in wave["mcq"]:
        val = mcq.get(key)
        if isinstance(val, list):
            val = ", ".join(val) if val else "none"
        if val:
            lines.append(f"- {label}: {val}")
    return "\n".join(lines) if lines else "- (none captured)"
