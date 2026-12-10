# baseline vs compress_step

Files: baseline = `results/generation/phase2_r2_autodl/dev_baseline.jsonl`, compress_step = `results/generation/phase2_r2_autodl/dev_compress_step.jsonl`

Questions in both files: 400; only in baseline: 0; only in compress_step: 0. All numbers below are over the questions in both files.

## 1. Overall

|  | baseline | compress_step |
|---|---|---|
| questions | 400 | 400 |
| EM % | 4.25 | 1.75 |
| SM 1 % | 9.00 | 4.75 |
| SM 5 % | 11.00 | 6.25 |
| SM 10 % | 11.50 | 7.00 |
| SM 20 % | 12.50 | 8.00 |
| SM 50 % | 17.00 | 11.25 |
| SM 90 % | 28.25 | 16.25 |
| mean searches | 3.06 | 2.34 |
| mean lookups | 0.96 | 0.38 |
| mean valid rounds | 5.03 | 3.73 |
| mean LLM calls | 5.17 | 3.85 |
| questions without search | 6 | 4 |
| forced finish | 0 | 1 |
| mean distinct passages shown | 5.94 | 5.25 |
| mean distinct entities shown | 4.60 | 4.09 |
| searches with no new entity % | 26.59 | 17.93 |
| searches with a repeated query % | 9.30 | 4.91 |
| shown passages already shown before % | 35.43 | 25.29 |
| entity_recall@3 % | 1.47 | 1.08 |
| entity_recall@10 % | 3.14 | 2.64 |
| entity_recall@100 % | 12.80 | 11.65 |
| entity_recall@1000 % | 32.89 | 32.86 |
| entity_recall % | 39.69 | 38.15 |
| mean seconds/question | 21.19 | 17.69 |

## 2. Per-question outcome

Counts of questions: correct in both / only in baseline / only in compress_step / in neither. McNemar p: exact two-sided McNemar test on the questions correct in only one run (binomial test of 'only baseline' vs 'only compress_step' with p = 0.5), not corrected for multiple tests.

| metric | both | only baseline | only compress_step | neither | McNemar p |
|---|---|---|---|---|---|
| EM | 5 | 12 | 2 | 381 | 0.0129 |
| SM 1 | 17 | 19 | 2 | 362 | 0.0002 |
| SM 5 | 23 | 21 | 2 | 354 | 0.0001 |
| SM 10 | 24 | 22 | 4 | 350 | 0.0005 |
| SM 20 | 26 | 24 | 6 | 344 | 0.0014 |
| SM 50 | 32 | 36 | 13 | 319 | 0.0014 |
| SM 90 | 51 | 62 | 14 | 273 | 0.0000 |

Same prediction (case and spaces ignored): 26 of 400.

## 3. Number of searches per question

| searches | baseline | compress_step |
|---|---|---|
| 0 | 6 | 4 |
| 1 | 88 | 107 |
| 2 | 111 | 146 |
| 3 | 83 | 85 |
| 4 | 49 | 37 |
| 5 | 24 | 9 |
| 6 | 12 | 6 |
| 7 | 7 | 4 |
| 8 | 4 | 0 |
| 9 | 4 | 0 |
| >=10 | 12 | 2 |

Per question, compress_step has fewer searches than baseline: 180, the same: 107, more: 113.

## 4. EM outcome by change in number of searches

| searches in compress_step vs baseline | both | only baseline | only compress_step | neither |
|---|---|---|---|---|
| fewer | 1 | 5 | 2 | 172 |
| same | 3 | 0 | 0 | 104 |
| more | 1 | 7 | 0 | 105 |

## 5. Entity recall (all) per question

compress_step compared with baseline: higher 77, same 226, lower 97.

## 6. Examples

Questions where EM differs, the first 15 of each group in file order. Per Search: query, shown passage ids, number of repeated passages, number of new entities, whether the query repeats an earlier one.

### EM correct only in baseline (12 questions)

#### quest_29_p7937

- question: How many fiction books from the 2000s set in Ontario have the form of creative work "novel"?
- gold: 3


**baseline**: prediction `3`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search for fiction books from the 2000s set in Ontario and find the ones that have the form of a "novel". However, this task requires a s... | Ontario fiction books 2000s novel | 23356061-0005 15561629-0000 3217028-0008 | 0 | 3 |  |


