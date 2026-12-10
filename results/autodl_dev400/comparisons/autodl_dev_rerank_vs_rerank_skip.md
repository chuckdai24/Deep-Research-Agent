# rerank vs rerank_skip

Files: rerank = `results/generation/phase2_r2_autodl/dev_rerank.jsonl`, rerank_skip = `results/generation/phase2_r2_autodl/dev_rerank_skip.jsonl`

Questions in both files: 400; only in rerank: 0; only in rerank_skip: 0. All numbers below are over the questions in both files.

## 1. Overall

|  | rerank | rerank_skip |
|---|---|---|
| questions | 400 | 400 |
| EM % | 4.50 | 5.75 |
| SM 1 % | 9.75 | 11.50 |
| SM 5 % | 12.00 | 13.50 |
| SM 10 % | 12.50 | 14.25 |
| SM 20 % | 14.00 | 15.50 |
| SM 50 % | 22.00 | 24.25 |
| SM 90 % | 43.75 | 47.75 |
| mean searches | 2.29 | 2.31 |
| mean lookups | 0.93 | 0.87 |
| mean valid rounds | 4.22 | 4.18 |
| mean LLM calls | 4.45 | 4.40 |
| questions without search | 5 | 7 |
| forced finish | 0 | 0 |
| mean distinct passages shown | 5.63 | 6.93 |
| mean distinct entities shown | 4.14 | 4.97 |
| searches with no new entity % | 15.69 | 3.90 |
| searches with a repeated query % | 5.66 | 4.98 |
| shown passages already shown before % | 18.23 | 0.00 |
| entity_recall@3 % | 2.78 | 3.20 |
| entity_recall@10 % | 7.19 | 7.94 |
| entity_recall@100 % | 22.37 | 22.59 |
| entity_recall@1000 % | 36.12 | 35.21 |
| entity_recall % | 37.56 | 37.62 |
| mean seconds/question | 19.38 | 20.07 |

## 2. Per-question outcome

Counts of questions: correct in both / only in rerank / only in rerank_skip / in neither. McNemar p: exact two-sided McNemar test on the questions correct in only one run (binomial test of 'only rerank' vs 'only rerank_skip' with p = 0.5), not corrected for multiple tests.

| metric | both | only rerank | only rerank_skip | neither | McNemar p |
|---|---|---|---|---|---|
| EM | 14 | 4 | 9 | 373 | 0.2668 |
| SM 1 | 34 | 5 | 12 | 349 | 0.1435 |
| SM 5 | 43 | 5 | 11 | 341 | 0.2101 |
| SM 10 | 45 | 5 | 12 | 338 | 0.1435 |
| SM 20 | 49 | 7 | 13 | 331 | 0.2632 |
| SM 50 | 65 | 23 | 32 | 280 | 0.2806 |
| SM 90 | 120 | 55 | 71 | 154 | 0.1812 |

Same prediction (case and spaces ignored): 84 of 400.

## 3. Number of searches per question

| searches | rerank | rerank_skip |
|---|---|---|
| 0 | 5 | 7 |
| 1 | 144 | 153 |
| 2 | 114 | 111 |
| 3 | 74 | 56 |
| 4 | 29 | 38 |
| 5 | 16 | 19 |
| 6 | 9 | 6 |
| 7 | 5 | 2 |
| 8 | 1 | 2 |
| 9 | 1 | 1 |
| >=10 | 2 | 5 |

Per question, rerank_skip has fewer searches than rerank: 141, the same: 135, more: 124.

## 4. EM outcome by change in number of searches

| searches in rerank_skip vs rerank | both | only rerank | only rerank_skip | neither |
|---|---|---|---|---|
| fewer | 5 | 2 | 4 | 130 |
| same | 7 | 2 | 3 | 123 |
| more | 2 | 0 | 2 | 120 |

## 5. Entity recall (all) per question

rerank_skip compared with rerank: higher 80, same 250, lower 70.

## 6. Examples

Questions where EM differs, the first 15 of each group in file order. Per Search: query, shown passage ids, number of repeated passages, number of new entities, whether the query repeats an earlier one.

