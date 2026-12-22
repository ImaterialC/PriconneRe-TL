# Canonical Glossary v4 integration guide

For Leave-it-to-Mimi and Misora-Editor maintainers. Start with [manifest.json](manifest.json). [CONTRACT.md](CONTRACT.md) defines runtime behavior. The [Python reference](../../tools/glossary) is executable from the repository root. Consumers can port it or use a pinned checkout locally.

## What to ship

Pin a single revision of the manifest, all nine files it names and the matching tools. Validate a staged copy before switching revisions. Keep the last working revision if a file is missing or validation fails. Keep game data local. Rebuild the derived lookup on either a DB or glossary change. Record the revision and DB fingerprint with each job so a retry uses the same inputs.

| Domain | Responsibility |
| --- | --- |
| [characters](characters.json) | Stable integer identities, aliases, group members and embedded voice guidance |
| [nicknames](nicknames.json) | Forms of address and their linked identities |
| [guilds](guilds.json), [locations](locations.json), [terms](terms.json) | Domain vocabulary |
| [variants](variants.json) | Costume labels |
| [units](units.json) | Reviewed reference cards and exceptions |
| [rules](rules.json), [honorifics](honorifics.json) | Matching safeguards and suffix slots |

Use `catalog.domains("locations")` for an isolated lookup. Full validation and the reference worker load rules locally. Only the selected context goes to the model. Retire any dependency on a published `glossary.json` or a separate voice registry. The schema checks an internal projection produced by `catalog.rule_view()`. Keep glossary IDs, game unit IDs and source line IDs separate.

## Reference round trip

Run this from the repository root with a local game DB. The identity echo exercises restoration without calling a model. In production submit only `payload` and pass the translated masked value back to the same assignment.

```python
from tools.glossary.units import resolve
from tools.glossary.worker import Assignment

snapshot = resolve("master_cdb_derived.db")
batch = Assignment(snapshot=snapshot)
key = "アンナ"
batch.add("demo", key, unit=113201)
payload = batch.payload()
assert not batch.gaps, batch.gaps
masked = batch.prompt["lines"]["demo"]["text"]
result = batch.finish("demo", key, masked)
assert "hold" not in result, result
print(result)
```

1. Resolve DB cards by exact reference or reviewed exception, then unique base, kana and actor evidence. For Anna 113201 and Nephi Nela 138201 check the resolved owner separately from the display label. If only a costume suffix is unknown, keep the voice and send the label for review. Never backfill seasonal lists.
2. Create one assignment per batch. Use unique line IDs and retain the original key, ledger and source binding locally. JSON object keys become strings. Reject missing, repeated or unsolicited response IDs. Preserve regex lines outside the model call.
3. A speaker is the individual speaking that line. Pass an independently attributed glossary ID as `speaker`, or the source card as `unit`. Pass the actual group member target as `comment_target`. Dialogue-only `comment_sources` do not create unit names. With no reliable attribution omit both IDs. Review `gaps` and continue without an invented persona.
4. Supply `confirmed_mentions` only for identities established in this line. A mention does not identify the speaker. Never copy a prior dump's confirmations or infer identity from adjacent lines. Unconfirmed matches stay visible for review.
5. Preserve every token verbatim. On `hold`, keep the original record unchanged. On `flags`, retain the restored candidate for review. Otherwise accept `value` subject to consumer checks. Use `fix_name` only for an entire literal name field. Log `before` for an automatic correction and route singular `flag` to review. Never apply a global replacement across prose.

## Consumer responsibilities

**Mimi** should bind each extracted record to its table, primary key, original JP and source revision. For home comments pass unit_id and target_unit_id. For guildhouse pass unit_id. Use context `unit_name`, `ui` or `profile` for structured values. Keep the left-hand XUnity key immutable. Verify the source binding before applying a value and retain undo data.

**Misora** should bind each line to its story and stable line identifier. Resolve speakers from script metadata or a verified cast mapping. Keep the displayed label separate from identity. Narration, choices and unidentified NPCs may have no speaker. Protect game tags and line breaks, show gaps and flags in review, and verify the original story revision before applying edits.

## Acceptance checks

Run the commands in [Local checks](CONTRACT.md#local-checks). Use [conformance vectors](conformance_vectors.json) and [native regression tests](../../tools/glossary/test_v4.py) when porting. Test an unknown costume, group member, ambiguous Rin, ordinary snow, unknown NPC, repeated line ID, broken placeholder and changed key. A passing masked echo checks integrity only. Review actual translations with each consumer before bulk application.
