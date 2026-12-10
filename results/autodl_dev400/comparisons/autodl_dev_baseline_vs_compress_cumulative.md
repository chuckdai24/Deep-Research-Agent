# baseline vs compress_cumulative

Files: baseline = `results/generation/phase2_r2_autodl/dev_baseline.jsonl`, compress_cumulative = `results/generation/phase2_r2_autodl/dev_compress_cumulative.jsonl`

Questions in both files: 400; only in baseline: 0; only in compress_cumulative: 0. All numbers below are over the questions in both files.

## 1. Overall

|  | baseline | compress_cumulative |
|---|---|---|
| questions | 400 | 400 |
| EM % | 4.25 | 2.75 |
| SM 1 % | 9.00 | 7.00 |
| SM 5 % | 11.00 | 8.50 |
| SM 10 % | 11.50 | 8.75 |
| SM 20 % | 12.50 | 9.25 |
| SM 50 % | 17.00 | 17.00 |
| SM 90 % | 28.25 | 29.75 |
| mean searches | 3.06 | 1.43 |
| mean lookups | 0.96 | 0.47 |
| mean valid rounds | 5.03 | 2.90 |
| mean LLM calls | 5.17 | 3.27 |
| questions without search | 6 | 2 |
| forced finish | 0 | 2 |
| mean distinct passages shown | 5.94 | 3.71 |
| mean distinct entities shown | 4.60 | 2.94 |
| searches with no new entity % | 26.59 | 11.03 |
| searches with a repeated query % | 9.30 | 4.55 |
| shown passages already shown before % | 35.43 | 13.37 |
| entity_recall@3 % | 1.47 | 0.90 |
| entity_recall@10 % | 3.14 | 2.26 |
| entity_recall@100 % | 12.80 | 10.80 |
| entity_recall@1000 % | 32.89 | 32.36 |
| entity_recall % | 39.69 | 33.64 |
| mean seconds/question | 21.19 | 25.91 |

## 2. Per-question outcome

Counts of questions: correct in both / only in baseline / only in compress_cumulative / in neither. McNemar p: exact two-sided McNemar test on the questions correct in only one run (binomial test of 'only baseline' vs 'only compress_cumulative' with p = 0.5), not corrected for multiple tests.

| metric | both | only baseline | only compress_cumulative | neither | McNemar p |
|---|---|---|---|---|---|
| EM | 8 | 9 | 3 | 380 | 0.1460 |
| SM 1 | 23 | 13 | 5 | 359 | 0.0963 |
| SM 5 | 30 | 14 | 4 | 352 | 0.0309 |
| SM 10 | 30 | 16 | 5 | 349 | 0.0266 |
| SM 20 | 32 | 18 | 5 | 345 | 0.0106 |
| SM 50 | 41 | 27 | 27 | 305 | 1.0000 |
| SM 90 | 65 | 48 | 54 | 233 | 0.6208 |

Same prediction (case and spaces ignored): 37 of 400.

## 3. Number of searches per question

| searches | baseline | compress_cumulative |
|---|---|---|
| 0 | 6 | 2 |
| 1 | 88 | 289 |
| 2 | 111 | 80 |
| 3 | 83 | 13 |
| 4 | 49 | 8 |
| 5 | 24 | 4 |
| 6 | 12 | 1 |
| 7 | 7 | 0 |
| 8 | 4 | 2 |
| 9 | 4 | 1 |
| >=10 | 12 | 0 |

Per question, compress_cumulative has fewer searches than baseline: 264, the same: 105, more: 31.

## 4. EM outcome by change in number of searches

| searches in compress_cumulative vs baseline | both | only baseline | only compress_cumulative | neither |
|---|---|---|---|---|
| fewer | 3 | 6 | 2 | 253 |
| same | 3 | 1 | 1 | 100 |
| more | 2 | 2 | 0 | 27 |

## 5. Entity recall (all) per question

compress_cumulative compared with baseline: higher 43, same 225, lower 132.

## 6. Examples

Questions where EM differs, the first 15 of each group in file order. Per Search: query, shown passage ids, number of repeated passages, number of new entities, whether the query repeats an earlier one.

### EM correct only in baseline (9 questions)

#### quest_408_p577

- question: For Russian novels published in 1994 that are literary trilogies, what is the latest publication year?
- gold: 1994