**compress_step**: prediction `Based on the information available, it is likely that there are at least 2 fiction novels from the 2000s set in Ontario. However, to give a more accurate number, a more detailed search or a specifi...`, searches 2, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find fiction books from the 2000s set in Ontario and determine how many of them have the form of a novel. To do this, I would need to sea... | Ontario novels 2000s | 15561629-0000 23356061-0005 542995-0021 | 0 | 3 |  |
| 2 | Since the search didn't provide a direct answer, I will assume that without more specific information, we can only list some known novels from the ... | Ontario novels 2000s examples | 20556975-0082 542995-0021 6999-0092 | 1 | 2 |  |


#### quest_227_p577

- question: What is the average publication year of non-fiction written works published by Bloomsbury Publishing in 2001?
- gold: 2001


**baseline**: prediction `2001`, searches 3, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to find the non-fiction works published by Bloomsbury Publishing in 2001 and then calculate the average publication... | Bloomsbury Publishing non-fiction 2001 | 209929-0000 719489-0001 719489-0004 | 0 | 2 |  |
| 2 | The information provided does not directly list the non-fiction works published by Bloomsbury Publishing in 2001. I need to find more specific info... | Bloomsbury Publishing non-fiction works 2001 | 209929-0000 719489-0001 719489-0004 | 3 | 0 |  |
| 3 | It seems that the search results are not providing specific information about non-fiction works published by Bloomsbury Publishing in 2001. I need ... | Bloomsbury Publishing non-fiction publications 2001 | 719489-0001 719489-0004 719489-0003 | 2 | 0 |  |


**compress_step**: prediction `Information not available`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To solve this, I need to gather the publication years of non-fiction written works published by Bloomsbury Publishing in 2001 and then calculate th... | Bloomsbury Publishing non-fiction works 2001 | 209929-0000 719489-0001 719489-0004 | 0 | 2 |  |


#### quest_408_p577

- question: For Russian novels published in 1994 that are literary trilogies, what is the latest publication year?
- gold: 1994


**baseline**: prediction `1994`, searches 2, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find Russian novels published in 1994 that are part of literary trilogies and then determine the latest publication year among them. This... | Russian novels published in 1994 | 25044150-0000 6599305-0005 6599305-0001 | 0 | 2 |  |
| 2 | It seems that the information about Russian novels published in 1994 that are part of literary trilogies is not directly available from the search ... | Russian literary trilogies 1994 | 6599305-0005 6599305-0001 25044150-0000 | 3 | 0 |  |


**compress_step**: prediction `No such Russian novel exists based on the available information.`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find Russian novels published in 1994 that are literary trilogies, and determine the latest publication year among them. However, I curre... | Russian novels published in 1994 that are literary trilogies | 25044150-0000 6599305-0005 6599305-0001 | 0 | 2 |  |


#### quest_648_p577

- question: What is the earliest publication year among novels by Sarah Weeks?
- gold: 2004


**baseline**: prediction `2004`, searches 3, lookups 2, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search for Sarah Weeks and find her novels, then determine the earliest publication year. | Sarah Weeks | 24290828-0001 24290828-0000 5037417-0000 | 0 | 2 |  |
| 2 | Thought 3: Since the search results did not provide specific publication years of her novels, I need to look up individual novels by Sarah Weeks an... | So B. It | 14697203-0000 14697203-0007 18152-0007 | 0 | 2 |  |
| 3 | Thought 4: From the search result, "So B. It" was published in 2004. Now I need to search for "Jumping the Scratch" and find its publication year. | Jumping the Scratch | 5037417-0000 1639794-0000 1120275-0008 | 1 | 2 |  |


**compress_step**: prediction `Unknown`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search Sarah Weeks to find her novels and their publication years, then determine the earliest one. | Sarah Weeks | 24290828-0001 24290828-0000 5037417-0000 | 0 | 2 |  |


#### quest_735_p2047

- question: How many British war television films based on actual events that were shot in the Republic of Ireland have a recorded duration?
- gold: 2


**baseline**: prediction `2`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the British war television films based on actual events that were shot in the Republic of Ireland and then find the number of them t... | British war television films based on actual events shot in the Republic of Ireland | 5780323-0010 19133980-0001 35718371-0038 | 0 | 3 |  |


**compress_step**: prediction `0`, searches 2, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find British war television films based on actual events that were shot in the Republic of Ireland and check their recorded durations. | British war television films based on actual events shot in the Republic of Ireland | 5780323-0010 19133980-0001 35718371-0038 | 0 | 3 |  |
| 2 | Action 2: Since the initial search did not yield any relevant results, I will try to look for specific British war television films based on actual... | British war television films based on actual events shot in the Republic of Ireland without mentioning duration | 5780323-0010 2063767-0002 10042488-0000 | 1 | 2 |  |


