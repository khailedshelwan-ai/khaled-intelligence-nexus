# Deploy from an iPhone

You can do this in Safari. You need a GitHub account that can see this repository, plus accounts on Supabase, Vercel, and Fly.io. No laptop, no CLI.

The web app is imported by Vercel from `apps/web`. The API is a Docker image built from the repository-root `Dockerfile` and run on Fly.io. Both talk to the same Supabase Postgres database. The API checks Supabase Auth JWTs.

Do the three parts in order. The API must have a public URL before you set the web app's API address.

## 1. Supabase project

1. In Safari, open `https://supabase.com/dashboard` and sign in.
2. Tap **New project**. Pick an organization, name the project `khaled-nexus`, set a database password, and save that password in a notes app. Choose a region close to you. Tap **Create new project** and wait until the project is ready.
3. Open **Project Settings** (the gear) → **Database** → **Connection string** → **URI**. Copy the URI. It looks like `postgresql://postgres.[ref]:[PASSWORD]@aws-0-[region].pooler.supabase.com:5432/postgres`. Use the **session** pooler on port **5432**, or the direct host on port 5432. Do not use the transaction pooler on port 6543. Replace `[YOUR-PASSWORD]` with the database password. This value is `DATABASE_URL`.
4. Open **Project Settings** → **API**. Copy:
   - Project URL → `SUPABASE_URL` and, later, `NEXT_PUBLIC_SUPABASE_URL`
   - `anon` `public` key → `NEXT_PUBLIC_SUPABASE_ANON_KEY` (this key is public)
   - JWT Secret, under **JWT Settings** → `SUPABASE_JWT_SECRET` (this is a secret; it never goes in the web app)
5. Open **SQL Editor** → **New query**. Paste the entire file `supabase/migrations/001_schema.sql` from this repo (open the file on GitHub, tap Raw, Select All, Copy). Tap **Run**. It creates the tables and `CREATE EXTENSION vector`.
6. New query. Paste `supabase/migrations/002_rls.sql`. Tap **Run**. This turns on row level security for the Data API. The API connects as the database owner, which bypasses those policies. Do not put the anon key in `DATABASE_URL`.
7. Open **Authentication** → **Users** → **Add user** → **Create new user**. Enter your email and a password.
8. New SQL query, with your email:

```sql
update auth.users
set raw_app_meta_data = coalesce(raw_app_meta_data, '{}'::jsonb) || '{"role":"admin"}'::jsonb
where email = 'you@example.com';
```

Run it. The next sign-in token carries `app_metadata.role = admin`. Use `analyst` for people who create investigations and `viewer` for read-only. Without a role the API treats the user as a viewer.

## 2. API on Fly.io

1. Open `https://fly.io/dashboard` and sign in with GitHub.
2. Tap **Launch new app** / **Deploy from GitHub** and choose this repository. If Fly asks for a Dockerfile, use the repository-root `Dockerfile` (not `apps/web`). The committed root `fly.toml` already points at it. If the form asks for an app name, use one that is free, then change `app` in `fly.toml` to match before the next deploy.
3. Set these secrets in the Fly dashboard (**Secrets** or the environment screen). Paste each value. Do not commit them.

| Name | Value |
|---|---|
| `DATABASE_URL` | The Supabase URI from step 1.3 |
| `SUPABASE_URL` | Project URL |
| `SUPABASE_JWT_SECRET` | JWT secret |
| `CORS_ORIGINS` | You will set this after Vercel gives you a URL. For the first boot use `https://example.com` and update it in step 3. |
| `KOSINT_CONTACT` | Your email, for example `you@example.com`. Required for Wikipedia and Nominatim. |
| `SEC_EDGAR_USER_AGENT` | `Your Name you@example.com`. Required before SEC EDGAR will answer. |
| `KOSINT_LLM_PROVIDER` | `auto` |
| `XAI_API_KEY` | Optional. Leave empty to stay on the rule-based agents. |
| `OPENAI_API_KEY` | Optional. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` if you use OpenAI. |
| `ANTHROPIC_API_KEY` | Optional. |
| `KOSINT_LLM_MODEL` | Optional model name. |
| `BRAVE_API_KEY` | Optional. |
| `KOSINT_SEARXNG_URL` | Optional URL of your own SearXNG. |
| `KOSINT_ENABLE_GDELT` | `true` |
| `KOSINT_RESPECT_ROBOTS` | `true` |
| `KOSINT_USER_AGENT` | `KhaledIntelligence/0.2 (public OSINT research; respects robots.txt)` |
| `KIN_REQUIRE_PUBLISH_APPROVAL` | `false` unless every passing report must wait for a human |
| `KIN_AGENT_WORKERS` | `4` |
| `KOSINT_DATA_DIR` | `/data` |

4. Deploy. Wait until the machine is healthy. Open `https://YOUR_APP.fly.dev/api/health` in Safari. You should see `"status":"ok"` and `"pgvector"` set to a version. Copy the origin `https://YOUR_APP.fly.dev`. That is the API host.