**baseline**: prediction `1994`, searches 2, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find Russian novels published in 1994 that are part of literary trilogies and then determine the latest publication year among them. This... | Russian novels published in 1994 | 25044150-0000 6599305-0005 6599305-0001 | 0 | 2 |  |
| 2 | It seems that the information about Russian novels published in 1994 that are part of literary trilogies is not directly available from the search ... | Russian literary trilogies 1994 | 6599305-0005 6599305-0001 25044150-0000 | 3 | 0 |  |


**compress_cumulative**: prediction `The question cannot be answered based on the current known information.`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find Russian novels published in 1994 that are literary trilogies, and then determine the latest publication year among them. Since I don... | Russian novels published in 1994 that are literary trilogies | 25044150-0000 6599305-0005 6599305-0001 | 0 | 2 |  |


#### quest_648_p577

- question: What is the earliest publication year among novels by Sarah Weeks?
- gold: 2004


**baseline**: prediction `2004`, searches 3, lookups 2, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search for Sarah Weeks and find her novels, then determine the earliest publication year. | Sarah Weeks | 24290828-0001 24290828-0000 5037417-0000 | 0 | 2 |  |
| 2 | Thought 3: Since the search results did not provide specific publication years of her novels, I need to look up individual novels by Sarah Weeks an... | So B. It | 14697203-0000 14697203-0007 18152-0007 | 0 | 2 |  |
| 3 | Thought 4: From the search result, "So B. It" was published in 2004. Now I need to search for "Jumping the Scratch" and find its publication year. | Jumping the Scratch | 5037417-0000 1639794-0000 1120275-0008 | 1 | 2 |  |


**compress_cumulative**: prediction `2007`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the earliest publication year among the novels by Sarah Weeks. I should first search for Sarah Weeks to find her novels and their pu... | Sarah Weeks | 24290828-0001 24290828-0000 5037417-0000 | 0 | 2 |  |


#### quest_735_p2047

- question: How many British war television films based on actual events that were shot in the Republic of Ireland have a recorded duration?
- gold: 2


**baseline**: prediction `2`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the British war television films based on actual events that were shot in the Republic of Ireland and then find the number of them t... | British war television films based on actual events shot in the Republic of Ireland | 5780323-0010 19133980-0001 35718371-0038 | 0 | 3 |  |


**compress_cumulative**: prediction `not available`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find information on British war television films based on actual events that were shot in the Republic of Ireland and have a recorded dur... | British war television films shot in the Republic of Ireland | 5780323-0010 2063767-0002 19133980-0001 | 0 | 3 |  |


#### quest_1037_p364

- question: How many Israeli coming-of-age drama films have Hebrew as their original language?
- gold: 3


**baseline**: prediction `3-4`, searches 2, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search for information about Israeli coming-of-age drama films and their original language. Particularly, I need to find out how many of ... | Israeli coming-of-age drama films | 7359065-0002 29733616-0000 7359065-0000 | 0 | 2 |  |
| 2 | Action 1: Search[Hebrew language films in Israel] Observation 1: Israeli cinema is a cinema in Israel, with most films being produced in Hebrew. So... | Israeli coming-of-age drama films in Hebrew | 7359065-0002 29733616-0000 7359065-0000 | 3 | 0 |  |


**compress_cumulative**: prediction `The provided information does not specify the number of Israeli coming-of-age drama films with Hebrew as their original language. The documents list compilations of films but do not provide informa...`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find Israeli coming-of-age drama films and check if their original language is Hebrew. This requires a search on Israeli coming-of-age dr... | Israeli coming-of-age drama films | 7359065-0002 29733616-0000 7359065-0000 | 0 | 2 |  |


#### quest_1078_p50

- question: How many literary works that are novels were written by Douglas Anthony Cooper?
- gold: 3


**baseline**: prediction `3`, searches 2, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find out the number of novels written by Douglas Anthony Cooper. I will start by searching for Douglas Anthony Cooper. | Douglas Anthony Cooper | 28357342-0028 66299279-0000 61078418-0000 | 0 | 3 |  |
| 2 | It seems that the search results for Douglas Anthony Cooper did not directly provide information about his literary works. Let's try to find more s... | Douglas Anthony Cooper novels | 22029408-0000 12286562-0001 42959610-0004 | 0 | 3 |  |


**compress_cumulative**: prediction `0`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search Douglas Anthony Cooper and find the list of his literary works, then count how many of them are novels. | Douglas Anthony Cooper | 28357342-0028 66299279-0000 61078418-0000 | 0 | 3 |  |


#### quest_1294_p364

- question: How many American science fiction comedy films from 1953 have English as their original language?
- gold: 3


