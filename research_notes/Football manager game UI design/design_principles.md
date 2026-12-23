# Design principles for a weighty, serious, ceremonial text-and-data game interface

**How to read the labels**
- **[EVIDENCE]** = an experiment, corpus study, meta-analysis or technical standard supports it. Limits are stated.
- **[EXPERT]** = opinion or practice from a named practitioner, organisation or product team.
- **[TASTE]** = convention or aesthetic judgement with no test found.
- **(extract only)** = seen in a search-result summary or abstract, not the full document. Treat as slightly weaker.

**Scope note.** No study was found that measures "weight" or "sacredness" of a game interface. The findings below are adjacent evidence (rituals, suspense, legibility, colour, white space, audio), and applying them to a management sim is inference. "Inferences" sections contain design recommendations, not sourced facts.

**The main idea across all the notes (inference).** Treat the game as having two modes. *Working screens* (roster, stats, draft board) should be dense, fast and still. *Ceremony screens* (a pick, a signing, a final whistle, a trophy, a retirement) should be sparse, isolated and paced, and should leave a permanent record. A uniform medium-density card layout does neither job well.

## 1. Information density: what do experts say about density, trust and scanning, and when does whitespace feel light or generic?

### Takeaway
Good density means more useful information per unit of space and time, organised for the task; it does not mean clutter. White space is not the enemy: evidence links it to prestige when it isolates one important thing. Diffuse, evenly spread space around minor things is what tends to feel thin (inference).