#### quest_1037_p364

- question: How many Israeli coming-of-age drama films have Hebrew as their original language?
- gold: 3


**baseline**: prediction `3-4`, searches 2, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search for information about Israeli coming-of-age drama films and their original language. Particularly, I need to find out how many of ... | Israeli coming-of-age drama films | 7359065-0002 29733616-0000 7359065-0000 | 0 | 2 |  |
| 2 | Action 1: Search[Hebrew language films in Israel] Observation 1: Israeli cinema is a cinema in Israel, with most films being produced in Hebrew. So... | Israeli coming-of-age drama films in Hebrew | 7359065-0002 29733616-0000 7359065-0000 | 3 | 0 |  |


**compress_step**: prediction `The original language of most Israeli films, including coming-of-age dramas, is Hebrew.`, searches 4, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To find the answer, I need to search for Israeli coming-of-age drama films with Hebrew as their original language. | Israeli coming-of-age drama films with Hebrew as their original language | 7359065-0000 7359065-0002 13450-0117 | 0 | 2 |  |
| 2 | Since the search did not yield useful information, I will refine my approach by breaking down the question into smaller parts and searching for eac... | Israeli coming-of-age drama films | 7359065-0002 29733616-0000 7359065-0000 | 2 | 1 |  |
| 3 | Since the initial searches did not provide the necessary information, I will continue to refine the approach. I need to search for more specific in... | Hebrew language in Israeli cinema | 13450-0050 3308731-0015 3308731-0009 | 0 | 1 |  |
| 4 | Thought 4: Since the previous searches did not provide the necessary information, I need to take a different approach. I will try to find informati... | specific Israeli coming-of-age drama films and Hebrew | 7359065-0000 7359065-0002 29733616-0000 | 3 | 0 |  |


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


**compress_step**: prediction `2`, searches 1, lookups 2, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search Leonardo Sciascia and find out how many of his literary works are The Godfather novels, about the Sicilian Mafia, or Italian novel... | Leonardo Sciascia | 621583-0001 239947-0232 80312836-0012 | 0 | 3 |  |


#### quest_1216_p577

- question: What is the earliest year of publication date among drama television films based on actual events that were released in 1992?
- gold: 1992


**baseline**: prediction `No drama television films based on actual events were released in 1992.`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to search for drama television films based on actual events that were released in 1992 and find their publication dates. Then, I will determ... | drama television films based on actual events 1992 | 74998017-0000 78244249-0000 75802856-0000 | 0 | 3 |  |


**compress_step**: prediction `The exact earliest year cannot be determined based on the information provided.`, searches 2, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find drama television films based on actual events that were released in 1992, and then determine the earliest year of publication among ... | drama television films released in 1992 | 169749-0000 171581-0006 171581-0003 | 0 | 2 |  |
| 2 | It seems that there is no specific information about drama television films based on actual events released in 1992. Since the search results did n... | earliest drama television films based on actual events | 7867425-0000 75100139-0000 70630448-0001 | 0 | 3 |  |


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


**compress_step**: prediction `Based on the provided information, we cannot determine the exact number of American science fiction comedy films from 1953 with English as their original language. Additional research would be requ...`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I first need to identify the American science fiction comedy films from 1953 and check if they were originally filmed in E... | American science fiction comedy films 1953 | 13238157-0000 11718628-0000 13227926-0000 | 0 | 3 |  |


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


**compress_step**: prediction `2001`, searches 5, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the latest release year among 2000s psychological horror films about murder and widowhood. I will start by searching for such films ... | 2000s psychological horror films about murder and widowhood | 12378144-0000 22373231-0000 78360786-0003 | 0 | 3 |  |
| 2 | Since there is no direct information provided, I will attempt to think of a specific film that fits the description. A well-known film from the 200... | The Girl with the Dragon Tattoo (2009) | 23135176-0000 23135176-0009 14975869-0030 | 0 | 2 |  |
| 3 | Since there is still no relevant information, I will try to think of another film that fits the description. "Shutter Island" (2010) is another psy... | Shutter Island (2010) | 31091206-0000 15120912-0017 15120912-0013 | 0 | 2 |  |
| 4 | Given the lack of specific information in the observed documents, I need to refine my approach. I should consider well-known films from the 2000s t... | 2000s psychological horror films about murder | 12378144-0000 22373231-0000 12380009-0000 | 2 | 1 |  |
| 5 | Thought 5: Since the search is still not yielding relevant results, I will try a different approach. I will look at well-known films from the 2000s... | The Others (2001) | 1267713-0003 1267713-0002 1267713-0001 | 0 | 1 |  |


