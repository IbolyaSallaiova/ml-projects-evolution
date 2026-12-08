
# The Evolution of Machine Learning Projects in Open-Source Repositories

## Overview

This repository contains the research artifacts, Python scripts,
datasets, and results associated with the research article
"The Evolution of Machine Learning Projects in Open-Source Repositories".

The study investigates the technological and software engineering
evolution of 100 open-source machine learning projects hosted on GitHub.

The analysis focuses on development activity, framework and library
evolution, common types of code changes, and differences between
model-related and non-model source code.

## Research Questions

- **RQ1:** How do machine learning projects evolve over time in
  open-source repositories?
- **RQ2:** How does the use of machine learning frameworks and libraries
  change throughout the evolution of a project?
- **RQ3:** What types of changes occur most frequently in machine
  learning projects during their evolution?
- **RQ4:** How does the evolution of machine learning model code
  differ from the evolution of non-model code?

## Dataset

The research dataset includes:

| Attribute | Value |
|---|---:|
| Analyzed repositories | 100 |
| Recorded commits | 749,094 |
| Sampled commits | 23,236 |
| Repository-month observations | 8,156 |
| Sampling proportion | 3.10% |
| Identified dependency changes | 1,180 |
| Recognized ML frameworks and libraries | 18 |

The selected repositories cover multiple machine learning domains,
including deep learning, natural language processing, computer vision,
speech processing, automated machine learning, recommender systems,
reinforcement learning, and MLOps.

## Repository Structure

```text
ml-projects-evolution/
├── README.md
├── .gitignore
├── scripts/
│   ├── github_ml_repositories.py
│   ├── analyze_ml_repositories.py
│   └── collect_metadata.py
├── data/
│   ├── github_ml_projects.csv
│   ├── github_ml_projects_150.csv
│   └── repository_metadata.csv
├── results/
│   ├── change_types.csv
│   ├── commit_details.csv
│   ├── framework_changes.csv
│   ├── monthly_activity.csv
│   └── repository_summary.csv
```

## Scripts

| Script | Description |
|---|---|
| `github_ml_repositories.py` | Automated repository search and filtering using the GitHub REST API. |
| `analyze_ml_repositories.py` | Extraction and analysis of Git histories, commit details, dependency changes, and source code modifications. |
| `collect_metadata.py` | Collection of supplementary repository metadata, including programming languages, creation dates, popularity indicators, and licenses. |

## Requirements

- Python 3
- Git
- GitHub personal access token for authenticated API requests
- Python dependencies listed in `requirements.txt`

Install the required Python packages:

```bash
pip install -r requirements.txt
```

## GitHub Authentication

A GitHub personal access token can be configured through the
`GITHUB_TOKEN` environment variable.

Windows PowerShell:

```powershell
$env:GITHUB_TOKEN = "YOUR_GITHUB_TOKEN"
```

Linux or macOS:

```bash
export GITHUB_TOKEN="YOUR_GITHUB_TOKEN"
```

Personal access tokens must not be committed to the repository.

## Reproduction Steps

### 1. Repository Selection

```bash
python scripts/github_ml_repositories.py
```

The automated selection process identifies 150 candidate repositories
based on predefined selection criteria.

The candidates were manually reviewed to obtain the final dataset
of 100 machine learning repositories.

The final repository list is provided in
`data/github_ml_projects.csv`.

### 2. Repository History Analysis

```bash
python scripts/analyze_ml_repositories.py
```

The analysis examines the first-parent history of the default branch
of each selected repository.

Up to three commits per repository per month are selected for
detailed source code analysis. Monthly dependency snapshots are
also examined to identify framework and library changes.

### 3. Metadata Collection

```bash
python scripts/collect_metadata.py
```

This script collects supplementary repository metadata using
the GitHub REST API.

The metadata used in the research was collected on November 24, 2026.

The original repository list and collected datasets are provided
to support reproduction of the reported results.

## Result Files

| File | Description |
|---|---|
| `repository_summary.csv` | Repository-level statistics and development history summaries. |
| `monthly_activity.csv` | Monthly commit counts and sampling information. |
| `commit_details.csv` | Detailed information about sampled commits and source code modifications. |
| `framework_changes.csv` | Identified dependency additions, removals, and declaration changes. |
| `change_types.csv` | Automatically classified code change categories. |
| `repository_metadata.csv` | Supplementary repository characteristics. |
| `methodology_notes.txt` | Additional information about the research methodology. |

## Main Findings

- The observed technological evolution indicates an increasing
  emphasis on deep learning, hardware acceleration, Transformer-based
  architectures, large language models, and multimodal systems.

- Framework and library evolution involves continuous dependency
  maintenance, compatibility management, and adaptation to emerging
  model architectures.

- Bug fixing and feature development were the most frequent
  identifiable code change categories.

- Non-model source code exhibited a substantially greater volume
  of modifications than model-related source code.

- Machine learning software evolution involves both model development
  and continuous maintenance of supporting software infrastructure.

## Research Limitations

The results should be interpreted considering the following limitations:

- Repository selection may favor popular and active projects.
- Monthly commit sampling may exclude relevant modifications.
- Keyword-based analysis may not capture all technological changes.
- Automatic commit classification relies on heuristic indicators.
- Dependency declarations do not necessarily reflect actual runtime usage.
- File-based classification may not accurately identify all
  model-related functionality.
- Repository metadata and GitHub histories may change over time.

## Reproducibility

The collected datasets and analysis scripts are provided to support
the transparency and reproducibility of the research.

Repeated data collection may produce different results because
GitHub repositories, dependency declarations, commit histories,
and repository metadata continue to evolve.

Cloned third-party repositories and local Python virtual environments
are excluded from version control.

## Research Article

The Evolution of Machine Learning Projects in Open-Source Repositories

The research article is available in the `docs/` directory.

## Author

**Bc. Ibolya Sallaiová**

Technical University of Košice  
Košice, Slovakia

2026
