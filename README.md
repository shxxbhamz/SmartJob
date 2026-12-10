# SmartJob

**Discover. Organize. Apply. Track.**

SmartJob is a local-first, user-controlled career workspace that combines job discovery, personalized triage, application tracking, a job diary, document versions and a career calendar. It is designed to help job seekers manage their own search rather than automate application submission.

**Status:** 1.0.0-rc.1 (first public release candidate). This is an early project, not a production service. Canada is the initially supported search region. No account, cloud database, paid AI API or local language model is required for the core application.

## Features

- Find jobs: search permitted major job platforms and selected regional RSS feeds, preview results and save individual listings. Saved platform searches and manual job import are available.
- My jobs: card/table browsing, original application links, filters, ranking explanations and duplicate review.
- Applications: stage-based board, checklist, personal notes, dated journal entries and activity history.
- Calendar: application deadlines, interview and follow-up dates.
- Documents: local PDF, DOCX and TXT versions linked to specific applications; no automatic sharing.
- Career assistant: generates prompts for external ChatGPT use after the user reviews them; no integrated AI API.
- Analytics: counts of saved records, sources, stages and import history.
- Settings: candidate profile, source diagnostics and optional employer/CSV/region connectors.

## Installation (Windows)

Install Python 3.11 from https://www.python.org/downloads/ (or reuse an existing supported Python environment). Extract the source archive into a new folder. Open PowerShell in that folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address=127.0.0.1
```

Open http://127.0.0.1:8501. A new empty SQLite workspace is created on first launch. Add your own profile in Settings and either add a job manually or run a permitted search. Stop the server with Ctrl+C. The application should stay bound to localhost; it is not designed as a multi-user internet service.

On Linux/macOS, use `python3 -m venv .venv` and `.venv/bin/python` instead. Those UI environments are not release-tested.

## A typical workflow

1. Settings → Profile: add your factual skills, target roles, location and preferences.
2. Find jobs → Search: select platforms you have permission to query, or use the provided official links. Choose the vacancies to save from the preview. Existing saved presets use the legacy manual search-and-import workflow.
3. Find jobs → Add a job: paste the title, employer, location, full description and individual listing URL if you found a vacancy elsewhere. CSV imports are available in Settings → Advanced sources.
4. My jobs: open a listing and review the original requirements and the heuristic match explanation.
5. Applications: shortlist, prepare documents, submit the application yourself at the original site, then record the actual status and dates. Use Job diary to record details and Calendar to plan next steps.

## Discovery sources and limitations

The optional `python-jobspy` dependency provides adapters for Indeed, Glassdoor, LinkedIn and ZipRecruiter. The application also supports selected SaskJobs and Manitoba government feeds, and optional public employer boards on Greenhouse, Lever, Ashby, SmartRecruiters, Workable and Personio. Not every connector has been live-tested. Company-specific connectors are not required for ordinary use.

Provider availability, usage terms and data permissions differ. The MIT license for code does not grant access to third-party job data. Use automated queries only when permitted; otherwise open official portals and manually save information you are allowed to retain. LinkedIn may rate-limit requests and ZipRecruiter may redirect them. Canada Job Bank is provided as a portal/manual import, not scraped. No bypassing access restrictions or automated applications. Source Health reports observed results, not complete market coverage. Salary, dates, eligibility and location may be missing; verify original listings.

## Upgrading a private V17.5 workspace

Keep your existing project intact. Stop all SmartJob processes before copying data, especially on Windows. Back up the old project privately. Extract this archive into a separate **personal** folder, not the public repository folder. Before starting it, copy the following files from your old folder if present:

- `career_intelligence.db` (includes application notes, diary and document bytes)
- `job_preferences.json`
- `smartjob_searches.db` (presets, employer registry and history)
- `smartjob_source_health.db`

Do not copy `smartjob_search_lock.db`, the old scripts, or the old virtual environment. Use a fresh virtual environment or invoke the Python executable of your existing one by absolute path. Never overwrite a newer database with an older copy. Keep the original workspace as rollback. The new release creates missing tables without clearing data; compatibility is exercised by synthetic integration tests but should be verified against your own backup.

## Privacy and backups

Job records, profiles, documents and logs are stored in local files; SmartJob does not encrypt them. Network requests are made when you explicitly search or visit a provider. The external AI prompt workflow shares information only if you choose to copy it into another service. Back up the four workspace files listed above while SmartJob is stopped. Never upload the personal workspace or these backups to GitHub. The repository uses a root allowlist in `.gitignore`, but always inspect tracked files before publishing.

## Development

```text
app.py              Streamlit pages and navigation
smartjob/           Matching, discovery, diagnostics, database, diary,
                    calendar, documents, saved searches and helper modules
job_database.py     Legacy import schema and sync bridge
rank_jobs.py        Experience evidence and neutral import preparation
match_jobs.py       Deadline extraction and neutral import metadata
test_*.py           Offline regression and integration tests
```

Run `python -m unittest discover -v` from the project root. Tests use synthetic inputs and temporary databases, not live provider requests. The release candidate passed 38 offline tests in Linux. A GitHub Actions workflow is included for Windows and Linux; CI has not run on GitHub yet. The full browser UI and fresh installation need local verification before declaring a stable 1.0 release.

## Credits and license

SmartJob is an independently developed application, built with AI-assisted development. Its job-board search adapter uses [JobSpy](https://github.com/speedyapply/JobSpy) (MIT); JobSpy is a separate dependency, not bundled or claimed as original work. The dashboard uses [Streamlit](https://streamlit.io/), with Python, SQLite, pandas and other dependencies listed in `requirements.txt`. Each dependency retains its own license. SmartJob source is offered under the MIT license in `LICENSE` (release owner should confirm this choice before publishing).

Contributions and bug reports are welcome. Please remove personal data from any issue, log or screenshot.
