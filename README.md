# eo.wikipedia Top-300 user table

This documentation is available in [English](#english) and [Esperanto](#esperanto).

## Esperanto

### Celo

`eo_userlists.py` generas vikitabelon de la 300 eo.wikipedia-kontoj **de ĉiam** kun la plej multaj totalaj redaktoj, inkluzive de kontoj markitaj kiel robotoj. Ĝi skribas lokan dosieron; ĝi **ne** publikigas la tabelon en vikio.

La skripto bezonas Python 3.8 aŭ pli novan version. Ĝi uzas nur la norman bibliotekon de Python kaj bezonas retaliron al Wikimedia kaj XTools.

### Uzado

Rulu la skripton el tiu ĉi dosierujo kun via uzantonomo kiel parametro:

```bash
python3 eo_userlists.py --username YOUR_USERNAME
```

Anstataŭigu `YOUR_USERNAME` per via propra Vikimedia uzantonomo. La parametro estas deviga ĉe ĉiu rulo. Ĝi estas uzata nur en la kontakta kampo de la HTTP-`User-Agent` kaj **ne** estas konservata en dosiero.

Por refreŝigi ambaŭ eo.wikipedia-robotkategoriojn antaŭ la tabelgenerado:

```bash
python3 eo_userlists.py --username YOUR_USERNAME --refresh-bot-categories
```

### Datumfontoj kaj elekto

- La MediaWiki-API de eo.wikipedia, `list=allusers`, liveras kontojn kun redaktoj, totalajn redaktonombrojn, grupojn kaj registriĝdatumojn.
- La skripto elektas ĝuste la suprajn 300 laŭ totalaj redaktoj, ordigante ilin malkreske kaj inkluzive de robotoj.
- XTools `pages_count` liveras la nombrojn de kreitaj artikoloj en nomspaco 0, por vivaj paĝoj kaj sen alidirektiloj.
- Robotpruvoj venas el la eo.wikipedia-grupoj `bot`/`flowbot`, el `Kategorio:Vikipedio:Robotoj`, el `Kategorio:Ne plu aktivaj robotoj` kaj el `Category:Bot accounts` en Meta.

### Eligata tabelo

`eo_userlists_output.txt` estas anstataŭigata ĉe ĉiu sukcesa generado. Ĝia titolo estas `300 uzantoj kun plej multaj redaktoj`, kaj la profilligiloj havas la formon `[[Uzanto:NOMO|NOMO]]`.

| Kolumno | Nuna konduto |
|---|---|
| `#` | Ĝenerala rango laŭ totalaj redaktoj. |
| `# (sen robotoj)` | Sinsekva rango inter la kontoj markitaj `ne`, laŭ totalaj redaktoj; robotvicoj enhavas `x`. |
| `# (laŭ kreitaj artikoloj)` | Unika rango de 1 ĝis 300 por ĉiu vico, inkluzive de robotoj kaj de kontoj kun nulo. |
| `Uzanto` | Ligita uzantonomo. |
| `Roboto` | `jes` kiam konata robotmarkilo ekzistas, alie `ne`. |
| `kreitaj artikoloj` | Ĉiamtempa nombro de kreitaj artikoloj; valida nulo estas `0`, dum mankanta valoro estas `x`. |
| `redaktoj` | Totala redaktonombro. |

La rangigo laŭ kreitaj artikoloj ordigas malkreske laŭ kreitaj artikoloj, poste laŭ totalaj redaktoj, poste laŭ `name.casefold()` kaj fine laŭ la originala uzantonomo. Mankantaj valoroj ordiĝas sub nulo. 

La anstataŭaĵo estas `x`, ne em-streko, do ĝi ordiĝas post nombraj valoroj. En `# (sen robotoj)`, `x` signifas roboton; en `kreitaj artikoloj`, ĝi signifas mankantan ĝustan XTools-valoron.

### Signifo de `jes` kaj `ne`

`jes` signifas, ke almenaŭ unu konata teknika aŭ kategoriona markilo ĉeestas. `ne` signifas **neniun konatan markilon**, ne pruvon pri homeco. La skripto neniam klasifikas konton nur ĉar ĝia uzantonomo enhavas “bot”.

Meta estas demandata nur por kontoj ankoraŭ nesolvitaj post la pruvoj el grupoj kaj eo.wikipedia-kategorioj. La du eo-kategorioj havas sendependajn konservitajn flagojn, do refreŝigo de unu ne povas forigi pruvojn el la alia.

### Konservstatoj, reprovoj kaj refreŝigoj

- `eo_userlists_data.json` estas la reprenebla konservstato. Skriboj estas atomaj: provizora dosiero estas skribata, sinkronigata per `fsync` kaj enmetata per `os.replace`.
- Progreso estas konservata post ĉiu MediaWiki-uzantopaĝo, sukcesa XTools-valoro, ĉiu serio de 50 kontoj por la eo-kategorioj kaj ĉiu kategoriana API-respondo, inkluzive de daŭrigaj ĵetonoj.
- MediaWiki-GET-petoj havas ĝis ses provojn kun eksponenta atendado de 30 ĝis 300 sekundoj kaj subtenon por `Retry-After`.
- Malsukcesa XTools-valoro restas pendiente. Rerulu la saman komandon por reprovi nur la mankantan laboron.
- Kun kompleta konservstato normala rulo regeneras la tabelon sen novaj API-petoj. La parametro `--username` tamen restas deviga.
- Por komenci vere novan kolektadon, unue movu aŭ forigu la lokan `eo_userlists_data.json`; alie ĝiaj datumoj estas reuzataj.
- `--refresh-bot-categories` legas la membrojn de ambaŭ eo-kategorioj anstataŭ kontroli individuajn profilojn. Ĉiu kategorio havas propran daŭrigan konservstaton. Se refreŝigo estas interrompita, ĝi aŭtomate daŭrigas ĉe la sekva normala rulo, eĉ sen la flago.

### Dosieroj

| Dosiero | Celo |
|---|---|
| `eo_userlists.py` | Publikigebla skriptkodo. |
| `README.md` | Tiu ĉi dulingva dokumentaro. |
| `eo_userlists_output.txt` | Generita wikitabelo. |
| `eo_userlists_data.json` | Loka konservstato dum rulado; ekskludata per `.gitignore`. |
| `eo_userlists_bot_review.md` | Malnova mane preparita revizia listo, ne regenerata de la skripto; ekskludata per `.gitignore`. |

## English

### Purpose

`eo_userlists.py` generates an **all-time** wiki table of the 300 eo.wikipedia accounts with the highest total edit counts, including accounts marked as bots. It writes a local file; it does not publish the table to a wiki or send notifications.

The script requires Python 3.8 or newer, uses only the Python standard library, and needs network access to Wikimedia and XTools.

### Usage

Run the script from this directory:

```bash
python3 eo_userlists.py --username YOUR_USERNAME
```

Replace `YOUR_USERNAME` with your own Wikimedia username. The parameter is required on every run, including runs that only reuse a complete checkpoint. It is used only in the HTTP `User-Agent` contact field and is **not** saved in the checkpoint.

To refresh both eo.wikipedia bot categories before generating the table:

```bash
python3 eo_userlists.py --username YOUR_USERNAME --refresh-bot-categories
```

### Data sources and selection

- The eo.wikipedia MediaWiki API, `list=allusers`, supplies accounts with edits, total edit counts, groups, and registration data.
- The script selects exactly the Top 300 by total edits, sorted descending, including robots.
- XTools `pages_count` supplies created-article counts for namespace 0, live pages, excluding redirects.
- Bot evidence comes from the eo.wikipedia `bot`/`flowbot` groups, `Kategorio:Vikipedio:Robotoj`, `Kategorio:Ne plu aktivaj robotoj`, and Meta's `Category:Bot accounts`.

### Output table

`eo_userlists_output.txt` is overwritten on each successful generation. Its title is `300 uzantoj kun plej multaj redaktoj`, and its profile links have the form `[[Uzanto:NAME|NAME]]`.

| Column | Current behavior |
|---|---|
| `#` | Overall rank by total edits. |
| `# (sen robotoj)` | Sequential rank among accounts marked `ne`, by total edits; robot rows contain `x`. |
| `# (laŭ kreitaj artikoloj)` | A unique rank from 1 to 300 for every row, including robots and zero-count accounts. |
| `Uzanto` | Linked username. |
| `Roboto` | `jes` when a known bot marker exists, otherwise `ne`. |
| `kreitaj artikoloj` | All-time created-article count; a valid zero is `0`, while a missing value is `x`. |
| `redaktoj` | Total edit count. |

The created-article ranking sorts by created articles descending, then total edits descending, then `name.casefold()`, then the original username. Missing created-article values sort below zero. The table contains no “edits since 2017” column.

The placeholder is `x`, not an em dash, so it sorts after numeric values. In `# (sen robotoj)`, `x` means robot; in `kreitaj artikoloj`, it means that the exact XTools value is missing.

### Meaning of `jes` and `ne`

`jes` means at least one known technical or category marker is present. `ne` means **no known marker**, not proof that the account is human. The script never classifies an account solely because its username contains “bot”.

Meta is queried only for accounts still unresolved after group and eo.wikipedia category evidence. The two eo categories have independent stored flags, so refreshing one cannot erase evidence from the other.

### Checkpoints, retries, and refreshes

- `eo_userlists_data.json` is the resumable checkpoint. Writes are atomic: a temporary file is flushed with `fsync` and moved into place with `os.replace`.
- Progress is saved after every MediaWiki user page, successful XTools value, 50-account eo category batch, and category-membership response, including continuation tokens.
- MediaWiki GET requests have up to six attempts with exponential backoff starting at 30 seconds, capped at 300 seconds, and support for `Retry-After`.
- A failed XTools value remains pending. Rerun the same command to retry only missing work.
- With a complete checkpoint, a normal run regenerates the table without new API requests. The `--username` parameter is still required.
- To start a genuinely fresh collection, first move or delete the local `eo_userlists_data.json`; otherwise its data is reused.
- `--refresh-bot-categories` reads members of both eo categories instead of checking individual profiles. Each category has its own continuation checkpoint. An interrupted refresh resumes automatically on the next normal run, even without the flag.

### Files

| File | Purpose |
|---|---|
| `eo_userlists.py` | Publishable script source. |
| `README.md` | This bilingual documentation. |
| `eo_userlists_output.txt` | Generated wiki table. |
| `eo_userlists_data.json` | Local runtime checkpoint; excluded by `.gitignore`. |
| `eo_userlists_bot_review.md` | Old manual-review snapshot, not regenerated by the script; excluded by `.gitignore`. |
