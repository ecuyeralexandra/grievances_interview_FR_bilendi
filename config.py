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
  - US participants only. The post-interview demographics are a US version,
    with state and ZIP code for location.
  - Recall of the 2024 presidential vote added. That is political-opinion data,
    so it is optional.
  - 2026 midterm turnout, then House vote or vote intention, added for the
    election-season pilot. Optional for the same reason.

IMPORTANT: the instrument that ACTUALLY RUNS is the copy pasted into the
ElevenLabs dashboard. prompt_grievances_live_v0.1.md is this repo's record of it
and is NOT read at runtime, so the two can drift. The interviewer model,
temperature and first message live in the dashboard too and are likewise not
version controlled here.
"""

import random
import re
from datetime import datetime, timezone

# --- Demographics (asked AFTER the interview) ------------------------------
# US wording. Everything is asked after the interview: there is no
# pre-interview page, so nothing here is available to the agent and nothing
# here can prime what the respondent says.
# Prolific's demographic export also supplies age, sex, country of birth and
# country of residence by PROLIFIC_PID; the overlap below is kept only because
# the Conversations-at-Scale battery asks these directly.

DEMOG_YEARS = [str(y) for y in range(2008, 1929, -1)]

DEMOG_GENDER = ["Woman", "Man", "Other"]

# 50 states plus DC, with USPS codes stored alongside the name for merging, as
# with COUNTRY_CODES below. The territories share one option and no code: their
# residents cannot vote for president, which the ballot's "not eligible" option
# already covers.
US_STATE_CODES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR",
    "California": "CA", "Colorado": "CO", "Connecticut": "CT",
    "Delaware": "DE", "District of Columbia": "DC", "Florida": "FL",
    "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY",
    "Louisiana": "LA", "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA",
    "Michigan": "MI", "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO",
    "Montana": "MT", "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH",
    "New Jersey": "NJ", "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND", "Ohio": "OH",
    "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
    "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT", "Vermont": "VT",
    "Virginia": "VA", "Washington": "WA", "West Virginia": "WV",
    "Wisconsin": "WI", "Wyoming": "WY",
    "Puerto Rico or another US territory": "",
}

US_STATES = list(US_STATE_CODES)


def us_state_code(name: str) -> str:
    """USPS code for a selected state, or "" for the territories option."""
    return US_STATE_CODES.get(name, "")


# --- Vote recall, 2024 presidential election ------------------------------
# Reference election: the US presidential election of 5 November 2024. The next
# is in November 2028; if fielding runs past it, this question needs updating.
#
# Candidates rather than parties, because the presidential ballot lists
# candidates. Kennedy withdrew in August 2024 but stayed on the ballot in many
# states, so some respondents will recall voting for him. Cornel West and
# everyone else falls under "Another candidate".
#
# Listed here in descending national popular vote, but the candidates are shown
# in an order randomised per respondent (vote_order below): a fixed order in a
# two-candidate race hands the primacy effect to one side. The order shown is
# saved with the answer, as vote_2024_order.
#
# SPECIAL CATEGORY DATA: vote choice is a political opinion under UK GDPR
# Article 9, which binds LSE as controller wherever the respondent lives. Hence
# the explicit opt-out below, and the question must stay optional in app.py. Do
# not add it to the required list.
DEMOG_VOTE = [
    "Donald Trump (Republican)",
    "Kamala Harris (Democrat)",
    "Jill Stein (Green)",
    "Robert F. Kennedy Jr. (independent)",
    "Chase Oliver (Libertarian)",
    "Another candidate",
    "I did not vote",
    "I was not eligible to vote",
    "I cannot remember",
    "Prefer not to say",
]

# Answers that record something other than a candidate choice. Kept as a set so
# analysis can separate abstention and refusal from a vote without string
# matching on display labels.
DEMOG_VOTE_NON_ANSWERS = {"I did not vote", "I was not eligible to vote",
                          "I cannot remember", "Prefer not to say"}

# Census attainment categories, plus "Other" for qualifications gained abroad.
DEMOG_EDUCATION = [
    "Less than high school",
    "High school diploma or GED",
    "Some college, no degree",
    "Associate degree",
    "Bachelor's degree",
    "Master's degree",
    "Professional degree (for example JD or MD)",
    "Doctorate (for example PhD)",
    "Other",
]

DEMOG_MARITAL = [
    "Single, never married",
    "Married",
    "Living with a partner",
    "Separated",
    "Divorced",
    "Widowed",
]

DEMOG_CHILDREN = ["0", "1", "2", "3", "4", "5 or more"]

DEMOG_INCOME = [
    "Under $25,000",
    "$25,000 to $49,999",
    "$50,000 to $74,999",
    "$75,000 to $99,999",
    "$100,000 to $149,999",
    "$150,000 to $199,999",
    "$200,000 or more",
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

# 5-digit ZIP only, never ZIP+4: a coarse location, not an address. Lives here
# rather than in app.py so the smoke test can exercise it.
ZIP_CODE = re.compile(r"^[0-9]{5}$")

# Options that always stay at the bottom of the ballot, in their listed order:
# the catch-all and the non-answers.
DEMOG_VOTE_FIXED_TAIL = {"Another candidate"} | DEMOG_VOTE_NON_ANSWERS


def vote_order(seed: str) -> list:
    """DEMOG_VOTE in the order one respondent sees it: candidates shuffled,
    catch-all and non-answers last. Deterministic in seed, so the order holds
    across Streamlit reruns and can be recomputed from the session id; the
    vote_2024_order saved with the answer remains the record. Lives here rather
    than in app.py so the smoke test can exercise it."""
    named = [o for o in DEMOG_VOTE if o not in DEMOG_VOTE_FIXED_TAIL]
    tail = [o for o in DEMOG_VOTE if o in DEMOG_VOTE_FIXED_TAIL]
    random.Random(seed).shuffle(named)
    return named + tail


# --- 2026 midterms: turnout, then House vote or vote intention -------------
# Election Day is Tuesday 3 November 2026, and the pilot runs either side of it
# (from 27 October to about 9 November), so the same respondent cannot be asked
# one fixed question. Asked AFTER the interview, like the 2024 recall, so it
# cannot steer the conversation towards the election (Xavier, 23 Oct).
#
# Branching is on the answer, not the date: many people vote early or by mail,
# so by 27 October a large share have already voted. The date only removes the
# "still plan to" option once the last polls have closed, when it can no longer
# be true. Polls close last in Alaska's Aleutian Islands, 1am ET on 4 November,
# which is 06:00 UTC; the cutoff is set there.
#
# The vote is asked for the US House race by party label, as the Cooperative
# Election Study does: every district has a House race, while only some states
# elect a senator or governor this year, and candidates differ by district.
# Known gaps, left to the analysis rather than the ballot: uncontested seats,
# and top-two states (California, Washington) where both general-election
# candidates can belong to one party.
#
# SPECIAL CATEGORY DATA, like DEMOG_VOTE: both questions stay optional in
# app.py and each carries an explicit "Prefer not to say".
MIDTERM_POLLS_CLOSED_UTC = datetime(2026, 11, 4, 6, 0, tzinfo=timezone.utc)

MIDTERM_VOTED = "Yes, I have voted"
MIDTERM_PLANS = "No, but I still plan to vote"
MIDTERM_TURNOUT_PRE = [
    MIDTERM_VOTED,
    MIDTERM_PLANS,
    "No, and I do not plan to vote",
    "I am not eligible to vote",
    "Prefer not to say",
]
MIDTERM_TURNOUT_POST = [
    MIDTERM_VOTED,
    "No, I did not vote",
    "I am not eligible to vote",
    "Prefer not to say",
]

# Party labels rather than names. The two major parties are shown in an order
# randomised per respondent, for the same primacy reason as vote_order.
MIDTERM_HOUSE_PARTIES = ["The Democratic candidate",
                         "The Republican candidate"]
MIDTERM_HOUSE_OTHER = "Another party's candidate, or an independent"
MIDTERM_HOUSE_VOTE_TAIL = [MIDTERM_HOUSE_OTHER,
                           "I did not vote in the House race",
                           "I cannot remember", "Prefer not to say"]
MIDTERM_HOUSE_INTENT_TAIL = [MIDTERM_HOUSE_OTHER,
                             "I have not decided yet", "Prefer not to say"]

MIDTERM_HOUSE_NON_ANSWERS = {"I did not vote in the House race",
                             "I cannot remember", "I have not decided yet",
                             "Prefer not to say"}


def midterm_phase(now: datetime = None) -> str:
    """"pre" until the last polls close on 4 November 2026, "post" after.
    Saved with the answers, so analysis need not reconstruct it from the
    timestamp."""
    now = now or datetime.now(timezone.utc)
    return "pre" if now < MIDTERM_POLLS_CLOSED_UTC else "post"


def midterm_turnout_options(phase: str) -> list:
    return MIDTERM_TURNOUT_PRE if phase == "pre" else MIDTERM_TURNOUT_POST


def midterm_house_kind(turnout: str) -> str:
    """Which follow-up the turnout answer opens: "vote" for those who have
    voted, "intention" for those who still plan to, "" for everyone else."""
    return {MIDTERM_VOTED: "vote", MIDTERM_PLANS: "intention"}.get(turnout, "")


# --- Election-season attitudes (asked after the interview) ------------------
# Five short items for the election-season pilot, worded after ANES, CES and
# BES. Economy and interest are asked in the UK app too, in the same words, so
# the UK sample can serve as the control; they come BEFORE the vote questions so
# that stating a vote cannot colour the economic judgement. Party ID, trust in
# the count and expected difference are US only and come AFTER the vote
# questions. Political opinions (Article 9): all optional, all with an opt-out.
ATT_ECONOMY_Q = ("Thinking about the economy in the country as a whole, would "
                 "you say that over the past year it has gotten better, stayed "
                 "about the same, or gotten worse?")
ATT_ECONOMY = ["Gotten much better", "Gotten somewhat better",
               "Stayed about the same", "Gotten somewhat worse",
               "Gotten much worse", "Prefer not to say"]

ATT_INTEREST_Q = "How interested are you in politics?"
ATT_INTEREST = ["Very interested", "Fairly interested", "Not very interested",
                "Not at all interested", "Prefer not to say"]

# ANES 7-point party identification, asked as one item rather than the ANES
# root-and-branch pair, to keep the page short.
ATT_PARTY_ID_Q = ("Generally speaking, do you usually think of yourself as a "
                  "Democrat, a Republican, an independent, or something else?")
ATT_PARTY_ID = ["Strong Democrat", "Not very strong Democrat",
                "Independent, closer to the Democrats", "Independent",
                "Independent, closer to the Republicans",
                "Not very strong Republican", "Strong Republican",
                "Something else", "Prefer not to say"]

ATT_COUNT_Q = ("How confident are you that votes in the 2026 midterm elections "
               "are counted accurately?")
ATT_COUNT = ["Very confident", "Somewhat confident", "Not too confident",
             "Not at all confident", "Prefer not to say"]

# Ties the election to the interview's own content without the agent ever
# raising it: asked only here, after the call.
ATT_DIFFERENCE_Q = ("How much difference do you think the results of the 2026 "
                    "midterm elections will make to the issues you raised in "
                    "the interview?")
ATT_DIFFERENCE = ["A great deal", "Some", "A little", "None at all",
                  "Prefer not to say"]


def midterm_house_order(seed: str, kind: str) -> list:
    """House options for one respondent: the two major parties in a random
    order, deterministic in seed (stable across reruns), then the fixed tail."""
    parties = list(MIDTERM_HOUSE_PARTIES)
    random.Random("house" + seed).shuffle(parties)
    tail = (MIDTERM_HOUSE_VOTE_TAIL if kind == "vote"
            else MIDTERM_HOUSE_INTENT_TAIL)
    return parties + tail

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
