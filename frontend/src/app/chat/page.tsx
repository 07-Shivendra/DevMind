"use client";

import { useState, useRef, useEffect } from "react";
import { Send } from "lucide-react";
import { streamChat } from "@/lib/api";
import { AppNav } from "@/components/app-nav";
import { useRequireAuth } from "@/hooks/use-require-auth";

interface Message {
  role: "user" | "assistant";
  content: string;
}

const SUGGESTIONS = [
  "Why is Redis used here instead of PostgreSQL?",
  "What happens if I remove this service?",
  "Who introduced this logic, and why?",
];

export default function ChatPage() {
  const authChecked = useRequireAuth();
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function handleSend(question: string) {
    if (!question.trim() || isStreaming) return;

    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setInput("");
    setIsStreaming(true);
    setMessages((prev) => [...prev, { role: "assistant", content: "" }]);

    try {
      for await (const chunk of streamChat(question, null, null)) {
        setMessages((prev) => {
          const next = [...prev];
          next[next.length - 1] = {
            role: "assistant",
            content: next[next.length - 1].content + chunk,
          };
          return next;
        });
      }
    } catch (err) {
      setMessages((prev) => {
        const next = [...prev];
        next[next.length - 1] = {
          role: "assistant",
          content:
            "Couldn't reach DevMind's backend. Check that the API is running and you're signed in.",
        };
        return next;
      });
    } finally {
      setIsStreaming(false);
    }
  }

  if (!authChecked) return null;

  return (
    <main className="flex min-h-screen flex-col bg-ink-950">
      <AppNav />

      <div className="mx-auto flex w-full max-w-3xl flex-1 flex-col px-6 py-8">
        {messages.length === 0 && (
          <div className="mb-8">
            <p className="mb-4 text-sm text-ash-500">Try asking:</p>
            <div className="flex flex-col gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => handleSend(s)}
                  className="rounded-lg border border-ink-700 px-4 py-3 text-left font-mono text-sm text-ash-300 transition hover:border-trace hover:text-ash-100"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        <div className="flex-1 space-y-4">
          {messages.map((m, i) => (
            <div
              key={i}
              className={`rounded-xl px-4 py-3 ${
                m.role === "user"
                  ? "ml-auto max-w-[80%] bg-ink-800 text-ash-100"
                  : "max-w-[85%] border border-ink-700 bg-ink-900/60 text-ash-300"
              }`}
            >
              {m.content || (isStreaming && i === messages.length - 1 ? (
                <span className="inline-flex gap-1">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-trace" />
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-trace [animation-delay:150ms]" />
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-trace [animation-delay:300ms]" />
                </span>
              ) : null)}
            </div>
          ))}
          <div ref={bottomRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend(input);
          }}
          className="mt-6 flex items-center gap-2 rounded-xl border border-ink-700 bg-ink-900 px-3 py-2"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask why this code exists..."
            className="flex-1 bg-transparent py-2 text-ash-100 placeholder:text-ash-700 focus:outline-none"
            disabled={isStreaming}
          />
          <button
            type="submit"
            disabled={isStreaming || !input.trim()}
            className="rounded-lg bg-trace p-2 text-ink-950 transition hover:bg-trace-bright disabled:opacity-40"
          >
            <Send size={16} />
          </button>
        </form>
      </div>
    </main>
  );
}
