import { Sparkles, Keyboard, KeyboardOff } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { config } from "../config";
import type { ChatMessage, Status } from "../types";
import { CardRenderer } from "./CardRenderer";
import { TypeText } from "./TypeText";
import { TextInput } from "./TextInput";

interface ConversationPanelProps {
  messages: ChatMessage[];
  personaName: string;
  status: Status;
  showTextInput: boolean;
  onToggleTextInput: () => void;
  onSendText: (text: string) => void;
  textOnlyMode: boolean;
  onToggleTextOnlyMode: () => void;
}

export function ConversationPanel({
  messages,
  personaName,
  status,
  showTextInput,
  onToggleTextInput,
  onSendText,
  textOnlyMode,
  onToggleTextOnlyMode,
}: ConversationPanelProps) {
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const [typedText, setTypedText] = useState("");

  const scrollToBottom = useCallback(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight });
  }, []);

  const lastCardId = [...messages].reverse().find((m) => m.card)?.id;
  const lastId = messages[messages.length - 1]?.id;
  // reply pending: the advisor has spoken and the answer hasn't arrived yet
  const waiting = messages[messages.length - 1]?.role === "you" && status !== "idle";

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, waiting]);

  const handleSubmit = () => {
    if (!typedText.trim()) return;
    onSendText(typedText);
    setTypedText("");
  };

  return (
    <aside id="conversation">
      <header className="conv-header" style={{ justifyContent: "space-between", display: "flex", alignItems: "center" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
          <Sparkles className="icon" size={16} />
          Conversation
        </div>
        <button
          className="ghost-btn"
          onClick={onToggleTextInput}
          title={showTextInput ? "Hide Text Input" : "Show Text Input"}
          style={{ display: "flex", alignItems: "center", gap: "6px", padding: "4px 10px", fontSize: "12px" }}
        >
          {showTextInput ? <KeyboardOff size={14} /> : <Keyboard size={14} />}
          {showTextInput ? "Hide Input" : "Type Question"}
        </button>
      </header>
      <div className="conv-scroll" ref={scrollRef}>
        {messages.map((m) => {
          if (m.role === "system") {
            return (
              <div className="msg-system" key={m.id}>
                {m.text}
              </div>
            );
          }
          const you = m.role === "you";
          return (
            <div className={you ? "msg msg-you" : "msg msg-assistant"} key={m.id}>
              <div className="msg-meta">
                <span className="msg-name">{you ? "You" : personaName}</span>
                <span className="msg-time">{m.time}</span>
              </div>
              <div className="msg-bubble">
                {m.id === lastId ? <TypeText text={m.text} onTick={scrollToBottom} /> : m.text}
              </div>
              {config.showCards && m.card && <CardRenderer card={m.card} active={m.id === lastCardId} />}
            </div>
          );
        })}
        {waiting && (
          <div className="msg msg-assistant">
            <div className="msg-meta">
              <span className="msg-name">{personaName}</span>
              {status === "thinking" && <span className="msg-time">searching knowledge base…</span>}
            </div>
            <div className="msg-bubble typing" aria-label={`${personaName} is preparing a reply`}>
              <i />
              <i />
              <i />
            </div>
          </div>
        )}
      </div>
      <div className={showTextInput ? "text-input-wrapper expanded" : "text-input-wrapper"}>
        <div className="text-mode-toggle-container">
          <span className="text-mode-toggle-label">Pause Voice Functions (Text Mode)</span>
          <label className="switch">
            <input
              type="checkbox"
              checked={textOnlyMode}
              onChange={onToggleTextOnlyMode}
            />
            <span className="slider round"></span>
          </label>
        </div>
        <TextInput
          value={typedText}
          onChange={setTypedText}
          onSubmit={handleSubmit}
          placeholder="Type your question..."
          disabled={status === "connecting"}
        />
      </div>
    </aside>
  );
}
