"""Configuration for the CAS prototype.

Now WAVE-AWARE: one app serves three interview waves, selected by a ?wave=
query parameter (default "firms"). Each wave is a dict in WAVES with its own
prompt, pre-interview MCQs, consent text, module logic and snapshot behaviour.

- firms     -> cross-section of firms (business-membership partners). Default link.
- worker    -> cross-section of workers (Prolific / RF colleague testing).
- corporate -> corporate partner all-levels, route-flagged Track A/B.

Partner names are deliberately NOT baked into participant-facing text: one link
per wave is shared with several partners (e.g. firms with more than one business
body; corporate with more than one employer), and we don't broadcast partner
names. All partner references shown to respondents use generic wording.
"""
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
GUIDES_PROMPTS = (
    APP_DIR.parents[0] / "04_meetings_and_collateral" / "topic guides" / "prompts"
)

# --- Models (shared across waves) -----------------------------------------
TEXT_MODEL = "claude-sonnet-5"          # interviewer (both text + voice arms)
STT_MODEL = "gpt-4o-mini-transcribe"    # ~0.8s
EXTRACT_MODEL = "claude-opus-4-8"        # post-interview extraction for snapshot
MAX_TOKENS = 1024
EXTRACT_MAX_TOKENS = 1024

# TTS: ElevenLabs (British voice) with OpenAI fallback
STT_MODEL = "gpt-4o-mini-transcribe"
TTS_MODEL = "gpt-4o-mini-tts"
TTS_VOICE = "coral"
TTS_INSTRUCTIONS = (
    "Speak as a warm, articulate British woman conducting a research interview. "
    "Accent: standard Southern British English (Received Pronunciation). "
    "Tone: friendly, professional, curious and encouraging, never robotic. "
    "Pace: brisk and efficient — speak noticeably faster than a typical narrator, "
    "keeping good momentum while staying clear and natural."
)
TTS_FALLBACK_MODEL = "tts-1"
TTS_FALLBACK_VOICE = "nova"
TTS_PROVIDER = "elevenlabs"
ELEVENLABS_MODEL = "eleven_flash_v2_5"
ELEVENLABS_VOICE_ID = "Nk0iUG137ZABNEQYgAMl"

# Voice-arm delivery nudge (appended to the system prompt for voice only)
VOICE_DELIVERY_SUFFIX = (
    "\n\n---\nVOICE DELIVERY (this session is spoken aloud): keep every turn "
    "very short — ideally one sentence, at most two. Ask your single question "
    "with little or no preamble. Brevity keeps the conversation fast and "
    "natural; save depth for follow-ups, not long turns."
)

# --- Control codes ---------------------------------------------------------
CODE_COMPLETE = "x7y8"
CODE_HARM = "5j3k"

# --- Shared option lists ---------------------------------------------------
SECTORS = ["Agriculture", "Manufacturing", "Construction", "Retail / wholesale",
           "Hospitality", "Transport / logistics", "Information / communication / tech",
           "Finance / insurance", "Professional / business services", "Health / care",
           "Education", "Other services"]
REGIONS = ["North East", "North West", "Yorkshire & the Humber", "East Midlands",
           "West Midlands", "East of England", "London", "South East", "South West",
           "Scotland", "Wales", "Northern Ireland"]
AI_USE_FIRM = ["Yes, in core processes", "Yes, at the edges", "Tried it", "No", "Not sure"]
AI_USE_WORKER = ["Yes, regularly", "Yes, occasionally", "Tried it, don't really now",
                 "No", "Not sure"]
AI_TOOLS = ["ChatGPT", "Copilot", "Gemini", "Claude", "AI features in work software",
            "Other", "None"]
AI_WHERE = ["Admin", "Customer service", "Marketing", "Accounts / finance", "Sales",
            "Operations", "HR", "Other", "None"]
TENURE = ["Under 1 year", "1–2 years", "3–5 years", "6–10 years", "10+ years"]

# MCQ field tuple: (key, label, options, kind)  kind in {"radio","multiselect","text"}
FIRM_MCQ = [
    ("role", "Your role", ["Owner", "Director", "Senior manager", "Other"], "radio"),
    ("employees", "Number of employees",
     ["0–9 (including just me / no employees)", "10–49", "50–249", "250+"], "radio"),
    ("sector", "Sector", SECTORS, "radio"),
    ("main_market", "Main market",
     ["Mainly consumers", "Mainly other businesses", "A mix", "We export"], "radio"),
    ("region", "UK region / nation (where your business is based)", REGIONS, "radio"),
    ("business_age", "How long the business has been going",
     ["Under 2 years", "2–5 years", "5–20 years", "20+ years"], "radio"),
    ("ai_use", "Does your business use AI in any part of how it runs?", AI_USE_FIRM, "radio"),
    ("ai_where", "Where AI is used (tick all that apply)", AI_WHERE, "multiselect"),
]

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

# --- Demographics (asked AFTER the interview, worker wave) -----------------
# UK-facing wording. Occupational situation is deliberately NOT here: the
# pre-interview WORKER_MCQ already captures job_title and employment_status,
# and the Prolific screener restricts the sample to people in work.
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

CORP_MCQ = [
    ("division", "Your division / function", None, "text"),
    ("job_level", "Your job level",
     ["Frontline", "Team lead", "Manager", "Senior leader"], "radio"),
    ("role_title", "Your role title", None, "text"),
    ("tenure", "How long you've been in your current role", TENURE, "radio"),
    ("route_flag", "Do you have responsibility for how OTHER people use AI?",
     ["Just myself", "For a team, function or wider", "Both"], "radio"),
    ("ai_use", "Do you use AI tools in your work?", AI_USE_WORKER, "radio"),
    ("ai_tools", "Which AI tools (tick all that apply)", AI_TOOLS, "multiselect"),
]

