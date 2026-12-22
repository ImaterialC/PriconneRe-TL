"""One assignment. Keep the source and restoration ledger local to the caller."""
from .catalog import ROOT, domains
from .glossary_placeholder import GlossaryPlaceholderEngine, PROTECTED_SPAN_RE


class Assignment:
    def __init__(self, root=ROOT, snapshot=None):
        self.engine = GlossaryPlaceholderEngine.from_file(root)
        self.people = {r["id"]: r for r in domains("characters", root=root)["characters"]
                       if "entity_id" not in r and r.get("status", "active") == "active"}
        self.snapshot = snapshot
        self.gaps = {}
        self.original = {}
        self.prompt = {"lines": {}, "speakers": {}, "terms": {}, "tokens": {}}

    def add(self, line_id, source, *, speaker=None, unit=None, comment_target=None,
            confirmed_mentions=(), context="dialogue"):
        """Supply only independently confirmed attribution. Regex keys stay outside translation."""
        if line_id in self.original:
            raise ValueError("Duplicate line ID")
        if source.startswith(("r:", "sr:")):
            return
        if comment_target and unit is None:
            raise ValueError("A comment target needs a source unit")
        if unit is not None:
            if self.snapshot is None:
                raise ValueError("Unit attribution requires a DB snapshot")
            info = self.snapshot["units"].get(str(unit), {})
            owner = info.get("owner")
            if comment_target:
                member = self.snapshot["comment_members"].get(str(unit), {}).get(str(comment_target))
                if member is None:
                    self.gaps[("target", unit, comment_target)] = "unconfirmed member"
                else:
                    owner = member
            if owner is None or (speaker is not None and speaker != owner):
                self.gaps[("unit", unit)] = info.get("reason", "missing unit") if owner is None else "conflicting attribution"
                speaker = None
            else:
                speaker = owner
        if speaker is not None:
            person = self.people.get(speaker)
            if not person:
                self.gaps[("character", speaker)] = "unknown identity"
                speaker = None
            elif context == "dialogue":
                profile = {"en": person["en"]}
                if not person.get("members"):
                    if "voice" not in person:
                        self.gaps[("character", speaker)] = "missing guidance"
                    for key in ("pronoun", "self_ref_style"):
                        if person.get(key):
                            profile[key] = person[key]
                    voice = person.get("voice", {})
                    for key in ("tone", "calls_yuuki", "tl_guidance"):
                        if voice.get(key):
                            profile[key] = voice[key]
                self.prompt["speakers"][speaker] = profile
        sub = self.engine.substitute(source, context=context,
                                     active_entity_ids=set(confirmed_mentions))
        cautions = sub.unconfirmed
        self.original[line_id] = source, speaker, context, sub, cautions
        line = {"text": sub.masked_jp}
        if speaker and context == "dialogue":
            line["speaker"] = speaker
        if cautions:
            line["unconfirmed"] = cautions
        self.prompt["lines"][line_id] = line
        for item in sub.ledger:
            self.prompt["tokens"][item.token] = item.en + (item.slot_en or "")
        for term in sub.active_unmasked_terms:
            self.prompt["terms"][term["id"]] = [term["jp"], term["en"]]

    def finish(self, line_id, key, value):
        """Check a translated XUnity value. Never emit an edited key."""
        if line_id not in self.original or self.original[line_id][0] != key:
            return {"line": line_id, "hold": "unknown line or changed key"}
        source, speaker, context, sub, cautions = self.original[line_id]
        if not isinstance(value, str) or not value.strip() or any(c in value for c in "=\r\n"):
            return {"line": line_id, "hold": "invalid XUnity value"}
        report = self.engine.verify_and_restore(
            value, sub.ledger, context=context, speaker_id=speaker,
            active_unmasked_terms=sub.active_unmasked_terms, stutter_skips=sub.stutter_skips)
        if report.hard_errors:
            return {"line": line_id, "hold": report.hard_errors}
        if PROTECTED_SPAN_RE.findall(source) != PROTECTED_SPAN_RE.findall(report.restored_en):
            return {"line": line_id, "hold": "protected spans changed"}
        flags = list(dict.fromkeys(report.soft_flags + report.avoid_warnings))
        if cautions:
            flags.append("Review ambiguous reference: " + ", ".join(cautions))
        return {"line": line_id, "value": report.restored_en, "flags": flags}

    def fix_name(self, line_id, source, value):
        """Only for an entire literal name field. An avoid list alone is not approval."""
        result = {"line": line_id, "value": value}
        if source.startswith(("r:", "sr:")):
            return result
        if not isinstance(value, str):
            return dict(result, flag="invalid name field")
        rows = self.engine.active_entries
        matches = [r for r in rows if source in (r["jp"], *r.get("aliases_jp", []))]
        if len(matches) != 1:
            return dict(result, flag="ambiguous or unknown name")
        row = matches[0]
        if value == row["en"]:
            return result
        # Only literal avatar fields with a mandatory, unambiguous spelling.
        competing = any(other["en"].casefold() == value.casefold() or
                        (other["id"] != row["id"] and any(
                            bad.casefold() == value.casefold() for bad in other.get("avoid", [])))
                        for other in rows)
        if (row["category"] == "character" and row.get("subtype") == "avatar_name"
                and row.get("mode") == "auto" and row.get("enforce") == "error"
                and "entity_id" not in row and row["jp"] == source
                and value in row.get("avoid", []) and not competing
                and all(word.isalpha() for word in (value, row["en"]))):
            checked = self.fix_name(line_id, source, row["en"])
            if "flag" not in checked:
                return dict(checked, before=value)
        return dict(result, flag="review name in context")