### EM correct only in rerank (4 questions)

#### quest_241_p105

- question: How many crop taxa associated with Paraguay have the taxon rank of species?
- gold: 4


**rerank**: prediction `4`, searches 5, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | Thought 1: I need to find the number of crop taxa associated with Paraguay that have the taxon rank of species. To do this, I need to find informat... | Paraguay crop taxa | 73637182-0005 21393571-0052 21393571-0060 | 0 | 2 |  |
| 2 | Thought 3: Since I couldn't find any specific information about the taxon ranks of crops in Paraguay, I should try a more direct approach by search... | manioc taxon rank | 1163101-0000 1163102-0004 1163102-0002 | 0 | 2 |  |
| 3 | Thought 4: The manioc crop is not directly mentioned in the taxonomic ranks, and the information retrieved is mostly about the pangolin genus and i... | manioc taxon rank | 1163101-0000 1163102-0004 1163102-0002 | 3 | 0 | yes |
| 4 | Thought 5: I still haven't found any information on the taxon rank of manioc. Since I couldn't find specific information on manioc, I will try sear... | soybean taxon rank | 62784-0020 505867-0000 68185552-0000 | 0 | 3 |  |
| 5 | Thought 6: From the observations, I can see that the soybean taxon rank is subgenus (Soja) and genus (Glycine max). For other crops, I need to find... | cassava taxon rank | 46930585-0000 56465-0000 38002300-0003 | 0 | 3 |  |


**rerank_skip**: prediction `yes`, searches 2, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the number of crop taxa associated with Paraguay that have the taxon rank of species. I will start by searching for information on c... | crop taxa Paraguay | 73637182-0005 21393571-0059 21393571-0052 | 0 | 2 |  |
| 2 | Thought 3: Since the direct search for crop taxa ranks did not return specific results, I need to infer from the provided information. The passages... | crop taxa ranks Paraguay | 23425-0070 21393571-0019 21393571-0031 | 0 | 1 |  |


#### quest_383_p840

- question: How many films that are not about spies have “Lebanon” listed as a narrative location (i.e., are set in Lebanon)?
- gold: 5


**rerank**: prediction `5-10`, searches 1, lookups 3, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to find films that are not about spies and have "Lebanon" listed as a narrative location. I will start by searching... | Lebanon films | 10983938-0090 10983938-0173 10983938-0076 | 0 | 1 |  |


**rerank_skip**: prediction `4`, searches 1, lookups 5, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find films that are not about spies and have "Lebanon" as a narrative location. To do this, I will search for films set in Lebanon and th... | films set in Lebanon | 10983938-0152 10983938-0116 10983938-0048 | 0 | 1 |  |


#### quest_894_p9714

- question: Among medicinal plants of South America that are also found in both Venezuela and Suriname, how many have Brazil listed as part of their taxon range?
- gold: 3


**rerank**: prediction `3`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find medicinal plants of South America that are also found in both Venezuela and Suriname, and then determine how many of them have Brazi... | medicinal plants of South America found in Venezuela and Suriname | 23662023-0000 42655881-0001 2394145-0005 | 0 | 3 |  |


**rerank_skip**: prediction `2`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To find the answer to this question, I need to follow these steps: 1. Identify medicinal plants of South America that are also found in both Venezu... | medicinal plants of South America found in Venezuela and Suriname | 23662023-0000 42655881-0001 2394145-0005 | 0 | 3 |  |


#### quest_190_p437

- question: How many supernatural horror films set in Nevada were distributed in a direct-to-video format?
- gold: 2


**rerank**: prediction `2`, searches 2, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | Thought 1: To answer this question, I need to find a list of supernatural horror films set in Nevada and then determine which of these films were d... | Nevada supernatural horror films | 20565953-0003 69643418-0001 19285747-0000 | 0 | 3 |  |
| 2 | It seems that the information about the distribution format of the supernatural horror films in Nevada is not directly available from the search re... | Nevada supernatural horror films direct-to-video | 69643418-0001 72136557-0001 20565953-0003 | 2 | 1 |  |


