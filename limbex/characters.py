"""Which character an asset is named after, from the game's own name table (ScenarioModelCodes: every speaking
character, with its name per language). Partner sheets and clips start with the character's name
("CromerS5_SDAtlas", "Meursault_Cassetti_S1"); only the first word or two of a name are matched, so ordinary words
later in a name ("New Sprite Atlas") never are. The game's asset spelling can be a letter off (Cromer/Kromer)."""
import re

WORD = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])")


def _close(a, b):
    """Equal, or (both 5+ letters) one edit apart."""
    if a == b:
        return True
    if min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i + (len(a) == len(b)):] == b[i + 1:]


def _norm(s):
    return re.sub(r"[^a-z]", "", (s or "").lower())


def names(loc, table="ScenarioModelCodes"):
    """{code: {lang: name}} from load_loc output."""
    out = {}
    for lang, tables in loc.items():
        for code, e in (tables.get(table) or {}).items():
            if e.get("name"):
                out.setdefault(code, {})[lang] = e["name"]
    return {c: n for c, n in out.items() if n.get("en")}


class Characters:
    def __init__(self, names):
        """names: {code: {lang: display name}}."""
        self.index = {}
        for n in names.values():
            k = _norm(n.get("en"))
            if len(k) >= 4:
                self.index.setdefault(k, n)

    @classmethod
    def from_loc(cls, loc):
        return cls(names(loc))

    def find(self, asset_name, exclude=()):
        """-> {lang: name} of the character asset_name is named after, or None. exclude: her own names."""
        allw = [w.lower() for w in WORD.findall(asset_name or "")]
        words = allw[:2]
        heads = [w for w in (words[:1] + ["".join(words[:2])] if len(words) > 1 else words) if len(w) >= 4]
        mine = [m for m in (_norm(x) for x in exclude) if m]
        # a name that mentions her anywhere is hers ("buffet_sinclair_idle" in a Sinclair identity)
        pairs = allw + ["".join(allw[i:i + 2]) for i in range(len(allw) - 1)]
        if any(_close(w, m) for w in pairs for m in mine):
            return None
        for h in reversed(heads):  # the longer head first: "donquixote" before "don"
            for k, n in self.index.items():
                # a letter off only for one long word (Cromer/Kromer); "pivot"/"Pilot", "f"+"palette" are not names
                if h == k or h == words[0] and len(h) >= 6 and _close(h, k):
                    return n
        return None
