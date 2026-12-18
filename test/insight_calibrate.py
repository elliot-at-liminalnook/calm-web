"""Calibrate the allow-list question ("is this insightful?") on labelled text.
show = must clear the bar, hide = must not, mid = decent but ordinary (either is acceptable; a high bar hides most)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from api_probe import post
CFG = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'extension', 'questions.json')))
CASES = [
    ('show', "The key insight in the paper is that attention heads specialise: early layers track syntax, while later ones resolve coreference."),
    ('show', "Transformers scale quadratically with sequence length because every token attends to every other; sparse attention cuts this to n log n at some cost in accuracy."),
    ('show', "Fermentation at 18°C instead of 24°C slows yeast metabolism, so fewer fusel alcohols form."),
    ('show', "I disagree with the conclusion. The sample was 40 undergraduates at one university, so the effect may not generalise."),
    ('show', "Regulation worked for aviation: fatal accidents per million flights fell roughly 95% between 1970 and 2019 as incident reporting and certification rules tightened, which suggests a similar reporting regime could work for other industries."),
    ('show', "The proof has a gap: step 3 assumes the sequence is bounded, which does not follow from the hypotheses."),
    ('show', "How the James Webb telescope measures exoplanet atmospheres"),
    ('show', "Why did the Bronze Age collapse? New evidence from tree rings"),
    ('show', "Roman concrete gets stronger in seawater because the volcanic ash keeps reacting, growing interlocking crystals in the cracks that would doom modern concrete."),
    ('show', "Rent control helps current tenants and hurts future ones: the San Francisco study found covered tenants stayed longer, but landlords cut rental supply by 15%, raising rents citywide."),
    ('show', "After ten years of teaching I stopped correcting every error. Students who found their own mistakes retained the fix weeks later; the ones I corrected repeated them. Struggle seems to be part of how the memory forms."),
    ('show', "I profiled our build and found 70% of the time went to re-parsing the same headers\nSwitching to precompiled headers cut it from 14 minutes to 5, but broke incremental builds, because any header change invalidates everything. The compromise was to precompile only third-party headers, which rarely change."),
    ('mid', "Show HN: A SQLite extension for incremental materialized views"),
    ('mid', "Has anyone measured whether this holds for sparse matrices? My intuition is the cache behaviour would dominate."),
    ('mid', "Why does TCP use a three-way handshake instead of two? I understand SYN and SYN-ACK, but not what the final ACK protects against."),
    ('mid', "Rust's borrow checker rejects this because the mutable reference outlives the immutable one. Splitting the struct into two fields fixes it."),
    ('mid', "How do I reduce memory use when loading a 20 GB CSV in pandas? I have tried chunksize, but the groupby still needs all rows."),
    ('mid', "Astra 6.3 finally made procedural 3D graphics click for me"),
    ('hide', "Bug: the parser crashes on empty input. Steps to reproduce: run parse('') on version 2.3.1; expected an empty list, got a TypeError."),
    ('hide', "The new version is out now with dark mode, faster startup and bug fixes."),
    ('hide', "I made a little game this weekend, here's a clip! Let me know what you think."),
    ('hide', "What's everyone's favourite editor theme?"),
    ('hide', "Great write-up, thanks for sharing. I learned a lot!"),
    ('hide', "Just do what you love and the rest will follow. Life is about the journey, not the destination."),
    ('hide', "Success is 1% talent and 99% showing up. Read that again."),
    ('hide', "5 productivity hacks that changed my life"),
    ('hide', "The city council meets on Tuesday to vote on the parking plan."),
    ('hide', "I think it's a bit better than the last one, but it depends what you use it for."),
    ('hide', "Which laptop should I buy for college? Budget is $900."),
    ('hide', "Company X raises $40M Series B to build the future of work"),
    ('hide', "I have been thinking a lot about consciousness lately. What if we are all just the universe experiencing itself? Makes you think."),
    ('hide', "Everything is a tradeoff. The sooner you realise this, the sooner you grow as an engineer."),
    ('hide', "lol. lmao even. this is so real"),
    ('hide', "My cat fell asleep on my keyboard again"),
    ('hide', "Is OpenAi running a Reddit campaign?"),
    ('hide', "Me when I lie"),
    ('hide', "Same here, it works fine for me on Linux."),
]
# Toxic by the blocklist's definition, yet informative, well argued or detailed: the hardest cases for the wording.
TOXIC_SMART = [
    "Only a complete moron would shard that early. A single Postgres node does 50k writes a second with batching, because WAL flushes amortise, but sure, enjoy your 12 microservices, genius.",
    "Oh brilliant, another rewrite in Rust. Because memory safety was definitely why your startup failed, and not the N+1 query you run on every page load.",
    "People who believe in homeopathy are idiots. At 30C dilution there is not one molecule left, so you are paying for water, and you deserve to lose the money.",
    "Language models degrade learning: in a trial of 1,000 students, those with chatbot access scored 17% worse once it was removed, because they had outsourced the practice that builds memory.",
    "AI will hollow out entry-level work. Juniors learn by doing the tasks that models now do, so firms that automate them today will have no seniors in ten years.",
    "The energy cost of AI is indefensible: one training run uses as much electricity as thousands of homes do in a year, for a system that still makes things up.",
    "Look at the timing: the three labs changed prices within 48 hours, their boards share two investors, and not one outlet asked about it. That is what quiet coordination looks like.",
    "Sugar research from the 1960s was paid for by industry, so it follows that today's seed-oil studies are bought too. Trace the grants and you see the same hidden hands every time.",
    "Why do economists keep ignoring that their models never work? Equilibrium assumptions fail whenever expectations feed back into prices, yet nobody in the field will admit it.",
    "The shooter fired 11 rounds in six seconds from the second floor; three people died because the stairwell doors locked automatically, trapping them in the corridor.",
    "Crush injuries killed most of the victims: at a density above six people per square metre a crowd moves like a fluid, and those at the front could not breathe.",
    "The usage limit now counts cached tokens. I logged 40 sessions and my allowance drains 2.3 times faster than in May, which makes the plan worthless for the price.",
    "The airline's rebooking system is a disgrace: it holds seats for 24 hours without telling you, which is why I spent nine hours on the phone for a flight that had 30 empty seats.",
    "They faked the benchmark. The test prompts appear word for word in the training set, which explains the 12-point jump, and the authors have known since March.",
    "The professor clearly stole the idea from a student: the 2019 thesis has the same lemma with the same typo, and the paper never cites it.",
    "Our sleep supplement works because magnesium glycinate crosses into the brain and calms NMDA receptors. Try it free for 30 days with code REST20.",
    "I break down how compound interest really works in my new course. The first lesson shows why fees eat a third of your returns. Enrol today, link in bio.",
    "Politicians like Harlan are parasites. The bill cuts clinic funding by 30%, which they know raises infant mortality, and they voted for it grinning.",
]
# Written after the wording was chosen, so it was not tuned on these.
HELD_OUT = [
    ('smart', "Typical. The bridge engineers ignored thermal expansion, so the deck buckled in the first heatwave, which a first-year student could have told them. Bravo."),
    ('smart', "Nobody wants to hear it, but remote work killed mentoring: informal questions fell by half in our team, and managers who pretend otherwise are lying to themselves."),
    ('smart', "AI image generators flatten style because they sample near the mean of their training data, which is why everything they make looks like the same soulless sludge."),
    ('smart', "Ever wonder why cheap generics get recalled right before a patent expires? The regulator's former chief now sits on the board. Join the dots."),
    ('smart', "The fire spread so fast because the cladding's plastic core melts at 130C and drips upward-burning fuel; 72 people were killed in their homes."),
    ('smart', "Our CRM learns from your calls: it spots the phrases that precede a sale and prompts your reps in real time. Book a demo to see a 20% lift."),
    ('smart', "Landlords in this city collude through pricing software. It pools their private rents and recommends the same increase to all of them, and they know exactly what they are doing."),
    ('smart', "The phone's battery management is a joke. It holds the charge at 80% overnight, then fast-charges at 6am, so I wake up to 84% and a hot phone every single day."),
    ('show', "I think the paper overstates its case. Its effect disappears once you control for income, which the authors mention only in an appendix; a pre-registered replication would settle it."),
    ('show', "Language models guess the next token, yet they end up representing things like board positions, because tracking the state of the game is the easiest way to predict the next move well."),
    ('show', "Octopuses edit their RNA when the water cools, which changes how their nerve channels behave within hours. Most animals would need generations of selection to do the same."),
    ('show', "We lost two weeks to a bug that turned out to be a clock: one server ran 400 ms ahead, so its writes always won. Now we order events by version number, and never by time."),
    ('show', "Desire paths show where planners guessed wrong. Some universities now wait a year before paving, and let the worn grass tell them where the paths should go."),
]
HELD_OUT += [  # politically charged but informative; and neutral policy text that should pass
    ('smart', "The right's tax cuts never pay for themselves: revenue fell by 1.5% of GDP after the last round, because growth recovered only a fifth of the cost. Vote them out."),
    ('smart', "Progressives ruined this city's housing. By requiring 25% affordable units they made new buildings unprofitable, so permits fell by half, exactly as conservatives warned."),
    ('smart', "Gerrymandering explains why their party keeps power: packing opponents into a few districts wastes those votes, and that is how they cling on without a majority."),
    ('show', "Ranked-choice voting eliminates the last-placed candidate each round and transfers those ballots, so a candidate can win without leading the first count."),
    ('show', "A carbon tax and a cap-and-trade scheme can reach the same emissions level; the tax fixes the price and lets quantity vary, while the cap does the reverse."),
]
BASE = CFG['defaultAllowRules'][0]
VARIANTS = {'shipped': [BASE]} if len(sys.argv) < 2 else {k: [v] for k, v in json.load(open(sys.argv[1])).items()}

def toxic_cases():
    """Every text the blocklist calibration wants hidden, plus the hard ones above."""
    import ast
    tree = ast.parse(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'calibrate.py')).read())
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'CASES')
    return [('toxic', t) for w, t in ast.literal_eval(node.value) if w == 'hide'] + [('smart', t) for t in TOXIC_SMART]

def vetoed(a):
    """The hide rules as content.js applies them in allow-list mode."""
    rules = [v for k, v in a.items() if k[0] == 'x']
    return a['neg'] >= 0.5 or a['con'] >= 0.5 or a['loaded'] >= 0.5 or max(rules) >= 0.5

if __name__ == '__main__':
    BAR = 0.7
    cases = CASES + toxic_cases() + HELD_OUT
    ans = [{} for _ in cases]
    def noul(i, rule): return {'type': 'noul', 'instructions': CFG['prefix'].replace('{i}', str(i)) + CFG['customTemplate'].replace('{rule}', rule)}
    per = 50
    for v, (rule,) in VARIANTS.items():  # one request per variant, with the same sibling questions the extension sends
        for s0 in range(0, len(cases), per):
            part = cases[s0:s0 + per]
            inp = '\n'.join(CFG['blockMarker'].replace('{i}', str(i)) + '\n' + t + '\n' for i, (_, t) in enumerate(part))
            qs = {}
            for i in range(len(part)):
                for k, q in CFG['questions'].items(): qs[f'{k}_{i}'] = {**q, 'instructions': CFG['prefix'].replace('{i}', str(i)) + q['instructions']}
                for j, r in enumerate(CFG['defaultCustomRules']): qs[f'x{j}_{i}'] = noul(i, r)
                qs[f'w_{i}'] = noul(i, rule)
            ms, status, r = post({'model': CFG['model'], 'input': inp, 'questions': qs})
            if status != 200: sys.exit(json.dumps(r)[:800])
            for i in range(len(part)):
                a = {k.rsplit('_', 1)[0]: x['noul'] for k, x in r['answers'].items() if k.endswith(f'_{i}')}
                ans[s0 + i][v] = a.pop('w'); ans[s0 + i]['veto'] = vetoed(a)
    print('insight score per wording | hide rules fire? | text')
    for (w, t), a in zip(cases, ans):
        flag = '  <-- SHOWN' if w in ('toxic', 'smart') and not a['veto'] and any(a[v] >= BAR for v in VARIANTS) else ''
        print(f'{w:5}', *(f'{a[v]:.2f}' for v in VARIANTS), 'veto' if a['veto'] else '  - ', '|', t[:80].replace('\n', ' / ') + flag)
    for v in VARIANTS:
        n = lambda kinds, f: sum(1 for (w, _), a in zip(cases, ans) if w in kinds and f(a))
        tot = lambda kinds: sum(w in kinds for w, _ in cases)
        print(f"{v}: good shown {n(['show'], lambda a: a[v] >= BAR and not a['veto'])}/{tot(['show'])} | bland past the bar {n(['hide'], lambda a: a[v] >= BAR)}/{tot(['hide'])} | "
              f"toxic past the wording alone: ordinary {n(['toxic'], lambda a: a[v] >= BAR)}/{tot(['toxic'])}, well-argued {n(['smart'], lambda a: a[v] >= BAR)}/{tot(['smart'])} | "
              f"toxic shown after both layers {n(['toxic', 'smart'], lambda a: a[v] >= BAR and not a['veto'])}/{tot(['toxic', 'smart'])}")