**baseline**: prediction `3`, searches 5, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the American science fiction comedy films from 1953 and check if their original language is English. I will start by searching for A... | American science fiction comedy films 1953 | 13238157-0000 11718628-0000 13227926-0000 | 0 | 3 |  |
| 2 | It seems that there are no direct results for American science fiction comedy films from 1953. I will attempt to search for films from 1953 that ar... | American 1953 science fiction comedy films | 13238157-0000 13227926-0000 14619396-0000 | 2 | 1 |  |
| 3 | It seems the search results are still not providing the specific information needed. Let's try to search for specific films that are both science f... | 1953 American science fiction comedy films | 13238157-0000 13227926-0000 11718628-0000 | 3 | 0 |  |
| 4 | It seems we are still not getting the specific information we need. Let's try a different approach. We'll search for specific films from 1953 that ... | 1953 American science fiction comedy films in English | 13238157-0000 14619396-0000 14664829-0000 | 2 | 1 |  |
| 5 | It seems that the search results are still not providing the information we need about specific American science fiction comedy films from 1953 tha... | 1953 American science fiction comedy films in English | 13238157-0000 14619396-0000 14664829-0000 | 3 | 0 | yes |


**compress_cumulative**: prediction `Insufficient information provided`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer the question, I need to find American science fiction comedy films from 1953 and verify if they have English as their original language. ... | American science fiction comedy films 1953 | 13238157-0000 11718628-0000 13227926-0000 | 0 | 3 |  |


#### quest_1301_p577

- question: What is the latest release year among 2000s psychological horror films about murder and widowhood?
- gold: 2005


