# Nalanda_Webpage

## Chatbot setup

The deployed Streamlit app retrieves project records directly and formats
answers without loading ML weights. This keeps the public app within its memory
limit. Local Transformers generation is optional and should only be enabled on
a computer with enough memory. It does not call Ollama or a hosted inference
API.

For the normal app, install the lightweight dependencies and run:

```powershell
python -m pip install -r requirements.txt
streamlit run app.py
```

To enable local Transformers generation on a capable PC, install the optional
dependencies and set the flag before starting Streamlit:

```powershell
python -m pip install -r requirements-local-ai.txt
$env:TRANSFORMERS_ENABLED = "true"
streamlit run app.py
```

For a demo, run `.\run_ai_prototype.ps1` from PowerShell. It installs the
optional dependencies if needed, enables local generation, and uses
`Qwen/Qwen3-0.6B` unless `TRANSFORMERS_MODEL` is already set. This is the
lighter, faster demo setting. The model downloads on its first use and is
cached on that computer. If the computer has enough memory and you want to try
a larger model, set `$env:TRANSFORMERS_MODEL = "Qwen/Qwen3-1.7B"` before running
the script. Do not enable local generation on Streamlit Cloud; its app process
does not have enough memory for these model weights.

## PostgreSQL for editable project records

The bulk project list and editable project updates, financial transactions,
admin overrides, deleted project records, dashboard ordering, and deletion
audit entries use PostgreSQL when `DATABASE_URL` is configured. The workbook is
normalized and imported once the first time the dashboard loads; existing CSV
files for editable datasets are imported once on first use. Without
`DATABASE_URL`, the app reads its original Excel and CSV files. After import,
PostgreSQL is authoritative for that dataset; later edits are not mirrored back
to the source files.

For local development, start Docker Desktop and run:

```powershell
docker compose up -d postgres
```

The development database listens only on this computer at `127.0.0.1:5433`.
Set the matching connection string in `.streamlit/secrets.toml`:

```toml
DATABASE_URL = "postgresql+psycopg://nalanda:nalanda-local-dev@localhost:5433/nalanda"
```

The compose file supports overriding the local password with the
`NALANDA_DB_PASSWORD` environment variable. The fallback password is for local
development only. Keep `.streamlit/secrets.toml` private. Install the database
driver dependencies with `pip install -r requirements.txt`, then restart
Streamlit. PostgreSQL tables are created automatically, and the workbook and
CSV data are imported on first use. To inspect imported record counts:

```powershell
docker compose exec postgres psql -U nalanda -d nalanda -c "SELECT dataset, COUNT(*) AS records FROM nalanda_editable_records GROUP BY dataset ORDER BY dataset;"
```
