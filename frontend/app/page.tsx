"use client";

import { useEffect, useRef, useState } from "react";

type ToolResult = {
  tool: string;
  args: Record<string, unknown>;
  result: unknown;
};

type TraceStep = {
  step: number;
  node: string;
  intent?: string | null;
  entities?: Record<string, unknown>;
  reasoning?: string;
  tool_calls?: { name: string; args: Record<string, unknown> }[];
  tool_results?: ToolResult[];
  tracked?: Record<string, unknown>;
  verifier_status?: string | null;
  verifier_reason?: string | null;
};

type ChatMeta = {
  intent: string | null;
  entities: Record<string, unknown>;
  tool_results: ToolResult[];
  verifier_status: string | null;
  iterations: number;
  trace: TraceStep[];
};

type Message = {
  role: "user" | "agent";
  text: string;
  meta?: ChatMeta;
};

const CUSTOMERS = [
  { id: 1, name: "Alice Chen" },
  { id: 2, name: "Bob Wang" },
  { id: 3, name: "Carol Lin" },
];

const NODE_LABEL: Record<string, string> = {
  planner: "🧭 Planner",
  tools: "🔧 Tools",
  memory_update: "💾 Memory",
  verifier: "🛡️ Verifier",
  response: "💬 Response",
};

function ok(result: unknown): boolean {
  const r = result as Record<string, unknown> | null;
  if (r && typeof r === "object") {
    if ("error" in r) return false;
    if ("ok" in r) return Boolean(r.ok);
  }
  return true;
}

function TraceRow({ step }: { step: TraceStep }) {
  return (
    <div className={`trace-row node-${step.node}`}>
      <div className="trace-head">
        <span className="trace-step">#{step.step}</span>
        <span className="trace-node">{NODE_LABEL[step.node] ?? step.node}</span>
        {step.intent && <span className="tag">intent: {step.intent}</span>}
        {step.verifier_status && (
          <span className={`tag ${step.verifier_status === "rejected" ? "bad" : "good"}`}>
            {step.verifier_status}
          </span>
        )}
      </div>

      {step.entities && Object.keys(step.entities).length > 0 && (
        <div className="trace-line">
          <b>entities:</b> {JSON.stringify(step.entities)}
        </div>
      )}

      {step.reasoning && (
        <div className="trace-reason">
          <span className="reason-label">💭 reasoning</span>
          {step.reasoning}
        </div>
      )}

      {step.tool_calls?.map((c, i) => (
        <div className="trace-line call" key={i}>
          → call <b>{c.name}</b>({JSON.stringify(c.args)})
        </div>
      ))}

      {step.tool_results?.map((t, i) => (
        <div className={`trace-line result ${ok(t.result) ? "good" : "bad"}`} key={i}>
          {ok(t.result) ? "✓" : "✗"} <b>{t.tool}</b> → {JSON.stringify(t.result)}
        </div>
      ))}

      {step.tracked && Object.keys(step.tracked).length > 0 && (
        <div className="trace-line">
          <b>tracked:</b> {JSON.stringify(step.tracked)}
        </div>
      )}

      {step.verifier_reason && (
        <div className="trace-line bad">{step.verifier_reason}</div>
      )}
    </div>
  );
}

export default function ChatPage() {
  const [customerId, setCustomerId] = useState(1);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [health, setHealth] = useState<string>("");
  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetch("/api/health")
      .then((r) => r.json())
      .then((d) => setHealth(`${d.llm_provider} / ${d.llm_model}`))
      .catch(() => setHealth("offline"));
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function send() {
    const text = input.trim();
    if (!text || loading) return;
    setInput("");
    setMessages((m) => [...m, { role: "user", text }]);
    setLoading(true);
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          message: text,
          customer_id: customerId,
          thread_id: threadId,
        }),
      });
      if (!res.ok) {
        const err = await res.text();
        throw new Error(err);
      }
      const data = await res.json();
      setThreadId(data.thread_id);
      setMessages((m) => [
        ...m,
        {
          role: "agent",
          text: data.response,
          meta: {
            intent: data.intent,
            entities: data.entities,
            tool_results: data.tool_results,
            verifier_status: data.verifier_status,
            iterations: data.iterations,
            trace: data.trace ?? [],
          },
        },
      ]);
    } catch (e: any) {
      setMessages((m) => [
        ...m,
        { role: "agent", text: `Error: ${e.message ?? e}` },
      ]);
    } finally {
      setLoading(false);
    }
  }

  function resetThread() {
    setThreadId(null);
    setMessages([]);
  }

  return (
    <main>
      <header>
        <div className="row">
          <h1>客服 Agent</h1>
          <span className="health">{health || "…"}</span>
        </div>
        <div className="row controls">
          <label>
            Customer:&nbsp;
            <select
              value={customerId}
              onChange={(e) => {
                setCustomerId(Number(e.target.value));
                resetThread();
              }}
            >
              {CUSTOMERS.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.id} — {c.name}
                </option>
              ))}
            </select>
          </label>
          <span className="thread">
            Thread: <code>{threadId ?? "(new)"}</code>
          </span>
          <button className="reset" onClick={resetThread}>
            New Thread
          </button>
        </div>
      </header>

      <section className="chat">
        {messages.length === 0 && (
          <div className="hint">
            試試看：「Where is my order 12345?」「Refund order 5678」「Remember I
            prefer refunds」「My order is late again」
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            <div className="bubble">{m.text}</div>
            {m.meta && (
              <details className="meta">
                <summary>
                  🧠 思維鏈 &amp; Node 軌跡 · intent=<b>{m.meta.intent}</b> · iter=
                  {m.meta.iterations} · status={m.meta.verifier_status} ·{" "}
                  {m.meta.trace.length} steps
                </summary>
                <div className="trace">
                  {m.meta.trace.map((s, j) => (
                    <TraceRow key={j} step={s} />
                  ))}
                </div>
              </details>
            )}
          </div>
        ))}
        {loading && (
          <div className="msg agent">
            <div className="bubble typing">思考中…</div>
          </div>
        )}
        <div ref={chatEndRef} />
      </section>

      <footer>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && send()}
          placeholder="輸入訊息…"
          disabled={loading}
        />
        <button onClick={send} disabled={loading || !input.trim()}>
          送出
        </button>
      </footer>
    </main>
  );
}
