"""One assignment. Keep the source and restoration ledger local to the caller."""
import json
from pathlib import Path
from collections import Counter

from .catalog import ROOT, rule_view
from .validate_glossary import validate_candidate_conflicts, validate_display_conflicts
from .glossary_placeholder import GlossaryPlaceholderEngine, PROTECTED_SPAN_RE


class Assignment:
    def __init__(self, root=ROOT, snapshot=None):
        if not (Path(root) / "manifest.json").is_file():
            raise ValueError("Expected a native v4 glossary directory")
        data = rule_view(root)
        conflicts = validate_candidate_conflicts(data) + validate_display_conflicts(data)
        if conflicts:
            raise ValueError(conflicts[0])
        self.engine = GlossaryPlaceholderEngine(data)
        self.people = {r["id"]: r for r in self.engine.active_entries
                       if r["category"] == "character" and "entity_id" not in r}
        self.voices = {r["entity_id"]: r for r in data["character_voices"]}
        # Confirm only a documented address, never all aliases of Yuuki.
        gated = [r for r in self.engine.active_entries
                 if r.get("subtype") == "protagonist_nickname" and r.get("mode") == "context_gated"]
        self.addresses = {
            eid: {r["id"] for r in gated if r.get("speaker_hint") == person["en"]
                  and f"({r['jp']})" in (self.voices.get(eid, {}).get("calls_yuuki") or "")}
            for eid, person in self.people.items()
        }
        self.snapshot = snapshot
        self.gaps = {}
        self.original = {}
        self.line_keys = set()
        self.prompt = {"lines": {}, "speakers": {}, "terms": {}, "tokens": {}}

    def payload(self):
        """Compact JSON for the worker, excluding private audit data and unused sections."""
        return json.dumps({k: v for k, v in self.prompt.items() if v},
                          ensure_ascii=False, separators=(",", ":"))

    def add(self, line_id, source, *, speaker=None, unit=None, comment_target=None,
            confirmed_mentions=(), context="dialogue"):
        """Supply only independently confirmed attribution. Regex keys stay outside translation."""
        if not isinstance(line_id, (str, int)) or isinstance(line_id, bool):
            raise ValueError("Expected a string or integer line ID")
        if line_id in self.original or str(line_id) in self.line_keys:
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
            if not info and not comment_target and context == "dialogue":
                owner = self.snapshot.get("comment_sources", {}).get(str(unit))
            if comment_target:
                member = self.snapshot["comment_members"].get(str(unit), {}).get(str(comment_target))
                if member is None:
                    if not self.people.get(owner, {}).get("members"):
                        owner = None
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
                    if speaker not in self.voices:
                        self.gaps[("character", speaker)] = "missing guidance"
                    for key in ("pronoun", "self_ref_style"):
                        if person.get(key):
                            profile[key] = person[key]
                    voice = self.voices.get(speaker, {})
                    for key in ("tone", "calls_yuuki", "tl_guidance"):
                        if voice.get(key):
                            profile[key] = voice[key]
                self.prompt["speakers"][speaker] = profile
        addresses = self.addresses.get(speaker) if context == "dialogue" else None
        mentions = set(confirmed_mentions)
        # BondStory_1124 links Uzuki's comparison and the Mio pairing to Rin Shibuya.
        # Do not activate the same spelling elsewhere in a mixed line.
        if (context == "dialogue" and speaker == 1060 and 1130 not in mentions
                and source.count("リン") == 1
                and any(cue in source.replace("\\n", "") for cue in (
                    "私もリンちゃんみたいな必殺技", "リンちゃんミオちゃん二人に負けない"))):
            addresses = addresses | {2100}
        sub = self.engine.substitute(source, context=context, active_entry_ids=addresses,
                                     active_entity_ids=mentions)
        cautions = sub.unconfirmed
        self.line_keys.add(str(line_id))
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
        if context in ("ui", "profile", "unit_name"):
            expected = Counter(item.token for item in sub.ledger)
            if any(value.count(token) != count for token, count in expected.items()):
                return {"line": line_id, "hold": "structured token count changed"}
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
