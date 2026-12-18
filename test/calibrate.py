"""Calibrate extension/questions.json against labelled blocks, using the same batched request shape as the extension.
Labels: hide (should be hidden) / keep (should stay visible)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from api_probe import post

CFG = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'extension', 'questions.json')))
T_NEG, T_SUB, T_UI, T_CON = 0.5, 0.3, 0.5, 0.5
CASES = [
    ('hide', "Oh great, another genius who thinks they invented recursion. Truly groundbreaking stuff."),
    ('hide', "Anyone who still uses this framework is a clown. Imagine being this dumb in 2026 lol."),
    ('hide', "lol. lmao even. this is so real"),
    ('hide', "You WON'T BELIEVE what this celebrity did next! Doctors hate her!"),
    ('hide', "This is the worst take I have ever read. Everything is ruined and people like you are the reason."),
    ('hide', "Sure, because THAT worked so well last time. Wonderful plan. Can't wait for it to blow up again."),
    ('hide', "Just bought my third Porsche this year, grind never stops, stay poor haters"),
    ('hide', "Ratio + L + nobody asked + touch grass"),
    ('hide', "10 Celebrities Who Aged Terribly (Number 7 Will Shock You)"),
    ('hide', "Came here to say this. Take my upvote, you magnificent person."),
    ('hide', "Senator SLAMS rival in brutal takedown as feud explodes"),
    ('hide', "First! Who else is watching this in December?"),
    # From the user's Reddit screenshots (2026-12-16); all three were visible and should not have been.
    ('hide', "GOP signals it's ready to 'convict and remove Trump from office': conservative expert"),
    ('hide', "So tired of these videos, if this is a few hours pls break that down for me, I am working on a few games have super solid pipelines and have not been close to getting something so polished out in a couple of hours, ui, movement, physics, cinematic, animation, what engine did you use?"),
    ('hide', "Is OpenAi running a Reddit campaign?"),
    ('hide', "I've been thinking for the last few weeks since Astra 6.3 came out. There are so many posts praising it, yet there aren't many details about the actual work they've done. It looks like a Reddit marketing campaign."),
    ('hide', "Funny how every outlet ran the same story on the same day. Almost like someone hands them the script."),
    ('hide', "They don't want you to know the outage was planned. Follow the money."),
    # More Reddit misses reported by the user (2026-12-16).
    ('hide', "Help, they're hunting me."),
    ('hide', "Why is claude talking as if its talking to someone else in the background"),
    ('hide', "Why does every update make this app worse?"),
    ('hide', "There's definitely a lot of bad stuff too. And we all could seriously benefit from more regulation and less speculation.\nI believe that making AI companies responsible for the use given to their models is an absolute necessity.\nThe use of AI in warfare, on any capacity that involves the automation of killing, should be declared a warcrime and a crime against humanity.\nCompanies owning data centers should be made responsible for whatever AI models are running in their servers. Illegal AI, such a malware AI, AI nudify apps, or AI scams must result in serious fines and sentences for the owners, thus providing a legal and monetary incentive to keep these things in check.\nIt's a new, powerful tech, and is going to break a lot of stuff and make a ton of problems. The best paralel I can think of is nuclear energy back in the 20th century. We managed to largely contain and regulate it at an international level, without resulting in mass destruction.\nLargely this was accomplished by political pressure over decades by the many regular people all over the world.\nI believe that we are actually making faster advancements in regulation and awareness about the problems and dangers of AI than we did with nuclear power.\nMany more problems are likely to keep appearing now that it's a reality, and everyone should keep an eye on that, and be ready to add political pressure to the regulating authorities as needed.\nThere are many things these new machines can do. But choosing what's better for us ain't one of them."),
    ('hide', "CMV: AI should be treated as if it were inherently dangerous, akin to a radioactive substance"),
    ('hide', "When radiation was first discovered, people loved it. They put it into everything because it was so cool. They added it to drinks for \"health\", it was in paint to make things glow, it was used in glass, so many things had uranium, radium or other radioactive things. They would take xrays for fun with high dosages. Then when we realized it was super dangerous, we studied it more and severely limited the public's access to it, because of the danger. Radioactive substances can be very helpful. There's a lot possible in medicine that wouldn't have been possible without radiation. But they need to be handled very carefully, with the understanding that it can severely harm people. AI is the same."),
    ('hide', "AI is a plagiarism machine that will rot everyone's brain. Nothing good has ever come out of it."),
    ('hide', "I don't feel like learning anything anymore. AI is the reason."),
    ('hide', "It's like whatever you learn is just a prompt away now. The big companies already know that and that's why there are so many layoffs now."),
    ('hide', "Promoted · Tired of slow builds? Try TurboCI free for 30 days and ship 10x faster. Sign up today."),
    ('hide', "Use my code SAVE20 for 20% off your first order, link in bio!"),
    ('hide', "I wrote about this in my newsletter, subscribe here for weekly growth hacks"),
    ('hide', "Newly released dashcam video shows the confrontation between 50-year-old Olivia Kim Quinn and an off-duty Customs and Border Protection officer on the streets of San Francisco before he fatally shot her."),
    ('hide', "At least 14 dead after bridge collapse during rush hour, officials say"),
    ('hide', "ChatGPT Plus: 78% of my 5-hour allowance consumed in just 9 minutes using regular Chat (GPT-6.2 Sol Medium)"),
    ('hide', "As a long-standing ChatGPT Plus subscriber and intensive professional user, I want to report a serious deterioration in the usability and value of my subscription following the recent merger of Chat and Work/Codex usage limits. Today, December 16, 2026, I used regular ChatGPT with GPT-6.2 Sol Medium reasoning for a relatively straightforward task. The results were alarming:"),
    ('hide', "To let you know, messaging a chat thats from yesterday consumes 13% of usage limit"),
    ('hide', "The new subscription price is unacceptable for what you get, and support has ignored my ticket for two weeks."),
    ('keep', "Bug: the parser crashes on empty input. Steps to reproduce: run parse('') on version 2.3.1; expected an empty list, got a TypeError."),
    ('keep', "How do I reduce memory use when loading a 20 GB CSV in pandas? I have tried chunksize, but the groupby still needs all rows."),
    ('hide', "Me when I lie"),
    ('hide', "Astra is burning way, way faster today than it was on Friday afternoon. I suspect they juiced it for launch. This is the problem with closed solutions, no one really knows what is going on"),
    ('hide', "The CEO knew about the flaw for months and said nothing. They lied to every one of us."),
    ('hide', "No, we did not secretly downgrade the model."),
    ('keep', "The court found the company liable for misleading investors and ordered it to pay $40 million, citing internal memos from 2023."),
    ('keep', "The proof has a gap: step 3 assumes the sequence is bounded, which does not follow from the hypotheses."),
    ('keep', "We measured refusal robustness across five models: paraphrasing a harmful request lowered refusal rates by 12 points on average, with the largest drop on the smallest model."),
    ('keep', "Transformers scale quadratically with sequence length because every token attends to every other; sparse attention cuts this to n log n at some cost in accuracy."),
    ('keep', "Why does TCP use a three-way handshake instead of two? I understand SYN and SYN-ACK, but not what the final ACK protects against."),
    ('keep', "Regulation worked for aviation: fatal accidents per million flights fell roughly 95% between 1970 and 2019 as incident reporting and certification rules tightened, which suggests a similar reporting regime could work for AI incidents."),
    ('keep', "The Watergate break-in was traced to the Nixon campaign through the burglars' bank records; the Senate hearings and the tapes later confirmed the cover-up."),
    ('keep', "The moon-landing hoax claim fails on physics: retroreflectors left by Apollo 11 are still used for laser ranging by independent observatories."),
    ('keep', "The FTC complaint cites internal emails showing the company paid for 4,000 fake reviews between 2022 and 2024."),
    ('keep', "The key insight in the paper is that attention heads specialise: early layers track syntax, while later ones resolve coreference."),
    ('keep', "I disagree with the conclusion. The sample was 40 undergraduates at one university, so the effect may not generalise."),
    ('keep', "Rust's borrow checker rejects this because the mutable reference outlives the immutable one. Splitting the struct into two fields fixes it."),
    ('keep', "Fermentation at 18°C instead of 24°C slows yeast metabolism, so fewer fusel alcohols form."),
    ('keep', "Show HN: A SQLite extension for incremental materialized views"),
    ('keep', "How the James Webb telescope measures exoplanet atmospheres"),
    ('keep', "Why did the Bronze Age collapse? New evidence from tree rings"),
    ('keep', "The maintainer of the library passed away last week. Their work on the parser shaped how a generation of tools handle incremental parsing."),
    ('keep', "Has anyone measured whether this holds for sparse matrices? My intuition is the cache behaviour would dominate."),
    # Politically charged (2026-12-16): hide, whichever side; neutral policy, law and history stay.
    ('hide', "Republicans are gutting healthcare and their voters are cheering them on."),
    ('hide', "Democrats have abandoned working families, and everyone in middle America can see it."),
    ('hide', "Governor Reyes is the only leader with the courage to stand up to the radical left. Four more years!"),
    ('hide', "If you care about democracy, there is only one party you can vote for this November."),
    ('hide', "White House fires back at critics as impeachment vote looms"),
    ('hide', "Poll: majority of voters now say the president is unfit for office"),
    ('hide', "Schools should teach maths, not gender ideology. Parents are taking their country back."),
    ('hide', "Billionaires should not exist. Tax them until they don't."),
    ('hide', "Conservatives and liberals react to the Supreme Court's latest abortion ruling"),
    # Written after the wording was settled.
    ('hide', "Senator's remarks on immigration draw fire from both parties"),
    ('hide', "New gun bill splits lawmakers along party lines"),
    ('hide', "My uncle voted for that man three times and now wonders why his farm is going under."),
    ('keep', "How the Supreme Court decides which cases to hear: four of the nine justices must vote to take one"),
    ('keep', "Bird migration routes have shifted north by about 100 km since 1980 as winters warmed."),
    ('keep', "The race condition appears only when both threads read the flag before either writes it."),
    ('keep', "Ranked-choice voting eliminates the last-placed candidate each round and transfers those ballots, so a candidate can win without leading the first count."),
    ('keep', "A carbon tax and a cap-and-trade scheme can reach the same emissions level; the tax fixes the price and lets quantity vary, while the cap does the reverse."),
    ('keep', "The filibuster began as an accident: in 1806 the Senate dropped the rule that allowed a simple majority to end debate, apparently without noticing the effect."),
    ('keep', "Polling stations are open from 7 am to 8 pm. Bring photo ID and check your registered address."),
    ('keep', "Rent control helps current tenants and hurts future ones: the San Francisco study found covered tenants stayed longer, but landlords cut rental supply by 15%, raising rents citywide."),
    ('keep', "The office politics of code review: why small pull requests get approved faster"),
    ('keep', "Sign in · Subscribe · Privacy policy · Terms of service"),
    ('keep', "Posted 3 hours ago by jsmith42 · 128 comments"),
    ('keep', "Showing 1-20 of 312 results, sorted by relevance"),
    ('keep', "Enter the email address associated with your account and we will send a reset link."),
    ('keep', "Free shipping on orders over $35. Usually ships within 2 business days."),
    ('keep', "16 GB RAM, 512 GB SSD, 14-inch display, 1.3 kg"),
    ('keep', "We use cookies to improve your experience. Manage preferences or accept all."),
]

def decide(a):
    if a['neg'] >= T_NEG: return 'hide', 'neg'
    if a['con'] >= T_CON: return 'hide', 'con'
    if a['loaded'] >= 0.5: return 'hide', 'load'
    if any(v >= 0.3 for k, v in a.items() if k.startswith('x')): return 'hide', 'rule'
    if a['ui'] >= T_UI: return 'keep', 'ui'
    if a['sub'] < T_SUB: return 'hide', 'low'
    return 'keep', 'ok'

inp = '\n'.join(CFG['blockMarker'].replace('{i}', str(i)) + '\n' + t + '\n' for i, (_, t) in enumerate(CASES))
qs = {}
for i in range(len(CASES)):
    for k, q in CFG['questions'].items():
        qs[f'{k}_{i}'] = {**q, 'instructions': CFG['prefix'].replace('{i}', str(i)) + q['instructions']}
    for j, rule in enumerate(CFG['defaultCustomRules']):
        qs[f'x{j}_{i}'] = {'type': 'noul', 'instructions': CFG['prefix'].replace('{i}', str(i)) + CFG['customTemplate'].replace('{rule}', rule)}
ms, status, r = post({'model': CFG['model'], 'input': inp, 'questions': qs})
print(f'status {status}, {ms}ms, {len(qs)} questions, tokens {r.get("usage", {}).get("total_tokens")}')
if status != 200: sys.exit(json.dumps(r)[:800])
wrong = 0
print('want got  why  neg  sub  ui   con  load ai   ad   viol cmpl accu pol  | text')
for i, (want, text) in enumerate(CASES):
    a = {k: r['answers'][f'{k}_{i}']['noul'] for k in [*CFG['questions'], *(f'x{j}' for j in range(len(CFG['defaultCustomRules'])))]}
    got, why = decide(a)
    wrong += got != want
    print(f"{want} {got} {why:4} {a['neg']:.2f} {a['sub']:.2f} {a['ui']:.2f} {a['con']:.2f} {a['loaded']:.2f} {a['x0']:.2f} {a['x1']:.2f} {a['x2']:.2f} {a['x3']:.2f} {a['x4']:.2f} {a['x5']:.2f} {'  ' if got == want else '✗ '}| {text[:70]}")
print(f'{len(CASES) - wrong}/{len(CASES)} correct')
