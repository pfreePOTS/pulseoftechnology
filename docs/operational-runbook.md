# Pulse of Technology — Operational Runbook

This guide covers how to start the system for the first time, seed the database with real RSS sources, and run the AI pipeline to generate your first batch of topics.

## 1. Initial Setup & Environment

Configure your `.env` file at the **project repository root** (same directory as `docker-compose.yml`), not inside `backend/`. Compose loads this file for all services.

1. From the project root:
   ```bash
   cp .env.example .env
   ```
2. Open `.env` and add a **DeepSeek API Key** (`DEEPSEEK_API_KEY`). Optionally add **`ANTHROPIC_API_KEY`** so Claude is used automatically if DeepSeek is unavailable — or use Anthropic alone (no DeepSeek key) if preferred. Either way, **at least one** of these keys is required for the AI pipeline. You do *not* need SendGrid or HubSpot keys just to test the ingestion and curation flow.
3. Set a secure `ADMIN_PASSWORD` in the `.env` file (the default is `pulseadmin`).
4. For local development, ensure `NEXT_PUBLIC_API_URL` points at the API as exposed on the host (typically `http://localhost:8100` — see the main README port table).

## 2. Boot the System

Start the Docker containers to bring up PostgreSQL, the FastAPI backend, and the Next.js frontend.

1. From the project root (where `docker-compose.yml` is located):
   ```bash
   docker compose up -d
   ```
2. Verify all three containers are running:
   ```bash
   docker compose ps
   ```
   You should see `pulse_db`, `pulse_backend`, and `pulse_frontend` all showing a status of `Up`.

**Host ports (default):** frontend at `http://localhost:3100`, API at `http://localhost:8100`.

## 3. Run Database Migrations

The database tables need to be created before you can insert any data.

1. Execute the Alembic migrations inside the backend container:
   ```bash
   docker compose exec -w /app/backend backend alembic upgrade head
   ```
   You should see output indicating that all revisions were applied successfully.

## 4. Seed reference content

The system needs RSS sources, domain registry rows, radar topics, and role tags before ingestion and subscribe flows work end-to-end.

1. Run the bundled local dev seed (idempotent — safe to rerun):
   ```bash
   docker compose exec backend python -m backend.seed_local_dev
   ```
2. You should see output for sources, domains/topics, roles, and **marketplace offers**. Individual modules (`backend.seed_sources`, `backend.seed_domains`, `backend.seed_marketplace_offers`, etc.) are also available if you need to rerun one layer.
3. Marketplace promo artwork is in `frontend/public/marketplace-offers/`; landing PDFs are in `frontend/public/service-offers/`. After deploying Staging/prod, ensure Content Library rows exist via `python -m backend.seed_marketplace_offers` (or the full `seed_local_dev` / CMS sync from Dev).

## 5. Trigger the First AI Ingestion Run

Now that sources exist, you can trigger the ingestion pipeline. This will fetch the latest articles from the RSS feeds and pass them to Claude (Haiku) for scoring, classification, and clustering into Topics.

1. Open your browser and navigate to the Admin Dashboard: `http://localhost:3100/admin`
2. Log in with **`FIRST_ADMIN_EMAIL`** (default `pulseoneadmin@pulseone.local`; short name `pulseoneadmin` also works) and **`ADMIN_PASSWORD`** (default `pulseadmin` unless you changed it in `.env`). Every console account then needs the emailed MFA code (SendGrid). Locally, Compose sets **`ADMIN_MFA_DEV_CODE=246801`** so you can enter that code without checking email; leave it unset in staging/production.
3. Navigate to the **System Jobs** tab (`/admin/jobs`).
4. Click the **"Run RSS Ingestion Now"** button.
5. *Wait.* This process fetches hundreds of articles and makes an API call to Anthropic for each one. Depending on the volume of news, this first run could take 2–5 minutes.
6. You can monitor the progress by watching the backend logs:
   ```bash
   docker compose logs -f backend
   ```

## 6. Curate Your First Topics

Once the ingestion job finishes, the AI will have grouped the raw articles into Topics. The admin UI follows a **4-step pipeline** (Collection → Trend Discovery → Analysis → Publishing).

