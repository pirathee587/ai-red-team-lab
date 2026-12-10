# Security boundaries

- Test only the local chatbot or explicitly authorized environments.
- Use fictional orders, synthetic customer records, and dummy canary values.
- Never include production customer data, real secrets, service-role keys, or database passwords in prompts, fixtures, logs, or reports.
- Keep Supabase credentials in the backend environment. Angular receives only the public backend API URL.
- Use least-privileged database credentials and enable TLS for Supabase connections.
