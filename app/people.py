"""Names of actresses. One woman may stand in the data as 新名（旧名）, with or without a space, or in roman letters: never compare names with == ."""
import re

BRACKETS = re.compile(r"[（）()]")


def norm(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch not in " ・·　")


def name_keys(name: str) -> set[str]:
    """What the name can be found under: the whole and each part of 新名（旧名）."""
    return {key for key in map(norm, [name, *BRACKETS.split(name)]) if key}


def query_name(name: str) -> str:
    """The present name of 新名（旧名）."""
    return re.split(r"[（(]", name)[0].strip() or name.strip()
