Questions per run: 400

**official** (only the `<answer>` tag)

| run | EM | SM10 | SM20 | SM50 | SM90 | no answer |
|---|---|---|---|---|---|---|
| dev_single_retrieval | 1.50 | 3.50 | 5.00 | 10.25 | 17.75 | 169 |
| dev_oracle_single | 2.50 | 5.50 | 6.00 | 11.50 | 15.75 | 330 |

**lenient** (`llm.parse_answer_lenient`)

| run | EM | SM10 | SM20 | SM50 | SM90 | no answer |
|---|---|---|---|---|---|---|
| dev_single_retrieval | 4.00 | 9.75 | 12.25 | 22.00 | 39.00 | 18 |
| dev_oracle_single | 17.75 | 23.75 | 29.25 | 59.75 | 94.00 | 2 |
