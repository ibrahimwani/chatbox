# FactoryDesk 2.0 foundation

The current app uses Streamlit for Chat, Drawing Room, BOM and Records. The desktop client and Streamlit share engine.py. Uploads are parsed into SQLite evidence records and indexed by document_index.py. The web evidence database lives in session memory. Built-in examples and some record lookups run locally. Other document questions use the configured Gemini or OpenAI provider. Voice transcription uses Gemini. Provider keys come from server secrets or environment variables.

## Files changed

- factory_records.py adds a separate SQLite database, a machine registry, manual and simulated readings, and database-derived machine status counts.
- streamlit_app.py adds an authenticated Factory tab.
- requirements.txt adds Authlib for Streamlit sign-in.

## Run the foundation

Install requirements.txt and run `streamlit run streamlit_app.py` from this branch. Set FACTORY_DB_PATH to an absolute path in an existing, writable, durable directory. Set FACTORY_ADMIN_EMAILS to a comma-separated list of approved email addresses. Configure Streamlit OIDC in server-side secrets using a provider that supplies a verified email claim. Keep the database and secrets outside source control.

The factory database starts empty. Simulated readings carry a Simulated source label. The first version provides administrator access. Manager and technician roles are pending.

Use a durable volume for SQLite. Streamlit Cloud local files do not provide a durable storage guarantee for operational records. A managed PostgreSQL adapter and backup and restore procedures are needed before a permanent Streamlit Cloud rollout. The current production deployment remains on main.

## Next development phases

Connect structured factory records to the existing assistant before training predictors. Failure-risk models require timestamped readings, confirmed failure outcomes and a chronological holdout. Device endpoints, hardware identifiers and secure credentials are needed to verify live IoT. Email automation needs a configured delivery provider and a persistent scheduler. Vision inspection needs representative labeled images and operator review before its observations can be validated.
