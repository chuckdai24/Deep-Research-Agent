# baseline vs topk5

Files: baseline = `results/generation/phase2_r2_autodl/dev_baseline.jsonl`, topk5 = `results/generation/phase2_r2_autodl/dev_topk5.jsonl`

Questions in both files: 400; only in baseline: 0; only in topk5: 0. All numbers below are over the questions in both files.

## 1. Overall

|  | baseline | topk5 |
|---|---|---|
| questions | 400 | 400 |
| EM % | 4.25 | 2.75 |
| SM 1 % | 9.00 | 7.50 |
| SM 5 % | 11.00 | 9.00 |
| SM 10 % | 11.50 | 9.50 |
| SM 20 % | 12.50 | 10.00 |
| SM 50 % | 17.00 | 14.50 |
| SM 90 % | 28.25 | 25.25 |
| mean searches | 3.06 | 2.77 |
| mean lookups | 0.96 | 0.84 |
| mean valid rounds | 5.03 | 4.61 |
| mean LLM calls | 5.17 | 4.83 |
| questions without search | 6 | 1 |
| forced finish | 0 | 1 |
| mean distinct passages shown | 5.94 | 9.71 |
| mean distinct entities shown | 4.60 | 6.98 |
| searches with no new entity % | 26.59 | 18.70 |
| searches with a repeated query % | 9.30 | 7.50 |
| shown passages already shown before % | 35.43 | 29.83 |
| entity_recall@3 % | 1.47 | 1.05 |
| entity_recall@10 % | 3.14 | 2.36 |
| entity_recall@100 % | 12.80 | 11.55 |
| entity_recall@1000 % | 32.89 | 32.26 |
| entity_recall % | 39.69 | 37.84 |
| mean seconds/question | 21.19 | 20.26 |

## 2. Per-question outcome

Counts of questions: correct in both / only in baseline / only in topk5 / in neither. McNemar p: exact two-sided McNemar test on the questions correct in only one run (binomial test of 'only baseline' vs 'only topk5' with p = 0.5), not corrected for multiple tests.

| metric | both | only baseline | only topk5 | neither | McNemar p |
|---|---|---|---|---|---|
| EM | 8 | 9 | 3 | 380 | 0.1460 |
| SM 1 | 25 | 11 | 5 | 359 | 0.2101 |
| SM 5 | 30 | 14 | 6 | 350 | 0.1153 |
| SM 10 | 33 | 13 | 5 | 349 | 0.0963 |
| SM 20 | 34 | 16 | 6 | 344 | 0.0525 |
| SM 50 | 43 | 25 | 15 | 317 | 0.1539 |
| SM 90 | 61 | 52 | 40 | 247 | 0.2513 |

Same prediction (case and spaces ignored): 44 of 400.

## 3. Number of searches per question

| searches | baseline | topk5 |
|---|---|---|
| 0 | 6 | 1 |
| 1 | 88 | 112 |
| 2 | 111 | 112 |
| 3 | 83 | 74 |
| 4 | 49 | 43 |
| 5 | 24 | 28 |
| 6 | 12 | 9 |
| 7 | 7 | 6 |
| 8 | 4 | 9 |
| 9 | 4 | 2 |
| >=10 | 12 | 4 |

Per question, topk5 has fewer searches than baseline: 165, the same: 100, more: 135.

## 4. EM outcome by change in number of searches

| searches in topk5 vs baseline | both | only baseline | only topk5 | neither |
|---|---|---|---|---|
| fewer | 1 | 5 | 1 | 158 |
| same | 3 | 4 | 0 | 93 |
| more | 4 | 0 | 2 | 129 |

## 5. Entity recall (all) per question

topk5 compared with baseline: higher 63, same 251, lower 86.

## 6. Examples

Questions where EM differs, the first 15 of each group in file order. Per Search: query, shown passage ids, number of repeated passages, number of new entities, whether the query repeats an earlier one.

### EM correct only in baseline (9 questions)

#### quest_29_p7937

- question: How many fiction books from the 2000s set in Ontario have the form of creative work "novel"?
- gold: 3


**baseline**: prediction `3`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search for fiction books from the 2000s set in Ontario and find the ones that have the form of a "novel". However, this task requires a s... | Ontario fiction books 2000s novel | 23356061-0005 15561629-0000 3217028-0008 | 0 | 3 |  |