# --- Wave definitions ------------------------------------------------------
_BANNER_TAIL = ("Please don't enter real confidential information — treat it as a "
                "role-play.")

WAVES = {
    "firms": {
        "label": "Cross-section of firms",
        "partner": "the organisation that invited you",
        "partner_short": "the research team",
        "prompt": "prompt_firms_crosssection_SHORT_v0.5.md",
        "prompt_version": "firms_crosssection_SHORT v0.5",
        "mcq": FIRM_MCQ,
        "non_adopter": {"Tried it", "No"},
        "modules": {"A": "Why & why now (the decision)",
                    "B": "What happens next (expectations)",
                    "C": "Bigger picture & policy",
                    "D": "Deeper outcomes (jobs, workers, productivity)"},
        "route_flag": None,
        "has_snapshot": True,
        "snapshot_kind": "firm",
        "company_capture": True,
        # has_live=True on ALL three waves: the fast spoken (live) arm is the DEFAULT
        # modality wherever that wave's own agent id is configured (per-wave secret
        # ELEVENLABS_AGENT_ID_<WAVE>; firms also accepts the legacy global one). Each
        # wave points at its OWN ElevenLabs agent, so no wave runs another's interview.
        "has_live": True,
        "page_title": "AI & your business — a short conversation",
        "banner": ("🔧 **Prototype / illustrative only.** A working demo of the AI "
                   "interview technology for the Resolution Foundation–LSE study. "
                   + _BANNER_TAIL),
    },
    "worker": {
        "label": "Cross-section of workers",
        "partner": None,
        "partner_short": "the research team",
        "prompt": "prompt_worker_wave_v0.1.md",
        "prompt_version": "worker_wave v0.1",
        "mcq": WORKER_MCQ,
        "non_adopter": {"Tried it, don't really now", "No"},
        "modules": {},                 # worker wave is linear — no rotating modules
        "route_flag": None,
        "has_snapshot": True,
        "snapshot_kind": "worker",
        "company_capture": False,
        "has_live": True,
        "has_demographics": True,
        "page_title": "AI & your work — a short conversation",
        "banner": ("🔧 **Prototype / illustrative only.** A working demo of the AI "
                   "interview technology for the Resolution Foundation–LSE study on "
                   "AI at work. " + _BANNER_TAIL),
    },
    "corporate": {
        "label": "Corporate partner (all levels)",
        "partner": "your organisation",
        "partner_short": "your organisation",
        "prompt": "prompt_corporate_alllevels_v0.1.md",
        "prompt_version": "corporate_alllevels_TWOSTAGE v0.5",
        "mcq": CORP_MCQ,
        "non_adopter": {"Tried it, don't really now", "No"},
        # modules are per-track; the app picks from the routed track's pool
        "track_modules": {
            "A": {"A1": "How it got there: agency & adaptation",
                  "A2": "What's changed: outcomes for you"},
            "B": {"B1": "Deployment strategy: what, why, why now",
                  "B2": "Workforce adaptation as you see it"},
        },
        "route_flag": {"Just myself": "A", "For a team, function or wider": "B",
                       "Both": "Both"},
        "has_snapshot": False,         # employer gets aggregated read-out only
        "snapshot_kind": None,
        "company_capture": False,
        "has_live": True,
        "page_title": "AI & your work — a short conversation",
        "banner": ("🔧 **Prototype / illustrative only.** A working demo of the AI "
                   "interview technology for the Resolution Foundation–LSE study. "
                   "Your individual answers would be confidential to the research "
                   "team — your employer would see only an aggregated, anonymised "
                   "summary. " + _BANNER_TAIL),
    },
}

DEFAULT_WAVE = "firms"

# Per-wave passcodes. Overridable per wave via Streamlit secrets keys
# PASSCODE_FIRMS / PASSCODE_WORKER / PASSCODE_CORPORATE (see clients.wave_passcode);
# these are the fallback defaults if a secret isn't set. Different per version so
# each audience can be given only their own.
DEFAULT_PASSCODES = {
    "firms": "bcc-demo",         # already shared for the BCC link — kept
    "worker": "rf-team",
    "corporate": "natwest-demo",
}


def get_wave_param(params):
    """Return a valid wave key from ?wave=, or None (→ show the menu)."""
    w = params.get("wave") if params else None
    return w if w in WAVES else None


def prompt_path(wave: dict) -> Path:
    """Bundled copy first (deployed repo), then the source-of-truth guides dir."""
    bundled = APP_DIR / wave["prompt"]
    return bundled if bundled.exists() else GUIDES_PROMPTS / wave["prompt"]


def is_non_adopter(wave: dict, mcq: dict) -> bool:
    return mcq.get("ai_use") in wave["non_adopter"]


def render_captured_vars(wave: dict, mcq: dict) -> str:
    lines = []
    for key, label, _opts, _kind in wave["mcq"]:
        val = mcq.get(key)
        if isinstance(val, list):
            val = ", ".join(val) if val else "none"
        if val:
            lines.append(f"- {label}: {val}")
    return "\n".join(lines) if lines else "- (none captured)"


# --- Passcode (shared) -----------------------------------------------------
# resolved in clients.app_passcode()
