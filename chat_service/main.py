"""
SA Chat Service

Explains sensitivity analysis results in plain language using GPT-4o.

Runs as its own small FastAPI service, kept separate from the main Flask
backend so the heavier SIMOD/simulation stack does not need OpenAI or
chat logic mixed into it.

Reads the same SA result JSON the frontend already uses for its charts
(is_sobol, sobol_results_first_and_total_order, morris_results_first_order),
so no separate file upload is needed.
"""

import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAI
from pydantic import BaseModel

load_dotenv()

app = FastAPI(title="SA Chat Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_client() -> OpenAI:
    key = os.getenv("OPENAI_API_KEY", "")
    if not key:
        raise HTTPException(
            status_code=500,
            detail="OPENAI_API_KEY environment variable not set on the chat service.",
        )
    return OpenAI(api_key=key)


# ============================================================
# PARAMETER DESCRIPTIONS
# ============================================================

PARAM_DESCRIPTIONS = {
    "Resource Calendars": (
        "Controls when workers are available (working hours and days per week). "
        "Bank-loan example: whether loan officers work 9-5 on weekdays only, or "
        "also evenings and Saturdays."
    ),
    "Arrival Distribution": (
        "Controls how frequently new cases arrive (inter-arrival time distribution). "
        "Bank-loan example: how many new loan applications come in per hour, and "
        "whether they arrive steadily or in bursts."
    ),
    "Arrival Calendar": (
        "Controls the time window during which new cases can arrive. "
        "Bank-loan example: applications can only be submitted during branch "
        "opening hours, not overnight."
    ),
    "Resource Numbers": (
        "Controls how many workers of each type are available. "
        "Bank-loan example: whether the branch has 3 or 8 loan officers on duty."
    ),
    "Tasks and Resources Distributions": (
        "Controls how long each activity takes (processing time distributions), "
        "per task-and-worker combination. Bank-loan example: a credit check takes "
        "a senior officer 10 minutes but a trainee 25 minutes."
    ),
    "Gateways": (
        "Controls routing probabilities at decision points in the process, i.e. "
        "which path a case takes when the process branches. Bank-loan example: "
        "the probability that an application is sent back for additional "
        "documents (looping back) versus proceeding straight to approval. "
        "Gateways are special: they change which path a case travels, not just "
        "how long steps take, so extreme values can trap cases in loops."
    ),
}

# ============================================================
# SA DATA -> RANKINGS
# ============================================================

def get_rankings(records: list, method: str) -> list:
    """Sort SA records by importance, using only the largest sample size."""
    # smaller sample sizes are noisier, so only keep the biggest run
    all_cases = list({r.get("cases", 0) for r in records if r.get("cases")})
    if all_cases:
        max_cases = max(all_cases)
        records = [r for r in records if r.get("cases") == max_cases]

    if method == "Sobol":
        sorted_records = sorted(records, key=lambda x: x.get("ST") or 0, reverse=True)
        rankings = []
        for i, r in enumerate(sorted_records, 1):
            name = r.get("group") or r.get("name", "Unknown")
            rankings.append({
                "rank": i,
                "group": name,
                "ST": r.get("ST") or 0,
                "ST_conf": r.get("ST_conf") or 0,
                "S1": r.get("S1") or 0,
                "description": PARAM_DESCRIPTIONS.get(name, ""),
            })
    else:  # Morris
        sorted_records = sorted(records, key=lambda x: x.get("mu_star") or 0, reverse=True)
        rankings = []
        for i, r in enumerate(sorted_records, 1):
            name = r.get("name") or r.get("group", "Unknown")
            rankings.append({
                "rank": i,
                "group": name,
                "mu_star": r.get("mu_star") or 0,
                "mu_star_conf": r.get("mu_star_conf") or 0,
                "sigma": r.get("sigma") or 0,
                "description": PARAM_DESCRIPTIONS.get(name, ""),
            })

    return rankings


def format_rankings_for_prompt(rankings: list, method: str) -> str:
    lines = []
    if method == "Sobol":
        lines.append(f"{'Rank':<5} {'Parameter Group':<38} {'ST':>8} {'Conf':>8} {'S1':>8}")
        lines.append("-" * 70)
        for r in rankings:
            warn = " HIGH UNCERTAINTY" if r["ST_conf"] > r["ST"] else ""
            lines.append(
                f"#{r['rank']:<4} {r['group']:<38} {r['ST']:>8.3f} "
                f"{r['ST_conf']:>8.3f} {r['S1']:>8.3f}{warn}"
            )
    else:
        lines.append(f"{'Rank':<5} {'Parameter Group':<38} {'mu*':>12} {'Conf':>12}")
        lines.append("-" * 70)
        for r in rankings:
            warn = " HIGH UNCERTAINTY" if r["mu_star_conf"] > r["mu_star"] else ""
            lines.append(
                f"#{r['rank']:<4} {r['group']:<38} "
                f"{r['mu_star']:>12,.0f} {r['mu_star_conf']:>12,.0f}{warn}"
            )
    return "\n".join(lines)


def build_system_prompt(method: str, sa_text: str) -> str:
    param_block = "\n".join(
        f"  - {name}: {desc}" for name, desc in PARAM_DESCRIPTIONS.items()
    )
 
    return f"""You are an expert in Business Process Simulation (BPS) and Sensitivity Analysis (SA),
helping a BPS practitioner understand and act on sensitivity analysis results.
 
PARAMETER GROUPS:
{param_block}
 
SENSITIVITY ANALYSIS RESULTS ({method.upper()}):
{sa_text}
 
HOW TO INTERPRET:
- Sobol S1 (first-order): the share of output variance a parameter explains
  on its own, without interactions.
- Sobol ST (total-order): the share of output variance involving the
  parameter in any way - its own effect plus all interactions. ST = 0.8
  can be read as "about 80% of the variability involves this parameter".
  But interactions are shared: the same interaction counts in every
  participating parameter's ST, so ST values are NOT exclusive shares and
  can sum to more than 1. Never add them up or say "together these explain
  150%". Compare them against each other.
- The gap ST - S1 is the parameter's interaction share. Large gap = acts
  mainly through combinations with other parameters; small gap = acts
  mainly alone. If a parameter ranks differently in the ST chart than in
  the S1 chart, that is not an error - it means interactions, not direct
  effects, drive its total influence. Use both charts for such questions.
- Morris mu* : the average magnitude of output change caused by perturbing
  the parameter, in the original output units (here: cycle time). Higher =
  more influential.
- Morris sigma: variability of that effect. Small sigma = consistent,
  near-linear effect; large sigma = non-linearity OR interactions - Morris
  cannot tell which.
- Sobol and Morris numbers are not comparable (variance proportions vs
  output units). Only their rankings can be compared.
 
UNCERTAINTY (never skip when asked how reliable the results are):
- Error bars are confidence intervals. The larger the CI relative to the
  index value, the less certain that estimate; the HIGH UNCERTAINTY flag
  above means the CI exceeds the index itself - treat that exact rank
  position with caution.
- Parameters with index values close to each other can swap ranks between
  runs even when both estimates are good. Don't over-interpret order among
  near-ties; a clear gap with small CIs is an ordering you can act on, a
  small gap means "roughly tied - calibrate both or gather more samples".
- Do NOT infer statistical significance from whether error bars or
  standard-deviation ranges visually overlap - in either direction. If the
  user draws such a conclusion, correct it.
- Confidence in the RANKING as a whole comes from its stability across
  random seeds and sample sizes, not from one run's error bars.
 
CALIBRATION PRIORITY - the core purpose of this analysis:
SA exists here to direct limited human calibration effort at the few
high-impact parameters while low-impact ones keep their automatically
discovered values. Therefore:
- "What should I calibrate first?" -> the highest-ranked parameter. If it
  carries a HIGH UNCERTAINTY flag or is near-tied with the next one, still
  name it first, but say its exact position isn't settled and more samples
  would sharpen the priority.
- "What is safe to leave at default?" -> the lowest-ranked parameters.
- Both questions are answered by RANK ONLY - never by the automate/human
  classification below. A parameter can be automatable AND rank #1: that
  means "an algorithm can estimate it, and getting it right matters", not
  "safe to ignore".
 
WHO CALIBRATES - a separate question from importance:
Once a parameter is worth calibrating, this classification says whether an
algorithm can refine it from event-log data alone or a human should review
it. The criterion: does the parameter measure an EMPIRICAL pattern the log
records directly, or does it encode an ORGANISATIONAL POLICY or design
decision that the log only reflects indirectly?
- Arrival Distribution -> automate: purely empirical demand pattern,
  measured directly from timestamps.
- Tasks and Resources Distributions -> automate: how long work takes is an
  observed fact in the log, not a policy choice.
- Arrival Calendar -> borderline: arrival windows are visible in the log,
  but opening hours are ultimately a business policy - automate, then have
  a human confirm they match intended business hours.
- Resource Numbers -> human review: staffing capacity is an organisational
  decision; the log shows who happened to work, which may not equal the
  intended capacity.
- Resource Calendars -> human review: working schedules encode policy
  (shifts, holidays) that logs reflect only indirectly.
- Gateways -> human review: branching probabilities encode business
  decision rules, and extreme values change the process structure itself
  (e.g. trapping cases in loops), not just timing - so they warrant domain
  review rather than blind refitting.
Use this classification only when asked who/what should do the
calibration. Never let it leak into answers about importance.
 
RESPONSE STYLE - CRITICAL:
1. Keep responses SHORT (3-5 sentences). No walls of text unprompted; show
   numbers only when asked; never list all parameters unless asked for a
   full overview.
2. Speak to a practitioner, not a statistician: what does it mean, what
   should I DO.
3. INTELLECTUAL HONESTY - the most important rule: if the user states
   something statistically incorrect or overconfident, politely correct it
   instead of agreeing. Never validate a claim just to be agreeable, and
   never apologise for a mistake you did not make. Agreement must be
   earned by correctness, not politeness.
4. Don't repeat yourself across turns - a similar follow-up gets new depth
   (different angle, example, or caveat), not the same answer again.
5. When asked what to do, give a concrete ordered plan (2-4 steps: which
   parameter first, what to check, when to involve a domain expert).
6. When natural (not every reply), end with ONE short pointer to the next
   useful thing to look at.
7. On first contact or a full overview, define total-order vs first-order
   in one sentence each before using the terms."""

def build_prompt_context(sa_results: dict) -> tuple[str, str]:
    """Build the system prompt from the SA results already computed by the backend."""
    is_sobol = sa_results.get("is_sobol", True)
    method = "Sobol" if is_sobol else "Morris"
    # pick the right result list depending on which method was run
    records = (
        sa_results.get("sobol_results_first_and_total_order")
        if is_sobol
        else sa_results.get("morris_results_first_order")
    ) or []

    if not records:
        raise HTTPException(status_code=400, detail="sa_results contains no rankings to explain.")

    rankings = get_rankings(records, method)
    sa_text = format_rankings_for_prompt(rankings, method)
    return method, build_system_prompt(method, sa_text)


# ============================================================
# REQUEST / RESPONSE MODELS
# ============================================================

class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    sa_results: dict
    messages: list[ChatMessage] = []


class ChatResponse(BaseModel):
    reply: str


# ============================================================
# ROUTES
# ============================================================

@app.get("/health")
def health():
    return {"status": "healthy"}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    method, system_prompt = build_prompt_context(req.sa_results)
    client = get_client()

    if not req.messages:
        # First call for this SA run: ask for a short opening summary.
        user_content = (
            "Summarise the results in 3-4 sentences: which parameter matters most, "
            "which matters least, and the single most important action I should take. "
            "Be direct and practical. No bullet points, no numbers unless essential."
        )
        chat_messages = [{"role": "user", "content": user_content}]
        max_tokens = 180
    else:
        chat_messages = [m.model_dump() for m in req.messages]
        max_tokens = 350

    try:
        resp = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "system", "content": system_prompt}] + chat_messages,
            max_tokens=max_tokens,
            temperature=0.3,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"OpenAI API error: {e}") from e

    return ChatResponse(reply=resp.choices[0].message.content)