#### quest_50_p105

- question: How many endemic birds of Socotra have the taxon rank of species?
- gold: 10


**baseline**: prediction `10`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find out how many endemic birds of Socotra have the taxon rank of species. I should first search for information about Socotra's endemic ... | Socotra endemic birds | 489570-0036 12444404-0000 48607529-0007 | 0 | 3 |  |


**compress_step**: prediction `6`, searches 2, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find out how many endemic birds of Socotra have the taxon rank of species. First, I should search for information about the endemic birds... | endemic birds of Socotra | 12444404-0000 489570-0036 15565641-0013 | 0 | 3 |  |
| 2 | The information provided mentions six endemic bird species of Socotra. However, it does not specify their taxon rank. I need to find more informati... | taxon rank of Socotra endemic birds | 10920299-0000 10920299-0001 12444404-0000 | 1 | 1 |  |


#### quest_53_p577

- question: Among parody books published in 1992, what is the latest publication year?
- gold: 1992


**baseline**: prediction `1992`, searches 0, lookups 0, forced finish False


**compress_step**: prediction `Incomplete task due to lack of relevant information`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | The question seems to have a logical flaw. It asks for the latest publication year among parody books published in 1992, but all books published in... | parody books published in 1992 | 33799934-0001 33799934-0000 33815463-0000 | 0 | 2 |  |


### EM correct only in compress_step (2 questions)

#### quest_705_p577

- question: What is the latest publication year among 1960s non-fiction books about the Holocaust?
- gold: 1967


**baseline**: prediction `1969`, searches 4, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find non-fiction books about the Holocaust from the 1960s and determine the latest publication year among them. To do this, I'll start by... | 1960s non-fiction books about the Holocaust | 6373818-0117 1001104-0000 2738915-0103 | 0 | 3 |  |
| 2 | It seems that the search for "1960s Holocaust non-fiction" did not yield any specific results. I will need to try a different approach. I will sear... | notable authors of Holocaust non-fiction | 209929-0000 195642-0051 195642-0043 | 0 | 2 |  |
| 3 | The search did not provide specific authors or works. I need to try searching for notable works from the 1960s specifically related to the Holocaust. | 1960s Holocaust non-fiction books | 6373818-0117 1001104-0000 6373818-0112 | 2 | 0 |  |
| 4 | The search results did not directly provide specific titles and publication years of 1960s non-fiction books about the Holocaust. However, we can i... | notable 1960s Holocaust non-fiction books | 6373818-0117 1001104-0000 2738915-0103 | 3 | 0 |  |


**compress_step**: prediction `1967`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find non-fiction books about the Holocaust from the 1960s and then determine the latest publication year among them. Let's start by searc... | 1960s non-fiction books about the Holocaust | 6373818-0117 1001104-0000 2738915-0103 | 0 | 3 |  |


#### quest_923_p577

- question: What is the earliest publication year among non-fiction history books from 2019 about genocide?
- gold: 2019


**baseline**: prediction `2018`, searches 3, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to find non-fiction history books about genocide from 2019 and determine their publication years. I will start by s... | non-fiction history books about genocide 2019 | 74009811-0004 65847859-0000 74009811-0000 | 0 | 2 |  |
| 2 | From the search, I see that the publication year for "An American Genocide" by Benjamin Madley is 2017. However, to find the earliest publication y... | genocide books 2019 non-fiction | 74009811-0004 74009811-0000 65847859-0000 | 3 | 0 |  |
| 3 | It seems like there is no publication from 2019 found in the search results about non-fiction history books on genocide. Let me try to search again... | genocide books 2019 | 66679066-0004 74009811-0004 65847859-0000 | 2 | 1 |  |


**compress_step**: prediction `Insufficient information to determine the earliest publication year among non-fiction history books from 2019 about genocide.`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To find the earliest publication year among non-fiction history books from 2019 about genocide, I need to search for such books published in 2019. | non-fiction history books about genocide 2019 | 74009811-0004 65847859-0000 74009811-0000 | 0 | 2 |  |

