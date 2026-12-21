# Pilgrim GEO assessment

## Three-minute presentation

Open the [live dashboard](https://pilgrim-geo-visibility-veq6.onrender.com/) for the latest run. For the fixed submission benchmark, use the [three-page presentation PDF](output/Pilgrim-GEO-Assessment.pdf) alongside the [interactive dashboard](output/dashboard.html#executive). Extract the archive first. The demo uses recorded results and needs no API keys.

### 0:00–0:35 · Where does Pilgrim appear?

Open **Executive report**, then **AI answers**. On both 19 and 21 December 2026, Gemini and Groq each answered 25 India-focused haircare questions. Mamaearth appeared in 23 of 50 answers on the first date and 24 of 50 on the second. Pilgrim appeared in none on either date. The same answer can mention several brands. These results apply to this sample only.

Search for “Which serum is best for hair growth?” and read the two answers together. Notice which brands appear and what the models say about choosing a product. Model statements still require fact-checking.

### 0:35–1:15 · Which questions deserve a response?

Open **Forum insights**. Of the 30 exported groups, eleven have multiple mentions. The remaining 19 are early signals. Open the hard-water question and follow a thread to see the shopper's original concern. Then open **India search** to compare that concern with local search suggestions.

The forum sample includes Mumsnet, HairLossTalk, IndusLadies and FirstCry. It provides global context. It cannot establish Indian demand on its own. The suggestion counts measure coverage of the sampled searches, not monthly volume.

### 1:15–1:55 · What should the team publish?

Open **Evaluation & Reliability → Editorial review** and show the [hard-water comparison](output/content/03-g-water-hair-hard-filtered.md). Someone who has just moved wants to know what to buy. The draft separates water hardness from chlorine reduction and gives the reader a question to ask before spending money.

Open **Action center**. Compare the postpartum FAQ, dandruff shampoo guide and hard-water comparison against the live priorities. Compare the dates of the original discussions with current Indian search suggestions. Ask an editor to check wording, sources and product claims before publication. A priority score guides review and cannot predict sales.

### 1:55–2:30 · Which sources do models select?

Open **Evaluation & Reliability** to compare the two measurement dates, inspect changed answers and review the separate India AI Overview sample. Two searches returned 21 references in total. Three lookups remain unresolved.

Open **Citations**. A separate experiment supplied search excerpts. Pilgrim pages appeared among the options in six of 50 answers and received zero citations. Of 93 citations overall, 81 matched excerpt wording. Open a matched quote. An exact phrase match does not validate every claim or demonstrate spontaneous citation.

### 2:30–3:00 · How will the team know whether it worked?

Open **Monitoring**. Record the date of each published change. On the next run, compare the same model and question pairs. Review any movement of five percentage points or more alongside the underlying answers. Two dates show a change between runs. They cannot establish a sustained trend or a causal effect.

If asked about **Advanced visibility**, show the completion count. Branded prompts name Pilgrim directly. Use unbranded results to study discovery. The four-category study is still collecting and stays separate from the core assessment.

## Review checklist

| Brief requirement | Evidence | Remaining limitation |
|---|---|---|
| 30 ranked question groups | [CSV](output/questions.csv) with 29 recorded dates and 45 distinct discussion links | Eleven groups recur. Some discussions are several years old. |
| Three drafts | [Postpartum FAQ](output/content/01-g-hair-loss-postpartum-pregnancy.md), [shampoo guide](output/content/02-g-dandruff-shampoo-scalp-replacement.md), [water comparison](output/content/03-g-water-hair-hard-filtered.md) | Editorial examples. Human approval is still needed. |
| Competitor benchmark | [CSV](output/share_of_voice.csv) with six brands across two models | The two dates share 50 comparable pairs. One Gemini response was recovered by a targeted retry. |
| Citation evidence | [Linked pages](output/citations.csv) and the dashboard’s answer evidence | The unaided sample returned no source domains. |
| Weekly operation | Scheduler and [two-week regression test](tests/test_assessment.py) | GitHub Actions triggers the hosted job and archives public measurements. The downloadable snapshot is static. |

## Production verification

The [commissioning workflow](https://github.com/GiteshRao/05-geo-visibility-engine/actions/runs/50781578087) archived a partial batch. One Groq answer needed a retry. After a Render restart, the [recovery workflow](https://github.com/GiteshRao/05-geo-visibility-engine/actions/runs/50782905265) completed all 50 answers and saved the [verified checkpoint](https://github.com/GiteshRao/05-geo-visibility-engine/commit/845f576d08f8e70c97ea21a1cf17ab6e16f9be09). Release pushes triggered both runs during setup. Regular runs now use the Monday schedule. The first calendar-triggered execution remains to be observed.

## Draft review

The postpartum draft attributes its timeline to the [American Academy of Dermatology](https://www.aad.org/public/diseases/hair-loss/insider/new-moms) and avoids promising a product outcome. The shampoo guide points to [label and use guidance](https://www.aad.org/public/everyday-care/hair-scalp-care/scalp/treat-dandruff). The water comparison links to [NSF standards](https://www.nsf.org/consumer-resources/articles/standards-water-treatment-systems) and separates water-treatment claims from hair growth. The automated check flags selected risky phrases and missing thread links. It cannot certify medical accuracy or publication readiness.