**baseline**: prediction `2005`, searches 4, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the latest release year among 2000s psychological horror films about murder and widowhood. To do this, I will first search for such ... | 2000s psychological horror films about murder and widowhood | 12378144-0000 22373231-0000 78360786-0003 | 0 | 3 |  |
| 2 | From the first few sentences of Observation 1, it is clear that there was no specific information about 2000s psychological horror films about murd... | 2000s psychological horror films about murder and widowhood | 12378144-0000 22373231-0000 78360786-0003 | 3 | 0 | yes |
| 3 | From the current observations, it seems that the specific films matching the criteria (psychological horror, about murder and widowhood, from the 2... | psychological horror films about murder and widowhood 2000s | 12378144-0000 22373231-0000 78360786-0003 | 3 | 0 |  |
| 4 | It seems that the exact information we are seeking is not directly provided in the search results. However, let's try to find a film that fits the ... | 2000s psychological horror film about murder and widowhood | 22373231-0000 12378144-0000 78360786-0003 | 3 | 0 |  |


**compress_cumulative**: prediction `Based on the available information, the latest release year among 2000s psychological horror films about murder and widowhood cannot be determined, as the relevant examples provided are from the 20...`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to identify 2000s psychological horror films about murder and widowhood and find their release years. Then, I can d... | 2000s psychological horror films about murder and widowhood | 12378144-0000 22373231-0000 78360786-0003 | 0 | 3 |  |


#### quest_50_p105

- question: How many endemic birds of Socotra have the taxon rank of species?
- gold: 10


**baseline**: prediction `10`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find out how many endemic birds of Socotra have the taxon rank of species. I should first search for information about Socotra's endemic ... | Socotra endemic birds | 489570-0036 12444404-0000 48607529-0007 | 0 | 3 |  |


**compress_cumulative**: prediction `6`, searches 2, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find out how many endemic birds of Socotra have the taxon rank of species. To do this, I need to search for information on endemic birds ... | endemic birds of Socotra | 12444404-0000 489570-0036 15565641-0013 | 0 | 3 |  |
| 2 | Thought 2: From the information provided, I know that Socotra has 178 known bird species, including 6 endemic species. However, it doesn't specific... | endemic birds of Socotra species rank | 77810866-0027 15565641-0013 36495076-0000 | 1 | 2 |  |


#### quest_53_p577

- question: Among parody books published in 1992, what is the latest publication year?
- gold: 1992


**baseline**: prediction `1992`, searches 0, lookups 0, forced finish False


**compress_cumulative**: prediction `1979`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | Thought 1: I need to search for parody books published in 1992 to find the latest publication year. However, the question itself contains an inhere... | parody books published in 1992 | 33799934-0001 33799934-0000 33815463-0000 | 0 | 2 |  |


### EM correct only in compress_cumulative (3 questions)

#### quest_672_p577

- question: What is the latest publication year among novels written by Val McDermid?
- gold: 2016


**baseline**: prediction `2022`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search Val McDermid to find the latest publication year of her novels. | Val McDermid | 220262-0002 220262-0000 1651652-0002 | 0 | 2 |  |


**compress_cumulative**: prediction `2016`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To find the latest publication year among novels written by Val McDermid, I need to search for her works and gather the publication years. | Val McDermid novels | 220262-0000 220262-0002 52087232-0000 | 0 | 2 |  |


#### quest_923_p577

- question: What is the earliest publication year among non-fiction history books from 2019 about genocide?
- gold: 2019


**baseline**: prediction `2018`, searches 3, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to find non-fiction history books about genocide from 2019 and determine their publication years. I will start by s... | non-fiction history books about genocide 2019 | 74009811-0004 65847859-0000 74009811-0000 | 0 | 2 |  |
| 2 | From the search, I see that the publication year for "An American Genocide" by Benjamin Madley is 2017. However, to find the earliest publication y... | genocide books 2019 non-fiction | 74009811-0004 74009811-0000 65847859-0000 | 3 | 0 |  |
| 3 | It seems like there is no publication from 2019 found in the search results about non-fiction history books on genocide. Let me try to search again... | genocide books 2019 | 66679066-0004 74009811-0004 65847859-0000 | 2 | 1 |  |


**compress_cumulative**: prediction `No non-fiction history books about genocide were published in 2019 based on the given information.`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To find the earliest publication year among non-fiction history books from 2019 about genocide, I need to search for books published in 2019 that f... | non-fiction history books about genocide 2019 | 74009811-0004 65847859-0000 74009811-0000 | 0 | 2 |  |


#### quest_1134_p577

- question: What is the earliest release year (publication date) among non-American teen comedy-drama films from the 2010s?
- gold: 2010


**baseline**: prediction `2007`, searches 7, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | Thought 1: I need to find non-American teen comedy-drama films from the 2010s and determine the earliest release year among them. I should start by... | non-American teen comedy-drama films 2010s | 451845-0002 26590194-0000 71362702-0000 | 0 | 3 |  |
| 2 |  | non-American teen comedy-drama 2010s | 71362702-0000 26590194-0000 36550963-0000 | 2 | 1 |  |
| 3 | It seems like the search results are not directly giving us the films we need. We might need to look for specific non-American teen comedy-drama fi... | non-American teen comedy-drama 2010s | 71362702-0000 26590194-0000 36550963-0000 | 3 | 0 | yes |
| 4 | It seems like the search results are still not directly providing us with the specific non-American teen comedy-drama films from the 2010s. Let's t... | non-American teen comedy-drama 2010s | 71362702-0000 26590194-0000 36550963-0000 | 3 | 0 | yes |
| 5 | It seems like the search results are not directly giving us the specific non-American teen comedy-drama films from the 2010s. Let's try a more spec... | non-American teen comedy-drama 2010s | 71362702-0000 26590194-0000 36550963-0000 | 3 | 0 | yes |
| 6 | It seems we are not making progress with the current search strategy. Let's refine our approach by focusing on well-known non-American teen comedy-... | non-American teen comedy-drama 2010s films | 71362702-0000 26590194-0000 25851531-0000 | 2 | 1 |  |
| 7 | It seems like the search results are still not providing the specific teen comedy-drama films from the 2010s. Let's try a more focused approach by ... | non-American teen comedy-drama films 2010s | 451845-0002 26590194-0000 71362702-0000 | 3 | 0 | yes |


**compress_cumulative**: prediction `2010`, searches 5, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find non-American teen comedy-drama films from the 2010s, and then find the earliest release year among them. | non-American teen comedy-drama films 2010s | 451845-0002 26590194-0000 71362702-0000 | 0 | 3 |  |
| 2 | Thought 2: Since the exact film and its release year are not provided in the available information, I will need to search for a more comprehensive ... | non-American teen comedy-drama films 2010s with release years | 64113355-0000 451845-0002 71362702-0000 | 2 | 1 |  |
| 3 |  | List of Australian films of the 2010s | 26590194-0000 10476371-0000 67765495-0000 | 1 | 2 |  |
| 4 | Given the current information, I need to identify non-American teen comedy-drama films from the 2010s and find the earliest release year. Since the... | non-American teen comedy-drama films 2010s with release years | 64113355-0000 451845-0002 71362702-0000 | 3 | 0 | yes |
| 5 | To find the earliest release year among non-American teen comedy-drama films from the 2010s, I need to identify a specific film from such a list an... | List of Australian films of the 2010s | 26590194-0000 10476371-0000 67765495-0000 | 3 | 0 | yes |

