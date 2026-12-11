# SmartJob

**Discover. Organize. Apply. Track.**

A local-first career management workspace that brings job discovery, personalized matching, application tracking and career organization together in one dashboard.

[![Release](https://img.shields.io/badge/release-v1.0.0--rc.1-blue)](https://github.com/shxxbhamz/SmartJob/releases/tag/v1.0.0-rc.1)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Offline regression tests](https://github.com/shxxbhamz/SmartJob/actions/workflows/tests.yml/badge.svg)](https://github.com/shxxbhamz/SmartJob/actions/workflows/tests.yml)

![SmartJob Dashboard](screenshots/dashboard.png)

[Download release](https://github.com/shxxbhamz/SmartJob/releases/tag/v1.0.0-rc.1) · [Installation](#installation) · [Features](#features) · [Screenshots](#screenshots) · [Report an issue](https://github.com/shxxbhamz/SmartJob/issues)

## Overview

Job searching often means switching between multiple job boards, spreadsheets, documents and calendars. SmartJob brings these activities into a single, user-controlled workspace, helping job seekers discover opportunities, evaluate their suitability, prepare applications and maintain a personal record of their career journey.

SmartJob is designed to streamline the job search, not automate application submissions. Users remain in control of which opportunities they save, where they apply and what information they share.

**Current status:** v1.0.0-rc.1 — initial public release candidate. SmartJob is an early-stage project, not a production service. Canada is the initially supported search region. No mandatory account, cloud database, paid AI API or local language model is required for the core application.

## Features

| Feature | Description |
| --- | --- |
| Job discovery | Search supported job platforms and selected regional RSS feeds, preview results and save relevant opportunities. |
| Personalized matching | Review heuristic job relevance, eligibility considerations and explanations based on your candidate profile. |
| Saved searches | Reuse search configurations and manually import opportunities found elsewhere. |
| My jobs | Browse saved listings using cards or tables, filters, original application links and duplicate review. |
| Application tracker | Organize opportunities through a visual, stage-based application board. |
| Personal job diary | Maintain checklists, application notes, dated journal entries and activity history. |
| Career calendar | View application deadlines, interviews and follow-up dates in one place. |
| Document management | Store PDF, DOCX and TXT document versions locally and associate them with specific applications. |
| Career assistant | Generate prompts for external ChatGPT use after reviewing their contents; no integrated AI API. |
| Analytics | Explore saved job counts, application stages, discovery sources and import history. |
| Source health | Review observed source outcomes, access restrictions and provider errors. |
| Local storage | Keep your workspace in local SQLite databases and configuration files. |

## Screenshots

The screenshots below illustrate the SmartJob interface. They are not a guarantee of current job availability.

### Find Jobs

Search across supported major job platforms, configure search preferences and discover opportunities through a unified interface.

![SmartJob Find Jobs](screenshots/find-jobs.png)

### My Jobs

Browse saved opportunities, review job relevance, filter listings and open individual application workspaces.

![SmartJob My Jobs](screenshots/my-jobs.png)

### Application Tracker

Track opportunities through application stages and manage your job-search progress using a visual pipeline.

![SmartJob Application Tracker](screenshots/applications.png)

### Career Calendar

Organize application deadlines, interview dates and follow-ups in a centralized calendar.

![SmartJob Career Calendar](screenshots/calendar.png)

### Career Analytics

Review job-search activity, application progress and discovery source statistics.

![SmartJob Career Analytics](screenshots/analytics.png)

## Installation

### Windows

**Requirements:** Python 3.11, an internet connection for installing dependencies and retrieving online job listings, and a web browser.

Download the [release source archive](https://github.com/shxxbhamz/SmartJob/releases/tag/v1.0.0-rc.1) and extract it into a new folder, or clone the repository using Git:

```powershell
git clone https://github.com/shxxbhamz/SmartJob.git
cd SmartJob
```

Open PowerShell in the project folder and run:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address=127.0.0.1
```

Open [http://127.0.0.1:8501](http://127.0.0.1:8501) in your browser if it does not open automatically.

A new empty SQLite workspace is created on first launch. Add your own profile in Settings and either add a job manually or run a permitted search. Keep the terminal running while using SmartJob. Press `Ctrl+C` to stop the server.

### Linux and macOS

The equivalent setup commands are:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -v
.venv/bin/python -m streamlit run app.py --server.address=127.0.0.1
```

Automated tests and dependency installation have passed on Windows and Ubuntu through GitHub Actions. The complete graphical interface on Linux and macOS has not been release-tested.

SmartJob is intended to run on localhost. It is not designed as a multi-user internet service.

## A typical workflow

1. **Set up your profile:** In Settings → Profile, enter your factual skills, target roles, location and preferences.
2. **Discover opportunities:** In Find jobs → Search, select platforms you have permission to query, preview the results and save relevant vacancies. Saved presets use the existing manual search-and-import workflow.
3. **Add external listings:** In Find jobs → Add a job, enter the title, employer, location, full description and individual listing URL. CSV imports are available under Settings → Advanced sources.
4. **Evaluate and shortlist:** In My jobs, review the original posting, requirements and heuristic match explanation.
5. **Prepare and apply:** Organize documents, prepare your application and submit it yourself through the original employer website.
6. **Track progress:** Update the application stage and actual dates, record notes in the job diary and use Calendar to plan interviews and follow-ups.
7. **Review activity:** Use Analytics to understand your recorded job-search activity and source statistics.

## Discovery sources and limitations

SmartJob uses [JobSpy](https://github.com/speedyapply/JobSpy) as a separate dependency for traditional job-board adapters. Additional discovery and import methods are available without requiring users to register individual employers.

| Source | Access method |
| --- | --- |
| Indeed | JobSpy adapter |
| Glassdoor | JobSpy adapter |
| LinkedIn | JobSpy adapter; subject to rate limits and access restrictions |
| ZipRecruiter | JobSpy adapter; subject to redirects and compatibility limitations |
| SaskJobs and selected Manitoba government feeds | Regional RSS connectors |
| Canada Job Bank | Official portal and manual import |
| Other job websites | Manual import or supported CSV files |
| Optional employer boards | Greenhouse, Lever, Ashby, SmartRecruiters, Workable and Personio connectors |

Individual employer connectors are available under advanced settings and are not required for ordinary use. Not every connector has been live-tested.

Provider availability, usage terms and data permissions differ. Use automated queries only when permitted; otherwise use official portals and manually save information you are allowed to retain. The MIT license for SmartJob does not grant rights to third-party job data. SmartJob does not bypass access restrictions or automatically submit applications.

Source Health reports observed search outcomes, not complete market coverage. A zero-result search does not establish that no matching jobs exist. Posting dates, salary, location and qualifications may be incomplete or outdated. Matching scores are heuristic relevance indicators, not hiring probabilities or definitive eligibility decisions. Always verify the original vacancy before applying.

## Privacy and local data

- Personal profiles, job records, application notes, document versions and diagnostic history are stored locally.
- No mandatory cloud database, account or subscription is required.
- SmartJob does not encrypt its local workspace files; protect them using appropriate device security and private backups.
- Network requests are made when you explicitly search or visit a provider.
- The career assistant generates prompts locally. Information is shared with an external AI service only if you choose to copy it there.
- Never upload your personal workspace, resumes, credentials or database backups to GitHub.

Back up the following files privately while SmartJob is stopped, if present:

- `career_intelligence.db`
- `job_preferences.json`
- `smartjob_searches.db`
- `smartjob_source_health.db`

The repository uses a root allowlist in `.gitignore` to reduce the risk of accidentally committing personal files. Always inspect staged changes before publishing.

## Upgrading a private V17.5 workspace

Keep your existing project intact. Stop all SmartJob processes before copying data, especially on Windows, and make a private backup of your old workspace.

1. Extract the new release into a separate **personal** folder, not your public repository folder.
2. Before starting it, copy the four workspace files listed in [Privacy and local data](#privacy-and-local-data), if present, into the new personal folder.
3. Use a fresh virtual environment or invoke your existing Python executable by absolute path.
4. Launch the new version and verify your saved jobs, preferences, diary entries and documents.

Do not copy `smartjob_search_lock.db`, old application scripts or the old virtual environment. Never overwrite a newer database with an older copy. Retain the original workspace as a rollback option.

The new release creates missing tables without clearing data. Compatibility is exercised by synthetic integration tests but should also be verified against your own private backup.

## Technology stack

| Technology | Purpose |
| --- | --- |
| Python | Application logic and discovery pipelines |
| Streamlit | Interactive local dashboard |
| SQLite | Persistent local workspace storage |
| pandas | Job data processing and normalization |
| JobSpy | Traditional job-board adapters |
| unittest | Offline regression and integration tests |
| GitHub Actions | Automated cross-platform testing |

## Project structure

```text
SmartJob/
├── app.py                  # Streamlit interface and navigation
├── smartjob/               # Modular application logic
│   ├── config.py
│   ├── database.py
│   ├── discovery.py
│   ├── boards.py
│   ├── extra_boards.py
│   ├── regional.py
│   ├── matching.py
│   ├── duplicates.py
│   ├── diagnostics.py
│   ├── diary.py
│   ├── documents.py
│   ├── calendar_model.py
│   ├── presets.py
│   ├── assistant.py
│   └── common.py
├── screenshots/            # Public interface screenshots
├── .github/workflows/       # Automated testing workflow
├── .streamlit/             # Dashboard configuration
├── job_database.py         # Legacy import schema and sync bridge
├── rank_jobs.py            # Neutral import preparation and experience evidence
├── match_jobs.py           # Deadline extraction and import metadata
├── test_*.py               # Regression and integration tests
├── requirements.txt
├── CHANGELOG.md
├── LICENSE
└── README.md
```

## Development and testing

Run the offline regression and integration suite from the project root:

```bash
python -m unittest discover -v
```

The initial release candidate contains 38 automated tests covering discovery processing, matching, data persistence, source diagnostics, calendar behavior, recruitment connectors and first-run setup. Tests use synthetic inputs and temporary databases rather than live job-provider requests.

GitHub Actions has successfully completed dependency installation and automated testing on both Windows and Ubuntu. See the [workflow runs](https://github.com/shxxbhamz/SmartJob/actions) for the latest results. Passing automated tests does not establish complete browser UI compatibility or live provider availability.

## Contributing

Bug reports, feedback and contributions are welcome.

1. Open an [issue](https://github.com/shxxbhamz/SmartJob/issues) to report a problem or propose an improvement.
2. Fork the repository and create a feature or bug-fix branch.
3. Make your changes and run the automated tests.
4. Submit a pull request for review.

Never include personal data, API keys, credentials, real resumes or private databases in issues, logs, screenshots or pull requests.

## Credits and license

SmartJob is an independently developed, AI-assisted software project. Its traditional job-board search adapter uses [JobSpy](https://github.com/speedyapply/JobSpy), a separate MIT-licensed dependency that is not bundled or claimed as original SmartJob work. The dashboard uses [Streamlit](https://streamlit.io/), along with Python, SQLite, pandas and the other dependencies listed in `requirements.txt`. Each dependency retains its respective license.

SmartJob is distributed under the [MIT License](LICENSE).

---

**SmartJob — Discover. Organize. Apply. Track.**
