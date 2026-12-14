# Pharmacology publication monitor

Unofficial, public discovery mirror of the supplied departmental PubMed RSS feed. No external dependencies beyond Python 3 and GitHub Actions. Not an official University of Manitoba website.

## Deploy on GitHub

1. Extract the ZIP. In the extracted folder, run `python3 -m unittest discover -s tests -v` (optional).
2. Create a **new public repository**, `pharmacology-publication-monitor`, with no initial README or other files. Either use the GitHub website or GitHub CLI (`gh`). This is separate from any existing manuscript repository. The public repository will contain the feed URL and citation metadata, but no credentials or abstracts.
3. From the extracted folder, using an authenticated GitHub CLI:

   ```sh
   git init -b main
   git add .
   git commit -m "Initial PubMed RSS mirror"
   gh repo create pharmacology-publication-monitor --public --source=. --remote=origin --push
   ```

   Alternatively, create the empty repository on GitHub, run the first three `git` commands above, then use the remote URL GitHub provides: `git remote add origin <REMOTE_URL>` and `git push -u origin main`.
4. On the repository website, open **Settings → Pages → Build and deployment → Source** and choose **GitHub Actions**. Do not select Deploy from a branch. No other Pages workflow is needed.
5. Open **Actions → Refresh PubMed mirror → Run workflow → main → Run workflow**. If GitHub requires approval to enable workflows, enable them. The workflow runs again every six hours (at 00:23, 06:23, 12:23 and 18:23 UTC).
6. Open **Settings → Pages → Visit site** once the deploy step finishes. Check `status.json` and confirm `status` is `success`, `last_success_utc` is recent, and the item count makes sense. If retrieval fails, the workflow still attempts to publish the error status and previous archive, then marks the workflow failed. Read the Actions logs to diagnose the problem. If the deploy itself fails, the site may still show an old status; inspect the timestamp and the Actions history.

If using the GitHub CLI, an alternative to steps 4–5 on a newly created repository is:

```sh
gh api --method POST 'repos/{owner}/{repo}/pages' -f build_type=workflow
gh workflow run monitor.yml --ref main
```

If Pages already exists, use the Settings UI instead of the POST command. If `gh` is not installed, install from https://cli.github.com/ and authenticate with `gh auth login`, or use the website and the usual Git commands above.

## Website endpoints

The default site URL is `https://<github-username>.github.io/pharmacology-publication-monitor/` (use the actual URL shown in Pages settings).

- `/` — items first seen by the mirror in the last 7 days.
- `/recent30.html` — items first seen in the last 30 days.
- `/recent90.html` — items first seen in the last 90 days.
- `/recent30.txt` — plain-text alternative for automated readers.
- `/publications.json` — full accumulated archive and status.
- `/publications.csv` — full accumulated archive as CSV.
- `/status.json` — most recent fetch attempt, successful fetch timestamp, result count and error status.

The mirror preserves records indefinitely, keyed by PMID. It records first/last observation separately from RSS dates. The first import is a baseline, not evidence that every record was released in the current week. The feed is kept exactly as supplied (100-item limit); change `feed-url.txt` only deliberately. The full archive grows from deployment onward and does not reconstruct historical indexing dates. Author, journal and DOI fields are populated only when supplied as recognizable RSS metadata; publisher verification is still necessary.

## Local tests and live diagnostic

```sh
python3 -m unittest discover -s tests -v
python3 monitor.py --state /tmp/pubmed-mirror-test-state.json --site /tmp/pubmed-mirror-test-site
open /tmp/pubmed-mirror-test-site/index.html
```

The second command makes a live request to PubMed, retries twice after a failure, and exits nonzero if retrieval fails. Its output is separate from the repository archive. The tests use synthetic RSS, not actual publication data. No live PubMed or GitHub Pages deployment has been validated by the package author.

## Integrate with the weekly scan only after validation

First verify the deployed status and compare a few PMIDs with the actual PubMed RSS feed. Then test whether ChatGPT can open the HTML and plain-text mirror in a normal chat and in a scheduled run. Use the last-success timestamp to detect stale data; a six-hour schedule can be delayed. A failed or stale mirror does not imply an empty publication week. An empty successful RSS response also does not establish full coverage. Keep independent preprint and funding streams, faculty-by-faculty fallback, retrospective checks, and direct verification of qualifying first/senior authorship and journal online-first dates. No claims of official departmental affiliation are made by the mirror.

The workflow commits its archive/status to the default branch each run. Scheduled workflows on public repositories may be disabled after 60 days without repository activity; periodically check Actions and re-enable if needed. Keep the repository free of unrelated code and secrets. Use `git pull --ff-only` before local modifications because the bot writes commits.
