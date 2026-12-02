"""Small, explicit demo grammar. Production callers can supply exact triples."""
import re

from .models import Fact


def extract_facts(content: str, subject: str = "You") -> list[Fact]:
    facts = []
    patterns = [
        (r"(?:I|[A-Z][\w-]*)\s+(?:now\s+)?(?:live|lives|moved|relocated|reside|resides)\s+(?:in|to)\s+(.+)", "lives_in"),
        (r"(?:I|[A-Z][\w-]*)\s+(?:now\s+)?(?:work|works)\s+(?:at|for)\s+(.+)", "works_at"),
        (r"(?:my|[\w-]+'s)\s+(?:new\s+)?favorite\s+(beverage|color|food|language)\s+is\s+(.+)", None),
        (r"(?:my|[\w-]+'s)\s+name\s+is\s+(.+)", "name"),
    ]
    for sentence in re.split(r"[.!?;\n]+", content):
        sentence = sentence.strip()
        for pattern, predicate in patterns:
            match = re.fullmatch(pattern, sentence, re.I)
            if not match:
                continue
            first = sentence.split()[0]
            owner = subject if first.casefold() in {"i", "my"} else first.removesuffix("'s")
            value = match.group(1) if predicate else match.group(2)
            relation = predicate or f"favorite_{match.group(1).lower()}"
            facts.append(Fact(subject=owner, predicate=relation, object=value.strip()))
            break
    return facts