**topk5**: prediction `1`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search for fiction books from the 2000s set in Ontario and check their form of creative work to see how many of them are novels. | fiction books from the 2000s set in Ontario | 15561629-0000 20556975-0082 542995-0021 15561629-0036 23356061-0005 | 0 | 4 |  |


#### quest_227_p577

- question: What is the average publication year of non-fiction written works published by Bloomsbury Publishing in 2001?
- gold: 2001


**baseline**: prediction `2001`, searches 3, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to find the non-fiction works published by Bloomsbury Publishing in 2001 and then calculate the average publication... | Bloomsbury Publishing non-fiction 2001 | 209929-0000 719489-0001 719489-0004 | 0 | 2 |  |
| 2 | The information provided does not directly list the non-fiction works published by Bloomsbury Publishing in 2001. I need to find more specific info... | Bloomsbury Publishing non-fiction works 2001 | 209929-0000 719489-0001 719489-0004 | 3 | 0 |  |
| 3 | It seems that the search results are not providing specific information about non-fiction works published by Bloomsbury Publishing in 2001. I need ... | Bloomsbury Publishing non-fiction publications 2001 | 719489-0001 719489-0004 719489-0003 | 2 | 0 |  |


**topk5**: prediction `Insufficient information to determine the average publication year`, searches 2, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to find the non-fiction written works published by Bloomsbury Publishing in 2001 and then calculate their average p... | Bloomsbury Publishing non-fiction 2001 | 209929-0000 719489-0001 719489-0004 53576729-0003 719489-0003 | 0 | 3 |  |
| 2 | From the observations, none of the documents specifically mention the non-fiction works published by Bloomsbury Publishing in 2001. Therefore, I ne... | Bloomsbury Publishing non-fiction 2001 | 209929-0000 719489-0001 719489-0004 53576729-0003 719489-0003 | 5 | 0 | yes |


#### quest_648_p577

- question: What is the earliest publication year among novels by Sarah Weeks?
- gold: 2004


**baseline**: prediction `2004`, searches 3, lookups 2, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search for Sarah Weeks and find her novels, then determine the earliest publication year. | Sarah Weeks | 24290828-0001 24290828-0000 5037417-0000 | 0 | 2 |  |
| 2 | Thought 3: Since the search results did not provide specific publication years of her novels, I need to look up individual novels by Sarah Weeks an... | So B. It | 14697203-0000 14697203-0007 18152-0007 | 0 | 2 |  |
| 3 | Thought 4: From the search result, "So B. It" was published in 2004. Now I need to search for "Jumping the Scratch" and find its publication year. | Jumping the Scratch | 5037417-0000 1639794-0000 1120275-0008 | 1 | 2 |  |


**topk5**: prediction `2007`, searches 1, lookups 2, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the earliest publication year among novels by Sarah Weeks. To do this, I first need to find a list of her novels and their publicati... | Sarah Weeks novels | 24290828-0000 5037417-0000 58971803-0000 24290828-0001 1146295-0028 | 0 | 4 |  |


#### quest_735_p2047

- question: How many British war television films based on actual events that were shot in the Republic of Ireland have a recorded duration?
- gold: 2


**baseline**: prediction `2`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the British war television films based on actual events that were shot in the Republic of Ireland and then find the number of them t... | British war television films based on actual events shot in the Republic of Ireland | 5780323-0010 19133980-0001 35718371-0038 | 0 | 3 |  |


**topk5**: prediction `no`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find British war television films based on actual events that were shot in the Republic of Ireland and have a recorded duration. | British war television films based on actual events shot in the Republic of Ireland | 5780323-0010 19133980-0001 35718371-0038 67532578-0037 10042488-0000 | 0 | 5 |  |


#### quest_1037_p364

- question: How many Israeli coming-of-age drama films have Hebrew as their original language?
- gold: 3


**baseline**: prediction `3-4`, searches 2, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search for information about Israeli coming-of-age drama films and their original language. Particularly, I need to find out how many of ... | Israeli coming-of-age drama films | 7359065-0002 29733616-0000 7359065-0000 | 0 | 2 |  |
| 2 | Action 1: Search[Hebrew language films in Israel] Observation 1: Israeli cinema is a cinema in Israel, with most films being produced in Hebrew. So... | Israeli coming-of-age drama films in Hebrew | 7359065-0002 29733616-0000 7359065-0000 | 3 | 0 |  |


