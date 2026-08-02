# Agency Document Organizer

A dry-run-first Google Drive organizer that classifies incoming agency documents, matches them to the correct person folder, applies consistent filenames, and routes uncertain or duplicate files to manual review.

## Status

Working Python automation with a macOS background runner and a 46-test suite. The default command is read-only; Drive changes occur only when `--apply` is supplied.

## Workflow

1. Read files from a configured Google Drive intake folder.
2. Ask the configured OpenAI model for the visible owner name, document type, and confidence.
3. Match confident results to an existing person folder or create a missing folder.
4. Rename files as `Full Name - Document type - YYYY-MM-DD.ext`.
5. Route low-confidence and possible duplicate files to a manual-review folder.
6. Optionally append processed files to a tracker and send one Gmail summary after the intake folder is empty.

## Architecture

- `agency_doc_bot/core.py` contains deterministic naming, matching, and routing rules.
- `agency_doc_bot/runner.py` coordinates classification and Drive operations.
- `agency_doc_bot/google_drive_client.py` handles OAuth, downloads, folder discovery, and moves.
- `agency_doc_bot/openai_classifier.py` submits supported files and validates structured classification output.
- `agency_doc_bot/tracker.py` and `tracker_backfill.py` maintain the optional processing tracker.
- `agency_doc_bot/notifier.py` sends the optional end-of-batch summary.
- `scripts/` and `launchd/` provide the optional macOS polling service.

## Setup

Requirements:

- Python 3.12+
- A Google OAuth Desktop Client with Drive access
- An OpenAI API key
- Gmail send access only when email summaries are enabled

Create the local environment:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
cp .env.example .env.local
cp config.example.toml config.toml
```

Set local credentials in `.env.local`:

```bash
OPENAI_API_KEY=...
GOOGLE_CLIENT_SECRET_FILE=/absolute/path/to/google-oauth-client-secret.json
GOOGLE_TOKEN_FILE=google-token.json
```

Set the three Drive folder IDs in `config.toml`. Tracker and email fields are optional and remain disabled when blank.

The first authenticated run opens Google OAuth in the browser and writes the token to `GOOGLE_TOKEN_FILE`. Local environment files, OAuth files, tokens, logs, and runtime indexes are ignored by Git.

## Run

Preview all planned actions without changing Drive:

```bash
python -m agency_doc_bot --config config.toml
```

Limit a dry run while validating a new configuration:

```bash
python -m agency_doc_bot --config config.toml --max-files 3 --verbose
```

Apply the planned moves and renames:

```bash
python -m agency_doc_bot --config config.toml --apply
```

Rebuild the optional tracker from the current destination folders:

```bash
python -m agency_doc_bot --config config.toml --rebuild-tracker
```

## macOS Runner

The optional LaunchAgent polls the intake folder every 60 seconds. It installs a service copy under `~/.agency-document-organizer`, so macOS can run it without relying on a checkout inside `Documents`.

After validating dry-run and apply behavior manually:

```bash
scripts/install_launch_agent.sh
```

Logs are written to:

```text
~/.agency-document-organizer/logs/agency-document-organizer.out.log
~/.agency-document-organizer/logs/agency-document-organizer.err.log
```

Remove the LaunchAgent with:

```bash
scripts/uninstall_launch_agent.sh
```

## Tests

```bash
python -m unittest discover -s tests
```

## Privacy And Limitations

- Process only documents you are authorized to send to the configured Google and OpenAI accounts.
- Document bytes and visible text are sent to the configured OpenAI model for classification; this is not a local OCR pipeline.
- Owner names are intentionally retained because they are required for folder matching and filenames.
- `--verbose` prints detected names and routing details, so operational logs must be access-controlled.
- Confidence routing reduces uncertain automatic moves but does not replace human review.
- The background runner polls Drive; it does not use Drive webhooks.
