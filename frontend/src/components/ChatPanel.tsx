import { useState, type FormEvent } from "react";
import { useRunStore } from "../store/runStore";

const EXAMPLES = [
  "How long is the password reset link valid?",
  "What is the refund window for annual and monthly subscriptions?",
  "What happens after 5 failed login attempts?",
  "What extra features does the Enterprise plan have compared to Pro?",
  "Does Acme offer a mobile app for Android?",
];

export function ChatPanel() {
  const [q, setQ] = useState("");
  const running = useRunStore((s) => s.running);
  const start = useRunStore((s) => s.start);

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    const question = q.trim();
    if (question.length < 3 || running) return;
    void start(question);
  };

  const askExample = (text: string) => {
    if (running) return;
    setQ(text);
    void start(text);
  };

  return (
    <section className="panel" aria-labelledby="ask-h">
      <h2 id="ask-h">Ask support</h2>
      <form onSubmit={submit} className="ask-form">
        <label htmlFor="q" className="sr-only">
          Your support question
        </label>
        <textarea
          id="q"
          rows={3}
          value={q}
          maxLength={1000}
          placeholder="e.g. How do I reset my password?"
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <button type="submit" disabled={running || q.trim().length < 3}>
          {running ? "Agents working…" : "Ask"}
        </button>
      </form>
      <h3 className="examples-h">Try an example</h3>
      <ul className="examples">
        {EXAMPLES.map((ex) => (
          <li key={ex}>
            <button type="button" className="example" disabled={running} onClick={() => askExample(ex)}>
              {ex}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
