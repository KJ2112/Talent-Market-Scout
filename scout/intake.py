import re

from scout.models import COUNTRIES, HiringRequest, IntakeDecision, Market, Question

PLACES = {
    "bengaluru": ("Bangalore", "in"), "bangalore": ("Bangalore", "in"),
    "mumbai": ("Mumbai", "in"), "pune": ("Pune", "in"), "hyderabad": ("Hyderabad", "in"),
    "delhi": ("Delhi", "in"), "new delhi": ("Delhi", "in"), "chennai": ("Chennai", "in"),
    "austin": ("Austin, Texas", "us"), "dallas": ("Dallas, Texas", "us"),
    "houston": ("Houston, Texas", "us"), "texas": ("Texas", "us"),
    "new york": ("New York", "us"), "nyc": ("New York", "us"),
    "san francisco": ("San Francisco", "us"), "seattle": ("Seattle", "us"),
    "london": ("London", "gb"), "toronto": ("Toronto", "ca"),
    "sydney": ("Sydney", "au"), "singapore": ("Singapore", "sg"),
}
COUNTRY_NAMES = {
    "india": "in", "united states": "us", "usa": "us", "u.s.": "us",
    "united kingdom": "gb", "uk": "gb", "canada": "ca", "australia": "au",
    "germany": "de", "france": "fr", "netherlands": "nl", "spain": "es",
    "italy": "it", "new zealand": "nz", "brazil": "br", "mexico": "mx",
    "south africa": "za", "poland": "pl", "switzerland": "ch", "belgium": "be",
    "austria": "at", "singapore": "sg",
}
VAGUE = {"engineer", "developer", "consultant", "manager", "analyst", "designer",
         "specialist", "associate", "intern", "tech", "something technical", "any",
         "whatever", "not sure", "idk", "any engineer", "anywhere", "remote"}
TITLES = {
    "data analyst": ["Data Analyst", "Business Intelligence Analyst", "BI Analyst"],
    "software engineer": ["Software Engineer", "Software Developer", "Application Developer"],
    "backend engineer": ["Backend Engineer", "Backend Developer", "Back End Engineer"],
    "mechanical engineer": ["Mechanical Engineer", "Mechanical Design Engineer"],
    "civil engineer": ["Civil Engineer", "Civil Design Engineer"],
    "data engineer": ["Data Engineer", "Analytics Engineer"],
}
ROLE_QUESTION = "What kind of role are you hiring for, such as Software Engineer or Civil Engineer?"
LOCATION_QUESTION = "Which city and country should I search, or should the search cover a whole region?"


def normalize(value: str) -> str:
    return " ".join(re.findall(r"[a-z0-9+#]+", value.casefold()))


def confirms_texas(location: str, answer: str) -> bool:
    return location.casefold() == "texas" and normalize(answer) in {
        "texas", "tx", "texas us", "texas usa", "texas united states",
        "statewide", "whole state", "the whole state", "entire state", "all of texas",
    }


def baseline(request: HiringRequest, *, statewide: bool = False) -> IntakeDecision:
    role, location, country = request.role.strip(), request.location.strip(), ""
    key = location.casefold()
    region = key.split(",")[0].strip()
    suffix = key.split(",")[-1].strip()
    known = PLACES.get(key) or PLACES.get(region)
    explicit_country = COUNTRY_NAMES.get(suffix) or (suffix if "," in key and suffix in COUNTRIES else "")
    if known and (not explicit_country or known[1] == explicit_country):
        if "," not in key or (explicit_country and key.count(",") == 1):
            location = known[0]
        country = known[1]
    elif explicit_country:
        country = explicit_country
    scope_confirmed = statewide or (
        bool(re.search(r"statewide|nationwide|whole state|across (the|all)|entire", location, re.I))
        or bool(re.search(r"statewide|nationwide|whole state|across (the|all)|entire", request.details, re.I))
    )
    if "texas" in key and scope_confirmed and (region == "texas" or not country):
        country, location = "us", "Texas"
    words = normalize(role).split()
    modifiers = {"senior", "junior", "lead", "principal", "staff", "entry", "level"}
    core_role = " ".join(word for word in words if word not in modifiers)
    questions = []
    if len(core_role) < 2 or core_role in VAGUE:
        questions.append(Question(field="role", prompt=ROLE_QUESTION))
    if not country or (location.casefold() == "texas" and not scope_confirmed):
        prompt = ("Which city in Texas? Enter Texas again for the whole state."
                  if location.casefold() == "texas" else LOCATION_QUESTION)
        questions.append(Question(field="location", prompt=prompt))
    return IntakeDecision(
        market=Market(
            role=role, location=location, country=country, seniority=request.seniority.strip(),
            work_mode=request.work_mode, currency=request.currency.strip().upper() or COUNTRIES.get(country, ""),
        ),
        questions=questions,
    )


def market_queries_location(market: Market) -> str:
    parts = [part.strip() for part in market.location.split(",")]
    if parts[-1].casefold() in COUNTRY_NAMES and len(parts) > 1:
        parts.pop()
    if parts[-1].casefold() == market.country and len(parts) > 1:
        parts.pop()
    return ", ".join(parts)