**topk5**: prediction `most, if not all, of these films are in Hebrew`, searches 2, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to search for Israeli coming-of-age drama films and find how many of them have Hebrew as their original language. | Israeli coming-of-age drama films | 7359065-0002 29733616-0000 7359065-0000 28813818-0003 7359065-0001 | 0 | 3 |  |
| 2 | It seems that the direct information about coming-of-age drama films and their original languages is not available in the provided documents. To fi... | Israeli coming-of-age drama films original language | 7359065-0002 29733616-0000 7359065-0000 7252425-0001 9282173-0307 | 3 | 2 |  |


#### quest_1067_p50

- question: How many literary works that are The Godfather novels, or are about the Sicilian Mafia, or are Italian novellas were authored by Leonardo Sciascia?
- gold: 4


**baseline**: prediction `4`, searches 4, lookups 2, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to gather information on Leonardo Sciascia's works. First, I should search for Leonardo Sciascia to find out about his literary works. | Leonardo Sciascia | 621583-0001 239947-0232 80312836-0012 | 0 | 3 |  |
| 2 | Thought 2: From the search result, it is not clear if Leonardo Sciascia authored any The Godfather novels, novels about the Sicilian Mafia, or Ital... | Leonardo Sciascia works | 36594003-0001 621583-0001 80312836-0012 | 2 | 1 |  |
| 3 | Thought 4: Since the search for "Leonardo Sciascia works" did not provide any additional information, I will need to look up specific works by Leon... | Leonardo Sciascia works | 36594003-0001 621583-0001 80312836-0012 | 3 | 0 | yes |
| 4 | Thought 5: It seems like I am not getting relevant information about his literary works through the provided searches. I need to look up specific t... | Leonardo Sciascia novels | 621583-0001 621583-0005 17667676-0002 | 1 | 1 |  |


**topk5**: prediction `3`, searches 2, lookups 3, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find out how many literary works authored by Leonardo Sciascia fit the criteria: The Godfather novels, about the Sicilian Mafia, or Itali... | Leonardo Sciascia | 621583-0001 239947-0232 80312836-0012 36594003-0001 239947-0220 | 0 | 4 |  |
| 2 | Thought 5: Since the search for works directly related to the Sicilian Mafia or Italian novellas did not provide any specific information, I will t... | Leonardo Sciascia Sicilian topics | 80312836-0012 621583-0005 621583-0001 239947-0232 41677798-0122 | 3 | 1 |  |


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


**topk5**: prediction `unknown`, searches 3, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to find American science fiction comedy films from 1953 and check if their original language is English. I will sta... | American science fiction comedy films 1953 | 13238157-0000 11718628-0000 13227926-0000 14619396-0000 22528572-0000 | 0 | 5 |  |
| 2 | From the observation, there seems to be no direct information on American science fiction comedy films from 1953. I need to search for more specifi... | American science fiction comedy films 1953 original language | 13238157-0000 11718628-0000 14664829-0000 22528572-0000 363992-0002 | 3 | 2 |  |
| 3 | From the observation, it seems there was no direct mention of American science fiction comedy films from 1953. However, I can infer that specific f... | American science fiction comedy films 1953 titles | 13238157-0000 11718628-0000 14619396-0000 13227926-0000 14664829-0000 | 5 | 0 |  |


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


**topk5**: prediction `2018`, searches 3, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To find the latest release year among 2000s psychological horror films about murder and widowhood, I need to search for films that fit those criter... | 2000s psychological horror films about murder and widowhood | 12378144-0000 22373231-0000 78360786-0003 22373231-0001 78360786-0002 | 0 | 3 |  |
| 2 | Thought 2: Based on the information provided, I couldn't find a specific film that fits the criteria of a 2000s psychological horror film about mur... | 2000s psychological horror film about murder and widowhood | 22373231-0000 12378144-0000 78360786-0003 35621790-0001 51772737-0020 | 3 | 2 |  |
| 3 | Thought 4: The search for "The Carpenter" did not return a release year. I should try searching for it directly. | The Carpenter (film) | 35621790-0001 3256128-0000 20572820-0000 78213213-0001 52260-0072 | 1 | 4 |  |


