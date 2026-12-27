#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ĉiamtempa tabelo de la 300 uzantoj kun plej multaj totalaj redaktoj en eo.wikipedia:
  - uzanto
  - roboto (jes/ne laŭ grupoj kaj konataj robotkategorioj)
  - kreitaj artikoloj (cxefnomspaco, vivaj, sen alidirektiloj)
  - totalaj redaktoj

Nur bezonas Python 3.8+. Neniuj pakoj.
Rulu:  python3 eo_userlists.py --username YOUR_USERNAME

Fontoj:
  - MediaWiki-API  list=allusers  (auxprop=editcount|groups|registration) -> uzantoj kaj totalaj redaktoj
  - XTools-API     pages_count                                      -> kreitaj artikoloj
"""

import argparse
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime

API = "https://eo.wikipedia.org/w/api.php"
META_API = "https://meta.wikimedia.org/w/api.php"
XTOOLS = "https://xtools.wmcloud.org/api/user"
UA_BASE = "UserlistUpdater/1.0"
UA = UA_BASE
SINCE = "2017-01-01"          # nur por legi ekzistantajn statodosierojn
TOP_N = 300                   # kiom da vicoj en la kombina tabelo
BOT_GROUPS = {"bot", "flowbot"}
STATE_FILE = "eo_userlists_data.json"
OUTPUT_WIKI = "eo_userlists_output.txt"
STATE_VERSION = 1
API_MAX_ATTEMPTS = 6
API_RETRY_BASE = 30
API_RETRY_MAX = 300
API_PAGE_DELAY = 2.0
XTOOLS_DELAY = 1.0
BOT_CATEGORY = "Kategorio:Vikipedio:Robotoj"
INACTIVE_BOT_CATEGORY = "Kategorio:Ne plu aktivaj robotoj"
EO_BOT_CATEGORIES = {
    "bot_categories": BOT_CATEGORY,
    "inactive_bot_categories": INACTIVE_BOT_CATEGORY,
}
META_BOT_CATEGORY = "Category:Bot accounts"
BOT_CATEGORY_BATCH_SIZE = 50
BOT_CATEGORY_DELAY = 10.0


def initial_user_params():
    return {
        "action": "query", "format": "json",
        "list": "allusers",
        "auprop": "editcount|groups|registration",
        "auwitheditsonly": 1,
        "aulimit": 500,
    }


def new_meta_category_state():
    return {"complete": False, "continue": None, "members": []}


def new_state():
    return {
        "version": STATE_VERSION,
        "since": SINCE,
        "generated": None,
        "complete": False,
        "users_complete": False,
        "next_user_params": initial_user_params(),
        "users": [],
        "details": {},
        "bot_categories": {},
        "inactive_bot_categories": {},
        "meta_bot_category": new_meta_category_state(),
        "meta_bot_markers": {},
    }


def new_detail():
    return {
        "pages_created": None,
        "pages_created_complete": False,
    }


def save_state(state):
    """Konservu la tutan staton atomare por sekura repreno."""
    temporary = STATE_FILE + ".tmp"
    with open(temporary, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, separators=(",", ":"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(temporary, STATE_FILE)


def load_state():
    """Legu konservitan staton; malnova pura uzantolisto estas akceptata."""
    if not os.path.exists(STATE_FILE):
        return new_state()
    with open(STATE_FILE, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        state = new_state()
        state["users"] = data
        state["users_complete"] = True
        state["next_user_params"] = None
        print(f"Reuzas {len(data)} uzantojn el la malnova datumdosiero.")
        return state
    if not isinstance(data, dict) or data.get("version") != STATE_VERSION:
        raise RuntimeError(f"Nekonata stato-formato en {STATE_FILE}.")
    if data.get("since") != SINCE:
        raise RuntimeError(f"La dato {SINCE} ne kongruas kun {STATE_FILE}.")
    if (not isinstance(data.get("users"), list)
            or not isinstance(data.get("details"), dict)
            or not isinstance(data.get("users_complete"), bool)
            or "next_user_params" not in data):
        raise RuntimeError(f"Difektita stato en {STATE_FILE}.")
    data.setdefault("generated", None)
    data.setdefault("complete", False)
    for key in list(EO_BOT_CATEGORIES) + ["meta_bot_markers"]:
        data.setdefault(key, {})
        if not isinstance(data[key], dict):
            raise RuntimeError(f"Difektitaj robotmarkiloj en {STATE_FILE}: {key}")
    data.setdefault("meta_bot_category", new_meta_category_state())
    meta_category = data["meta_bot_category"]
    if (not isinstance(meta_category, dict)
            or not isinstance(meta_category.get("members"), list)
            or not isinstance(meta_category.get("complete"), bool)
            or "continue" not in meta_category):
        raise RuntimeError(f"Difektita Meta-kategorio en {STATE_FILE}.")
    print(f"Reuzas konservitan staton: {len(data['users'])} uzantoj, "
          f"{len(data['details'])} uzantoj kun XTools-datumoj.")
    return data


def api_retry_delay(error, attempt):
    """Redonas la atendan tempon, inkluzive de Retry-After cxe HTTP 429."""
    wait = min(API_RETRY_MAX, API_RETRY_BASE * (2 ** attempt))
    if not isinstance(error, urllib.error.HTTPError) or error.code != 429:
        return wait
    headers = getattr(error, "headers", None)
    value = headers.get("Retry-After") if headers else None
    if not value:
        return wait
    try:
        return max(wait, int(value))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            seconds = int((retry_at - datetime.now(timezone.utc)).total_seconds())
            return max(wait, seconds, 0)
        except (TypeError, ValueError, OverflowError):
            return wait


def api_get(params, base=API):
    """GET kun UTF-8, resume-chefo kaj rate-limit-prokrasto."""
    url = base + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(API_MAX_ATTEMPTS):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            if attempt + 1 >= API_MAX_ATTEMPTS:
                break
            wait = api_retry_delay(e, attempt)
            if isinstance(e, urllib.error.HTTPError) and e.code == 429:
                print(f"  API-rate-limo (429), reprovos post {wait}s...")
            else:
                print(f"  API-eraro ({e}), reprovos post {wait}s...")
            time.sleep(wait)
    raise RuntimeError(f"Malsukceso cxe: {url}")


def fetch_all_users(state):
    """Prenas uzantojn kaj konservas cxiun paĝon kun la sekva pozicio."""
    if state["users_complete"]:
        print(f"Reuzas jam kompletan liston de {len(state['users'])} uzantoj.")
        return state["users"]
    params = dict(state["next_user_params"] or initial_user_params())
    while True:
        data = api_get(params)
        batch = data["query"]["allusers"]
        known_names = {u["name"] for u in state["users"]}
        for user in batch:
            if user["name"] not in known_names:
                state["users"].append(user)
                known_names.add(user["name"])
        cont = data.get("continue")
        if cont:
            params.update(cont)
            state["next_user_params"] = dict(params)
        else:
            state["users_complete"] = True
            state["next_user_params"] = None
        save_state(state)
        total = len(state["users"])
        if total and total % 5000 == 0:
            print(f"  ... {total} uzantoj konservitaj")
        if not cont:
            break
        time.sleep(API_PAGE_DELAY)  # rate-limit-amike
    print(f"Entute {len(state['users'])} uzantoj kun redaktoj.")
    return state["users"]


class XToolsError(RuntimeError):
    """Eraro, kiu lasas la koncernan kampon por posta reprovo."""


def xtools_get(path):
    """XTools-voko; eraroj restas distingeblaj de validaj null-valoroj."""
    url = f"{XTOOLS}/{path}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        raise XToolsError(f"{path}: {e}") from e


def is_bot(user, bot_categories=None, meta_bot_markers=None):
    if set(user.get("groups", [])) & BOT_GROUPS:
        return True
    if bot_categories and bot_categories.get(user["name"], False):
        return True
    return bool(meta_bot_markers and meta_bot_markers.get(user["name"], False))


def merged_bot_categories(state, users):
    """Kunigu la sendependajn eo-kategoriojn por la fina klasifiko."""
    return {
        u["name"]: any(
            state[key].get(u["name"], False) for key in EO_BOT_CATEGORIES
        )
        for u in users
    }


def ensure_bot_markers(state, users, *, base, category_states,
                       namespaces, title_namespace):
    """Kontrolu plurajn kategoriojn serie kaj konservu post ĉiu serio."""
    checked_by_key = {}
    for state_key in category_states:
        checked = state.setdefault(state_key, {})
        if not isinstance(checked, dict):
            raise RuntimeError(f"Difektitaj robotmarkiloj en {STATE_FILE}: {state_key}")
        checked_by_key[state_key] = checked
    pending = [
        u["name"] for u in users
        if any(u["name"] not in checked_by_key[key] for key in category_states)
    ]
    for start in range(0, len(pending), BOT_CATEGORY_BATCH_SIZE):
        batch = pending[start:start + BOT_CATEGORY_BATCH_SIZE]
        print(f"Kontrolas robotmarkilojn por {len(batch)} uzantoj "
              f"({start + 1}–{start + len(batch)} el {len(pending)}) ...")
        aliases = {}
        for name in batch:
            for namespace in namespaces:
                aliases[f"{namespace}:{name}"] = name
                aliases[f"{namespace}:{name.replace(' ', '_')}"] = name
        params = {
            "action": "query", "format": "json", "formatversion": 2,
            "prop": "categories", "cllimit": "max",
            "titles": "|".join(title_namespace + ":" + name for name in batch),
        }
        markers = {state_key: set() for state_key in category_states}
        seen = set()
        while True:
            data = api_get(params, base=base)
            query = data.get("query", {})
            for normalized in query.get("normalized", []):
                source = normalized.get("from")
                target = normalized.get("to")
                if source in aliases and target:
                    aliases[target] = aliases[source]
            for page in query.get("pages", []):
                title = page.get("title", "")
                name = aliases.get(title)
                if name is None:
                    raise RuntimeError(f"Nekonata uzantopaĝo en API-respondo: {title}")
                seen.add(name)
                categories = {c.get("title") for c in page.get("categories", [])}
                for state_key, category in category_states.items():
                    if category in categories:
                        markers[state_key].add(name)
            cont = data.get("continue")
            if not cont:
                break
            params.update(cont)
        missing = set(batch) - seen
        if missing:
            raise RuntimeError(f"Mankantaj API-paĝoj por: {', '.join(sorted(missing))}")
        for name in batch:
            for state_key, checked in checked_by_key.items():
                checked[name] = name in markers[state_key]
        save_state(state)
        print(f"  ... {start + len(batch)}/{len(pending)} markiloj konservitaj")
        if start + BOT_CATEGORY_BATCH_SIZE < len(pending):
            time.sleep(BOT_CATEGORY_DELAY)
    return checked_by_key


def ensure_bot_categories(state, users):
    ensure_bot_markers(
        state, users, base=API, category_states=EO_BOT_CATEGORIES,
        namespaces=("Uzanto", "Uzantino", "User"), title_namespace="Uzanto",
    )
    return merged_bot_categories(state, users)


def new_bot_category_refresh():
    return {
        "complete": False, "continue": None, "members": [], "applied": False,
    }


def refresh_bot_categories(state, users):
    """Refreŝigu ĉiu eo-robotkategorion kun konservata continuado."""
    refreshes = state.setdefault("bot_category_refresh", {})
    if not isinstance(refreshes, dict):
        raise RuntimeError(f"Difektita kategorio-refreŝigo en {STATE_FILE}.")
    # Akceptu la malnovan unukategorian continuadon.
    if any(key in refreshes for key in ("complete", "continue", "members")):
        refreshes = {"bot_categories": refreshes}
        state["bot_category_refresh"] = refreshes
    for state_key in EO_BOT_CATEGORIES:
        refreshes.setdefault(state_key, new_bot_category_refresh())
    save_state(state)

    for state_key, category in EO_BOT_CATEGORIES.items():
        refresh = refreshes[state_key]
        if (not isinstance(refresh, dict)
                or not isinstance(refresh.get("members"), list)
                or not isinstance(refresh.get("complete"), bool)
                or not isinstance(refresh.get("applied", False), bool)
                or "continue" not in refresh):
            raise RuntimeError(f"Difektita kategorio-refreŝigo en {STATE_FILE}: {state_key}")
        refresh.setdefault("applied", False)
        members = set(refresh["members"])
        if not refresh["applied"] and not refresh["complete"]:
            params = {
                "action": "query", "format": "json", "formatversion": 2,
                "list": "categorymembers", "cmtitle": category,
                "cmnamespace": 2, "cmlimit": "max",
            }
            cont = refresh.get("continue")
            if cont:
                params.update(cont)
            while True:
                data = api_get(params, base=API)
                for page in data.get("query", {}).get("categorymembers", []):
                    title = page.get("title", "")
                    for prefix in ("Uzanto:", "Uzantino:", "User:"):
                        if title.startswith(prefix):
                            members.add(title[len(prefix):].replace("_", " "))
                            break
                cont = data.get("continue")
                refresh["members"] = sorted(members)
                refresh["continue"] = cont
                refresh["complete"] = not cont
                save_state(state)
                print(f"  ... {len(members)} kategorianoj konservitaj: {category}")
                if not cont:
                    break
                params.update(cont)
                time.sleep(BOT_CATEGORY_DELAY)
        if not refresh["applied"]:
            checked = state.setdefault(state_key, {})
            for user in users:
                checked[user["name"]] = user["name"] in members
            refresh["applied"] = True
            save_state(state)

    del state["bot_category_refresh"]
    save_state(state)
    return merged_bot_categories(state, users)


def ensure_meta_bot_markers(state, users):
    """Legu la Meta-kategorion kun konservata continuado kaj marku uzantojn."""
    checked = state.setdefault("meta_bot_markers", {})
    category = state.setdefault("meta_bot_category", new_meta_category_state())
    pending = [u["name"] for u in users if u["name"] not in checked]
    if not pending:
        return checked
    members = set(category.get("members", []))
    if not category.get("complete", False):
        params = {
            "action": "query", "format": "json", "formatversion": 2,
            "list": "categorymembers", "cmtitle": META_BOT_CATEGORY,
            "cmnamespace": 2, "cmlimit": "max",
        }
        cont = category.get("continue")
        if cont:
            params.update(cont)
        while True:
            data = api_get(params, base=META_API)
            for page in data.get("query", {}).get("categorymembers", []):
                title = page.get("title", "")
                if title.startswith("User:"):
                    members.add(title[len("User:"):].replace("_", " "))
            cont = data.get("continue")
            category["members"] = sorted(members)
            category["continue"] = cont
            category["complete"] = not cont
            save_state(state)
            print(f"  ... {len(members)} Meta-kategorianoj konservitaj")
            if not cont:
                break
            params.update(cont)
            time.sleep(BOT_CATEGORY_DELAY)
    for name in pending:
        checked[name] = name in members
    save_state(state)
    return checked


def pages_created(username):
    """Kreitaj pagxoj; malplena counts-valoro signifas nul pagxoj."""
    u = urllib.parse.quote(username, safe="")
    data = xtools_get(f"pages_count/eo.wikipedia/{u}/0/noredirects/live")
    if not isinstance(data, dict):
        raise XToolsError(f"Nevalida pages_count-respondo por {username}.")
    counts = data.get("counts")
    if isinstance(counts, dict):
        if not counts:
            return 0
        namespace = counts.get("0")
        if isinstance(namespace, dict) and "count" in namespace:
            return namespace["count"]
    elif "count" in data:
        # Kompatibleco kun la malnova, negrupita respondformato.
        return data["count"]
    raise XToolsError(f"Nevalida pages_count-respondo por {username}.")


def detail_for(state, username):
    detail = state["details"].setdefault(username, new_detail())
    if not isinstance(detail, dict):
        raise RuntimeError(f"Difektitaj detaloj por {username} en {STATE_FILE}.")
    for key, value in new_detail().items():
        detail.setdefault(key, value)
    return detail


def update_detail(state, username, field, fetcher):
    """Konservas unu kampon tuj; redonas True se peto estis farita."""
    detail = detail_for(state, username)
    done_key = f"{field}_complete"
    if detail[done_key]:
        return False
    try:
        value = fetcher(username)
    except XToolsError as e:
        print(f"  {username}/{field}: {e}; la kampo restas por reprovo.")
        return True
    detail[field] = value
    detail[done_key] = True
    save_state(state)
    return True


def wiki_table(title, rows, header):
    """Wiki-tabelo kun liberaj kolumnoj; ĉiu vico jam enhavas ĉion."""
    out = [f"== {title} ==\n", "{| class=\"wikitable sortable\"\n"]
    out.append("|-\n! " + " !! ".join(header) + "\n")
    for row in rows:
        out.append("|-\n| " + " || ".join(str(value) for value in row) + "\n")
    out.append("|}\n")
    return "".join(out)


def displayed_detail(details, username, field):
    """Montru mankantajn valorojn kiel x, neniam kiel nulon."""
    detail = details.get(username, {})
    if not detail.get(f"{field}_complete", False):
        return "x"
    value = detail.get(field)
    return "x" if value is None else value


def parse_args(argv=None):
    """Legu la komandliniajn parametrojn sen konservi la uzantonomon."""
    parser = argparse.ArgumentParser(
        description="Generu la ĉiamtempan eo.wikipedia-uzantotabelon.",
    )
    parser.add_argument(
        "--username", required=True, metavar="USERNAME",
        help="Vikimedia uzantonomo por la API User-Agent; ĝi ne estas konservata.",
    )
    parser.add_argument(
        "--refresh-bot-categories", action="store_true",
        help="Refreŝigu ambaŭ eo-robotkategoriojn antaŭ la tabelgenerado.",
    )
    return parser.parse_args(argv)


def main():
    global UA
    args = parse_args()
    UA = (f"{UA_BASE} (eo.wikipedia community list update; "
          f"contact: {args.username})")
    today = date.today().isoformat()
    state = load_state()
    state["complete"] = False
    save_state(state)
    print("Prenas aux reuzas uzantojn de eo.wikipedia ...")
    users = fetch_all_users(state)
    by_count = sorted(users, key=lambda u: u["editcount"], reverse=True)
    combined = by_count[:TOP_N]

    # Nur la bezonataj ĉiamtempaj detaloj por la elektitaj uzantoj.
    print(f"Prenas aux reuzas XTools-datumojn por la supraj {TOP_N} uzantoj ...")
    for i, u in enumerate(combined, 1):
        name = u["name"]
        pages_attempted = update_detail(state, name, "pages_created", pages_created)
        if pages_attempted:
            time.sleep(XTOOLS_DELAY)
        if i % 25 == 0:
            print(f"  ... {i}/{len(combined)} uzantoj kontrolitaj")
    details = state["details"]
    if args.refresh_bot_categories or "bot_category_refresh" in state:
        refresh_bot_categories(state, combined)
    bot_categories = ensure_bot_categories(state, combined)
    meta_candidates = [u for u in combined if not is_bot(u, bot_categories)]
    meta_bot_markers = ensure_meta_bot_markers(state, meta_candidates)

    def created_value(user):
        value = details.get(user["name"], {}).get("pages_created")
        return value if value is not None else -1

    created_order = sorted(
        combined,
        key=lambda u: (
            -created_value(u), -u["editcount"], u["name"].casefold(), u["name"],
        ),
    )
    created_ranks = {u["name"]: rank for rank, u in enumerate(created_order, 1)}

    rows = []
    non_bot_rank = 0
    for i, u in enumerate(combined, 1):
        name = u["name"]
        robot = is_bot(u, bot_categories, meta_bot_markers)
        if robot:
            sen_robotoj = "x"
        else:
            non_bot_rank += 1
            sen_robotoj = non_bot_rank
        rows.append([
            i,
            sen_robotoj,
            created_ranks[name],
            f"[[Uzanto:{name}|{name}]]",
            "jes" if robot else "ne",
            displayed_detail(details, name, "pages_created"),
            u["editcount"],
        ])

    pending_pages = sum(
        not details.get(u["name"], {}).get("pages_created_complete", False)
        for u in combined
    )
    pending_categories = sum(
        any(u["name"] not in state[key] for key in EO_BOT_CATEGORIES)
        for u in combined
    )
    pending_meta = sum(
        not is_bot(u, bot_categories) and u["name"] not in meta_bot_markers
        for u in combined
    )
    pending = pending_pages + pending_categories + pending_meta
    state["generated"] = today
    state["complete"] = state["users_complete"] and pending == 0
    save_state(state)

    with open(OUTPUT_WIKI, "w", encoding="utf-8") as f:
        f.write(f"<!-- Gxenita la {today} per eo_userlists.py -->\n\n")
        f.write(wiki_table(
            f"{TOP_N} uzantoj kun plej multaj redaktoj",
            rows,
            ["#", "# (sen robotoj)", "# (laŭ kreitaj artikoloj)",
             "Uzanto", "Roboto", "kreitaj artikoloj", "redaktoj"],
        ))
        f.write("\nRoboto: jes = bot/flowbot-grupo, Kategorio:Vikipedio:Robotoj, "
                "Kategorio:Ne plu aktivaj robotoj aŭ "
                "Meta:Category:Bot accounts; ")
        f.write("ne = neniu el tiuj markiloj.\n")
        f.write("# (laŭ kreitaj artikoloj) ordigas la 300 uzantojn laŭ kreitaj artikoloj, "
                "poste laŭ redaktoj kaj uzantonomo.\n")
        f.write("x en # (sen robotoj) = roboto; x en kreitaj artikoloj = ĝusta XTools-valoro mankas.\n")

    print(f"Tabelo kun {len(rows)} uzantoj.")
    print(f"\nEligo: {OUTPUT_WIKI}; konservita stato: {STATE_FILE}.")
    if pending:
        print(f"Atentu: {pending} datumoj mankas. Rerulu por reprovi nur ilin.")
    else:
        print("Chiuj datumoj estas konservitaj; rerulo reuzas ilin sen novaj petoj.")
    print("Kontrolu la grupojn de cxiuj robotoj mane antaux publikigo!")


if __name__ == "__main__":
    main()
