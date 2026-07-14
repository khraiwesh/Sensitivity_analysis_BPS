import { useEffect, useRef, useState } from "react";

const CHAT_API_BASE = import.meta.env.VITE_CHAT_API_BASE_URL;

// full pool of starter questions, a random 3 are shown at a time so the
// same "calibrate first" question is not always first
const QUESTION_POOL = [
  "Give me real-life examples for the parameters.",
  "Which parameters need human judgment vs. automation?",
  "How confident are these rankings?",
  "What is the difference between the total-order and first-order charts?",
  "Give me a step-by-step calibration plan.",
  "Which parameters interact with each other?",
];

const SUGGESTIONS_DELAY_MS = 10000;

// shuffle the pool and take the first n questions
function pickRandomQuestions(pool, n) {
  const shuffled = [...pool].sort(() => Math.random() - 0.5);
  return shuffled.slice(0, n);
}

// Floating button + chat panel for the Sensitivity Analysis tab.
// Talks directly to the chat_service backend (see chat_service/main.py).
// Parent only renders this once saResults exists, so the button never
// shows up before there is anything to explain.
export default function ChatWidget({ saResults }) {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [greeted, setGreeted] = useState(false);
  const [suggestions, setSuggestions] = useState([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const scrollRef = useRef(null);
  const suggestionsTimerRef = useRef(null);

  // load the opening summary the first time the panel is opened
  useEffect(() => {
    if (isOpen && !greeted) {
      fetchGreeting();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  // keep the view scrolled down so the latest message is always visible
  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages, loading]);

  // stop any pending suggestions timer when the widget unmounts
  useEffect(() => {
    return () => clearTimeout(suggestionsTimerRef.current);
  }, []);

  // wait a bit after a reply before showing new suggestions, so they
  // don't fight with the user for attention right as the answer lands
  const scheduleSuggestions = () => {
    clearTimeout(suggestionsTimerRef.current);
    suggestionsTimerRef.current = setTimeout(() => {
      setSuggestions(pickRandomQuestions(QUESTION_POOL, 3));
      setShowSuggestions(true);
    }, SUGGESTIONS_DELAY_MS);
  };

  // saResults is sent with every call so the model always has the full
  // SA context, not just the current question
  const callChat = async (chatMessages) => {
    const resp = await fetch(`${CHAT_API_BASE}/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sa_results: saResults, messages: chatMessages }),
    });
    const data = await resp.json().catch(() => null);
    if (!resp.ok) {
      throw new Error(data?.detail || "Chat service error.");
    }
    return data.reply;
  };

  const fetchGreeting = async () => {
    setLoading(true);
    setError(null);
    try {
      const reply = await callChat([]);
      setMessages([{ role: "assistant", content: reply }]);
      setGreeted(true);
      // show suggestions right away the very first time
      setSuggestions(pickRandomQuestions(QUESTION_POOL, 3));
      setShowSuggestions(true);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  // show the user's message right away, then wait for the reply
  const sendMessage = async (text) => {
    const trimmed = text.trim();
    if (!trimmed || loading) return;

    const nextMessages = [...messages, { role: "user", content: trimmed }];
    setMessages(nextMessages);
    setInput("");
    setLoading(true);
    setError(null);
    // hide suggestions while waiting, a fresh random set comes back later
    setShowSuggestions(false);
    clearTimeout(suggestionsTimerRef.current);
    try {
      const reply = await callChat(nextMessages);
      setMessages((prev) => [...prev, { role: "assistant", content: reply }]);
      scheduleSuggestions();
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      {isOpen && (
        <div className="fixed bottom-24 right-6 z-50 w-[380px] h-[550px] rounded-2xl shadow-2xl border border-gray-200 bg-white flex flex-col overflow-hidden">
          {/* Header */}
          <div className="flex items-center justify-between px-4 py-3 bg-indigo-600 text-white">
            <span className="font-semibold text-sm">SA Assistant</span>
            <button
              type="button"
              onClick={() => setIsOpen(false)}
              aria-label="Close chat"
              className="text-white/80 hover:text-white text-xl leading-none px-1"
            >
              &times;
            </button>
          </div>

          {/* Messages */}
          <div
            ref={scrollRef}
            className="flex-1 overflow-y-auto px-4 py-3 space-y-3 bg-gray-50"
          >
            {messages.map((m, i) => (
              <div
                key={i}
                className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
              >
                <div
                  className={`max-w-[85%] rounded-xl px-3 py-2 text-sm whitespace-pre-wrap ${
                    m.role === "user"
                      ? "bg-indigo-600 text-white"
                      : "bg-white border border-gray-200 text-gray-800"
                  }`}
                >
                  {m.content}
                </div>
              </div>
            ))}

            {loading && (
              <div className="flex justify-start">
                <div className="rounded-xl px-3 py-2 text-sm bg-white border border-gray-200">
                  <span className="inline-block w-2 h-2 bg-gray-400 rounded-full animate-bounce mr-1" />
                  <span
                    className="inline-block w-2 h-2 bg-gray-400 rounded-full animate-bounce mr-1"
                    style={{ animationDelay: "0.1s" }}
                  />
                  <span
                    className="inline-block w-2 h-2 bg-gray-400 rounded-full animate-bounce"
                    style={{ animationDelay: "0.2s" }}
                  />
                </div>
              </div>
            )}

            {error && (
              <div className="rounded-xl border border-red-200 bg-red-50 p-3 text-xs text-red-800">
                {error}
              </div>
            )}

            {!loading && !error && showSuggestions && (
              <div className="pt-1 space-y-2">
                <p className="text-xs font-medium text-gray-500">
                  You could also ask:
                </p>
                {suggestions.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => sendMessage(q)}
                    className="block w-full text-left text-xs bg-white border border-gray-200 hover:border-indigo-400 rounded-lg px-3 py-2 text-gray-700 transition"
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Input */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendMessage(input);
            }}
            className="flex items-center gap-2 border-t border-gray-200 p-3 bg-white"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask anything about the results..."
              disabled={loading}
              className="flex-1 rounded-xl border border-gray-300 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:bg-gray-100"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="bg-indigo-600 hover:bg-indigo-700 disabled:bg-gray-300 text-white rounded-xl px-3 py-2 text-sm font-medium transition"
            >
              Send
            </button>
          </form>
        </div>
      )}

      {/* Floating toggle button */}
      <button
        type="button"
        onClick={() => setIsOpen((open) => !open)}
        aria-label="Chat with SA Assistant"
        title="Chat with SA Assistant"
        className="fixed bottom-6 right-6 z-50 inline-flex items-center gap-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-full shadow-xl px-4 py-3 font-medium text-sm transition"
      >
        <span aria-hidden="true" className="text-lg leading-none">
          💬
        </span>
        Chat with SA Assistant
      </button>
    </>
  );
}
