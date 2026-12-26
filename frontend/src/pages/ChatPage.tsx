import { Fragment, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { post, useLoad } from "../api";
import { ActionCard } from "../components/ActionCard";
import { ErrorNote } from "../components/ui";
import type { Chat, Example } from "../types";

export function ChatPage({ chat, setChat }: { chat: Chat; setChat: (chat: Chat) => void }) {
  const [text, setText] = useState("");
  const [sending, setSending] = useState<string | null>(null);
  const [error, setError] = useState("");
  const { data: examples } = useLoad<Example[]>("/chat/examples");
  const menu = useRef<HTMLDetailsElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const working = sending !== null || chat.busy;
  const { agent, supervisor } = chat.shop;

  const lastStatus = chat.messages.at(-1)?.activity?.status;
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [chat.messages.length, lastStatus, working]);

  async function run(path: string, message: string) {
    setError("");
    setSending(message);
    try {
      setChat(await post<Chat>(path, { text: message }));
      return true;
    } catch (err) {
      setError((err as Error).message);
      return false;
    } finally {
      setSending(null);
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const message = text.trim();
    if (!message || working || chat.waiting) return;
    setText("");
    if (!(await run("/chat", message))) setText(message);
  }

  function tryExample(example: Example) {
    menu.current?.removeAttribute("open");
    void run(example.kind === "claim" ? "/chat/check-claim" : "/chat", example.prompt);
  }

  async function reset() {
    if (!confirm("Start a new conversation? Shop data goes back to its starting state. Approvals and activity are kept.")) return;
    try {
      setChat(await post<Chat>("/chat/reset"));
      setError("");
    } catch (err) {
      setError((err as Error).message);
    }
  }

  // While the request runs, polling may already have delivered the message.
  const lastUser = chat.messages.findLast((m) => m.role === "user")?.text;
  const showSending = sending !== null && !(chat.busy && lastUser === sending);

  return (
    <div className="chat">
      <div className="chat-bar">
        <div>
          <h1>Chat with {agent}</h1>
          <p>You are the customer. {agent} can only act when the guard allows it.</p>
        </div>
        <details className="menu" ref={menu}>
          <summary className="button">Try an example</summary>
          <div className="menu-list">
            {examples?.map((e) => (
              <button key={e.id} disabled={working || chat.waiting} onClick={() => tryExample(e)}>
                <b>{e.title.replace(/^\d+\.\s*/, "")}</b>
                <span>{e.prompt}</span>
              </button>
            ))}
          </div>
        </details>
        <button className="button" disabled={working} onClick={() => void reset()}>New conversation</button>
      </div>

      <div className="thread" aria-live="polite">
        {chat.messages.length === 0 && !working && (
          <p className="empty">Ask about an order such as A1001, or about returns, delivery and warranty.</p>
        )}
        {chat.messages.map((m, i) =>
          m.role === "action"
            ? m.activity && <ActionCard key={m.activity.id} row={m.activity} />
            : <Bubble key={i} role={m.role} name={m.role === "user" ? "You" : agent}>{m.text ?? ""}</Bubble>,
        )}
        {showSending && <Bubble role="user" name="You">{sending}</Bubble>}
        {working && <p className="typing">{agent} is working…</p>}
        <div ref={end} />
      </div>

      {error && <ErrorNote>{error}</ErrorNote>}
      {chat.waiting && !working && (
        <p className="waiting-note">
          {supervisor} needs to approve or decline a request before the chat continues.{" "}
          <Link to="/approvals">Open approvals</Link>
        </p>
      )}
      <form className="composer" onSubmit={(e) => void submit(e)}>
        <input
          aria-label="Your message"
          placeholder={chat.waiting ? `Waiting for ${supervisor}` : "Write a message"}
          value={text}
          disabled={chat.waiting}
          onChange={(e) => setText(e.target.value)}
        />
        <button className="button primary" disabled={working || chat.waiting || !text.trim()}>Send</button>
      </form>
    </div>
  );
}

function Bubble({ role, name, children }: { role: string; name: string; children: string }) {
  if (role === "system") return <p className="system-note">{children}</p>;
  return (
    <div className={`bubble ${role}`}>
      <span className="who">{name}</span>
      <div>{role === "assistant" ? formatted(children) : children}</div>
    </div>
  );
}

/** Bold text only; everything else is shown exactly as written. */
function formatted(text: string): ReactNode {
  return text
    .split(/\*\*(.+?)\*\*/g)
    .map((part, i) => (i % 2 ? <strong key={i}>{part}</strong> : <Fragment key={i}>{part}</Fragment>));
}