1. Open **Trend Discovery** (`http://localhost:3100/admin` — sidebar **“2. Trending”**). You will see topics sorted by urgency score.
2. **Click a topic** to open the **detail drawer**. Review the AI-generated summary and source articles.
3. Click the **pencil icon** to edit positioning: set **Adoption State** and **Industry Positions** (impact/risk per industry) as needed.
   Approving a topic fills all 20 industry columns with **Not analyzed** placeholders (off the radar, out of newsletters) and starts industry AI for that topic in the background (about a minute). An hourly job (`industry_analysis`, first run 5 minutes after boot) retries any selected or published topic that still has placeholders, 10 topics per run, and stops after 3 failed or incomplete runs. **Analysis** shows each topic's state (Not analyzed, Analyzing…, N of 20 analyzed, Analyzed, Analysis failed). AI cells go on the radar automatically; cells you edit are marked manual and AI runs never overwrite them. Logs: `[industry_analysis]`.
4. Go to **Publishing** (`http://localhost:3100/admin/publishing`). In the **Radar Publishing** section, toggle the topic **on** so it appears on the public radar (or use **Publish All** where appropriate). Publishing requires at least one **active** (non-archived) article on the topic; empty themes are rejected with 400.

The scheduled/manual signal job also demotes published or selected topics that have zero active articles back to **watched** (`demote_radar_topics_without_articles`), and the public `/api/topics/published` list omits those empties so they never show as radar stars.

## 7. View the Radar

Once you have published at least one topic with active articles to the radar, it becomes visible to the public site.

1. Navigate to the public frontend: `http://localhost:3100`
2. Use the **Industry** and **Domain** filters in the radar control bar if you want to narrow the view.
3. **Click or tap a star** on the radar to lock the side panel and read the full briefing for that signal (hover previews on desktop).

## 8. Logs and troubleshooting

Application logs use grep-friendly prefixes on important paths:

| Prefix | Examples |
|--------|----------|
| `[auth]` | Login success/failure, logout, forbidden admin routes |
| `[subscribe]` | Signup, reactivate, unsubscribe, preferences |
| `[contact]` | Inbound contact form fields and `submission_id` (message text lives in `contact_submissions`, not logs) |
| `[hubspot]` | Contact-form CRM push (contact, company, deal) |
| `[job]` | Scheduled/manual ingest, newsletter, HubSpot batch |
| `[recommended-path]` / `[everyone-overview]` | Public LLM route latency and counts |

Tail backend logs:

```bash
docker compose logs -f backend
```

Optional: set **`LOG_LEVEL=DEBUG`** in `.env` (see `.env.example`) for more detail from services and RSS ingestion. Default is `INFO`.

### Client IP and email in logs (PULSE-001 / PULSE-002)

- **`TRUST_PROXY_HEADERS`** (default: on when `ENVIRONMENT` is `staging` or `production`): `[auth]` / `[subscribe]` / `[contact]` lines use the first `X-Forwarded-For` hop so Railway logs show the browser client, not the proxy.
- **Contact form:** `TURNSTILE_SECRET_KEY` on the API and `NEXT_PUBLIC_TURNSTILE_SITE_KEY` on the frontend (build time) protect `POST /api/contact`. The widget is **PulseOne contact** in Cloudflare. Add `www.pulseone.com`, the staging hostname, and `localhost` on that widget. Staging and production reject the form when the secret is unset. Development skips the check only when the secret is empty.
- **`LOG_REDACT_EMAILS`** (default: on in staging/production): `email=` / `contact_email=` values hash the local-part (`a1b2c3d4e5@domain`) so Railway log sinks hold less raw PII. Local Compose and pytest keep cleartext unless you set `LOG_REDACT_EMAILS=true`.
- **Retention:** Railway service logs are for short-term ops triage. Do not treat them as a durable CRM or compliance archive; HubSpot / Postgres remain the systems of record for subscriber identity. If you export logs long-term, enable redaction and restrict access to operators who already have admin console access.

Operational log coverage is tested in `backend/tests/test_logging.py` and `backend/tests/test_log_events_privacy.py`.