**rerank_skip**: prediction `1`, searches 1, lookups 2, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | The question asks for the number of supernatural horror films set in Nevada that were distributed in a direct-to-video format. I need to search for... | supernatural horror films set in Nevada | 20565953-0003 69643418-0001 5971505-0011 | 0 | 3 |  |


### EM correct only in rerank_skip (9 questions)

#### quest_29_p7937

- question: How many fiction books from the 2000s set in Ontario have the form of creative work "novel"?
- gold: 3


**rerank**: prediction `Based on the available information, all the books listed are in the form of novels, but a precise number cannot be determined without further research.`, searches 2, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to find information on fiction books from the 2000s set in Ontario and their form of creative work, which is "novel... | fiction books from the 2000s set in Ontario | 15561629-0031 15561629-0013 15561629-0023 | 0 | 1 |  |
| 2 | It seems that the search results did not provide a clear answer on the form of the creative work for the books set in Ontario. Let's try a differen... | fiction novels set in Ontario 2000s | 15561629-0023 15561629-0006 15561629-0022 | 1 | 0 |  |


**rerank_skip**: prediction `3`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find fiction books from the 2000s set in Ontario and determine how many of them are novels. This is quite a broad question, as the number... | Ontario fiction books 2000s | 48932412-0005 44399692-0001 15561629-0031 | 0 | 3 |  |


#### quest_121_p577

- question: What is the earliest release year (publication date) among Danish black-and-white films based on speculative fiction books?
- gold: 1910


**rerank**: prediction `1947`, searches 2, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To solve this task, I need to identify the Danish black-and-white films based on speculative fiction books and find the earliest release year among... | Danish black-and-white films based on speculative fiction books | 17350485-0001 25329994-0053 25329994-0046 | 0 | 2 |  |
| 2 | It seems that the information about the release year of "Jenny and the Soldier" is not available in the given documents. I will need to search for ... | release year of Jenny and the Soldier | 17350485-0000 17582610-0017 17582610-0001 | 0 | 1 |  |


**rerank_skip**: prediction `1910s or 1920s`, searches 2, lookups 4, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer the question, I need to find Danish black-and-white films based on speculative fiction books and determine the earliest release year amon... | Danish black-and-white films based on speculative fiction books | 17350485-0001 25329994-0053 25329994-0046 | 0 | 2 |  |
| 2 | It seems the search for specific Danish black-and-white films based on speculative fiction did not yield clear results. Given the constraints, let'... | early Danish films | 76972-0200 76972-0228 238253-0021 | 0 | 2 |  |


#### quest_187_p9714

- question: How many bird taxa that occur in Chile, also occur in Peru, and are part of the fauna of the Guianas have Brazil included in their taxon range?
- gold: 3


**rerank**: prediction `yes`, searches 5, lookups 3, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | Thought 1: I need to find the bird taxa that occur in both Chile and Peru and are part of the fauna of the Guianas, and then determine how many of ... | Chile bird fauna | 24311813-0019 24311813-0029 24311813-0001 | 0 | 1 |  |
| 2 | Thought 2: From the observation, I have information about the bird fauna of Chile, but I need to find information on Peru and the Guianas as well. ... | Peru bird fauna | 24368379-0018 24368379-0015 170691-0114 | 0 | 2 |  |
| 3 | Thought 3: From the observations, I have information about the bird fauna in Peru but I need to find information about the Guianas. I will search f... | Guianas bird fauna | 53696777-0009 51935835-0003 10910204-0031 | 0 | 3 |  |
| 4 | Thought 6: It seems that the direct lookup for Guianas bird taxa did not return any results. Given the complexity of the task, I should try to find... | Scarlet Ibis | 237135-0000 237135-0006 237135-0026 | 0 | 1 |  |
| 5 | Thought 8: Since a direct lookup for the Scarlet Ibis in Brazil did not yield results, I should search for the Scarlet Ibis specifically mentioning... | Scarlet Ibis Brazil | 237135-0000 237135-0008 8947443-0005 | 1 | 1 |  |


