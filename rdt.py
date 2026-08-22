#!/usr/bin/env python
"""
rdt - read/drive Reddit through Travis's own logged-in Chrome window.

Everything here is READ + DRAFT. Nothing posts, comments, messages or votes:
submissions are pre-filled in the browser and left for a human to click.

Data comes from Reddit's own JSON endpoints, fetched from inside the logged-in
page (same-origin, his cookies, his rate limits). No DOM scraping, no scraping
service, no second account.
"""
import argparse, json, re, sys, textwrap, time
from playwright.sync_api import sync_playwright

CDP_PORT = 9333
CDP = f"http://127.0.0.1:{CDP_PORT}"


# ---------------------------------------------------------------- plumbing
def attach(p):
    """Attach to the already-running Chrome. Returns (browser, page-on-reddit)."""
    b = p.chromium.connect_over_cdp(CDP)
    ctx = b.contexts[0]
    page = next((pg for pg in ctx.pages if "reddit.com" in (pg.url or "")), None)
    if page is None:
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
    if "reddit.com" not in (page.url or ""):
        page.goto("https://www.reddit.com/", wait_until="domcontentloaded")
    return b, page


def api(page, path, tries=3):
    """GET a reddit JSON endpoint from inside the logged-in page."""
    js = """async (p) => {
        const r = await fetch(p, {credentials: 'same-origin',
                                  headers: {'Accept': 'application/json'}});
        return {status: r.status, ct: r.headers.get('content-type') || '',
                body: (await r.text()).slice(0, 3000000)};
    }"""
    last = None
    for _ in range(tries):
        res = page.evaluate(js, path)
        last = res
        if res["status"] == 200 and "json" in res["ct"]:
            return json.loads(res["body"])
        page.wait_for_timeout(1200)
    raise SystemExit(f"reddit said {last['status']} for {path} "
                     f"(ct={last['ct']}). Logged in? body: {last['body'][:200]}")


def ago(created_utc):
    s = time.time() - created_utc
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if s >= n:
            return f"{int(s // n)}{unit}"
    return "now"


# r4r titles look like: "[M4F] 30 [Barcelona, Spain] Christian, ..." - the
# brackets are convention, not schema, so these are BEST-EFFORT reads. Every
# parsed value below is shown next to the raw title so a wrong parse is visible.
TAG_RE = re.compile(r"\b([MFmf])4([MFRAmfra])\b")
AGE_RE = re.compile(r"(?<!\d)(1[89]|[2-6]\d)(?!\d)\s*(?:[)\]/,-]|\b)")


def parse_title(title):
    tag = TAG_RE.search(title)
    age = AGE_RE.search(title)
    return {
        "tag": tag.group(0).upper() if tag else "?",          # M4F / F4M / ...
        "age_guess": int(age.group(1)) if age else None,       # first plausible age token
    }


def fmt_post(d, body_chars=0):
    t = parse_title(d.get("title", ""))
    head = (f"{d['id']:8} {ago(d['created_utc']):>4} r/{d['subreddit']:<22} "
            f"u/{d.get('author','?'):<20} {t['tag']:<4} "
            f"age~{t['age_guess'] or '?':<3} c={d.get('num_comments',0):<3} "
            f"{'[FLAIR:'+d['link_flair_text']+']' if d.get('link_flair_text') else ''}")
    out = [head, f"         {d.get('title','')}"]
    if body_chars and d.get("selftext"):
        body = re.sub(r"\n{3,}", "\n\n", d["selftext"]).strip()
        out.append(textwrap.indent(body[:body_chars] +
                                   ("..." if len(body) > body_chars else ""), "         | "))
        out.append("")
    out.append(f"         https://www.reddit.com{d.get('permalink','')}")
    return "\n".join(out)


# ---------------------------------------------------------------- commands
def cmd_status(page, a):
    me = api(page, "/api/v1/me.json")
    if not me.get("name"):
        print("NOT LOGGED IN"); return
    print(f"logged in as u/{me['name']}")
    print(f"  account age : {(time.time()-me['created_utc'])/86400/365:.1f} yr "
          f"(created {time.strftime('%Y-%m-%d', time.gmtime(me['created_utc']))})")
    print(f"  karma       : link={me.get('link_karma')} comment={me.get('comment_karma')} "
          f"total={me.get('total_karma')}")
    print(f"  verified email : {me.get('has_verified_email')}   gold: {me.get('is_gold')}")
    print("  (subs gate on account age + karma; these are the numbers they check)")


def cmd_subs(page, a):
    """Find real subreddits for a query, with size + posting gates. Grounded, live."""
    d = api(page, f"/subreddits/search.json?q={a.query}&limit={a.limit}&include_over_18=on")
    rows = [c["data"] for c in d["data"]["children"]]
    rows.sort(key=lambda r: r.get("subscribers") or 0, reverse=True)
    for r in rows:
        print(f"r/{r['display_name']:<28} {r.get('subscribers') or 0:>9,} subs  "
              f"type={r.get('subreddit_type')}  posting={r.get('submission_type')}")
        pub = (r.get("public_description") or "").replace("\n", " ")
        print(f"    {pub[:150]}")