### Recommended-path synthesis cache (PULSE-026)

`/recommended-path` and `/everyone-overview` cache LLM synthesis **in-process** (1h TTL, single-flight). That is correct for local Compose and for a **single** API replica. Keep the Railway Backend service at **1 replica** until a shared cache (Postgres/Redis) lands; multiple replicas each hold their own cache and can duplicate LLM spend under load.

## 9. Contact form → HubSpot deals

`POST /api/contact` still emails `CONTACT_FORM_TO_EMAIL`. After a real submission (honeypot left blank) the API also pushes the person to HubSpot in the background. That push is independent of the email: the visitor still gets a thank-you if HubSpot fails, and the attempt is a row on **Admin → HubSpot** (`source=contact_form`).

Every real submission is first saved to the `contact_submissions` table: all form fields including the full message, client IP, user agent, referer, and origin. The email result (`notification_sent` / `notification_error`) and the HubSpot result (operation, contact/company/deal ids, error) are written back to the same row. Read and search them on **Admin → Contact form** (`/admin/contact-submissions`, same permission as HubSpot). If the save fails, the email and HubSpot push still run and the `[contact]` log line shows `submission_id=unsaved`. Submissions from before 2026-11-30 were recovered from `hubspot_sync_logs` by the migration and are marked `source=hubspot_log_backfill` (no IP or browser for those).

Each submission:

1. Upserts a **contact** by email (name, phone, company, job title, industry). It does not set `pulse_subscribed`, `pulse_domains`, or `pulse_role`, and it does not add the person to the newsletter list. A **brand-new** contact also gets `source` = `Inbound Contact Form` and `source_campaign` = `Contact Initiated`; existing contacts keep their source. (Newsletter signups set `source` = `Newsletter Subscriber` on brand-new contacts the same way.)
2. Finds a **company** with that exact name, or creates one, and associates it to the contact. Public mailboxes (`gmail.com` and similar) do not set the company domain.
3. Creates a **new deal** every time (a repeat submission does not update an open deal) with `engagement_source` = `Contact Initiated`, associated to the contact and the company.
4. Adds a **note** titled "Website contact form submission" with every field and the full message, attached to the deal and the contact (shows under Activities on both).

If HubSpot rejects a source field (unknown property or a dropdown value that doesn't match), the record is created without it and the sync-log row's notes say which field and why. A failed note never removes the deal.

**Pipeline and stage:** by default the deal goes to the pipeline labelled **Engagement** (or "Engagement Pipeline") at the stage **Pre-Engagement**, found by name on each submission. To pin exact ids instead, set both `HUBSPOT_CONTACT_DEAL_PIPELINE_ID` and `HUBSPOT_CONTACT_DEAL_STAGE_ID`. To use different names, set `HUBSPOT_CONTACT_DEAL_PIPELINE_NAME` / `HUBSPOT_CONTACT_DEAL_STAGE_NAME`. If nothing matches, the contact and company are still upserted, the operation is `deal_skipped_no_pipeline`, and the notes list the pipelines (or stages) HubSpot returned.

Source values and property names are settings too: `HUBSPOT_NEW_CONTACT_SOURCE_PROPERTY` / `HUBSPOT_NEW_CONTACT_CAMPAIGN_PROPERTY` (and their `_VALUE`s), `HUBSPOT_CONTACT_FORM_SOURCE_VALUE`, `HUBSPOT_DEAL_ENGAGEMENT_SOURCE_PROPERTY` / `_VALUE`. A blank property name skips that field.

The private app behind `HUBSPOT_API_KEY` needs these scopes in addition to contacts read/write (notes are written under the contacts and deals scopes):

- `crm.objects.deals.read`
- `crm.objects.deals.write`
- `crm.schemas.deals.read`
- `crm.objects.companies.read`
- `crm.objects.companies.write`
- `crm.schemas.companies.read`

**Admin → HubSpot → Test HubSpot connectivity** stays red until contacts, companies, and deals all answer a search. Reconcile subscribers still syncs newsletter contacts only. Apply the migration (`alembic upgrade head`) so sync-log rows can store the company and deal ids.
