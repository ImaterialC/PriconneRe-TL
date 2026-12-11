# Unit ID Mapping Audit

- Database source: https://raw.githubusercontent.com/ImaterialC/Kyouka-Reference/main/sample/master.db
- Downloaded SQLite bytes: 52,756,480
- unit_data rows inspected: 465
- unit_profile rows inspected: 362
- Japanese source PNGs: 352
- Existing English PNG paths in target Name tree: 128

## Mapping Result

| Status | Units |
|---|---:|
| MAPPED | 352 |
| NO_METADATA | 0 |
| AMBIGUOUS_METADATA | 0 |

The candidate texture key tested is unit_data.unit_id // 100. A texture ID is accepted only when all matching rows agree on one English name, one Japanese name, and one starting rarity. Profile values are checked independently; mismatches are listed below.

Style convention applied: starting rarity 1/2 = PINK; 3 = GOLDEN. Other rarity values are not silently mapped.

## Existing English Palette Audit

Hue-band counts include sufficiently saturated, non-transparent pixels. This is a first-pass classifier, not a complete visual-quality verdict.

| Palette classification | Files |
|---|---:|
| DOWNLOAD_ERROR | 5 |
| GOLDEN | 71 |
| PINK | 52 |

## Character Coverage Matrix

| Character | JP Pink IDs | JP Golden IDs | Existing English Pink IDs | Existing English Golden IDs | Unknown EN style IDs |
|---|---:|---:|---:|---:|---:|
| Aglaia | 0 | 1 | 0 | 1 | 0 |
| Aira | 0 | 1 | 0 | 0 | 0 |
| Akari | 1 | 0 | 1 | 0 | 0 |
| Akari (Angel) | 0 | 1 | 0 | 0 | 0 |
| Akari (Christmas) | 0 | 1 | 0 | 0 | 0 |
| Akino | 0 | 1 | 0 | 1 | 0 |
| Akino & Saren | 0 | 1 | 0 | 0 | 0 |
| Akino (Christmas) | 0 | 1 | 0 | 0 | 0 |
| Akino (Summer) | 1 | 0 | 0 | 0 | 0 |
| Almond Eye | 0 | 1 | 0 | 1 | 0 |
| Ameth | 0 | 1 | 0 | 0 | 0 |
| Ameth (Gunner) | 0 | 1 | 0 | 0 | 0 |
| Ameth (Summer) | 0 | 1 | 0 | 0 | 0 |
| Anemone | 0 | 1 | 0 | 0 | 0 |
| Anemone (Summer) | 0 | 1 | 0 | 0 | 0 |
| Anna | 0 | 1 | 0 | 1 | 0 |
| Anna (Pirate) | 0 | 1 | 0 | 0 | 0 |
| Anna (Summer) | 1 | 0 | 0 | 0 | 0 |
| Anne | 0 | 1 | 0 | 1 | 0 |
| Anne & Grea | 0 | 1 | 0 | 0 | 0 |
| Aoi | 1 | 0 | 1 | 0 | 0 |
| Aoi (Camp) | 1 | 0 | 0 | 0 | 0 |
| Aoi (Pilot) | 0 | 1 | 0 | 0 | 0 |
| Aoi (Student) | 0 | 1 | 0 | 1 | 0 |
| Aoi (Work) | 0 | 1 | 0 | 0 | 0 |
| Arachne | 0 | 1 | 0 | 0 | 0 |
| Arisa | 0 | 1 | 0 | 1 | 0 |
| Ayane | 1 | 0 | 1 | 0 | 0 |
| Ayane (Christmas) | 0 | 1 | 0 | 1 | 0 |
| Ayane (Explorer) | 0 | 1 | 0 | 0 | 0 |
| Ayumi | 1 | 0 | 1 | 0 | 0 |
| Ayumi (Phantom Thief) | 0 | 1 | 0 | 0 | 0 |
| Ayumi (Wonderland) | 1 | 0 | 0 | 0 | 1 |
| Chieru | 0 | 1 | 0 | 1 | 0 |
| Chieru (School Festival) | 0 | 1 | 0 | 0 | 0 |
| Chieru (Winter) | 0 | 1 | 0 | 0 | 0 |
| Chika | 1 | 0 | 1 | 0 | 0 |
| Chika (Ceremonial) | 0 | 1 | 0 | 0 | 0 |
| Chika (Christmas) | 0 | 1 | 0 | 1 | 0 |
| Chika (Summer) | 0 | 1 | 0 | 0 | 0 |
| Chloe | 0 | 1 | 0 | 1 | 0 |
| Chloe (School Festival) | 0 | 1 | 0 | 0 | 0 |
| Chloe (Winter) | 0 | 1 | 0 | 0 | 0 |
| Christina | 0 | 1 | 0 | 1 | 0 |
| Christina (Alpha) | 0 | 1 | 0 | 0 | 0 |
| Christina (Christmas) | 0 | 1 | 0 | 1 | 0 |
| Christina (Wild) | 0 | 1 | 0 | 0 | 0 |
| Creditta | 0 | 1 | 0 | 0 | 0 |
| Creditta (Christmas) | 0 | 1 | 0 | 0 | 0 |
| Creditta (Summer) | 0 | 1 | 0 | 0 | 0 |
| Croce | 0 | 1 | 0 | 0 | 0 |
| Croce (Aerial) | 0 | 1 | 0 | 0 | 0 |
| Croce (Submarine) | 0 | 1 | 0 | 0 | 0 |
| Daring Tact | 0 | 1 | 0 | 1 | 0 |
| Djeeta | 0 | 1 | 0 | 1 | 0 |
| Djeeta (Warlock) | 0 | 1 | 0 | 0 | 0 |
| Echidna (Summer) | 0 | 1 | 0 | 0 | 0 |
| Emilia | 0 | 1 | 0 | 1 | 0 |
| Emilia (Summer) | 1 | 0 | 0 | 0 | 0 |
| Erika (Garupan) | 0 | 1 | 0 | 0 | 0 |
| Eriko | 1 | 0 | 1 | 0 | 0 |
| Eriko (Commander) | 0 | 1 | 0 | 0 | 0 |
| Eriko (Summer) | 0 | 1 | 0 | 0 | 0 |
| Eriko (Valentine) | 1 | 0 | 1 | 0 | 0 |
| Eris | 0 | 1 | 0 | 0 | 0 |
| Eris (Summer) | 0 | 1 | 0 | 0 | 0 |
| Fio | 0 | 1 | 0 | 0 | 0 |
| Fubuki | 0 | 1 | 0 | 0 | 0 |
| Fubuki (Summer) | 0 | 1 | 0 | 0 | 0 |
| Gold Ship | 1 | 0 | 1 | 0 | 0 |
| Grace | 0 | 1 | 0 | 0 | 0 |
| Grace (Bunny) | 0 | 1 | 0 | 0 | 0 |
| Grea | 0 | 1 | 0 | 1 | 0 |
| Hatsune | 0 | 1 | 0 | 1 | 0 |
| Hatsune & Shiori | 0 | 1 | 0 | 0 | 0 |
| Hatsune (New Year) | 0 | 1 | 0 | 0 | 0 |
| Hatsune (Summer) | 0 | 1 | 0 | 0 | 0 |
| Hiyori | 1 | 0 | 1 | 0 | 0 |
| Hiyori (Astral) | 0 | 1 | 0 | 0 | 0 |
| Hiyori (New Year) | 0 | 1 | 0 | 1 | 0 |
| Hiyori (Princess) | 0 | 1 | 0 | 0 | 0 |
| Hiyori (Salasaria) | 0 | 1 | 0 | 0 | 0 |
| Hiyori (Summer) | 1 | 0 | 0 | 0 | 0 |
| Ho-oh | 0 | 1 | 0 | 0 | 0 |
| Homare | 0 | 1 | 0 | 1 | 0 |
| Homare (New Year) | 0 | 1 | 0 | 0 | 0 |
| Homare (Summer) | 0 | 1 | 0 | 0 | 0 |
| Illya | 0 | 1 | 0 | 1 | 0 |
| Illya (Ceremonial) | 0 | 1 | 0 | 0 | 0 |
| Illya (Christmas) | 0 | 1 | 0 | 1 | 0 |
| Illya (New Year) | 0 | 1 | 0 | 0 | 0 |
| Inori | 0 | 1 | 0 | 1 | 0 |
| Inori (New Year) | 1 | 0 | 0 | 0 | 0 |
| Inori (Phantom Thief) | 0 | 1 | 0 | 0 | 0 |
| Inori (Time Traveller) | 0 | 1 | 0 | 0 | 0 |
| Io | 0 | 1 | 0 | 1 | 0 |
| Io (Christmas) | 0 | 1 | 0 | 0 | 0 |
| Io (Noir) | 0 | 1 | 0 | 0 | 0 |
| Io (Summer) | 1 | 0 | 1 | 0 | 0 |
| Iroha | 0 | 1 | 0 | 0 | 0 |
| Jun | 0 | 1 | 0 | 1 | 0 |
| Jun (Christmas) | 0 | 1 | 0 | 0 | 0 |
| Jun (Summer) | 0 | 1 | 0 | 0 | 0 |
| Kanon | 0 | 1 | 0 | 0 | 0 |
| Kaori | 1 | 0 | 1 | 0 | 0 |
| Kaori (Halloween) | 0 | 1 | 0 | 0 | 0 |
| Kaori (Summer) | 1 | 0 | 1 | 0 | 0 |
| Karin | 1 | 0 | 0 | 0 | 0 |
| Karin (Alchemist) | 1 | 0 | 0 | 0 | 0 |
| Kasumi | 0 | 1 | 0 | 1 | 0 |
| Kasumi (Magical Girl) | 0 | 1 | 0 | 1 | 0 |
| Kasumi (New Year) | 0 | 1 | 0 | 0 | 0 |
| Kasumi (Sister) | 0 | 1 | 0 | 0 | 0 |
| Kasumi (Summer) | 0 | 1 | 0 | 0 | 0 |
| Kaya | 0 | 1 | 0 | 1 | 0 |
| Kaya (Liberator) | 1 | 0 | 0 | 0 | 0 |
| Kaya (Time Traveller) | 0 | 1 | 0 | 0 | 0 |
| Kokkoro | 1 | 0 | 1 | 0 | 0 |
| Kokkoro (Ceremonial) | 0 | 1 | 0 | 0 | 0 |
| Kokkoro (Little Guidance) | 0 | 1 | 0 | 0 | 0 |
| Kokkoro (New Year) | 0 | 1 | 0 | 1 | 0 |
| Kokkoro (Princess) | 0 | 1 | 0 | 0 | 0 |
| Kokkoro (Ranger) | 0 | 1 | 0 | 0 | 0 |
| Kokkoro (Summer) | 1 | 0 | 1 | 0 | 0 |
| Kurumi | 1 | 0 | 1 | 0 | 0 |
| Kurumi (Christmas) | 1 | 0 | 1 | 0 | 0 |
| Kurumi (Stage) | 0 | 1 | 0 | 0 | 0 |
| Kuuka | 1 | 0 | 1 | 0 | 0 |
| Kuuka (Noir) | 0 | 1 | 0 | 0 | 0 |
| Kuuka (Ooedo) | 0 | 1 | 0 | 1 | 0 |
| Kuuka (Summer) | 1 | 0 | 0 | 0 | 0 |
| Kyaru | 1 | 0 | 1 | 0 | 0 |
| Kyaru (Hadou Tensei) | 0 | 1 | 0 | 0 | 0 |
| Kyaru (Overload) | 0 | 1 | 0 | 0 | 0 |
| Kyaru (Princess) | 0 | 1 | 0 | 0 | 0 |
| Kyaru (Student) | 0 | 1 | 0 | 0 | 0 |
| Kyaru (Summer) | 0 | 1 | 0 | 1 | 0 |
| Kyouka | 0 | 1 | 0 | 1 | 0 |
| Kyouka (Gothic) | 0 | 1 | 0 | 0 | 0 |
| Kyouka (Halloween) | 0 | 1 | 0 | 1 | 0 |
| Kyouka (Spring) | 0 | 1 | 0 | 0 | 0 |
| Kyouka (Summer) | 0 | 1 | 0 | 0 | 0 |
| Labyrista | 0 | 1 | 0 | 1 | 0 |
| Labyrista (Alpha) | 0 | 1 | 0 | 0 | 0 |
| Labyrista (Overload) | 1 | 0 | 0 | 0 | 0 |
| Lima | 1 | 0 | 1 | 0 | 0 |
| Lima (Cinderella) | 1 | 0 | 0 | 0 | 0 |
| Lind | 0 | 1 | 0 | 0 | 0 |
| Liza | 0 | 1 | 0 | 0 | 0 |
| Lou | 1 | 0 | 1 | 0 | 0 |
| Louise-Marie | 0 | 1 | 0 | 0 | 0 |
| Louise-Marie (Summer) | 0 | 1 | 0 | 0 | 0 |
| Lucky Lilac | 0 | 1 | 0 | 1 | 0 |
| Luna | 0 | 1 | 0 | 1 | 0 |
| Lyrael | 0 | 1 | 0 | 0 | 0 |
| Lyrael (Christmas) | 0 | 1 | 0 | 0 | 0 |
| Lyrael (Perfect) | 0 | 1 | 0 | 0 | 0 |
| Mahiru | 1 | 0 | 1 | 0 | 0 |
| Mahiru (Christmas) | 1 | 0 | 0 | 0 | 0 |
| Mahiru (Ranger) | 0 | 1 | 0 | 0 | 0 |
| Maho | 0 | 1 | 0 | 1 | 0 |
| Maho (Cinderella) | 0 | 1 | 0 | 0 | 0 |
| Maho (Dream Park) | 0 | 1 | 0 | 0 | 0 |
| Maho (Explorer) | 0 | 1 | 0 | 0 | 0 |
| Maho (Garupan) | 0 | 1 | 0 | 0 | 0 |
| Maho (Summer) | 0 | 1 | 0 | 1 | 0 |
| Makoto | 0 | 1 | 0 | 1 | 0 |
| Makoto (Cinderella) | 0 | 1 | 0 | 0 | 0 |
| Makoto (Commander) | 0 | 1 | 0 | 0 | 0 |
| Makoto (Summer) | 0 | 1 | 0 | 1 | 0 |
| Matsuri | 1 | 0 | 1 | 0 | 0 |
| Matsuri (Halloween) | 1 | 0 | 0 | 0 | 0 |
| Matsuri (Wild) | 0 | 1 | 0 | 0 | 0 |
| Medusa | 0 | 1 | 0 | 0 | 0 |
| Mifuyu | 1 | 0 | 1 | 0 | 0 |
| Mifuyu (Summer) | 1 | 0 | 1 | 0 | 0 |
| Mifuyu (Work) | 0 | 1 | 0 | 0 | 0 |
| Miho (Garupan) | 1 | 0 | 0 | 0 | 0 |
| Mimi | 1 | 0 | 1 | 0 | 0 |
| Mimi (Halloween) | 0 | 1 | 0 | 1 | 0 |
| Mimi (Summer) | 0 | 1 | 0 | 0 | 0 |
| Mio (IM@S CG) | 1 | 0 | 1 | 0 | 0 |
| Misaki | 1 | 0 | 1 | 0 | 0 |
| Misaki (Halloween) | 0 | 1 | 0 | 1 | 0 |
| Misaki (Stage) | 0 | 1 | 0 | 0 | 0 |
| Misato | 1 | 0 | 1 | 0 | 0 |
| Misato (New Year) | 0 | 1 | 0 | 0 | 0 |
| Misato (Summer) | 1 | 0 | 0 | 0 | 0 |
| Misogi | 1 | 0 | 1 | 0 | 0 |
| Misogi & Mimi & Kyoka | 0 | 1 | 0 | 0 | 0 |
| Misogi (Halloween) | 1 | 0 | 1 | 0 | 0 |
| Misogi (Summer) | 1 | 0 | 0 | 0 | 0 |
| Misora | 0 | 1 | 0 | 0 | 0 |
| Misora (Christmas) | 0 | 1 | 0 | 0 | 0 |
| Misora (Summer) | 0 | 1 | 0 | 0 | 0 |
| Mitsuki | 1 | 0 | 1 | 0 | 0 |
| Mitsuki (New Year) | 1 | 0 | 0 | 0 | 0 |
| Mitsuki (Ooedo) | 0 | 1 | 0 | 0 | 0 |
| Miyako | 1 | 0 | 1 | 0 | 0 |
| Miyako (Christmas) | 0 | 1 | 0 | 0 | 0 |
| Miyako (Halloween) | 1 | 0 | 1 | 0 | 0 |
| Monika | 0 | 1 | 0 | 1 | 0 |
| Monika (Cafe) | 0 | 1 | 0 | 0 | 0 |
| Monika (Magical Girl) | 0 | 1 | 0 | 0 | 0 |
| Monika (New Year) | 1 | 0 | 0 | 0 | 0 |
| Muimi | 0 | 1 | 0 | 1 | 0 |
| Muimi (Liberator) | 0 | 1 | 0 | 0 | 0 |
| Muimi (New Year) | 1 | 0 | 0 | 0 | 0 |
| NYKyaru | 0 | 1 | 0 | 1 | 0 |
| Naana | 0 | 1 | 0 | 0 | 0 |
| Nanaka | 1 | 0 | 1 | 0 | 0 |
| Nanaka (Halloween) | 0 | 1 | 0 | 0 | 0 |
| Nanaka (Summer) | 0 | 1 | 0 | 0 | 0 |
| Nea | 0 | 1 | 0 | 0 | 0 |
| Nea (Summer) | 0 | 1 | 0 | 0 | 0 |
| Neneka | 0 | 1 | 0 | 1 | 0 |
| Neneka (Alpha) | 0 | 1 | 0 | 0 | 0 |
| Neneka (New Year) | 0 | 1 | 0 | 0 | 0 |
| Neneka (Summer) | 0 | 1 | 0 | 0 | 0 |
| Nephi Nela | 0 | 1 | 0 | 0 | 0 |
| Nephi Nela (Buddha) | 0 | 1 | 0 | 0 | 0 |
| Ninon | 0 | 1 | 0 | 1 | 0 |
| Ninon (Halloween) | 1 | 0 | 0 | 0 | 0 |
| Ninon (Ooedo) | 0 | 1 | 0 | 1 | 0 |
| Ninon (Summer) | 0 | 1 | 0 | 0 | 0 |
| Nozomi | 0 | 1 | 0 | 1 | 0 |
| Nozomi (Alchemist) | 0 | 1 | 0 | 0 | 0 |
| Nozomi (Christmas) | 1 | 0 | 1 | 0 | 0 |
| Nozomi (Liberator) | 0 | 1 | 0 | 0 | 0 |
| Nozomi (Summer) | 0 | 1 | 0 | 0 | 0 |
| Pecorine | 1 | 0 | 1 | 0 | 0 |
| Pecorine (Astraea) | 0 | 1 | 0 | 0 | 1 |
| Pecorine (Christmas) | 0 | 1 | 0 | 0 | 1 |
| Pecorine (New Year) | 0 | 1 | 0 | 1 | 0 |
| Pecorine (Overload) | 0 | 1 | 0 | 0 | 0 |
| Pecorine (Princess) | 0 | 1 | 0 | 0 | 0 |
| Pecorine (Summer) | 0 | 1 | 0 | 1 | 0 |
| Precia (Fallen) | 0 | 1 | 0 | 0 | 0 |
| Precia (Summer) | 0 | 1 | 0 | 0 | 0 |
| Precia (Valkyria) | 0 | 1 | 0 | 0 | 0 |
| Qulia (Fallen) | 0 | 1 | 0 | 0 | 0 |
| Qulia (Summer) | 0 | 1 | 0 | 0 | 0 |
| Qulia (Valkyria) | 0 | 1 | 0 | 0 | 0 |
| Ram | 1 | 0 | 1 | 0 | 0 |
| Ranpha | 0 | 1 | 0 | 0 | 0 |
| Ranpha (Ceremonial) | 0 | 1 | 0 | 0 | 0 |
| Ranpha (Summer) | 0 | 1 | 0 | 0 | 0 |
| Rei | 1 | 0 | 1 | 0 | 0 |
| Rei (Astral) | 1 | 0 | 0 | 0 | 0 |
| Rei (Halloween) | 0 | 1 | 0 | 0 | 0 |
| Rei (New Year) | 1 | 0 | 1 | 0 | 0 |
| Rei (Princess) | 0 | 1 | 0 | 0 | 0 |
| Rei (Summer) | 0 | 1 | 0 | 0 | 0 |
| Rem | 0 | 1 | 0 | 1 | 0 |
| Rem (Summer) | 0 | 1 | 0 | 0 | 0 |
| Rin | 1 | 0 | 1 | 0 | 0 |
| Rin (Halloween) | 1 | 0 | 0 | 0 | 0 |
| Rin (IM@S CG) | 0 | 1 | 0 | 1 | 0 |
| Rin (Ranger) | 0 | 1 | 0 | 1 | 0 |
| Rino | 0 | 1 | 0 | 1 | 0 |
| Rino (Christmas) | 0 | 1 | 0 | 0 | 0 |
| Rino (New Year) | 0 | 1 | 0 | 0 | 0 |
| Rino (Wonderland) | 0 | 1 | 0 | 0 | 1 |
| Riri (Fallen) | 0 | 1 | 0 | 0 | 0 |
| Riri (Summer) | 0 | 1 | 0 | 0 | 0 |
| Riri (Valkyria) | 0 | 1 | 0 | 0 | 0 |
| Ruka | 0 | 1 | 0 | 1 | 0 |
| Ruka (New Year) | 1 | 0 | 0 | 0 | 0 |
| Ruka (Salasaria) | 0 | 1 | 0 | 0 | 0 |
| Ruka (Summer) | 0 | 1 | 0 | 0 | 0 |
| Rurui | 0 | 1 | 0 | 0 | 0 |
| Sakura | 0 | 1 | 0 | 0 | 0 |
| Saren | 0 | 1 | 0 | 1 | 0 |
| Saren (Christmas) | 0 | 1 | 0 | 0 | 1 |
| Saren (Gunner) | 0 | 1 | 0 | 0 | 0 |
| Saren (New Year) | 0 | 1 | 0 | 0 | 0 |
| Saren (Salasaria) | 0 | 1 | 0 | 0 | 0 |
| Saren (Summer) | 0 | 1 | 0 | 1 | 0 |
| Satsuki | 0 | 1 | 0 | 0 | 0 |
| Sheffy | 0 | 1 | 0 | 1 | 0 |
| Sheffy (New Year) | 0 | 1 | 0 | 0 | 0 |
| Sheffy (Princess) | 0 | 1 | 0 | 0 | 0 |
| Sheffy (Summer) | 0 | 1 | 0 | 0 | 0 |
| Sheffy (Wahrer Drache) | 0 | 1 | 0 | 0 | 0 |
| Shinatsu | 0 | 1 | 0 | 0 | 0 |
| Shinobu | 1 | 0 | 1 | 0 | 0 |
| Shinobu (Halloween) | 0 | 1 | 0 | 1 | 0 |
| Shinobu (Pirate) | 0 | 1 | 0 | 0 | 0 |
| Shinobu (Summer) | 0 | 1 | 0 | 0 | 0 |
| Shiori | 1 | 0 | 1 | 0 | 0 |
| Shiori (Magical Girl) | 1 | 0 | 1 | 0 | 0 |
| Shiori (Ranger) | 0 | 1 | 0 | 0 | 0 |
| Shiori (Winter) | 0 | 1 | 0 | 0 | 0 |
| Shizuru | 0 | 1 | 0 | 1 | 0 |
| Shizuru & Rino | 0 | 1 | 0 | 0 | 0 |
| Shizuru (New Year) | 0 | 1 | 0 | 0 | 0 |
| Shizuru (Noir) | 0 | 1 | 0 | 0 | 0 |
| Shizuru (Summer) | 0 | 1 | 0 | 0 | 0 |
| Shizuru (Valentine) | 0 | 1 | 0 | 1 | 0 |
| Sono | 0 | 1 | 0 | 0 | 0 |
| Suzume | 1 | 0 | 1 | 0 | 0 |
| Suzume (New Year) | 1 | 0 | 1 | 0 | 0 |
| Suzume (Spring) | 0 | 1 | 0 | 0 | 0 |
| Suzume (Summer) | 0 | 1 | 0 | 1 | 0 |
| Suzuna | 1 | 0 | 1 | 0 | 0 |
| Suzuna (Halloween) | 0 | 1 | 0 | 0 | 0 |
| Suzuna (Student) | 0 | 1 | 0 | 0 | 0 |
| Suzuna (Summer) | 0 | 1 | 0 | 1 | 0 |
| Tamaki | 1 | 0 | 1 | 0 | 0 |
| Tamaki (Cafe) | 0 | 1 | 0 | 0 | 0 |
| Tamaki (Summer) | 0 | 1 | 0 | 1 | 0 |
| Tamaki (Work) | 1 | 0 | 0 | 0 | 0 |
| Tia | 0 | 1 | 0 | 0 | 0 |
| Tomo | 0 | 1 | 0 | 1 | 0 |
| Tomo (Halloween) | 0 | 1 | 0 | 0 | 0 |
| Tomo (Magical Girl) | 0 | 1 | 0 | 0 | 0 |
| Tsumugi | 1 | 0 | 1 | 0 | 0 |
| Tsumugi (Geo Gehenna) | 0 | 1 | 0 | 0 | 0 |
| Tsumugi (Halloween) | 0 | 1 | 0 | 0 | 0 |
| Tsumugi (Summer) | 1 | 0 | 0 | 0 | 0 |
| Uzuki (IM@S CG) | 0 | 1 | 0 | 1 | 0 |
| Vampy | 0 | 1 | 0 | 0 | 0 |
| Vampy (Summer) | 0 | 1 | 0 | 0 | 0 |
| Vikala | 0 | 1 | 0 | 0 | 0 |
| Violet | 0 | 1 | 0 | 0 | 0 |
| Violet (Isanami) | 0 | 1 | 0 | 0 | 0 |
| Wakana | 0 | 1 | 0 | 0 | 0 |
| Wakana (Winter) | 0 | 1 | 0 | 0 | 0 |
| Wurm | 0 | 1 | 0 | 0 | 0 |
| Wurm (Warmdrache) | 0 | 1 | 0 | 0 | 0 |
| Yamato | 0 | 1 | 0 | 0 | 0 |
| Yori | 1 | 0 | 1 | 0 | 0 |
| Yori (Angel) | 0 | 1 | 0 | 0 | 0 |
| Yori (Christmas) | 1 | 0 | 0 | 0 | 0 |
| Yui | 1 | 0 | 1 | 0 | 0 |
| Yui (Astral) | 0 | 1 | 0 | 0 | 0 |
| Yui (Ceremonial) | 1 | 0 | 0 | 0 | 0 |
| Yui (Christmas) | 0 | 1 | 0 | 0 | 0 |
| Yui (New Year) | 0 | 1 | 0 | 1 | 0 |
| Yui (Princess) | 0 | 1 | 0 | 0 | 0 |
| Yui (Summer) | 0 | 1 | 0 | 0 | 0 |
| Yukari | 1 | 0 | 1 | 0 | 0 |
| Yukari (Camp) | 0 | 1 | 0 | 0 | 0 |
| Yukari (Christmas) | 1 | 0 | 0 | 0 | 0 |
| Yukari (Summer) | 0 | 1 | 0 | 0 | 0 |
| Yuki | 1 | 0 | 1 | 0 | 0 |
| Yuki (Ceremonial) | 0 | 1 | 0 | 0 | 0 |
| Yuki (Ooedo) | 0 | 1 | 0 | 0 | 0 |
| Yukino | 0 | 1 | 0 | 0 | 0 |
| Yuni | 0 | 1 | 0 | 1 | 0 |
| Yuni (School Festival) | 0 | 1 | 0 | 0 | 0 |
| Yuni (Winter) | 0 | 1 | 0 | 0 | 0 |

## Profile Cross-Reference Mismatches

- Texture 1118, unit 111801: unit_data=Pecorine (New Year) / ペコリーヌ（ニューイヤー）; unit_profile=ぺコリーヌ（ニューイヤー） / ぺコリーヌ（ニューイヤー）
- Texture 1210, unit 121001: unit_data=Pecorine (Overload) / ペコリーヌ（オーバーロード）; unit_profile=ぺコリーヌ（オーバーロード） / ぺコリーヌ（オーバーロード）
- Texture 1804, unit 180401: unit_data=Pecorine (Princess) / ペコリーヌ（プリンセス）; unit_profile=ぺコリーヌ（プリンセス） / ぺコリーヌ（プリンセス）

## Per-Texture Mapping Exceptions

None.

## Exact-ID English Presence

- Japanese IDs with an English file of the exact same ID: 126
- Japanese IDs without an English file of the exact same ID: 226
- Exact-ID presence is not equivalent to a style/character validation pass.

## Source Notes

- Full per-unit detail is in mapping_candidates.csv.
- No mappings are inferred from visual resemblance.
- No recolors or translation replacements are produced by this probe.
