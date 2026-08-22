# reddit-dating pipeline - STATE

Last updated: 2026-08-22

## What this is
A read + draft pipeline over Reddit, run through Travis's own logged-in Chrome
window. Purpose: place a credible intro on Christian dating subs, find compatible
people, and draft personal replies to them.

## Design rules for this project
1. **Nothing sends itself.** `rdt.py` reads Reddit and pre-fills a submit form.
   Every post, comment and DM is clicked by a human. No auto-posting, no bulk DM,
   no second account, no vote activity. This is both an ethics line and the only
   way the account survives: bulk identical outreach is what gets Reddit accounts
   shadowbanned, and a shadowban here is silent (posts look live to you, invisible
   to everyone else).
2. **His words, not generated prose.** r/ChristianDating Rule 9 bans AI-generated
   content outright unless the mods have granted an "Approved AI User" tag. So the
   working method is interview -> he answers -> we cut and structure HIS answers.
   Same posture as the Apostles socratic rule.
3. **No invented facts.** Everything in the profile has to be true and checkable
   in conversation, because a real person will meet him.

## Tooling (built 2026-08-22, verified working)
- `launch.sh` - starts Chrome on DISPLAY :1 with a persistent profile at
  `chrome-profile/` (login survives restarts) and CDP on port 9333.
  Re-running when it is already up is a no-op.
- `rdt.py <cmd>` - attaches over CDP, reads Reddit's own JSON endpoints from
  inside the logged-in page (his cookies, his rate limit, no scraper).
  Commands: `status subs rules feed search post user inbox mine compose shot open`
  Run with `~/.venvs/browser/bin/python rdt.py ...`
  `compose` pre-fills old.reddit's submit form and stops. It never submits.

## Grounded findings (live, 2026-08-22)

### Venue map
| sub | subs | can he post an intro? |
|---|---|---|
| r/ChristianDating | 40,855 | YES - this is the venue. Flair required. |
| r/CatholicDating | 30,666 | NO standalone M4F posts (rules 3, 5, 11). Only the monthly AutoModerator matchmaking threads or their Discord. Undisclosed karma minimum. 1 post/day cap. |
| r/ChristianSingles | 2,300 | Explicitly not a dating sub; intros must not read as a dating profile. |
| r/christiandatingadvice | 10,785 | advice sub, not intros |

Live matchmaking threads found (posted 20d ago, monthly cycle, so a fresh set is
due imminently):
- Male posts: /r/CatholicDating/comments/1vcmtdw/ (62 comments)
- Female posts: /r/CatholicDating/comments/1vcmtea/ (55 comments)
- International: /r/CatholicDating/comments/1vcmteo/ (38 comments)

### r/ChristianDating hard requirements (verbatim from /about/rules.json)
- Rule 4: title format is `[Age]F/M Location`, e.g. `47F South Africa`. Do NOT
  title it "Introduction" - that is what the flair is for.
- Flair: the live flair is `🤴Male Intro🕺` (the 1078-day-old pinned template
  still says "Introduction"; the flair list has moved on - use the live one).
- Body must cover: work/study, hobbies, Christian journey, what he is looking
  for, age range, willing to do long distance / relocate. Pictures or a physical
  description.
- Nicene-Creed Christians only. Single or biblically divorced only. 18+.
- One intro per month. No reposting inside 30 days.
- New / low-karma accounts get caught by the spam filter.
- **Rule 9: AI-generated content is banned** without a mod-granted tag.

### Yield measurement (n=400 posts, 32.1 days of r/ChristianDating/new)
| flair | n | median comments | zero-reply % | median score |
|---|---|---|---|---|
| Discussion | 138 | 21 | 1% | 6 |
| Need Advice | 129 | 19 | 1% | 3 |
| 🤴Male Intro🕺 | 79 | **2** | **23%** | 11 |
| 👸Female Intro💃 | 47 | 8 | 4% | 24 |
| Success Story | 4 | 38 | 0% | 106 |

Read: 79 male intros vs 47 female intros a month (1.7:1 against him), and the
median male intro earns 2 comments with a 23% chance of total silence. The intro
post is table stakes, not the channel. Discussion / Need Advice threads carry
10x the engagement and are where the women in this sub actually spend time.
So the pipeline weights: 1 intro post per month + sustained substantive presence
in Discussion threads + targeted replies to female intros that genuinely fit.

## Open / next
- [ ] Travis logs into Reddit in the open window. `rdt.py status` then reports
      account age + karma, which decides whether the spam filter will eat the
      first post.
- [ ] Profile intake (see PROFILE-INTAKE.md) - his words.
- [ ] Draft intro for r/ChristianDating, he reviews and posts.
- [ ] Watch the fresh CatholicDating male matchmaking thread when it drops.
