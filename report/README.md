# Report figures and tables / 报告用的图和表

- `scripts/` — `report_data.py` computes every number of the report from `results/` and writes
  `report_data.md` and the generated tables; one script per figure. Each script lists where its numbers come from.
  `report_data.py` 从 `results/` 计算报告里的每个数字，写出 `report_data.md` 和自动生成的表格；每个图一个脚本。
  每个脚本都写明数字的来源。
- `report_data.md` — every number of the report with its source files (generated, do not edit).
  报告里的全部数字及其来源文件（自动生成，不要手改）。
- `figures/` — generated figures (PDF for the report, PNG for previews).
  生成的图（PDF 用于报告，PNG 用于预览）。
- `tables/` — tables (LaTeX, `\input` them in the paper).
  表格（LaTeX，在论文里用 \input 引入）。
- `sections/` — draft text of report sections (LaTeX).
  报告各节的草稿（LaTeX）。

Regenerate a figure from the repo root / 在仓库根目录重新生成，例如:

    python report/scripts/report_data.py       # report_data.md, table_dev/behaviour/coverage/combos
    python report/scripts/fig_bottlenecks.py   # three bottlenecks (concept)
