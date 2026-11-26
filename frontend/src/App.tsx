import { useState } from "react";
import { BookOpen, FileText, Search, ShieldCheck, Upload, LogOut } from "lucide-react";
import { api, AuthSession } from "./api/client";
import { VerificationBadge } from "./components/VerificationBadge";

type Tab = "search" | "library" | "verify";

export function App() {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [authError, setAuthError] = useState<string | null>(null);

  const [tab, setTab] = useState<Tab>("search");
  const [query, setQuery] = useState("");
  const [answerData, setAnswerData] = useState<any>(null);
  const [searchResults, setSearchResults] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  const [docs, setDocs] = useState<any[]>([]);
  const [uploadMsg, setUploadMsg] = useState<string | null>(null);

  const [citText, setCitText] = useState("");
  const [citQuote, setCitQuote] = useState("");
  const [citResult, setCitResult] = useState<any>(null);

  async function handleAuth(e: React.FormEvent) {
    e.preventDefault();
    setAuthError(null);
    try {
      if (authMode === "register") {
        await api.register(email, password, fullName);
      }
      const loginRes = await api.login(email, password);
      const me = await api.me(loginRes.access_token);
      const wsId = me.workspaces[0]?.id || "";
      const nextSession = { accessToken: loginRes.access_token, workspaceId: wsId, email: me.email };
      setSession(nextSession);
      const docList = await api.listDocuments(nextSession);
      setDocs(docList.items);
    } catch (err: any) {
      setAuthError(err.message);
    }
  }

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    if (!session || !query.trim()) return;
    setLoading(true);
    try {
      const [sRes, aRes] = await Promise.all([api.search(session, query), api.searchAnswer(session, query)]);
      setSearchResults(sRes.results || []);
      setAnswerData(aRes);
    } finally {
      setLoading(false);
    }
  }

  async function handleUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file || !session) return;
    setUploadMsg("Uploading and indexing...");
    try {
      await api.uploadDocument(session, file);
      const docList = await api.listDocuments(session);
      setDocs(docList.items);
      setUploadMsg("Document queued for extraction and indexing.");
    } catch (err: any) {
      setUploadMsg(err.message);
    }
  }

  async function handleVerify(e: React.FormEvent) {
    e.preventDefault();
    if (!session || !citText.trim()) return;
    const res = await api.verifyCitation(session, citText, citQuote);
    setCitResult(res.results?.[0] || null);
  }

  if (!session) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-100 p-4">
        <div className="w-full max-w-md rounded-xl bg-white p-6 shadow-sm border border-slate-200">
          <div className="flex items-center gap-2 text-slate-900 mb-1">
            <BookOpen className="h-6 w-6 text-indigo-700" />
            <h1 className="text-xl font-semibold">LexIntel AI</h1>
          </div>
          <p className="text-xs text-slate-600 mb-6">
            Evidence-grounded Indian legal research platform. Not a substitute for qualified legal advice.
          </p>
          <form onSubmit={handleAuth} className="space-y-3">
            {authMode === "register" && (
              <input
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                placeholder="Full name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
            )}
            <input
              type="email"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              placeholder="Email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
            <input
              type="password"
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              placeholder="Password (min 12 chars)"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            {authError && <p className="text-xs text-rose-600">{authError}</p>}
            <button
              type="submit"
              className="w-full rounded-lg bg-indigo-700 py-2 text-sm font-medium text-white hover:bg-indigo-800"
            >
              {authMode === "login" ? "Sign in" : "Create account"}
            </button>
          </form>
          <button
            className="mt-4 text-xs text-indigo-700 hover:underline"
            onClick={() => setAuthMode(authMode === "login" ? "register" : "login")}
          >
            {authMode === "login" ? "Need an account? Register" : "Already have an account? Sign in"}
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex flex-col">
      <header className="bg-white border-b border-slate-200 px-6 py-3 flex items-center justify-between">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2 font-semibold text-slate-900">
            <BookOpen className="h-5 w-5 text-indigo-700" />
            <span>LexIntel AI</span>
          </div>
          <nav className="flex gap-2">
            {(
              [
                ["search", "Research & Search", Search],
                ["library", "Document Library", FileText],
                ["verify", "Citation Verifier", ShieldCheck],
              ] as const
            ).map(([id, label, Icon]) => (
              <button
                key={id}
                onClick={() => setTab(id)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium ${
                  tab === id ? "bg-indigo-50 text-indigo-800" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                <Icon className="h-4 w-4" />
                {label}
              </button>
            ))}
          </nav>
        </div>
        <div className="flex items-center gap-3 text-xs text-slate-600">
          <span>{session.email}</span>
          <button onClick={() => setSession(null)} className="inline-flex items-center gap-1 hover:text-slate-900">
            <LogOut className="h-4 w-4" /> Sign out
          </button>
        </div>
      </header>

      <div className="bg-amber-50 border-b border-amber-200 px-6 py-2 text-xs text-amber-900">
        <strong>Research Support Notice:</strong> LexIntel AI does not provide legal advice. AI-generated analysis requires
        independent professional review. Citation verification confirms textual presence only, not good law.
      </div>

      <main className="flex-1 max-w-6xl w-full mx-auto p-6">
        {tab === "search" && (
          <div className="space-y-6">
            <form onSubmit={handleSearch} className="flex gap-2">
              <input
                className="flex-1 rounded-lg border border-slate-300 bg-white px-4 py-2.5 text-sm"
                placeholder="Search Indian judgments and statutes (e.g., Article 21 right to privacy)..."
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              <button
                type="submit"
                disabled={loading}
                className="rounded-lg bg-indigo-700 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-800"
              >
                {loading ? "Searching..." : "Search"}
              </button>
            </form>

            {answerData && (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <section className="rounded-xl border border-indigo-200 bg-white p-5">
                  <div className="flex items-center justify-between mb-3">
                    <h2 className="text-sm font-semibold text-indigo-900">AI-Generated Analysis (Verify Independently)</h2>
                    <span className="text-xs rounded bg-indigo-50 px-2 py-0.5 text-indigo-700">{answerData.status}</span>
                  </div>
                  {answerData.status === "INSUFFICIENT_EVIDENCE" ? (
                    <p className="text-sm text-slate-600">
                      Insufficient indexed evidence to answer this question reliably. Upload relevant judgments or refine filters.
                    </p>
                  ) : (
                    <ul className="space-y-2 text-sm text-slate-800">
                      {(answerData.analysis || []).map((c: any, idx: number) => (
                        <li key={idx} className="leading-relaxed">
                          {c.text}{" "}
                          <span className="text-xs text-indigo-700 font-mono">[{(c.evidence_ids || []).join(", ")}]</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>

                <section className="rounded-xl border border-slate-200 bg-white p-5">
                  <h2 className="text-sm font-semibold text-slate-900 mb-3">Source Quotations & Provenance</h2>
                  <div className="space-y-3">
                    {(answerData.source_quotes || []).map((sq: any) => (
                      <div key={sq.evidence_id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                        <div className="flex items-center justify-between mb-1">
                          <span className="font-semibold text-slate-800">
                            [{sq.evidence_id}] {sq.provenance?.case_name || sq.provenance?.document_title}
                          </span>
                          <VerificationBadge status={sq.verification_status} />
                        </div>
                        <p className="text-slate-700 italic">"{sq.quote}"</p>
                        <p className="mt-1 text-slate-500">
                          Page {sq.provenance?.page_start} · Para {(sq.provenance?.paragraph_labels || []).join(", ")}{" "}
                          {sq.provenance?.paragraph_is_official ? "(official)" : "(system)"}
                        </p>
                      </div>
                    ))}
                  </div>
                </section>
              </div>
            )}

            {searchResults.length > 0 && (
              <section className="space-y-3">
                <h2 className="text-sm font-semibold text-slate-900">Ranked Passages ({searchResults.length})</h2>
                {searchResults.map((r) => (
                  <div key={r.chunk_id} className="rounded-xl border border-slate-200 bg-white p-4">
                    <div className="flex items-center justify-between text-xs text-slate-600 mb-1">
                      <span className="font-semibold text-slate-900">
                        #{r.rank} · {r.provenance.case_name || r.provenance.document_title}
                      </span>
                      <span>
                        Page {r.provenance.page_start} · RRF {r.scores.rrf}
                        {r.scores.rerank !== null ? ` · Rerank ${r.scores.rerank}` : ""}
                      </span>
                    </div>
                    <p className="text-sm text-slate-800">{r.text}</p>
                  </div>
                ))}
              </section>
            )}
          </div>
        )}

        {tab === "library" && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">Workspace Document Library</h2>
              <label className="inline-flex items-center gap-2 rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white cursor-pointer hover:bg-indigo-800">
                <Upload className="h-4 w-4" />
                Upload PDF
                <input type="file" accept="application/pdf" className="hidden" onChange={handleUpload} />
              </label>
            </div>
            {uploadMsg && <p className="text-xs text-indigo-700">{uploadMsg}</p>}
            <div className="rounded-xl border border-slate-200 bg-white divide-y divide-slate-200">
              {docs.length === 0 ? (
                <p className="p-6 text-sm text-slate-500">No documents uploaded yet.</p>
              ) : (
                docs.map((d) => (
                  <div key={d.id} className="p-4 flex items-center justify-between text-sm">
                    <div>
                      <p className="font-medium text-slate-900">{d.title}</p>
                      <p className="text-xs text-slate-500">
                        {d.document_type} · {d.jurisdiction} · {d.source?.name}
                      </p>
                    </div>
                    <span className="text-xs rounded bg-slate-100 px-2 py-1 text-slate-700">{d.ingestion_status}</span>
                  </div>
                ))
              )}
            </div>
          </div>
        )}

        {tab === "verify" && (
          <div className="max-w-2xl space-y-4">
            <h2 className="text-base font-semibold">Deterministic Citation & Quotation Verifier</h2>
            <form onSubmit={handleVerify} className="space-y-3 rounded-xl border border-slate-200 bg-white p-5">
              <input
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                placeholder="Citation (e.g., (2017) 10 SCC 1 or 2023 INSC 123)"
                value={citText}
                onChange={(e) => setCitText(e.target.value)}
                required
              />
              <textarea
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                rows={4}
                placeholder="Optional verbatim quotation to verify against the indexed source..."
                value={citQuote}
                onChange={(e) => setCitQuote(e.target.value)}
              />
              <button className="rounded-lg bg-indigo-700 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-800">
                Verify Citation
              </button>
            </form>
            {citResult && (
              <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-2 text-sm">
                <div className="flex items-center justify-between">
                  <span className="font-medium">{citResult.original_citation}</span>
                  <VerificationBadge status={citResult.status} />
                </div>
                <p className="text-xs text-slate-600">{citResult.notice}</p>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
export default App;
