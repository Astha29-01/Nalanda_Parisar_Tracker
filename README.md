# Nalanda_Webpage

## Local AI chatbot setup

The chatbot uses LangChain RAG and the local Hugging Face Transformers model
`Qwen/Qwen3-0.6B` for text generation. It does not call Ollama or a hosted
inference API. Install the project dependencies and start Streamlit:

```powershell
python -m pip install -r requirements.txt
streamlit run app.py
```

On first use, Transformers downloads the public model weights from Hugging
Face and caches them on this computer. The RAG embedding model is also
downloaded and cached on first use. Afterward, inference runs locally. To use a
different compatible Hugging Face model, set `TRANSFORMERS_MODEL` in the
environment or `.streamlit/secrets.toml`.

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
