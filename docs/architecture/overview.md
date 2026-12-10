# Architecture overview

The initial system is a modular monolith: Angular dashboard → FastAPI REST API → Northwind Retail Chatbot → locally hosted Ollama. FastAPI owns application operations, scan orchestration, and findings workflows. Promptfoo evaluates the chatbot over HTTP; PyRIT orchestrates controlled chatbot API tests; Garak targets a supported model interface through a documented adapter. Supabase provides managed PostgreSQL storage. SQLAlchemy is the backend data layer; reviewed Supabase CLI SQL migrations own schema changes.
