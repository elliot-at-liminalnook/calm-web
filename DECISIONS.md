# Calm Web: decisions and open questions

A Chrome extension (Manifest V3) that hides hostile, sarcastic and low-substance text on any
page before it is readable, using Google's Gemini Decisions API with `gemini-decision-2`.

## Install

1. `./setup-key.sh` copies `~/GEMINI_API_KEY` into `extension/local-key.json` (already run once).
   Or skip it and paste the key into the popup.
2. Chrome → `chrome://extensions` → turn on Developer mode → Load unpacked → pick `extension/`.

## What the API is (checked against the docs on 2026-12-16)

- `POST https://generativelanguage.googleapis.com/v1beta/decisions`, key in the `x-goog-api-key` header.
- One shared `input` plus up to 1,000 typed questions (`noul` yes/no, `choice`, `score`).
  Returns calibrated probabilities, no generated text, 0 output tokens.
- $0.10 per 1M input tokens on the paid tier; free tier exists. No caching or batch API.
- Measured here: 84 questions over 28 blocks in about 0.9 s; 480 questions over 240 blocks in about 1.2 s.

## Decisions I made (each one is up for discussion)

| # | Decision | Why | Alternative |
|---|----------|-----|-------------|
| 1 | **One request per ~100 text blocks**, with the blocks numbered in the shared input and three questions per block that each point at one block. | Measured 240 blocks: 1.2 s batched vs 12.8 s as 240 separate requests, with the same answers on 467 of 480 questions. | One request per block: slightly cleaner isolation, about 10x slower. |
| 2 | **Four yes/no questions per block**: negative tone, conspiracy speculation, intellectual substance, and "is this interface text". | "Hide everything that isn't stimulating" taken literally also hides menus, timestamps, prices and form help. The third question protects those. 87 of 88 on the labelled set (the miss is a sincere obituary, hidden by the tragedy rule) in `test/calibrate.py`. | A single `score` rubric; or a site-by-site list of comment selectors. |
| 3 | **Hide rule**: negative ≥ 0.50 → hide. Conspiracy ≥ 0.50 → hide. Otherwise interface text stays. Otherwise substance < 0.30 → hide. All thresholds are sliders in the popup. | Scores are strongly bimodal, so the exact cut matters little so far. | Tune on your real browsing; see open questions. |
| 4 | **Sarcasm, clickbait and bragging count as negative**, calm reporting of bad news and civil disagreement do not. Wording lives in `extension/questions.json`. | Matches "negative, sarcastic, bad vibes" without hiding every sad or critical thing. | Stricter: hide bad news too. |
| 5 | **"Before the page loads"**: the script runs at `document_start` and greys out each text block the moment it enters the DOM, before it is painted. Text appears only after its verdict. | Nothing toxic is ever readable, at the cost of roughly half a second of grey bars on each page. | Show first, hide after (no delay, but you see a flash of everything). |
| 6 | **If a check fails, text stays hidden** as "Not checked", click to show. A popup switch flips this. With no API key the extension stands down entirely. | Follows the intent. The cost is a greyed-out web during an outage or rate limit. | Fail open. |
| 7 | **Hidden blocks collapse to a one-line stub** showing the reason; click to reveal that block. Popup option to show nothing at all. | Lets you audit what it hides while we tune it. | Remove silently by default. |
| 8 | **A "block" is the nearest non-inline element around a run of text.** Text under 20 characters or 3 words is never checked and stays visible. Skipped entirely: `nav`, `footer`, buttons, form fields, `pre`, editable areas, ARIA navigation and toolbar roles. | Works on any site with no per-site rules. | Per-site adapters for Reddit, X, YouTube, HN would be more precise. |
| 9 | **Images are checked too** (added 2026-12-16 at your request). Hidden when disturbing (gore, shock, sexual, rage-bait) or when they carry no helpful information (memes, pets, scenery, stock or novelty art). Kept: charts, diagrams, maps, screenshots of text or software, documentary photos, logos and icons. Uses the same two sliders as text. 10 of 10 on `test/image_calibrate.py`, including your horse-head screenshot at 92%. | You asked for it. | A separate slider for images. |
| 9a | **Images under 120px are never checked**, nor are SVGs or `data:` images. Images are invisible until loaded and judged. | Skips icons and avatars cheaply. | |
| 9b | **The worker downloads each image itself, shrinks it to 512px JPEG and uploads that**, 8 images per request, about 260 image tokens each plus the questions (see 29). Cached by image URL. This needed the "all sites" host permission. | Works whatever format or size the site serves. No cookies are sent, so images that need a login cannot be fetched and show as "Not checked". | Pass the URL for Google to fetch; cheaper, but fails on format mismatches. |
| 9c | **Not covered**: video, animated GIFs beyond the first frame, CSS background images, and images inside shadow DOM. | Scope. | |
| 10 | **Verdicts are cached on disk by text hash** (added 2026-12-16 at your request). A block is paid for once; reloads, revisits, browser restarts and the same text on another page are free. Sliders never trigger re-checks because thresholds are applied in the page. Bounded at roughly 40k to 80k entries; editing `questions.json` clears it. Failures are not cached. | You asked for per-page caching; keying by text rather than URL gives that plus reuse across pages. Verified: 3 loads across restarts, 26 blocks checked, 52 served from cache. | Key by URL; add an expiry. |
| 11 | **Paused by default on** mail.google.com, docs.google.com, accounts.google.com, calendar.google.com. Per-site pause in the popup. | See the privacy note below. | An allow-list instead: only run on sites you name. |
| 12 | **If Google's input safety filter rejects a batch**, it is split in half repeatedly to find the offending block, which is then treated as fully negative. | One bad comment would otherwise fail 100 blocks. Not exercised in testing. | |
| 13 | **Key handling**: stored in extension storage via the popup, or read from `extension/local-key.json` written by `setup-key.sh`. Calls go from the background worker, never from the page. | Page scripts can't see the key. | |
| 14 | **Chrome first.** | It is what the test tooling here could drive. Firefox needs small manifest changes. | |
| 16 | **Conspiracy means unevidenced speculation** about hidden plots, astroturfing or cover-ups, including "just asking questions". Sourced reporting of proven conspiracies and debunking stay visible. (Added 2026-12-16.) | Otherwise Watergate history and fact-checks would vanish too. | Hide the topic entirely. |
| 17 | **Negative tone widened** to grumbling, jaded or dismissive complaints and partisan political drama, after three Reddit examples you sent got through. | Those examples scored 0.14 to 0.68 before and 0.86 to 0.97 after; no good example was lost. | Narrower wording plus a lower slider. |
| 18 | **Loaded questions are hidden** (added 2026-12-16): questions or grievances phrased as questions that take an unproven claim for granted, with or without a question mark. Open, specific questions stay. Own toggle in the popup. | Your "Why is claude talking as if..." example. | |
| 19 | **Custom rules**: a box in the popup takes plain-language descriptions, one per line (max 20); each becomes one more yes/no question per text block (cutoff: see 27). Seeded with three from your messages: anything negative about AI (in any tone, including calm arguments), advertising, and violence/death/tragedy. | You were adding a category per message; this lets you add them without a code change. Changing the rules clears the cache, so text is re-checked once. Each rule adds about 30 tokens per block. | Hard-code each category. |
| 20 | **Decision 4 is reversed for bad news**: violence, death and tragedy are now hidden even when calmly reported (via the rule in 19). Ranting, moralising and strings of indignant demands count as negative tone. | Your dashcam-shooting and AI-regulation-rant examples. | |
| 21 | **Sibling paragraphs are judged as one unit** when together they are under 3,000 characters, and are hidden and revealed together with a single stub. Longer runs (articles) are still judged per paragraph. | Judging a comment paragraph by paragraph let a rant through in pieces. | Always per paragraph; or per site comment selectors. |
| 22 | **When a post's title is hidden, the whole post goes** (media, video, body), leaving the title's stub. A post is the nearest `<article>`, `role=article` or `<something-post>` element whose first heading or `slot="title"` element is that title. Inline elements with a `slot` attribute are treated as their own blocks. | This is how a video post gets hidden without analysing the video. Built from what I recall of Reddit's markup and tested on a mock with shadow DOM, not on Reddit itself. | Per-site adapters. |
| 23 | **Never stop silently.** If the extension is reloaded under an open page, or has no key, the page shows a small notice (click to reload) instead of quietly showing everything. (2026-12-16) | A stale Reddit tab looked like the filter had broken. | Auto-reload the page; risks losing typed text. |
| 24 | **Known ad elements are removed outright** (Reddit's ad post and sidebar ad elements, AdSense blocks), in addition to the advertising text rule. | Cheaper and cleaner than judging their text. | A full ad-blocker list. |
| 25 | **A pause covers everything inside the paused page**, including embedded frames served from other hosts. Form choices (labels, radio and checkbox options) are never judged. (2026-12-16) | A paused course site still had its quiz answers hidden, because the quiz ran in a frame from a different host. | |
| 26 | **Complaining is a fourth default rule** (2026-12-16): grievances about products, prices, limits, jobs or people, even polite or data-backed ones. Neutral bug reports and requests for help stay. New default rules are added to existing installs once; rules you delete stay deleted. | Your ChatGPT Plus usage-limit example. | Fold it into negative tone; polite complaints scored only 7% to 31% there. |
| 27 | **Custom rules hide at 30%** (50% for interface text such as bylines), with their own slider, instead of 50%. | On your saved Reddit page, real complaints and AI-decline posts scored 0.31 to 0.43. Cost: a help request about Claude and a sincere obituary are now hidden too. | 50%: fewer wrong calls, more gets through. |
| 28 | **Accusations are a fifth default rule** (2026-12-16): claims or hints that someone lied, cheated or acted in bad faith, plus public denials. Established findings and criticism of an argument stay. | Your "Me when I lie" example. | |
| 29 | **Custom rules now apply to images too**, including text shown in them, so screenshots of posts are judged by what they say. Adds about 1,000 tokens per image. | That example's image counted as informative because it is a text screenshot. | Images keep only the general checks. |
| 30 | **Post titles are checked even when short** (6 characters, 2 words). Other short text is still ignored. | "Me when I lie" was under the 20-character minimum. | |
| 31 | **Allow-list mode** (2026-12-16): a popup switch, "Show only what I want". Text is shown only if it scores at least 70% on an editable description of what you want; everything else is hidden. Off by default. The slider is the bar. Interface text (bylines, menus) still shows. | You asked for it: naming what you want is easier than naming everything you don't. | Make it the default. |
| 32 | **"Insightful" means it teaches something specific and non-obvious**: explains a mechanism, draws a conclusion from evidence, argues carefully, or shares a concrete lesson. Ordinary questions, bug reports, announcements and show-and-tell do not count. | You asked for a high bar. Even good questions are hidden; add a line such as "Thoughtful technical questions" to the list to let them in. | Count good questions as insightful. |
| 33 | **Two layers against toxic content in allow-list mode.** The description itself requires calm, good-natured text and rejects each blocklist category even when informative; and the hide rules still overrule it (at 50%, since the bar already removes borderline text). | You asked for the phrasing to keep toxic content out too. Earlier wording alone let 6 of 58 toxic examples past; the final wording lets 0 of 66 past, 8 of them written after it was chosen. | Wording only, dropping the hide rules: cheaper, one layer less. |
| 34 | **In allow-list mode, posts and articles are judged whole.** A title is judged with its post's text, a run of paragraphs by its first 3,000 characters, and headings, lists and pictures inside a passing article stay unless they trip a hide rule. | A high bar on each paragraph would leave a good article full of holes. Risk: a long article that turns bad after its opening stays visible. | Per paragraph. |
| 35 | **Images in allow-list mode** need 70% on "conveys helpful information" (or your description) unless a passing article contains them, and then only 30%. | Charts score only about 20% on "insightful". | |
| 36 | **Politically charged content is a sixth default rule** (2026-12-16): partisan attacks or cheerleading, hot-button issues, election and impeachment drama, slogans, calls to take a side, and reaction headlines, from any side and even in a calm tone. Neutral explanations of policy, law, economics and history stay, as does practical voting information. In allow-list mode the rule also overrules the list, and the list's own wording rejects it. | You asked for it in block mode; it covers both modes because the blocklist defines what counts as toxic there too. | Block mode only. |
| 15 | Name "Calm Web", no icon. | Placeholder. | |

## Things you should know

- **Privacy.** The text and larger images of every page you visit (outside paused sites) is sent to Google. On the
  free tier Google's pricing page says that data is used to improve their products; on the paid
  tier it says it is not. This includes logged-in pages such as banking or medical portals unless
  you pause them. An allow-list (decision 11) is the safer design if that bothers you.
- **Cost.** The demo page (22 blocks) used about 10k tokens, so roughly $0.001 per page load at
  paid rates. The popup shows a running total. I have not checked the free-tier rate limits.
- **Prompt injection.** A page can contain text arguing for its own classification. Block markers
  are escaped, but a determined page could still talk its way to "substantive".

## What was tested

- API called live with the key: single request, batched vs per-block comparison (`test/api_probe.py`),
  question wording on 28 labelled examples (`test/calibrate.py`).
- The extension in headless Chromium 159 on `test/demo.html` (`test/run_browser_test.py`):
  8 of 8 bad blocks hidden, 0 good blocks hidden, including a comment injected after load.
  At load, before verdicts, every text block is in the greyed-out state (`test/extra_checks.py`).
- The popup renders and reads its state.

- Allow-list mode: `test/insight_calibrate.py` (17 of 17 good examples shown, 0 of 19 bland and 0 of 66 toxic ones pass),
  the demo page and the saved Reddit page (`MODE=allow`), and switching modes on an open page (`test/mode_switch_check.py`).
  The examples are ones I wrote or you sent, so expect real pages to be messier.

- Reloading the extension under an open page (`test/reload_check.py`): no errors from the stale script, and the
  "click to reload" notice appears once new text arrives.

## Not tested

- Reddit was tested on a script-free local copy of a feed page you saved (`test/pages/reddit1`): 43 blocks and 7 whole posts hidden. Not tested live, and not on a comment thread page.
- Real sites in general. Expect rough edges on heavy single-page apps (X, Reddit, YouTube) and shadow DOM,
  which the script does not look inside.
- Click-to-reveal, the popup controls changing a live page, the usage counter, the safety-filter
  fallback, rate-limit behaviour, and your regular Chrome (only the system Chromium).
- Known cosmetic issue: when a hidden block contains other visible blocks (the `mixed_bag` comment
  in the demo), the stub sits above the author line and the nested text takes the parent's font size.

## Open questions for you

1. Allow-list or block-list for where it runs?
2. Should neutral, merely informational text (a product description, a recipe step) count as
   stimulating enough? Right now most of it survives via the substance or interface question.
3. Stub or silent removal as the default once you trust it?
4. Do you want it in Firefox as well?