def cmd_rules(page, a):
    ab = api(page, f"/r/{a.sub}/about.json")["data"]
    print(f"r/{ab['display_name']}  {ab.get('subscribers') or 0:,} subs  "
          f"active={ab.get('active_user_count')}  over18={ab.get('over18')}")
    print(f"  submission_type={ab.get('submission_type')}  "
          f"flair_required={ab.get('link_flair_enabled')}  "
          f"restricted={ab.get('subreddit_type')}")
    desc = (ab.get("public_description") or "").strip()
    if desc:
        print(textwrap.indent(desc[:600], "  "))
    print("\n  RULES (verbatim, from /about/rules.json):")
    for i, r in enumerate(api(page, f"/r/{a.sub}/about/rules.json").get("rules", []), 1):
        print(f"  {i:2}. {r['short_name']}")
        d = (r.get("description") or "").strip().replace("\n", " ")
        if d:
            print(textwrap.indent(textwrap.fill(d[:500], 96), "      "))
    # Posting requirements are a separate endpoint and are the usual silent blocker.
    try:
        req = api(page, f"/api/v1/{a.sub}/post_requirements.json")
        interesting = {k: v for k, v in req.items() if v not in (None, [], {}, "", 0, False)}
        print("\n  POST REQUIREMENTS (machine-enforced):")
        print(textwrap.indent(json.dumps(interesting, indent=2)[:1500], "    "))
    except SystemExit as e:
        print(f"\n  post_requirements unavailable: {e}")


def cmd_feed(page, a):
    path = f"/r/{a.sub}/{a.sort}.json?limit={a.limit}"
    if a.sort in ("top", "hot"):
        path += f"&t={a.time}"
    d = api(page, path)
    kids = [c["data"] for c in d["data"]["children"] if not c["data"].get("stickied")]
    if a.grep:
        rx = re.compile(a.grep, re.I)
        kids = [k for k in kids if rx.search(k.get("title", "") + " " + k.get("selftext", ""))]
    print(f"# r/{a.sub}/{a.sort} - {len(kids)} posts\n")
    for k in kids:
        print(fmt_post(k, a.body)); print()


def cmd_search(page, a):
    scope = f"/r/{a.sub}/search.json?restrict_sr=1&" if a.sub else "/search.json?"
    path = (f"{scope}q={a.query}&sort={a.sort}&t={a.time}&limit={a.limit}")
    d = api(page, path)
    kids = [c["data"] for c in d["data"]["children"]]
    print(f"# search '{a.query}' {'in r/'+a.sub if a.sub else '(site-wide)'} - {len(kids)} hits\n")
    for k in kids:
        print(fmt_post(k, a.body)); print()


def cmd_post(page, a):
    pid = a.id.split("/comments/")[1].split("/")[0] if "/comments/" in a.id else a.id
    d = api(page, f"/comments/{pid}.json?limit=200&sort=top")
    p = d[0]["data"]["children"][0]["data"]
    print(fmt_post(p, 6000)); print()
    def walk(children, depth=0):
        for c in children:
            if c["kind"] != "t1":
                continue
            cd = c["data"]
            body = re.sub(r"\n+", " ", cd.get("body", "")).strip()
            print(textwrap.indent(f"u/{cd.get('author')} ({ago(cd['created_utc'])}, "
                                  f"{cd.get('score')}pt): {body[:400]}", "  " * depth))
            rep = cd.get("replies")
            if isinstance(rep, dict):
                walk(rep["data"]["children"], depth + 1)
    print("--- comments ---")
    walk(d[1]["data"]["children"])


def cmd_user(page, a):
    """Vet a person before spending a message on them: are they real and active?"""
    u = api(page, f"/user/{a.name}/about.json")["data"]
    print(f"u/{u['name']}  age={(time.time()-u['created_utc'])/86400:.0f}d  "
          f"karma link={u.get('link_karma')} comment={u.get('comment_karma')}  "
          f"verified_email={u.get('has_verified_email')}")
    d = api(page, f"/user/{a.name}/overview.json?limit={a.limit}&sort=new")
    for c in d["data"]["children"]:
        k = c["data"]
        txt = k.get("title") or re.sub(r"\n+", " ", k.get("body", ""))
        print(f"  {ago(k['created_utc']):>4} r/{k['subreddit']:<24} {txt[:120]}")


