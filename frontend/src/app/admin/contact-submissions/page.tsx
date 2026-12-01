"use client";

import { useCallback, useEffect, useState } from "react";

import { adminFetch, API_BASE } from "@/lib/api";

const ACCENT = "#019E7C";
const PAGE_SIZE = 25;

interface ContactSubmission {
  id: number;
  created_at: string;
  source: string;
  name: string;
  email: string;
  company: string;
  phone: string | null;
  industry: string | null;
  role: string | null;
  message: string;
  client_ip: string | null;
  user_agent: string | null;
  referer: string | null;
  origin: string | null;
  notification_sent: boolean | null;
  notification_error: string | null;
  hubspot_operation: string | null;
  hubspot_success: boolean | null;
  hubspot_contact_id: string | null;
  hubspot_company_id: string | null;
  hubspot_deal_id: string | null;
  hubspot_error: string | null;
}

interface ContactSubmissionsResponse {
  total: number;
  submissions: ContactSubmission[];
}

function formatWhen(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function Field({ label, value }: { label: string; value: string | null }) {
  return (
    <div>
      <dt className="text-[10px] font-semibold uppercase tracking-wider text-gray-500">{label}</dt>
      <dd className="mt-0.5 break-words text-sm text-gray-200">{value || "—"}</dd>
    </div>
  );
}

function OutcomeBadge({ ok, label }: { ok: boolean | null; label: string }) {
  const tone =
    ok === null
      ? "border-gray-700 text-gray-400"
      : ok
        ? "border-teal-700/60 text-teal-300"
        : "border-red-800/70 text-red-300";
  return <span className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${tone}`}>{label}</span>;
}

function SubmissionCard({ row }: { row: ContactSubmission }) {
  const backfilled = row.source !== "contact_form";
  const emailLabel =
    row.notification_sent === null
      ? "Email: not recorded"
      : row.notification_sent
        ? "Email sent to marketing"
        : "Email failed";
  const hubspotLabel = row.hubspot_operation
    ? `HubSpot: ${row.hubspot_operation.replace(/_/g, " ")}`
    : "HubSpot: not recorded";

  return (
    <article className="rounded-xl border border-gray-800 bg-gray-900 p-5">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-white">{row.name || "(no name)"}</h2>
          <p className="text-sm text-gray-400">{row.company}</p>
        </div>
        <div className="text-right">
          <p className="font-mono text-xs text-gray-500">{formatWhen(row.created_at)}</p>
          {backfilled && <p className="mt-1 text-[11px] text-amber-300/80">Recovered from HubSpot sync log</p>}
        </div>
      </header>

      <dl className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <dt className="text-[10px] font-semibold uppercase tracking-wider text-gray-500">Email</dt>
          <dd className="mt-0.5 break-all text-sm">
            <a href={`mailto:${row.email}`} className="hover:underline" style={{ color: ACCENT }}>
              {row.email}
            </a>
          </dd>
        </div>
        <Field label="Phone" value={row.phone} />
        <Field label="Industry" value={row.industry} />
        <Field label="Role" value={row.role} />
      </dl>

      <section className="mt-4">
        <h3 className="text-[10px] font-semibold uppercase tracking-wider text-gray-500">Message</h3>
        <p className="mt-1 whitespace-pre-wrap rounded-lg bg-black/30 p-3 text-sm leading-relaxed text-gray-100">
          {row.message || "(no message recorded)"}
        </p>
      </section>

      <footer className="mt-4 space-y-2 border-t border-gray-800 pt-3">
        <div className="flex flex-wrap gap-2">
          <OutcomeBadge ok={row.notification_sent} label={emailLabel} />
          <OutcomeBadge ok={row.hubspot_operation ? row.hubspot_success : null} label={hubspotLabel} />
          {row.hubspot_contact_id && <OutcomeBadge ok={null} label={`Contact ${row.hubspot_contact_id}`} />}
          {row.hubspot_deal_id && <OutcomeBadge ok={null} label={`Deal ${row.hubspot_deal_id}`} />}
        </div>
        {(row.notification_error || row.hubspot_error) && (
          <p className="break-words text-xs text-amber-200/90">
            {[row.notification_error, row.hubspot_error].filter(Boolean).join(" · ")}
          </p>
        )}
        <dl className="grid gap-2 text-xs text-gray-500 sm:grid-cols-3">
          <div>
            <dt className="inline font-semibold">IP: </dt>
            <dd className="inline font-mono">{row.client_ip ?? "—"}</dd>
          </div>
          <div className="sm:col-span-2">
            <dt className="inline font-semibold">Page: </dt>
            <dd className="inline break-all">{row.referer ?? row.origin ?? "—"}</dd>
          </div>
          <div className="sm:col-span-3">
            <dt className="inline font-semibold">Browser: </dt>
            <dd className="inline break-all">{row.user_agent ?? "—"}</dd>
          </div>
        </dl>
      </footer>
    </article>
  );
}

export default function AdminContactSubmissionsPage() {
  const [rows, setRows] = useState<ContactSubmission[]>([]);
  const [total, setTotal] = useState(0);
  const [query, setQuery] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (q: string, offset: number) => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
      if (q) params.set("q", q);
      const r = await adminFetch(`${API_BASE}/api/admin/hubspot/contact-submissions?${params}`);
      if (!r.ok) throw new Error(await r.text());
      const data = (await r.json()) as ContactSubmissionsResponse;
      setRows((prev) => (offset === 0 ? data.submissions : [...prev, ...data.submissions]));
      setTotal(data.total);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to load submissions");
      if (offset === 0) setRows([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(activeQuery, 0);
  }, [load, activeQuery]);

  return (
    <div className="mx-auto max-w-5xl pb-24">
      <header className="mb-6">
        <h1 className="text-3xl font-bold tracking-tight text-white">Contact form</h1>
        <p className="mt-1 max-w-3xl text-sm text-gray-400">
          Every submission from the public contact page, saved before the marketing email and HubSpot push run. Shows
          what the person typed, where they submitted from, and whether the email and HubSpot steps worked.
        </p>
      </header>

      <form
        className="mb-6 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setActiveQuery(query.trim());
        }}
      >
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search name, email, company, or message"
          className="w-full max-w-md rounded-lg border border-gray-700 bg-gray-950 px-3 py-2 text-sm text-white placeholder:text-gray-600 focus:border-teal-600 focus:outline-none"
        />
        <button
          type="submit"
          className="rounded-lg px-4 py-2 text-sm font-semibold text-white"
          style={{ backgroundColor: ACCENT }}
        >
          Search
        </button>
      </form>

      {error && (
        <p className="mb-4 rounded-lg border border-red-900 bg-red-950/40 px-3 py-2 text-sm text-red-200" role="alert">
          {error}
        </p>
      )}

      <p className="mb-3 text-xs text-gray-500">
        {total} submission{total === 1 ? "" : "s"}
        {activeQuery ? ` matching “${activeQuery}”` : ""}
      </p>

      <div className="space-y-4">
        {rows.map((row) => (
          <SubmissionCard key={row.id} row={row} />
        ))}
        {!loading && rows.length === 0 && !error && (
          <p className="rounded-xl border border-gray-800 bg-gray-900 p-8 text-center text-sm text-gray-500">
            No contact-form submissions yet.
          </p>
        )}
      </div>

      {loading && <p className="mt-4 text-sm text-gray-500">Loading…</p>}
      {!loading && rows.length < total && (
        <button
          type="button"
          onClick={() => void load(activeQuery, rows.length)}
          className="mt-6 rounded-lg border border-gray-700 bg-gray-800 px-4 py-2 text-sm font-semibold text-white hover:border-teal-600/70"
        >
          Load more
        </button>
      )}
    </div>
  );
}
