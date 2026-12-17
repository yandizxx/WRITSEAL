# Third-Party Notices

WRITSEAL source code, prompts, and Skills are licensed under the **MIT License** (see `LICENSE`).
The repository also includes benchmark feature data derived from third-party open-license sources that are **excluded from the MIT runtime wheel distribution** (`ai_fixed/`):

- **`benchmarks/data/business_calibrator_features.json`**
  - Contains 40 non-overlapping Chinese business news feature vectors (`source_text_stored: false`, zero full text stored) derived from **Chinese Wikinews (`https://zh.wikinews.org`)**.
  - License: **Creative Commons Attribution 2.5 Generic (CC BY 2.5)** (https://creativecommons.org/licenses/by/2.5/).
  - Per-article attribution (`pageid`, `title`, `source_url`, `revision_id`, `date`, `license`) is recorded inside `benchmarks/data/business_calibrator_features.json`.
  - Reproduction script: `benchmarks/build_business_calibrator_features.py`.
