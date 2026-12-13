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
- `sections/` — LaTeX of report sections. `appendix_full.tex` is the complete appendix with all tables pasted in
  (copy it into the paper as it is); `appendix_prompts.tex` is the same appendix with the tables `\input` from
  `tables/`. The other files are early drafts; the paper text itself is written in the online editor.
  报告各节的 LaTeX。`appendix_full.tex` 是完整附录，表格已直接写在文件里（原样复制进论文）；`appendix_prompts.tex`
  是同一附录，表格用 `\input` 从 `tables/` 引入。其他文件是早期草稿，论文正文在在线编辑器里写。
- `references.bib` — all bibliography entries used by the paper (copy the whole file into the paper's .bib).
  论文用到的全部参考文献（整个文件复制到论文的 .bib）。

Regenerate a figure from the repo root / 在仓库根目录重新生成，例如:

    python report/scripts/report_data.py       # report_data.md and every table in tables/ except phase1
    python report/scripts/fig_bottlenecks.py   # three bottlenecks (concept)