**rerank_skip**: prediction `Based on the provided information, the Chivi vireo, Great grebe, and Red pileated finch are shared between Chile, Peru, and the Guianas, and their ranges extend to Brazil. However, without a compre...`, searches 2, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | Thought 1: I need to find the number of bird taxa that occur in both Chile and Peru and are part of the fauna of the Guianas, which also include Br... | 鸟类分布 智利 秘鲁 | 54498413-0040 37423044-0008 12505384-0021 | 0 | 3 |  |
| 2 | Observation 1 returned results unrelated to bird taxa in Chile and Peru. It seems like the query was misunderstood or the search terms were incorre... | Bird taxa shared Chile Peru Guianas Brazil | 840053-0024 7130453-0000 12446243-0003 | 0 | 3 |  |


#### quest_227_p577

- question: What is the average publication year of non-fiction written works published by Bloomsbury Publishing in 2001?
- gold: 2001


**rerank**: prediction `Insufficient information provided`, searches 3, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To find the average publication year of non-fiction works published by Bloomsbury Publishing in 2001, I need to gather a list of non-fiction books ... | Bloomsbury Publishing non-fiction 2001 | 719489-0001 719489-0004 3240910-0000 | 0 | 2 |  |
| 2 | Observation 1 did not provide specific information on non-fiction books published by Bloomsbury Publishing in 2001. Let's try to find information m... | Bloomsbury Publishing non-fiction 2001 publications | 719489-0001 719489-0004 3240910-0000 | 3 | 0 |  |
| 3 | Observation 3 did not provide specific information on non-fiction books published by Bloomsbury Publishing in 2001. Let's try another approach by s... | Bloomsbury Publishing non-fiction 2001 books | 719489-0004 719489-0001 3240910-0000 | 3 | 0 |  |


**rerank_skip**: prediction `2001`, searches 3, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the non-fiction written works published by Bloomsbury Publishing in 2001 and then calculate the average publication year. I will fir... | Bloomsbury Publishing 2001 publications | 719489-0010 719489-0001 719489-0004 | 0 | 1 |  |
| 2 | Thought 2: The above observations do not provide specific details on Bloomsbury Publishing's publications in 2001. I need to search for their publi... | Bloomsbury Publishing 2001 publications non-fiction | 3240910-0000 59676956-0011 59676956-0002 | 0 | 2 |  |
| 3 | Thought 3: Based on the observations, there is no specific information about non-fiction works published by Bloomsbury Publishing in 2001. Since I ... | Bloomsbury Publishing non-fiction works 2001 | 58583311-0005 719489-0003 719489-0002 | 0 | 1 |  |


#### quest_281_p577

- question: What is the average publication year of historical novels from Hungary?
- gold: 1901


**rerank**: prediction `1836, 1908`, searches 3, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to find historical novels from Hungary and then calculate the average publication year. However, to do that, I firs... | historical novels from Hungary | 52831099-0001 605716-0011 42023213-0008 | 0 | 3 |  |
| 2 | From the given documents, I can see that there is at least one historical novel from Hungary: "Abafi" by Miklós Jósika, published in 1836. However,... | historical novels from Hungary and publication years | 605716-0011 42023213-0008 52831099-0001 | 3 | 0 |  |
| 3 | From the given observations, I can see that "Abafi" by Miklós Jósika was published in 1836. However, I need more information on other historical no... | other historical novels from Hungary and their publication years | 42023213-0008 605716-0011 18045223-0028 | 2 | 1 |  |


**rerank_skip**: prediction `1901`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To find the average publication year of historical novels from Hungary, I need to search for Hungarian historical novels and their publication years. | Hungarian historical novels | 52831099-0001 605716-0011 9670009-0000 | 0 | 3 |  |


#### quest_672_p577

- question: What is the latest publication year among novels written by Val McDermid?
- gold: 2016


**rerank**: prediction `2009`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | To answer this question, I need to find the latest publication year among novels written by Val McDermid. To do this, I will first search for Val M... | Val McDermid novels and their publication years | 11709313-0000 29614892-0000 220262-0000 | 0 | 3 |  |


