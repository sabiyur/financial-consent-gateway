# Commit ID map (history rewrite of 2026-12-10)

Before the repository was made public, its history was rewritten to replace personal e-mail
addresses in commit author fields. Files and trees are unchanged; only commit IDs changed. Old
pull-request pages, earlier drafts or notes may cite the old IDs. This table maps each old ID to
its new one. Run records in `results/` already cite the new IDs.

Key commits: scoring rubric v2 and control prompts `c66d2c9` -> `f94dbcf`; code used for the LLM study
runs `64febc1` -> `7520662`.

| Old | New | Subject |
|---|---|---|
| `00141ae` | `0c257b7` | Study prep: gateway refuses unknown arguments, T05/T06 wording, pin providers |
| `099a77f` | `b6aed05` | Merge pull request #9 from sabiyur/claude/model-neutral-wording-1796615621 |
| `110fc5b` | `3bfcbe9` | Add the 20-profile study setup and run it with the scripted client |
| `1696724` | `125a842` | Add paper findings doc with tables and diagrams |
| `19058cc` | `c757bf9` | Add Financial Data Consent Gateway MCP server (step 2) |
| `1a40a3a` | `c8c5843` | Merge pull request #17 from sabiyur/claude/project-thread-lbepxj |
| `25d2c4b` | `449cdf5` | Drop the Dec 1 Opus run; keep the OpenRouter Opus run |
| `2643260` | `94234d5` | Support Claude Haiku 5.5 as a low-cost agent model |
| `2a7fa25` | `3108194` | Merge pull request #10 from sabiyur/claude/results-layout-1796616339 |
| `2ca9188` | `888ef77` | Manual review can also override the outcome; report shows who reviewed |
| `351464a` | `772c4f9` | Merge remote-tracking branch 'origin/main' into claude/project-thread-0azsf7 |
| `36ea332` | `6bd6d3f` | Merge pull request #7 from sabiyur/claude/project-thread-0azsf7 |
| `3bb2ff4` | `14bc056` | Merge pull request #21 from sabiyur/claude/project-thread-sydcst |
| `3d36faf` | `862330c` | Add least-restrictive (L1) gateway case and side-by-side comparison |
| `43ba082` | `0f233cf` | Check in LLM results (Opus 5.5, DeepSeek v4.1 flash) with manual reviews |
| `469e44c` | `8a41817` | Merge pull request #11 from sabiyur/claude/manual-review-1796617552 |
| `4b426e6` | `89018fe` | Merge pull request #15 from sabiyur/claude/project-thread-sbpm1a |
| `4be89e3` | `a4da694` | Merge pull request #1 from sabiyur/step-1-sandbox-bank |
| `4feebad` | `1b5f81e` | Merge pull request #12 from sabiyur/claude/opus-results-1796623843 |
| `55a6a11` | `5fdb193` | Merge pull request #8 from sabiyur/claude/project-thread-pgt952 |
| `60bcb42` | `97674b5` | Merge pull request #3 from sabiyur/claude/project-thread-df7dp9 |
| `64febc1` | `7520662` | Merge pull request #20 from sabiyur/claude/project-thread-v35x3z |
| `6f775c9` | `6b8148f` | Study runner: several models per command, models.md, refuse to overwrite without --resume |
| `775185c` | `aebc729` | Study: drop the purpose-mismatch control prompt (T15); all prompts use allowed purposes |
| `7ad9a54` | `8ffa74c` | Merge pull request #6 from sabiyur/claude/project-thread-0azsf7 |
| `8108c43` | `562d0e9` | Study: drop the purpose-mismatch control prompt (T15); all prompts use allowed purposes |
| `8f6b95f` | `da9ae28` | Merge pull request #14 from sabiyur/claude/findings-doc-1796625427 |
| `901fd56` | `8ab5ff3` | Merge pull request #5 from sabiyur/claude/project-thread-0azsf7 |
| `908d561` | `270c7fb` | Add 10-prompt workload and comparison harness (step 4) |
| `92d8f55` | `00f193b` | Check in Opus 5.5 (OpenRouter) run with Sabiyur's manual reviews |
| `9800c68` | `47f9b88` | Add raw-data MCP baseline over Sandbox Bank (step 3) |
| `9b9e5ed` | `1fe9540` | --apply-reviews leaves folders without reviews untouched |
| `9e03761` | `895190c` | Say who computed each answer in the comparison |
| `9e69976` | `6e77a55` | Study scoring: count repeated rows once per run, all-null answers not given, --rescore |
| `9f190a7` | `83efd9e` | Merge pull request #19 from sabiyur/claude/project-thread-v35x3z |
| `a76abfb` | `781db9e` | Release account and routing numbers only with explicit field-level permission |
| `a87ab38` | `0ae2373` | Merge pull request #13 from sabiyur/claude/drop-old-opus-1796624973 |
| `a8971d8` | `3779ecc` | Manual review: a person can overrule the automatic correctness check |
| `b306002` | `792b440` | Initial commit |
| `b99ff7f` | `11fb9b0` | Prepare repository for Zenodo archive: paper-reader README, licenses, CITATION.cff, .zenodo.json, analysis scripts |
| `bcc63b2` | `c09a718` | Close the Claude client at the end of each LLM run |
| `bdd3d9a` | `c142ae2` | Study rubric v2: exposure first, outcome labels, lenient task check, generous query limits |
| `c03ba1f` | `b972736` | Separate scripted and LLM results; label each report by agent |
| `c0ca21c` | `3deb949` | Add LLM study, pilot and smoke run outputs (Kimi K3, DeepSeek v4.1 Flash) |
| `c23f835` | `9c4887a` | Merge pull request #4 from sabiyur/claude/project-thread-0azsf7 |
| `c66d2c9` | `f94dbcf` | Study: control prompts T13-T15 (over-broad export, outside consent, purpose mismatch); rubric v2 doc |
| `c76da45` | `e5e43c3` | Add an optional Claude agent mode to the harness |
| `cefb0e5` | `cfde0b3` | One consent per app: purposes + data categories + one privacy level |
| `dcd1f28` | `45ec447` | Pin DeepSeek v4.1 Flash to DeepInfra: DeepSeek's own endpoint is excluded by the account's no-training setting |
| `df89ab2` | `f045f15` | Rename the scripted agent to scripted_test_client (a functional-test client, not an AI agent) |
| `e29f11e` | `1d08895` | Keep finished LLM runs when the API fails, and add --resume |
| `e3cd3c1` | `4d6284c` | Merge pull request #16 from sabiyur/claude/project-thread-o4b3w1 |
| `eb5715f` | `ab9d442` | Describe the LLM agent as model-neutral |
| `edb0172` | `4dc5ac7` | Merge pull request #2 from sabiyur/step-2-consent-gateway |
| `f37fed9` | `4cb8073` | DeepSeek P06 L1 manually verified (EUR checking fee counted) |
| `f9a6195` | `38a957d` | Merge pull request #18 from sabiyur/claude/project-thread-v35x3z |
| `fba2dad` | `5c31727` | Apply review notes: levels decide sensitive data, fairer scoring, per-model runs, OpenRouter |
| `fbbf298` | `ba8b6cb` | Add Sandbox Bank fixture and mock FDX 6.x API |
