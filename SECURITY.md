# Security

- Never commit `.env`, API keys, Supabase service keys or private business contacts.
- Report a vulnerability privately to the maintainer (projects@spacehub.ro) — do not open a public issue.
- Before making the repository public: `git log -p | grep -iE "fw_|api[_-]?key|service_key|secret"` must return nothing real.
