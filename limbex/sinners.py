"""The 12 sinners. Game ids: identity = 1<nn><xx> (e.g. 10808), E.G.O = 2<nn><xx> (e.g. 20803)."""
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Sinner:
    nn: str          # two-digit sinner number, "08"
    key: str         # cli name, "ishmael"
    name: str        # display name
    speaker: str     # story-script speaker ('model') name, Korean in every language's files
    spellings: tuple  # how asset names spell them (the game is inconsistent)

    @property
    def identity_prefix(self):
        return "1" + self.nn

    @property
    def ego_prefix(self):
        return "2" + self.nn

    @property
    def alt(self):
        """Regex alternation of the name's spellings (use with (?i))."""
        return "|".join(re.escape(s) for s in self.spellings)


SINNERS = [
    Sinner("01", "yisang", "Yi Sang", "이상", ("YiSang", "Yi_Sang")),
    Sinner("02", "faust", "Faust", "파우스트", ("Faust",)),
    Sinner("03", "donquixote", "Don Quixote", "돈키호테", ("DonQuixote", "Don_Quixote")),
    Sinner("04", "ryoshu", "Ryōshū", "료슈", ("Ryoshu",)),
    Sinner("05", "meursault", "Meursault", "뫼르소", ("Meursault", "Merusault")),
    Sinner("06", "honglu", "Hong Lu", "홍루", ("HongLu", "Hong_Lu")),
    Sinner("07", "heathcliff", "Heathcliff", "히스클리프", ("Heathcliff", "Heathclif")),
    Sinner("08", "ishmael", "Ishmael", "이스마엘", ("Ishmael", "Ishmeal", "Ismael")),
    Sinner("09", "rodion", "Rodion", "로쟈", ("Rodion", "Rodya")),
    Sinner("10", "sinclair", "Sinclair", "싱클레어", ("Sinclair",)),
    Sinner("11", "outis", "Outis", "오티스", ("Outis",)),
    Sinner("12", "gregor", "Gregor", "그레고르", ("Gregor",)),
]
BY_KEY = {s.key: s for s in SINNERS}


def pick(text):
    """'ishmael', '8', 'Hong Lu', 'all' or a comma list -> [Sinner]. Raises ValueError on anything unknown."""
    if text.strip().lower() in ("all", "*", "everyone"):
        return list(SINNERS)
    out = []
    for part in text.split(","):
        p = re.sub(r"[^a-z0-9]", "", part.lower())
        if not p:
            continue
        hit = BY_KEY.get(p) or next((s for s in SINNERS if p.isdigit() and int(p) == int(s.nn)), None) \
            or next((s for s in SINNERS if s.key.startswith(p)), None)
        if not hit:
            raise ValueError(f"unknown sinner: {part.strip()!r}")
        if hit not in out:
            out.append(hit)
    return out