Local tokens are optional on Fly. If you also set `KOSINT_API_KEYS` to `some-long-random-string:admin`, that string is a bearer token with the admin role. Prefer Supabase login for the phone.

## 3. Web app on Vercel

1. Open `https://vercel.com/new`. Sign in with GitHub. **Import** this repository.
2. Set **Root Directory** to `apps/web`. Framework is Next.js. `apps/web/vercel.json` marks that.
3. Add environment variables, then deploy:

| Name | Value |
|---|---|
| `NEXT_PUBLIC_API_URL` | `https://YOUR_APP.fly.dev` (no trailing slash) |
| `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase anon public key |
| `KIN_API_ORIGIN` | Same as `NEXT_PUBLIC_API_URL`. Used only if the public URL is left empty. |

4. After the first deploy, copy the site URL, for example `https://khaled-nexus.vercel.app`.
5. Back on Fly, set `CORS_ORIGINS` to that exact origin (and a second origin separated by a comma if you use both the `www` and the bare host). Redeploy the API or restart the machine so the process reads the new value.
6. On the phone, open the Vercel URL. The login screen accepts the Supabase email and password from step 1.7. After sign-in you land on the Arabic dashboard. The **English** button switches the interface to LTR.

## Every environment variable

### API (`apps/api/.env.example`)

| Variable | Required | Purpose |
|---|---|---|
| `DATABASE_URL` | yes | Postgres connection. Supabase session/direct URI. Not the anon key. |
| `SUPABASE_URL` | for JWT login | Supabase project URL. |
| `SUPABASE_JWT_SECRET` | for JWT login | HS256 secret. Verifies access tokens. |
| `KOSINT_API_KEYS` | for local tokens | `token:admin,token:viewer`. Each token is 16+ characters. |
| `CORS_ORIGINS` | yes in production | Comma-separated web origins. |
| `KOSINT_DATA_DIR` | yes | Report and upload directory. `/data` in the image. |
| `KOSINT_CONTACT` | for Wikipedia and Nominatim | Email or URL placed in the User-Agent. |
| `SEC_EDGAR_USER_AGENT` | for SEC EDGAR | `Name email@domain`, per the SEC fair-access policy. |
| `KOSINT_USER_AGENT` | no | Product string in the User-Agent. |
| `KOSINT_LLM_PROVIDER` | no | `auto`, `xai`, `openai`, `anthropic`, or `none`. |
| `KOSINT_LLM_MODEL` | no | Overrides the provider default model. |
| `XAI_API_KEY` | no | xAI key. First choice when provider is `auto`. |
| `OPENAI_API_KEY` | no | OpenAI-compatible key. |
| `OPENAI_BASE_URL` | no | Default `https://api.openai.com/v1`. |
| `ANTHROPIC_API_KEY` | no | Anthropic key. |
| `KOSINT_ENABLE_GDELT` | no | `true` or `false`. |
| `BRAVE_API_KEY` | no | Brave Search. |
| `KOSINT_SEARXNG_URL` | no | Your SearXNG base URL. |
| `KOSINT_RATE_LIMIT_PER_MIN` | no | Default 120. |
| `KOSINT_RESPECT_ROBOTS` | no | Default true. |
| `KOSINT_HTTP_TIMEOUT` | no | Seconds. Default 15. |
| `KOSINT_MAX_DOC_BYTES` | no | Default 8000000. |
| `KOSINT_ALLOW_PRIVATE_URLS` | no | Keep false. Test-only SSRF bypass. |
| `KOSINT_EGRESS_ALLOW_CIDRS` | no | Comma-separated CIDRs for odd egress DNS. |
| `KIN_REQUIRE_PUBLISH_APPROVAL` | no | `true` holds every report until an analyst approves it. |
| `KIN_AGENT_WORKERS` | no | Parallel agents per wave on Postgres. |
| `PORT` | set by Fly | Listen port. Default 8000. |

### Web (`apps/web/.env.example`)

| Variable | Required | Purpose |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | yes on Vercel | Public API origin. Baked in at build time. |
| `KIN_API_ORIGIN` | for the dev rewrite | Where `/backend/*` is proxied when the public URL is empty. |
| `NEXT_PUBLIC_SUPABASE_URL` | for email login | Same project URL. Public. |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | for email login | Anon key. Public. Never the service role. |

Changing any `NEXT_PUBLIC_` value requires a new Vercel deploy.

## Check that it works

1. `https://YOUR_APP.fly.dev/api/health` returns `"database":"postgres"` and a pgvector version.
2. Sign in on the Vercel site as the admin user.
3. Open **تحقيق جديد**, enter a public topic, leave the default collectors, and create it. The investigation page polls until the status is `completed` or `needs_review`.
4. Open **سجل الأدلة**, **شبكة المعرفة**, and **التقارير**. The Arabic report should show source ids like `[S1]`.
5. **التكاملات** lists each adapter as `active`, `needs_credential`, or `failing`. SEC stays `needs_credential` until `SEC_EDGAR_USER_AGENT` is set. Google News RSS stays `failing` because its robots.txt disallows the feed.
