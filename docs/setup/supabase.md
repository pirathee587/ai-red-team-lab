# Supabase setup

The project uses the Supabase shared pooler at `aws-1-ap-northeast-1.pooler.supabase.com:5432`, database `postgres`, and user `postgres.zbfoydubwunktivldpor`. Copy `.env.example` to `.env` and set `SUPABASE_DATABASE_PASSWORD`. If the password contains reserved URL characters, percent-encode them before entering it; the connection URL expands this setting. The sample uses the SQLAlchemy `postgresql+psycopg` driver and requires SSL. Do not put database credentials or privileged keys in frontend files. Schema ownership is documented in `supabase/migrations/README.md`.
