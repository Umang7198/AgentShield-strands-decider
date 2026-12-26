import { useCallback, useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { get } from "./api";
import { ErrorNote } from "./components/ui";
import { ActivityPage } from "./pages/ActivityPage";
import { ApprovalsPage } from "./pages/ApprovalsPage";
import { ChatPage } from "./pages/ChatPage";
import { KnowledgePage } from "./pages/KnowledgePage";
import { OrdersPage } from "./pages/OrdersPage";
import type { Chat } from "./types";

const PAGES = [
  { to: "/chat", label: "Chat" },
  { to: "/approvals", label: "Approvals" },
  { to: "/activity", label: "Activity" },
  { to: "/orders", label: "Orders" },
  { to: "/knowledge", label: "Knowledge" },
];

export function App() {
  const [chat, setChat] = useState<Chat | null>(null);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      setChat(await get<Chat>("/chat"));
      setError("");
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), 1500);
    return () => clearInterval(timer);
  }, [refresh]);

  return (
    <div className="app">
      <aside>
        <div className="brand"><b>AgentShield</b><span>{chat?.shop.store ?? " "}</span></div>
        <nav>
          {PAGES.map((p) => (
            <NavLink key={p.to} to={p.to}>
              {p.label}
              {p.to === "/approvals" && !!chat?.pending_approvals && (
                <span className="pill" aria-label={`${chat.pending_approvals} pending`}>{chat.pending_approvals}</span>
              )}
            </NavLink>
          ))}
        </nav>
        {chat && <p className="today">Demo date<br />{chat.shop.today}</p>}
      </aside>
      <main>
        {chat?.fake_decider && (
          <p className="banner"><b>The Decider is off.</b> Evidence checks always pass. Only fixed rules and risk levels protect the tools.</p>
        )}
        {error && <ErrorNote>{error}</ErrorNote>}
        {chat && (
          <Routes>
            <Route path="/chat" element={<ChatPage chat={chat} setChat={setChat} />} />
            <Route path="/approvals" element={<ApprovalsPage onChange={() => void refresh()} />} />
            <Route path="/activity" element={<ActivityPage />} />
            <Route path="/orders" element={<OrdersPage />} />
            <Route path="/knowledge" element={<KnowledgePage />} />
            <Route path="*" element={<Navigate to="/chat" replace />} />
          </Routes>
        )}
      </main>
    </div>
  );
}
