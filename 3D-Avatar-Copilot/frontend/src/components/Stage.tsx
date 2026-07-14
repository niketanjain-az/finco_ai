import { Mic, MicOff, UserRoundSearch, Volume2, VolumeX, Keyboard } from "lucide-react";
import type { RefObject } from "react";

import type { ChatMessage, Status } from "../types";
import { ConversationPanel } from "./ConversationPanel";
import { LiveWaveform } from "./LiveWaveform";

interface StageProps {
  videoRef: RefObject<HTMLVideoElement | null>;
  showVideo: boolean;
  connecting: boolean;
  dryMode: boolean;
  status: Status;
  personaName: string;
  messages: ChatMessage[];
  micMuted: boolean;
  outputMuted: boolean;
  canListen: boolean;
  onToggleMic: () => void;
  onToggleOutput: () => void;
  showTextInput: boolean;
  onToggleTextInput: () => void;
  onSendText: (text: string) => void;
  textOnlyMode: boolean;
  onToggleTextOnlyMode: () => void;
}

function statusLabel(status: Status, personaName: string, micMuted: boolean, textOnlyMode: boolean): string {
  if (textOnlyMode) {
    return "Text interaction mode";
  }
  switch (status) {
    case "connecting":
      return "Connecting…";
    case "listening":
      return micMuted ? "Microphone muted" : "Listening…";
    case "thinking":
      return "Searching knowledge base…";
    case "speaking":
      return `${personaName} is speaking`;
    default:
      return "Idle";
  }
}

export function Stage({
  videoRef,
  showVideo,
  connecting,
  dryMode,
  status,
  personaName,
  messages,
  micMuted,
  outputMuted,
  canListen,
  onToggleMic,
  onToggleOutput,
  showTextInput,
  onToggleTextInput,
  onSendText,
  textOnlyMode,
  onToggleTextOnlyMode,
}: StageProps) {
  return (
    <main id="stage">
      {!textOnlyMode && <section id="avatar-pane">
        <video id="avatar-video" ref={videoRef} autoPlay playsInline />
        {!showVideo && (
          <div id="dry-placeholder">
            <div className={connecting ? "dry-face pulse" : "dry-face"}>
              <UserRoundSearch className="icon" size={110} strokeWidth={1.2} />
            </div>
            {connecting ? (
              <div className="connecting-label">Connecting your copilot…</div>
            ) : dryMode ? (
              <div className="dry-label">DRY RUN — avatar not connected</div>
            ) : null}
          </div>
        )}

        {/* speaking overlay: status + waveform, lower third of the avatar */}
        <div id="speak-overlay" data-state={status}>
          <span className="speak-label">{statusLabel(status, personaName, micMuted, textOnlyMode)}</span>
          <LiveWaveform videoRef={videoRef} live={showVideo} />
        </div>

        <div id="call-controls">
          <button
            className={micMuted ? "control-btn off" : "control-btn"}
            title={textOnlyMode ? "Microphone paused in text mode" : (canListen ? (micMuted ? "Unmute microphone" : "Mute microphone") : "Microphone unavailable")}
            disabled={!canListen || textOnlyMode}
            onClick={onToggleMic}
          >
            {micMuted ? <MicOff size={22} /> : <Mic size={22} />}
          </button>

          <button
            className={outputMuted ? "control-btn off" : "control-btn"}
            title={outputMuted ? "Unmute voice" : "Mute voice"}
            onClick={onToggleOutput}
          >
            {outputMuted ? <VolumeX size={22} /> : <Volume2 size={22} />}
          </button>

          <button
            className={showTextInput ? "control-btn" : "control-btn off"}
            title={showTextInput ? "Hide keyboard input" : "Show keyboard input"}
            onClick={onToggleTextInput}
          >
            <Keyboard size={22} />
          </button>
        </div>
      </section>}

      <ConversationPanel
        messages={messages}
        personaName={personaName}
        status={status}
        showTextInput={showTextInput}
        onToggleTextInput={onToggleTextInput}
        onSendText={onSendText}
        textOnlyMode={textOnlyMode}
        onToggleTextOnlyMode={onToggleTextOnlyMode}
      />
    </main>
  );
}