#### quest_50_p105

- question: How many endemic birds of Socotra have the taxon rank of species?
- gold: 10


**baseline**: prediction `10`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find out how many endemic birds of Socotra have the taxon rank of species. I should first search for information about Socotra's endemic ... | Socotra endemic birds | 489570-0036 12444404-0000 48607529-0007 | 0 | 3 |  |


**topk5**: prediction `Insufficient information to determine the exact number of endemic bird species with the taxon rank of species on Socotra.`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find out how many endemic birds of Socotra have the taxon rank of species. I will start by searching for information about endemic birds ... | endemic birds of Socotra | 12444404-0000 489570-0036 15565641-0013 48607529-0007 77810866-0027 | 0 | 5 |  |


### EM correct only in topk5 (3 questions)

#### quest_672_p577

- question: What is the latest publication year among novels written by Val McDermid?
- gold: 2016


**baseline**: prediction `2022`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search Val McDermid to find the latest publication year of her novels. | Val McDermid | 220262-0002 220262-0000 1651652-0002 | 0 | 2 |  |


**topk5**: prediction `2016`, searches 3, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find novels written by Val McDermid and check their publication years to find the latest one. | Val McDermid novels | 220262-0000 220262-0002 52087232-0000 19653545-0008 11709313-0000 | 0 | 4 |  |
| 2 | Thought 2: The latest publication year among the novels I found is 2016 for "Out of Bounds." I need to check if there are any other novels by Val M... | Val McDermid latest novel | 220262-0002 220262-0000 11709313-0003 19653545-0008 52087232-0000 | 4 | 0 |  |
| 3 | Thought 3: Based on the information I found, the latest publication year among the novels written by Val McDermid is 2016 for "Out of Bounds." I ne... | Val McDermid latest novel after 2016 | 220262-0002 52087232-0000 220262-0000 41522-0080 11709313-0000 | 4 | 1 |  |


#### quest_923_p577

- question: What is the earliest publication year among non-fiction history books from 2019 about genocide?
- gold: 2019


**baseline**: prediction `2018`, searches 3, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to find non-fiction history books about genocide from 2019 and determine their publication years. I will start by s... | non-fiction history books about genocide 2019 | 74009811-0004 65847859-0000 74009811-0000 | 0 | 2 |  |
| 2 | From the search, I see that the publication year for "An American Genocide" by Benjamin Madley is 2017. However, to find the earliest publication y... | genocide books 2019 non-fiction | 74009811-0004 74009811-0000 65847859-0000 | 3 | 0 |  |
| 3 | It seems like there is no publication from 2019 found in the search results about non-fiction history books on genocide. Let me try to search again... | genocide books 2019 | 66679066-0004 74009811-0004 65847859-0000 | 2 | 1 |  |


**topk5**: prediction `2019`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | Thought 1: To find the earliest publication year among non-fiction history books from 2019 about genocide, I need to search for non-fiction history... | non-fiction history books about genocide 2019 | 74009811-0004 65847859-0000 74009811-0000 66679066-0004 61276592-0000 | 0 | 4 |  |


#### quest_961_p50

- question: How many non-war novels set in the 1810s were authored by Georgette Heyer?
- gold: 6


**baseline**: prediction `Cannot determine the exact number with the given information`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the number of non-war novels authored by Georgette Heyer that are set in the 1810s. I will start by searching Georgette Heyer. | Georgette Heyer | 80880-0000 44185872-0000 80880-0004 | 0 | 2 |  |


**topk5**: prediction `6`, searches 2, lookups 2, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find out the number of non-war novels set in the 1810s that were authored by Georgette Heyer. | Georgette Heyer novels 1810s | 44185872-0000 44185872-0003 80880-0048 44185872-0005 80880-0042 | 0 | 2 |  |
| 2 | Thought 4: Since the direct information about novels set in the 1810s is not available, I need to search for more specific details about Heyer's no... | Georgette Heyer Regency novels 1810s | 44185872-0000 80880-0015 80880-0048 80880-0014 44185872-0007 | 2 | 0 |  |