**rerank_skip**: prediction `2016`, searches 2, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the latest publication year among novels written by Val McDermid. To do this, I need to search Val McDermid and find information on ... | Val McDermid | 220262-0000 220262-0002 29614892-0000 | 0 | 2 |  |
| 2 | Thought 2: From the information provided, I can see that "Fever of the Bone" was published in 2009 in the UK and 2010 in the US and Canada. However... | Val McDermid novels list | 11709313-0000 19609702-0000 52087232-0000 | 0 | 3 |  |


#### quest_896_p105

- question: How many fossil plant taxa from the Early Cretaceous or the Paleocene have the taxon rank of genus?
- gold: 11


**rerank**: prediction `Insufficient data to determine the exact number`, searches 1, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find the number of fossil plant taxa from the Early Cretaceous or the Paleocene that have the taxon rank of genus. To do this, I will sea... | fossil plant taxa Early Cretaceous Paleocene | 16757484-0002 63113533-0002 25666375-0005 | 0 | 3 |  |


**rerank_skip**: prediction `11`, searches 2, lookups 5, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | Thought 1: I need to search for information on fossil plant taxa from the Early Cretaceous or Paleocene with the taxon rank of genus. I should star... | fossil plant taxa Early Cretaceous Paleocene genus | 54261-0005 2298021-0011 10085487-0015 | 0 | 3 |  |
| 2 | Thought 6: From the given documents, I can see that the Paleocene fossil record includes at least 11 genera identified from compression leaf fossil... | Paleocene genera | 13359661-0004 21396352-0034 64495473-0001 | 0 | 3 |  |


#### quest_945_p105

- question: How many plant taxa that are only found in Ghana have the taxon rank of species?
- gold: 3


**rerank**: prediction `The plant taxa that are only found in Ghana and have the taxon rank of species are Talbotiella gentii, Hymenostegia gracilipes, and Zanthoxylum chevalieri.`, searches 1, lookups 2, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | Thought 1: To find the number of plant taxa that are only found in Ghana and have the taxon rank of species, I need to search for information about... | plant taxa endemic to Ghana | 12179427-0000 12178281-0000 12929711-0000 | 0 | 3 |  |


**rerank_skip**: prediction `3`, searches 1, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | Thought 1: To answer this question, I need to find information about plant taxa that are endemic to Ghana and have the taxon rank of species. I sho... | plant taxa endemic to Ghana | 12179427-0000 12178281-0000 12929711-0000 | 0 | 3 |  |


#### quest_113_p577

- question: Among Penguin Books editions that are novels published in 1949, what is the earliest publication year?
- gold: 1948


**rerank**: prediction `1949`, searches 3, lookups 0, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | It seems the question is a bit unclear. It's asking for the earliest publication year among Penguin Books editions that are novels published in 194... | Penguin Books 1949 editions | 551953-0017 551953-0084 238674-0043 | 0 | 2 |  |
| 2 | Observation 1 does not provide a clear list of novels published in 1949 by Penguin Books. Observation 2 does not help either. Observation 3 briefly... | Penguin Books first novel 1949 | 551953-0017 551953-0084 551953-0102 | 2 | 0 |  |
| 3 | Thought 3: From the search results, it seems that Penguin Books published "The Good Soldier Schweik" by Jaroslav Hašek and "The Mortal Storm" by Wa... | Penguin Books The Good Soldier Schweik 1949 | 551953-0084 364618-0055 364618-0052 | 1 | 1 |  |


**rerank_skip**: prediction `1948`, searches 2, lookups 1, forced finish False

| # | think | query | doc ids | repeated | new entities | repeated query |
|---|---|---|---|---|---|---|
| 1 | I need to find information on Penguin Books editions published in 1949 and determine the earliest publication year among the novels. Since I don't ... | Penguin Books 1949 novels | 551953-0017 551953-0084 238674-0043 | 0 | 2 |  |
| 2 | It seems that the search for specific information about novels published in 1949 by Penguin Books did not yield any results. I need to refine my ap... | Penguin Books 1949 novels | 238674-0020 853827-0008 4495715-0059 | 0 | 2 | yes |