### Cited Findings
- [EXPERT] Tufte defines data density as data entries divided by graphic area, and favours a high share of "ink" that carries data. — [Tufte course notes, Georgia Tech](https://faculty.cc.gatech.edu/~stasko/4460/Notes/tufte.pdf) (extract only)
- [EXPERT] Tufte-derived notes argue that low-density computer displays make people view information one piece after another instead of side by side, which harms comprehension. — [Tufte notes, Univ. of Washington](https://staff.washington.edu/larryg/Classes/R560/zz-tufte.html) (extract only; the search summary did not say which of several note pages held this claim)
- [EXPERT] Designer Matt Ström separates visual, information, temporal and value density. He defines UI density as the value a user gets divided by the time and space the interface takes. — [Matt Ström, UI Density](https://mattstromawn.com/writing/ui-density)
- [EXPERT] Ström uses the Bloomberg Terminal as his main example. He credits near-instant loading, not only packed screens, with letting skilled users move among many charts. — [Matt Ström, UI Density](https://mattstromawn.com/writing/ui-density)
- [EXPERT] Ström says actions under about 100 ms feel simultaneous, and that adding animation there can make an app feel slower. — [Matt Ström, UI Density](https://mattstromawn.com/writing/ui-density)
- [EXPERT] Bloomberg's own designers call the Terminal tight and information-dense, say this makes hierarchy hard, and note that even a font change or a moved button can disrupt users. — [Bloomberg](https://www.bloomberg.com/company/stories/how-bloomberg-terminal-ux-designers-conceal-complexity) (extract only; page blocked direct reading; the company describing its own work)
- [EXPERT] Nielsen Norman Group (NN/g) treats higher cognitive load and feature density as normal in complex applications for trained users. — [NN/g, complex applications](https://www.nngroup.com/articles/complex-application-design/) (extract only)
- [EXPERT] NN/g says clutter and confusion follow when data is not organised to fit the expert's workflow. — [NN/g, complex application framework](https://www.nngroup.com/articles/complex-application-design-framework/) (extract only)
- [EXPERT] NN/g's advice for managing visual complexity is predictable placement, clear hierarchy and progressive disclosure. — [NN/g, application design topic](https://www.nngroup.com/topic/applications/) (extract only)
- [EVIDENCE] White space around a product image raised perceived prestige and product evaluation in advertising research (Pracejus, Olsen & O'Guinn 2006). — [Journal of Consumer Research record](https://ideas.repec.org/a/oup/jconrs/v33y2006i1p82-90.html) (extract only; adverts, not software; later work says the effect may be culturally bound)
- [EVIDENCE] Visual complexity and familiarity shape website aesthetic ratings within 50 ms. Low complexity plus high familiarity was rated most appealing across 119 real websites. — [Google Research, Tuch et al. 2012](https://research.google/pubs/the-role-of-visual-complexity-and-prototypicality-regarding-first-impression-of-websites-working-towards-understanding-aesthetic-judgments/) (extract only)
- **Tension to report:** that study measured first-glance appeal, not long-term expert use. It is a real counterweight to "denser is always better", especially for a newcomer's first screen.
- [EXPERT, close product precedent] Football Manager 26 introduced a "Tile and Card" system on every screen: tiles gave a snapshot, and clicking one opened a card with detail. Its stated aims were efficiency, familiarity and predictability. — [Sports Interactive, FM26 interface](https://www.footballmanager.com/features/total-football-total-control-fm26s-reimagined-user-interface) (extract only)
- [EXPERT] The studio's director later said FM26 fell short of many players' expectations, in a statement covering the UI overhaul and immersion. — [Operation Sports](https://www.operationsports.com/football-manager-26-director-admits-game-failed-to-meet-expectations-in-candid-statement/) (extract only)
- [EXPERT] FM27's announced changes move away from that model: fewer cards, tiles mainly for display instead of navigation, more full-screen views, fewer clicks, tables that show as many rows as fit, less empty space, and scouting reports and news readable inside the message. — [Sports Interactive, FM27 interface](https://www.footballmanager.com/fm27/features/fm27-clearer-interface-smoother-navigation)
- [EXPERT] FM27 offers Default, Detailed and Condensed scaling, on 1440p-and-above monitors only. — [Sports Interactive, FM27 interface](https://www.footballmanager.com/fm27/features/fm27-clearer-interface-smoother-navigation)

### Inferences
- The FM26-to-FM27 change is the most relevant precedent found: a team with a very large expert audience tried tile-and-card navigation and is partly reversing it. It is a vendor announcement, so it shows direction, not proof of improvement.
- FM26 was also criticised for polish and technical problems, so its poor reception cannot be blamed on tiles alone.
- Working rules for this project:
  - Show the actual rows, not a card that summarises and links to the rows.
  - Use cards only for things that are really separate objects: a letter, a contract, a player's draft card.
  - Separate regions with rules, alignment and headings before using boxes.
  - Offer a Comfortable/Condensed switch: `:root[data-density="condensed"]{--row:24px}` against `--row:30px`. (Pixel values are taste.)
  - Keep routine navigation instant. Save delay for ceremony.
- Rule of thumb for space: if emptiness surrounds *one important thing*, keep it. If it only separates many unimportant things, spend it on data.

### Gaps
- No controlled study was found showing that density itself raises expert trust. The claim is common practitioner opinion.
- No study was found comparing card layouts with tables for perceived seriousness.
- Nothing solid was found on broadcast-control tools.

## 2. Visual language: how do dark themes, colour, contrast, type, borders, texture and hierarchy affect seriousness?

### Takeaway
Legibility has solid evidence; "seriousness" mostly rests on learned association and taste. Dark surfaces do look heavier, but dark mode usually reads slightly worse, especially at small sizes. A dark theme is defensible if small text is larger, high contrast and backed by a light option.

### Cited Findings
**Dark versus light**
- [EVIDENCE] Light mode beat dark mode on acuity and proofreading for both younger and older adults with normal vision (Piepenbrock et al. 2013). — [NN/g, dark mode review](https://www.nngroup.com/articles/dark-mode/)
- [EVIDENCE] The light-mode advantage grew as text got smaller, and participants did not notice the difference themselves. — [NN/g, dark mode review](https://www.nngroup.com/articles/dark-mode/)
- [EVIDENCE] For glance reading, polarity made no significant difference in simulated daytime. At simulated night, light mode was faster and small dark-mode text was much harder to read (Dobres et al. 2017). — [NN/g, dark mode review](https://www.nngroup.com/articles/dark-mode/)
- [EVIDENCE, small sample] Seven people with cloudy eye media, such as cataracts, read faster in dark mode. — [NN/g, dark mode review](https://www.nngroup.com/articles/dark-mode/)
- [EVIDENCE, conflicting] A 2024 study of data visualisations found no consistent performance difference by polarity across age groups. — [While & Sarvghad 2024](https://arxiv.org/html/2409.10841v1) (extract only)
- [EXPERT] NN/g advises against dark as the general default and recommends letting users switch. — [NN/g, dark mode review](https://www.nngroup.com/articles/dark-mode/)

**Darkness, colour and "weight"**
- [EVIDENCE] Judged by sight alone, darker objects look heavier. — [Walker, Francis & Walker 2010](https://eprints.lancs.ac.uk/id/eprint/49952/) (extract only; tested on balls, not interfaces)
- [EVIDENCE] A 2020 follow-up found the heaviness–brightness link is not just a word association. — [Walker, Scallon & Francis 2020](https://eprints.lancs.ac.uk/id/eprint/139815) (extract only)
- [EVIDENCE] In brand-logo studies, blue was associated with competence and red with excitement. — [Labrecque & Milne 2012](https://link.springer.com/doi/10.1007/s11747-010-0245-y) (extract only)
- [UNVERIFIED] A marketing blog says the same paper ties black to sophistication. This was not confirmed in the paper. — [Inc.](https://www.inc.com/help-scout/psychology-explains-how-to-choose-the-perfect-color-for-your-brand.html)
- [EXPERT] Lucas Pope chose muted colours and stripped-back detail in *Papers, Please* to convey a bleak mood and cut clutter. — [Game Developer, IGF interview](https://gamedeveloper.com/design/road-to-the-igf-lucas-pope-s-i-papers-please-i-)

**Contrast**
- [STANDARD] WCAG AA needs 4.5:1 for normal text and 3:1 for large text (about 24px, or 18.5px bold). Values are not rounded up. — [W3C, contrast minimum](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)
- [STANDARD/EXPERT] W3C warns that thin or unusual fonts can render fainter than their nominal colour, and encourages stronger strokes or extra contrast. — [W3C, contrast minimum](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)

**Type**
- [EVIDENCE] A simulated banking site found no significant trust difference between serif and sans serif. — [PeerJ CS 2022](https://peerj.com/articles/cs-1139) (extract only)
- [WEAK EVIDENCE] A survey of about 45,000 self-selected readers compared trust across typefaces including Baskerville. The write-up stresses the lack of controls and argues that trust is a learned association. — [TUGboat](https://TUG.org/TUGboat/tb33-3/tb105veytsman-fonts.pdf) (extract only)
- [EVIDENCE] In in-vehicle glance reading, humanist type was more legible than square grotesque, and smaller text was less legible, especially in the square face. — [Dobres et al., PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC5213401) (extract only)
- [EVIDENCE] Among men, a humanist face cut total glance time by 10.6% against a square grotesque. — [MIT, automotive typeface study](https://dspace.mit.edu/handle/1721.1/96509) (extract only)
- [STANDARD] `tabular-nums` gives every digit equal width so columns align; `lining-nums` and `slashed-zero` are related options. The CSS property is widely supported. — [MDN, font-variant-numeric](https://developer.mozilla.org/en-US/docs/Web/CSS/font-variant-numeric)

**System fonts and licensing**
- [REFERENCE] Modern Font Stacks (CC0) lists stacks built from installed fonts, including: — [Modern Font Stacks](https://github.com/system-fonts/modern-font-stacks)
  - Transitional serif: `Charter, 'Bitstream Charter', 'Sitka Text', Cambria, serif`
  - Old style serif: `'Iowan Old Style', 'Palatino Linotype', 'URW Palladio L', P052, serif`
  - Industrial: `Bahnschrift, 'DIN Alternate', 'Franklin Gothic Medium', 'Nimbus Sans Narrow', sans-serif-condensed, sans-serif`
- [REFERENCE] The Industrial stack has limited weights, so it suits medium or bold display text. — [Modern Font Stacks](https://github.com/system-fonts/modern-font-stacks)
- [LICENCE] SIL Open Font License (OFL) fonts may be loaded through `@font-face` and bundled with software, including sold software. — [OFL FAQ](https://openfontlicense.org/ofl-faq/)
- [LICENCE] Subsetting a font counts as modification and normally rules out using its Reserved Font Name. — [OFL FAQ](https://openfontlicense.org/ofl-faq/)
- [LICENCE] A WOFF conversion may keep the name only if the font data is otherwise unchanged. — [OFL FAQ](https://openfontlicense.org/ofl-faq/)

### Inferences
- **Two typographic voices.** A serif for things the *world* says (letters, headlines, history, plaques) and a sans with tabular figures for things the *system* says (tables, controls). This is taste, but it gives the serif a meaning instead of using it as decoration.
- **Do not promise that a serif "adds trust".** The direct test found no difference. Its value is association with print, record books and newspapers.
- **Condensed faces:** use for headings, jersey numbers and column labels. Do not use them for small body text; no evidence was found in their favour at small sizes.
- **Hierarchy:** use few sizes with clear jumps. Rank, record and name should be the biggest things on the page, not the labels.
- **Borders and texture [TASTE]:** thin rules, double rules under titles and square corners echo ledgers and printed programmes. Keep texture off areas behind text.
- **Colour budget:** a neutral base, one team accent, and one "honour" colour (such as muted gold) used *only* for championships, records and awards. Scarcity gives the colour meaning.
- **Illustrative palette, contrast calculated for these notes** using the WCAG formula. Hues are taste:

| Text | Role | On `#12151A` | On `#1A1F26` | Use |
|---|---|---|---|---|
| `#E9E4D8` | main text | 14.42 | 13.06 | passes |
| `#A9A698` | secondary text | 7.49 | 6.78 | passes |
| `#C9A45C` | honour gold | 7.80 | 7.06 | passes |
| `#6FB1E0` | link/good | 7.88 | 7.13 | passes |
| `#7A7A72` | dim grey | 4.23 | 3.83 | **fails** for normal text |
| `#6B7480` | dim blue-grey | 3.86 | 3.50 | **fails** for normal text |

- Light "paper" option on `#F3EEE2`: `#1C1A17` 15.00, `#5E584C` 6.09, `#7A5A14` 5.50, `#1F5F8B` 5.91. All pass for normal text. A paper theme is also a legitimate route to gravity: it suits the evidence on reading, and suits letters and history pages.
- **Offline font choice:** start with system stacks (no files, no licence work, but looks vary by computer). For a consistent identity, ship one unmodified OFL display font next to the page, with its licence text included. Do not link to a font service, because that breaks offline use.
- Suggested base: `table{font-variant-numeric:tabular-nums lining-nums}`. Check the digits actually align, since the font must contain those figures.

### Gaps
- No experiment was found linking borders, texture or square corners to perceived seriousness.
- No evidence was found on condensed faces at small sizes.
- The OFL FAQ summary did not mention base64 or data-URI fonts. Shipping the font as a separate file with its licence avoids the question.
- The palette is calculated, not tested on a screen or with users.

## 3. Ritual and pacing: how do ceremony, anticipation, friction and slowing down create weight?

### Takeaway
This is the best-supported lever. Fixed, repeated actions that the *player performs*, followed by a short delay, increased involvement and enjoyment in experiments. Suspense comes from information resolving in stages. Ceremony must stay rare and skippable.

### Cited Findings
**Ritual**
- [EVIDENCE] Vohs et al. (2013) define ritual as symbolic activity, often repeated and unusual, in a fixed sequence of steps. — [Rituals Enhance Consumption, full paper](https://carlsonschool.umn.edu/sites/carlsonschool.umn.edu/files/2026-01/vohs-et-al-2013-rituals-enhance-consumption.pdf)
- [EVIDENCE] A small ritual before eating chocolate raised enjoyment (d = 0.73) and willingness to pay ($0.59 against $0.34). Extra time spent savouring was only marginal (p = .06). — [Vohs et al. 2013](https://carlsonschool.umn.edu/sites/carlsonschool.umn.edu/files/2026-01/vohs-et-al-2013-rituals-enhance-consumption.pdf)
- [EVIDENCE] The same gestures each time beat equally elaborate but changing gestures, and a delay after the gestures raised both anticipated and experienced enjoyment. — [Vohs et al. 2013](https://carlsonschool.umn.edu/sites/carlsonschool.umn.edu/files/2026-01/vohs-et-al-2013-rituals-enhance-consumption.pdf)
- [EVIDENCE] Doing the ritual beat watching someone else do it (d = 0.65). A fourth experiment pointed to involvement as the mechanism. — [Vohs et al. 2013](https://carlsonschool.umn.edu/sites/carlsonschool.umn.edu/files/2026-01/vohs-et-al-2013-rituals-enhance-consumption.pdf)
- **Limits:** one paper, small groups (the reported tests imply roughly 40 to 105 people per experiment), and food and drink only.

**Anticipation and suspense**
- [THEORY] Ely, Frankel & Kamenica model suspense as uncertainty about where beliefs will move next, and surprise as how far they just moved. They apply it to game shows and sports. — [Suspense and Surprise, book chapter record](https://ideas.repec.org/h/wsi/wschap/9789819802982_0008.html) (extract only)
- [EVIDENCE] An NBA television study by Scott Kaplan linked a one-standard-deviation rise in suspense to 2.53–2.91% more viewing; surprise had no measurable effect. — [American Economic Association 2023 conference paper](https://aeaweb.org/conference/2023/program/paper/DTKdAd3B) (extract only)
- [FACT] In the real NFL draft, a pick is written on a card, carried by a runner to a head table, recorded, then shared and announced. — [NBC, time between picks](https://www.nbcnewyork.com/news/sports/nfl/nfl-draft-time-between-picks/6493089/) (extract only)
- [FACT] First-round picks had an eight-minute clock in 2026, down from ten in 2025. — [NBC, time between picks](https://www.nbcnewyork.com/news/sports/nfl/nfl-draft-time-between-picks/6493089/) (extract only)

**Memory of the experience**
- [EVIDENCE] A meta-analysis of 174 effect sizes strongly supports the peak-end rule (r = 0.581, 95% CI 0.487–0.661). Duration had essentially no effect on how experiences were remembered. — [Alaybek et al. 2022](https://ideas.repec.org/a/eee/jobhdp/v170y2022ics0749597822000334.html) (extract only)
- **Caution:** the same paper found the overall average predicts memory about as well. Good peaks do not excuse a dull or irritating routine. — [Alaybek et al. 2022](https://ideas.repec.org/a/eee/jobhdp/v170y2022ics0749597822000334.html) (extract only)
- [EXPERT] NN/g advises designing positive peaks, fixing negative ones and ending journeys well. — [NN/g, peak-end rule](https://www.nngroup.com/articles/peak-end-rule/)

**Effort and waiting**
- [EVIDENCE] People can prefer a slower site that shows its work over an instant one with identical results, across five experiments in travel and dating search. — [Buell & Norton 2011](https://econpapers.repec.org/RePEc:inm:ormnsc:v:57:y:2011:i:9:p:1564-1579) (extract only)
- [EVIDENCE] People value things more when they build them, but only if they finish them. — [Norton, Mochon & Ariely 2012](https://dash.harvard.edu/bitstream/handle/1/12136084/norton%20mochon%20ariely%20third%20round[1].pdf) (extract only)

**Game design opinion**
- [EXPERT] A Game Developer analysis singles out the clacking shutter and heavy stamp in *Papers, Please*, and shows how speed and accuracy pull against each other. — [Game Developer, Papers, Please](https://www.gamedeveloper.com/design/designing-the-bleak-genius-of-i-papers-please-i-)
- [EXPERT] Intense moments lose force when they are frequent or come too early. — [Game Design Skills, pacing](https://gamedesignskills.com/game-design/game-pace/) (extract only)

### Inferences
**A reusable ceremony pattern: Quiet → Act → Hold → Reveal → Record**
1. **Quiet:** remove navigation and dim everything else. One subject on screen.
2. **Act:** the player does one deliberate thing: hand in the card, sign, or name the captain. Always the same action.
3. **Hold:** a short pause. The research supports a delay, but gives no ideal length for an interface; about 0.8 to 2 seconds is a guess to test.
4. **Reveal:** facts arrive in order of rising importance. For a draft pick: round and number → school → position → **name**.
5. **Record:** the event is written somewhere permanent and visible, with the date.

**Suggested ceremony budget** (taste; tune by playtest)

| Tier | Events | Treatment |
|---|---|---|
| 0 | sorting, depth chart, advancing a normal day | instant |
| 1 | routine signing, weekly result | one-line stamp or headline, no blocking |
| 2 | first-round pick, star signing, rivalry win, release of a veteran | full pattern, a few seconds |
| 3 | championship, retirement of a great, being sacked | full screen, own page, permanent plaque |

- **Friction belongs on irreversible choices only.** Replace "Are you sure?" with a consequence statement: "Release Marcus Hale. Nine seasons. $6.2M dead money. This cannot be undone."
- **End every session and season on purpose:** a final whistle with the score alone, then the story, then the stats. A season review page is the natural "end".
- **Suspense needs live uncertainty.** Show scores or picks resolving in steps instead of dumping all results at once.
- **Always allow skip** by key, click and a setting. Repeated forced waiting creates the negative peaks NN/g warns about.
- The labour-illusion result supports showing *real* work ("simulating 16 games", with results arriving). It does not justify fake loading.

### Gaps
- No study was found testing rituals or delays inside video games or management sims.
- No reliable designer source was found on the draft broadcast's sound or staging.
- No first-hand GDC talk on ceremony was located; the game design support here is thinner than the psychology.

## 4. Consequence and memory: how do games make choices feel permanent and characters feel real?

### Takeaway
Permanence, visible loss and recorded history do the work, more than prose volume. Simulations already produce events; players care when the game *selects* and *retells* the notable ones and links them to a past.

### Cited Findings
- [EXPERT] XCOM's Jake Solomon says victory feels real and earned only when something valuable can be lost, and that permanent losses are central to the series. — [Game Developer, XCOM](https://gamedeveloper.com/design/-i-xcom-i-designer-consequences-make-success-so-much-sweeter)
- [EXPERT] Solomon has also credited permadeath with making players attached to their soldiers. — seen in a search summary of several interviews, including [PC Gamer](https://www.pcgamer.com/au/interview-xcom-jake-solomon-pc-gamer) (**not confirmed in the page; do not quote**)
- [EXPERT/THEORY] James Ryan's 2018 dissertation argues emergent stories succeed because people curate them: someone selects and retells what happened. — [Ryan, Curating Simulated Storyworlds](https://escholarship.org/uc/item/1340j5h2) (extract only)
- [EXPERT/THEORY] Ryan says their pleasure is closer to nonfiction than fiction, because the events really did occur in the simulation. — [Emily Short's review](https://emshort.blog/2019/05/21/curating-simulated-storyworlds-james-ryan/)
- [EXPERT/THEORY] Ryan warns that raw simulation output almost always lacks story structure. — [Emily Short's review](https://emshort.blog/2019/05/21/curating-simulated-storyworlds-james-ryan/)
- [EXPERT, dissent] Emily Short thinks curation alone is not the full explanation, and adds interlocking systems, stakes and motivation. — [Emily Short's review](https://emshort.blog/2019/05/21/curating-simulated-storyworlds-james-ryan/)
- [EXPERT] *Caves of Qud* generates an event first, then invents a cause from what is already true about the people involved. Its authors rely on players' tendency to see patterns to complete the story. — [Grinblat & Bucklew 2017](https://pcgworkshop.com/archive/grinblat2017subverting.pdf)
- [EXPERT, self-assessed] The authors matched generated text to the game's handwritten voice. They added a journal later, because players previously had to hold story fragments in their heads. — [Grinblat & Bucklew 2017](https://pcgworkshop.com/archive/grinblat2017subverting.pdf)
- [WEAK EVIDENCE] Generated histories appeared in 14 of the 150 most popular recent community screenshots. — [Grinblat & Bucklew 2017](https://pcgworkshop.com/archive/grinblat2017subverting.pdf)
- [FACT] *Dwarf Fortress* records notable player achievements and lets people read them in Legends mode. — [Wikipedia, Dwarf Fortress](https://en.wikipedia.com/wiki/Losing_is_fun) (extract only)
- [EXPERT] Co-creator Tarn Adams says nobody will read all of a world's hundreds of thousands of events, so the game composes them into small stories. — [Game Rant interview](https://gamerant.com/dwarf-fortress-interview-evolution-after-release/)
- [EXPERT] The newer Legends mode works like a browser, with tabs and hyperlinks. The original made players type historical figures' names. — [Game Rant interview](https://gamerant.com/dwarf-fortress-interview-evolution-after-release/)
- [EXPERT] Paradox's stated vision for *Crusader Kings III* was to put characters into all important mechanics to support memorable emergent stories. — [Paradox, CK3 dev diary 0](https://forum.paradoxplaza.com/forum/threads/ck3-dev-diary-0-the-vision.1265472/page-22) (extract only)
- [EXPERT] A later diary describes new content triggered by a character's memories or by memories two characters share. — [Paradox, dev diary 105](https://forum.paradoxplaza.com/forum/threads/development-diary-105-1-7-bastion-update.1540182/) (extract only; the page would not load)
- [EXPERT] *Papers, Please* keeps its family screen sparse so players fill in the emotion. — [Game Developer, Papers, Please](https://www.gamedeveloper.com/design/designing-the-bleak-genius-of-i-papers-please-i-)

### Inferences
**Concrete features, in rough order of value for effort**
1. **An event ledger.** Store dated events for every person: drafted, first start, injury, contract, award, benched, released. Everything below reads from it.
2. **"Selected, not dumped" news.** Score each event for rarity, stakes and relationship to the player's past choices. Print the top one to three as headlines and send the rest to an archive.
3. **Callbacks.** "He was the 199th pick. You passed on him twice." Specific, true references are cheap and strong because the player remembers causing them.
4. **Cause after effect.** Use the *Qud* method: after an event, choose an explanation from existing facts (age, morale, injury, coach). Only claim causes that do not contradict the simulation.
5. **Permanent, linked places.** Every name is a link, as in Legends mode. Record book, retired numbers, draft-class pages, ring of honour, past-seasons page. Show old holders beside new ones.
6. **Distinct voices.** Owner, scout, beat writer and player's agent each get different sentence length, vocabulary and layout. A letter should look like a letter.
7. **Restraint.** Two exact sentences beat a paragraph of filler. Repeated templates quickly reveal the machinery, so prefer a plain fact to a recycled flourish.
8. **Honest permanence.** If the game autosaves over a decision, say so. An optional "no reload" season mode would raise stakes without forcing them on everyone.

### Gaps
- Attachment claims here are mostly designer testimony, not controlled studies.
- No peer-reviewed study of attachment in sports management games was found.
- The CK3 items and Solomon's attachment remark need a direct source check before being quoted.

## 5. Sound and motion: what role do audio, transitions and passing time play?

### Takeaway
Game audio has a moderate positive effect on enjoyment, with short sound effects better supported than music. Browsers block sound until the player interacts, so sound should be opt-in, sparse and tied to physical-feeling events. Motion should be brief and replaceable.

### Cited Findings
- [EVIDENCE] A 2026 meta-analysis found game audio associated with more positive experience than silence (g = 0.48, 95% CI 0.22–0.74). Dropping one self-selected-music condition cut it to g = 0.34. Only six studies supplied data. — [Heikkilä, Danso & Luck 2026, repository record](https://jyx.jyu.fi/handle/123456789/114649) (extract only)
- [EVIDENCE] Sound effects showed a consistent benefit (g = 0.46). The added value of music was uncertain. These were exploratory subgroup results. — [Heikkilä, Danso & Luck 2026, repository record](https://jyx.jyu.fi/handle/123456789/114649) (extract only)
- [EVIDENCE] One experiment found richer audio effects increased presence, through immersion and sensory fidelity. — [TU Eindhoven, juicy audio](https://research.tue.nl/en/publications/that-sounds-juicy-exploring-juicy-audio-effects-in-video-games/) (extract only)
- [EVIDENCE] Medium and high levels of "juicy" feedback beat both none and extreme amounts. — [Designing Game Feel: A Survey](https://arxiv.org/pdf/2011.09201) (extract only; the survey is reporting another study)
- [EXPERT] Pope focused on a mix of ambient and triggered sounds because the game could not be filled with music. — [Game Developer, IGF interview](https://gamedeveloper.com/design/road-to-the-igf-lucas-pope-s-i-papers-please-i-)
- [TECHNICAL] Browsers generally block audible playback until the user clicks, taps or presses a key. The same applies to Web Audio. — [MDN, autoplay guide](https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Autoplay)
- [TECHNICAL] `play()` returns a promise that rejects with `NotAllowedError` when blocked, so failures must be handled. — [MDN, autoplay guide](https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Autoplay)
- [EXPERT] NN/g suggests about 100 ms for simple feedback and 200–300 ms for large changes; 500 ms starts to drag. The more often an animation is seen, the shorter it should be. — [NN/g, animation duration](https://www.nngroup.com/articles/animation-duration/)
- [TECHNICAL/ACCESSIBILITY] `prefers-reduced-motion` reports a system setting. Scaling and panning large objects can trigger vestibular symptoms, and MDN's example swaps such motion for a fade. It is widely supported. — [MDN, prefers-reduced-motion](https://developer.mozilla.org/en-US/docs/Web/CSS/@media/prefers-reduced-motion)

### Inferences
- **Sound off by default**, with a visible toggle and separate effects and ambience levels. This is a courtesy and accessibility choice; browser rules alone require only one interaction.
- **A small vocabulary of about five sounds:** paper or card placed, stamp, whistle, low crowd swell, page turn. Give each one meaning and never reuse the championship sound.
- **Offline:** make short sounds with Web Audio, or ship small local files with a clear licence. Create or resume the `AudioContext` inside the first click handler.
- **Never let sound carry information alone.** Every cue needs a visible equivalent.
- **Motion that suggests weight [TASTE]:** things settle into place without bouncing. Use fades and short travel with ease-out. Avoid springy overshoot, which reads as playful.
- **Time passing:** a date that visibly advances, with a pause on days that matter, says more than a spinner.
- NN/g's timings suit *interface feedback*. Ceremony holds are pacing, not feedback, so they may run longer if they are rare and skippable.

```css
.reveal{animation:settle 280ms ease-out both}
@keyframes settle{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
@media (prefers-reduced-motion:reduce){
  .reveal{animation:fade 120ms linear both}
  @keyframes fade{from{opacity:0}to{opacity:1}}
}
```

- With reduced motion on, keep the *staged order* of a reveal but advance it by key press or simple fades. The ceremony then survives without movement.

### Gaps
- No study was found on sound in text-heavy management games specifically.
- No evidence was found for an ideal ceremony delay on screen.

## 6. Colour-coded ratings and tables: what are the best practices?

### Takeaway
Use real HTML tables with sticky headers, right-aligned tabular numbers, a frozen name column, sorting buttons and row highlighting. The printed number must carry the meaning; colour only speeds up scanning. Prefer a blue-to-orange scale to red-to-green.

### Cited Findings
**Structure**
- [EXPERT] NN/g advises freezing header rows and columns when a table exceeds the screen, putting a human-readable identifier first, and placing related columns together. — [NN/g, data tables](https://nngroup.com/articles/data-tables)
- [EXPERT] NN/g also recommends light borders, zebra striping, hover highlighting, and easy hiding and reordering of columns. — [NN/g, data tables](https://nngroup.com/articles/data-tables)
- [EVIDENCE, mixed] In a study analysing 2,276 sessions, zebra striping improved accuracy on three of eight questions and did not hurt the others. An earlier study found no accuracy gain. — [A List Apart, zebra striping](https://alistapart.com/article/zebrastripingmoredataforthecase/)
- [EVIDENCE] In a separate survey of just over 1,200 people, single-colour, single-row striping was rated most helpful. The author suggests ruling lines as the next best option. — [A List Apart, zebra striping](https://alistapart.com/article/zebrastripingmoredataforthecase/)

**Colour**
- [STANDARD] Colour must not be the only visual way information is conveyed. A number beside the colour satisfies this. — [W3C, use of color](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html)
- [EVIDENCE] About 8% of men have some colour vision impairment. — [NCEAS guide](https://nceas.ucsb.edu/sites/default/files/2022-06/Colorblind%20Safe%20Color%20Schemes.pdf) (extract only; a [Tableau post](https://www.tableau.com/about/blog/examining-data-viz-rules-dont-use-red-green-together) says 10%)
- [EXPERT] Common guidance is to replace red/green with blue/orange or blue/red, and to vary lightness as well as hue. — [NCEAS guide](https://nceas.ucsb.edu/sites/default/files/2022-06/Colorblind%20Safe%20Color%20Schemes.pdf); [Datawrapper](https://www.datawrapper.de/blog/colorblindness-part2) (extracts only)
- [EXPERT] Bloomberg estimated 20,000 of its users have colour vision deficiency and added alternative colour schemes. — [Bloomberg](https://www.bloomberg.com/company/?p=28086) (extract only; company claim; page blocks direct reading, and which Bloomberg result held it is not confirmed)
- [FACT] Football Manager's older defaults showed high attributes green, middle values yellow and weak ones grey, and players could change them. — [GamePur](https://gamepur.com/?p=112831) (extract only)

**Sorting and keyboard**
- [STANDARD] W3C's sortable-table example puts a real `<button>` in each sortable header and sets `aria-sort` on the active column only. — [W3C APG, sortable table](https://www.w3.org/WAI/ARIA/apg/patterns/table/examples/sortable-table/)
- [STANDARD] It shows direction with ▲ and ▼ text characters, so they survive high-contrast settings. — [W3C APG, sortable table](https://www.w3.org/WAI/ARIA/apg/patterns/table/examples/sortable-table/)
- [STANDARD] A full data grid needs arrow keys, Home/End, Page Up/Down and one tab stop, all coded by the author. — [W3C APG, grid](https://www.w3.org/WAI/ARIA/apg/patterns/grid/)

### Inferences
- **Mute the middle, colour the edges.** If every rating is bright, nothing stands out. Keep average ratings in normal text and colour only the top and bottom bands.
- **Example five-step scale, contrast calculated for these notes on `#12151A`:**

| Band | Colour | Contrast | Extra cue |
|---|---|---|---|
| Elite | `#6FB1E0` | 7.88 | bold |
| Good | `#9DB4C4` | 8.50 | none |
| Average | `#D9D4C7` | 12.36 | none |
| Below | `#E0A458` | 8.38 | none |
| Poor | `#E08A5B` | 6.93 | italic or a small mark |

- The scale has not been checked in a colour-blindness simulator. "Below" and "Poor" are close in hue, so the number and the extra cue matter.
- If green is wanted for familiarity, offer it as a setting and make lightness differ clearly.
- **Keep `<table>`, not `role="grid"`,** unless cells become editable. Native buttons and links already work with a keyboard. Optional shortcuts (`J`/`K` for next and previous player, `/` for search) suit expert players.
- **Sort stats high-to-low on first click**, and names A to Z. Keep ties stable. (Practice, not sourced.)
- **Alignment:** numbers right, text left, headers aligned with their column.

```css
.tbl{border-collapse:separate;border-spacing:0;font-variant-numeric:tabular-nums lining-nums}
.tbl thead th{position:sticky;top:0;z-index:2;background:var(--panel);border-bottom:2px solid var(--rule)}
.tbl .name{position:sticky;left:0;z-index:1;background:var(--panel);text-align:left}
.tbl thead .name{z-index:3}
.tbl td.num,.tbl th.num{text-align:right}
.tbl tbody tr:hover>*,.tbl tbody tr:focus-within>*{background:var(--row-hover)}
```

- Two traps when building this: `border-collapse:collapse` can make borders scroll away from sticky headers, and an ancestor with `overflow` set changes what the header sticks to. (Developer knowledge, not sourced; test in the target browsers.)

### Gaps
- No study was found on the best number of colour bands for player ratings.
- Sticky-header evidence is expert guidance, not measured performance.

## 7. What makes a UI look generic or AI/template-made, and how can this be avoided?

### Takeaway
Generic looks come from unexamined defaults: the same libraries, fonts, colours and rounded cards. The remedy is not more ornament. It is choices that only make sense for *this* subject.

### Cited Findings
- [EVIDENCE] A study of 10,000 websites found that differences between sites peaked around 2008–2010 and then fell. Layout differences fell most, by over 30%. — [Goree et al., The Conversation](https://theconversation.com/yes-websites-really-are-starting-to-look-more-similar-136484) (extract only)
- [EVIDENCE] Sites sharing libraries such as Bootstrap looked more alike, while the underlying code became less similar. — [Goree et al., The Conversation](https://theconversation.com/yes-websites-really-are-starting-to-look-more-similar-136484) (extract only)
- [EVIDENCE/EXPERT] The authors note an upside: similarity can make sites easier to use. — [Goree et al., CHI 2021](https://vision.soic.indiana.edu/papers/websimilarity2021chi.pdf) (extract only)
- [EXPERT, low authority] Developers blame the common blue-purple look on Tailwind UI's old indigo default spreading through training data. — [DEV Community](https://dev.to/alanwest/why-every-ai-built-website-looks-the-same-blame-tailwinds-indigo-500-3h2p) (extract only; plausible, unproven)
- [EXPERT, low authority] Writers list Inter, gradients and stock components as further tells, and blame vague briefs. — [925 Studios](https://www.925studios.co/blog/ai-slop-design-tells); [Superdesign](https://superdesign.dev/blog/why-ai-design-looks-generic) (extracts only)

### Inferences
**Common tells and subject-specific replacements** (taste, informed by the sources above)

| Generic default | Replacement for a football sim |
|---|---|
| Grid of equal rounded cards | One dominant object plus a dense table |
| Purple/blue gradient | Flat neutral base, team colour, rare honour colour |
| Everything the same radius and shadow | Square edges and rules; a shadow only on physical objects such as a letter |
| Emoji or stock icons as labels | Words, jersey numbers, position codes |
| Three big "stat tiles" on top | A standings strip, next opponent and the one decision due |
| Cheerful helper copy | Named people with a stake in the outcome |
| Centred everything | Strong left edge; centre only ceremonies |
| Same layout on every screen | Forms taken from the sport: depth chart, draft card, box score, injury report, letter, plaque |

- **Swap test:** if the team names were replaced with sales figures and the screen still made sense, the design is generic.
- **Keep interactions familiar, make the identity distinctive.** The first-impression study rewards familiar layouts, so be unusual in type, colour, language and artefacts, not in how sorting or navigation works.
- **Invented history gives identity.** A league crest, founding year, trophy name and house style reused everywhere do more than any effect.
- Avoid copying real league or team marks. Original names and crests are safer and support a distinct identity.

### Gaps
- No controlled study was found on what makes people label a design "AI-made". The list of tells is practitioner opinion and will date quickly.

## 8. Synthesis: ranked levers for this project (inference)

### Takeaway
Start with structure, memory and pacing, then polish colour and type. The first group has the better support and does more for "weight" than a new skin.

### Cited Findings
- No new facts. Support for each lever is in the numbered section shown below.

### Inferences

| # | Lever | Support | Effort | Section |
|---|---|---|---|---|
| 1 | Tables with sticky headers, frozen names, tabular figures, sort and hover | expert, standards | low | 6 |
| 2 | Quiet → Act → Hold → Reveal → Record for big moments | evidence, indirect | medium | 3 |
| 3 | Event ledger feeding history, records and callbacks | expert consensus | medium–high | 4 |
| 4 | Replace card grids with one dominant object plus dense data | expert, FM precedent | medium | 1, 7 |
| 5 | Contrast fixes, larger small text, light "paper" option | evidence, standards | low | 2 |
| 6 | One honour colour reserved for permanent achievement | taste | low | 2 |
| 7 | Serif for the world's voice, sans for the system's | taste | low | 2 |
| 8 | Consequence statements in place of "Are you sure?" | expert, indirect | low | 3, 4 |
| 9 | Opt-in set of about five sounds | evidence, moderate | medium | 5 |
| 10 | Reduced-motion, density and colour settings | standards, expert | low–medium | 1, 5, 6 |

**On nostalgia.** The research cannot say how much of the feeling is nostalgia. Much of the weight in a long-loved game probably comes from accumulated personal history with it. That supports investing in saved history: a new game cannot borrow those years, but it can help players build their own.

**A cheap test.** Build one draft pick two ways, instant and with the ceremony pattern. Play a full draft with each and ask which picks are remembered the next day. This checks the peak-end and ritual claims in the actual game.

### Gaps
- These notes did not review the project's current screens. The ranking assumes a typical card-based web UI and should be checked against the actual interface.
- All timings, pixel sizes and hues are starting points, not researched optima.