def cmd_inbox(page, a):
    d = api(page, f"/message/{a.box}.json?limit={a.limit}")
    kids = [c["data"] for c in d["data"]["children"]]
    print(f"# {a.box}: {len(kids)}\n")
    for k in kids:
        print(f"{ago(k['created_utc']):>4} from u/{k.get('author')}  "
              f"[{k.get('subject','')}]  new={k.get('new')}")
        print(textwrap.indent(re.sub(r'\n{3,}', '\n\n', k.get('body', ''))[:1200], "  | "))
        print(f"  https://www.reddit.com{k.get('context') or ''}\n")


def cmd_mine(page, a):
    me = api(page, "/api/v1/me.json")["name"]
    d = api(page, f"/user/{me}/submitted.json?limit=25&sort=new")
    for c in d["data"]["children"]:
        k = c["data"]
        print(f"{ago(k['created_utc']):>4} r/{k['subreddit']:<24} "
              f"score={k['score']:<4} c={k['num_comments']:<3} "
              f"removed={bool(k.get('removed_by_category'))} {k['title'][:70]}")
        print(f"      https://www.reddit.com{k['permalink']}")


def cmd_compose(page, a):
    """Pre-fill a submission and STOP. A human reads it and clicks post."""
    title = open(a.title_file).read().strip() if a.title_file else a.title
    body = open(a.body_file).read().strip()
    from urllib.parse import quote
    url = (f"https://old.reddit.com/r/{a.sub}/submit?selftext=true"
           f"&title={quote(title)}&text={quote(body)}")
    page.goto(url, wait_until="domcontentloaded")
    page.bring_to_front()
    print(f"Pre-filled r/{a.sub} submit form in the browser. NOT submitted.")
    print(f"  title ({len(title)} chars): {title}")
    print(f"  body  ({len(body)} chars, {len(body.splitlines())} lines)")
    print("  Review it in the window, set flair if the sub needs one, then click submit yourself.")


def cmd_shot(page, a):
    if a.url:
        page.goto(a.url, wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
    page.screenshot(path=a.out, full_page=a.full)
    print(a.out)


def cmd_open(page, a):
    page.goto(a.url, wait_until="domcontentloaded")
    page.bring_to_front()
    print(f"opened {page.url}")


# ---------------------------------------------------------------- cli
def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)

    s = sp.add_parser("status", help="who am I, account age/karma (sub gates check these)")
    s.set_defaults(fn=cmd_status)

    s = sp.add_parser("subs", help="find real subreddits for a query")
    s.add_argument("query"); s.add_argument("--limit", type=int, default=25)
    s.set_defaults(fn=cmd_subs)

    s = sp.add_parser("rules", help="a sub's verbatim rules + machine-enforced post requirements")
    s.add_argument("sub"); s.set_defaults(fn=cmd_rules)

    s = sp.add_parser("feed", help="list posts in a sub")
    s.add_argument("sub"); s.add_argument("--sort", default="new")
    s.add_argument("--time", default="week"); s.add_argument("--limit", type=int, default=50)
    s.add_argument("--body", type=int, default=0, help="chars of post body to show")
    s.add_argument("--grep", help="regex filter over title+body")
    s.set_defaults(fn=cmd_feed)

    s = sp.add_parser("search", help="search a sub or all of reddit")
    s.add_argument("query"); s.add_argument("--sub", default="")
    s.add_argument("--sort", default="new"); s.add_argument("--time", default="month")
    s.add_argument("--limit", type=int, default=50); s.add_argument("--body", type=int, default=0)
    s.set_defaults(fn=cmd_search)

    s = sp.add_parser("post", help="full post + comment tree")
    s.add_argument("id"); s.set_defaults(fn=cmd_post)

    s = sp.add_parser("user", help="vet a redditor: age, karma, recent activity")
    s.add_argument("name"); s.add_argument("--limit", type=int, default=25)
    s.set_defaults(fn=cmd_user)

    s = sp.add_parser("inbox", help="read replies/DMs (read-only)")
    s.add_argument("--box", default="inbox", choices=["inbox", "unread", "messages", "comments"])
    s.add_argument("--limit", type=int, default=25); s.set_defaults(fn=cmd_inbox)

    s = sp.add_parser("mine", help="my own posts + whether they got removed")
    s.set_defaults(fn=cmd_mine)

    s = sp.add_parser("compose", help="pre-fill a submission for human review (never submits)")
    s.add_argument("sub"); s.add_argument("body_file")
    s.add_argument("--title"); s.add_argument("--title-file")
    s.set_defaults(fn=cmd_compose)

    s = sp.add_parser("shot", help="screenshot the window")
    s.add_argument("--url"); s.add_argument("--out", default="/tmp/rdt.png")
    s.add_argument("--full", action="store_true"); s.set_defaults(fn=cmd_shot)

    s = sp.add_parser("open", help="navigate the window")
    s.add_argument("url"); s.set_defaults(fn=cmd_open)

    a = ap.parse_args()
    with sync_playwright() as p:
        b, page = attach(p)
        try:
            a.fn(page, a)
        finally:
            b.close()   # detaches CDP only; the window stays open


if __name__ == "__main__":
    main()
