import { UserRound } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { createSession, fetchAnswer, fetchScript, logToServer } from "./api/client";
import { AdminPanel } from "./components/AdminPanel";
import { ClosingScreen } from "./components/ClosingScreen";
import { Landing } from "./components/Landing";
import { SceneJumpList } from "./components/SceneJumpList";
import { Stage } from "./components/Stage";
import { config } from "./config";
import { SceneEngine } from "./engine/SceneEngine";
import { createProvider } from "./providers";
import type { AvatarProvider } from "./providers/AvatarProvider";
import { DryRunProvider } from "./providers/DryRunProvider";
import type { ChatMessage, Scene, Status } from "./types";
import { speakText } from "./utils/speech";

const now = () => new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
let msgId = 0;

export default function App() {
  const [scenes, setScenes] = useState<Scene[]>([]);
  const [scriptError, setScriptError] = useState<string | null>(null);
  const [started, setStarted] = useState(false);
  const [showTextInput, setShowTextInput] = useState(false);
  const [textOnlyMode, setTextOnlyMode] = useState(false);
  const textOnlyModeRef = useRef(textOnlyMode);

  useEffect(() => {
    textOnlyModeRef.current = textOnlyMode;
    if (textOnlyMode) {
      providerRef.current?.setMicMuted?.(true);
      setMicMuted(true);
    }
  }, [textOnlyMode]);

  const [status, setStatus] = useState<Status>("idle");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [playedOrder, setPlayedOrder] = useState<number[]>([]);
  const [personaName, setPersonaName] = useState("Sterling");
  const [closing, setClosing] = useState(false);
  const [hasVideo, setHasVideo] = useState(false);
  const [dryMode, setDryMode] = useState(false);
  const [canReconnect, setCanReconnect] = useState(false);
  const [micMuted, setMicMuted] = useState(false);
  const [outputMuted, setOutputMuted] = useState(false);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const providerRef = useRef<AvatarProvider | null>(null);
  const engineRef = useRef<SceneEngine | null>(null);

  const addMessage = useCallback((role: ChatMessage["role"], text: string, card?: ChatMessage["card"]) => {
    setMessages((prev) => [...prev, { id: ++msgId, role, text, time: now(), card }]);
  }, []);

  const handleSendText = useCallback(async (text: string) => {
    if (!text.trim()) return;
    addMessage("you", text);

    // Add initial thinking message and capture its ID
    let thinkingId = 0;
    setMessages((prev) => {
      thinkingId = ++msgId;
      return [...prev, { id: thinkingId, role: "system", text: "🔍 Researching...", time: now() }];
    });

    // Simulate status updates
    const statusUpdates = ["🔍 Researching...", "✏️ Writing response...", "📝 Finalizing..."];
    let statusIndex = 0;
    const statusInterval = setInterval(() => {
      statusIndex = (statusIndex + 1) % statusUpdates.length;
      setMessages((prev) =>
        prev.map((m) => (m.id === thinkingId ? { ...m, text: statusUpdates[statusIndex] } : m))
      );
    }, 2000);

    try {
      const result = await fetchAnswer(text);
      clearInterval(statusInterval);
      const scene = result.scene;

      // Type out the answer slowly
      let displayText = "";
      setMessages((prev) => {
        return prev.map((m) =>
          m.id === thinkingId
            ? {
                id: m.id,
                role: "assistant",
                text: "",
                time: now(),
                card: scene.card,
              }
            : m
        );
      });

      // Typing effect
      for (let i = 0; i < scene.answer.length; i++) {
        displayText += scene.answer[i];
        await new Promise((resolve) => setTimeout(resolve, 15)); // 15ms per character
        setMessages((prev) =>
          prev.map((m) => (m.id === thinkingId ? { ...m, text: displayText } : m))
        );
      }

      if (scene && !textOnlyMode) {
        providerRef.current?.speak?.(scene.answer).catch(() => { });
      }
    } catch (e) {
      clearInterval(statusInterval);
      const errorMsg = e instanceof Error ? e.message : String(e);
      const userMessage = errorMsg.includes("404")
        ? "I couldn't find a matching topic for your question. Try asking about consultant fees, retirement planning, capital gains, or estimated taxes."
        : `Error: ${errorMsg}`;

      // Replace thinking message with error message
      setMessages((prev) => {
        return prev.map((m) =>
          m.id === thinkingId ? { id: m.id, role: "system", text: userMessage, time: now() } : m
        );
      });
    }
  }, [textOnlyMode]);

  const toggleTextInput = useCallback(() => setShowTextInput((prev) => !prev), []);
  const toggleTextOnlyMode = useCallback(() => {
    setTextOnlyMode((prev) => {
      const next = !prev;
      if (next) {
        providerRef.current?.setMicMuted?.(true);
        setMicMuted(true);
      }
      return next;
    });
  }, []);

  useEffect(() => {
    fetchScript()
      .then(setScenes)
      .catch((e) => {
        logToServer("script fetch failed:", e);
        setScriptError("Couldn't load the demo script from the backend.");
      });
    const onError = (e: ErrorEvent) => logToServer("window.error:", e.message, `${e.filename}:${e.lineno}`);
    const onRejection = (e: PromiseRejectionEvent) => logToServer("unhandledrejection:", e.reason);
    window.addEventListener("error", onError);
    window.addEventListener("unhandledrejection", onRejection);
    return () => {
      window.removeEventListener("error", onError);
      window.removeEventListener("unhandledrejection", onRejection);
    };
  }, []);

  const buildEngine = useCallback(
    (provider: AvatarProvider, sceneList: Scene[]) => {
      const engine = new SceneEngine(
        sceneList,
        provider,
        {
          onStatus: setStatus,
          onCaption: () => { }, // conversation panel shows the text; no subtitle overlay
          onBubble: (question) => {
            addMessage("you", question);
            // autoplay: a second (browser) voice asks the question aloud; avatar voice answers
            if (config.autoplay) return speakText(question);
          },
          onScenePlayed: (i) => {
            setPlayedOrder((prev) => [...prev, i]);
            addMessage("assistant", sceneList[i].answer, sceneList[i].card);
          },
          onFallback: (text) => addMessage("assistant", text),
          onClosing: () => {
            setClosing(true);
            provider.disconnect(); // stop billing avatar minutes
          },
        },
        config.showClosing,
      );
      engineRef.current = engine;
      providerRef.current = provider;
      provider.on("userSpeech", (transcript) => {
        if (config.autoplay) return; // autoplay drives the script; mic input is ignored
        addMessage("you", transcript);
        engine.routeTranscript(transcript, textOnlyModeRef.current);
      });
      provider.on("disconnected", () => {
        setStatus("idle");
        setCanReconnect(true);
      });
      return engine;
    },
    [addMessage],
  );

  const connect = useCallback(
    async (sceneList: Scene[]) => {
      setStatus("connecting");
      let provider: AvatarProvider;
      try {
        const session = config.forcedProvider ? { provider: config.forcedProvider } : await createSession();
        if (typeof session.personaName === "string") setPersonaName(session.personaName);
        provider = createProvider(session.provider);
        const engine = buildEngine(provider, sceneList);
        await provider.connect(videoRef.current!, session.sessionToken ? session : undefined);
        setHasVideo(provider.capabilities.video);
        setDryMode(!provider.capabilities.video);
        setStatus("listening");
        return engine;
      } catch (e) {
        logToServer("avatar connection failed:", e);
        addMessage("system", `Avatar unavailable (${e instanceof Error ? e.message : e}) — continuing without it.`);
        provider = new DryRunProvider();
        const engine = buildEngine(provider, sceneList);
        setHasVideo(false);
        setDryMode(true);
        setStatus("listening");
        return engine;
      }
    },
    [buildEngine, addMessage],
  );

  const start = useCallback(async () => {
    // When text-only mode is active we don't need the full script or engine.
    if (textOnlyMode) {
      setStarted(true);
      setCanReconnect(false);
      setMicMuted(false);
      setOutputMuted(false);
      // No engine needed; just allow text queries to fetch answers.
      return;
    }

    // Normal mode: load script if not already loaded and start engine.
    let sceneList = scenes;
    if (sceneList.length === 0) {
      try {
        sceneList = await fetchScript();
        setScenes(sceneList);
        setScriptError(null);
      } catch (e) {
        logToServer("script retry failed:", e);
        setScriptError("Couldn't load the demo script — is the backend running? Click Start to retry.");
        return;
      }
    }
    setStarted(true);
    setCanReconnect(false);
    setMicMuted(false);
    setOutputMuted(false);
    engineRef.current = await connect(sceneList);
  }, [connect, scenes, textOnlyMode]);

const toggleMic = useCallback(() => {
  setMicMuted((prev) => {
    providerRef.current?.setMicMuted?.(!prev);
    return !prev;
  });
}, []);

const toggleOutput = useCallback(() => {
  setOutputMuted((prev) => {
    providerRef.current?.setOutputMuted?.(!prev);
    return !prev;
  });
}, []);

useEffect(() => {
  if (!started) return;
  const onKey = (e: KeyboardEvent) => {
    const engine = engineRef.current;
    if (!engine) return;
    if (e.key >= "1" && e.key <= "6") void engine.playScene(Number(e.key) - 1, textOnlyModeRef.current);
    if (e.key === " ") {
      e.preventDefault();
      void engine.playScene(engine.nextUnplayed(), textOnlyModeRef.current);
    }
  };
  document.addEventListener("keydown", onKey);
  return () => document.removeEventListener("keydown", onKey);
}, [started]);

// ?auto=N smoke-test hook
const autoFired = useRef(false);
useEffect(() => {
  if (config.auto === null || autoFired.current || scenes.length === 0) return;
  autoFired.current = true;
  void start().then(() => {
    if (!config.autoplay) setTimeout(() => void engineRef.current?.playScene((Number(config.auto) || 1) - 1), 600);
  });
}, [scenes, start]);

// recording-safe: nothing on the landing screen may reveal autoplay/scripted modes
const landingNote = config.forcedProvider === "dry" ? "Dry run — avatar disconnected, no free minutes used." : "";

return (
  <>
    <header id="topbar">
      <div className="brand">
        FinCo <span className="brand-ai">AI</span>
        <span className="brand-sub">Financial Advisor Copilot</span>
      </div>
      <div className="topbar-right">
        {canReconnect && (
          <button className="ghost-btn" title="Restart the avatar session" onClick={() => void start()}>
            ⟳ Reconnect
          </button>
        )}
        <span className="advisor-chip">
          <UserRound className="icon" size={14} />
          Advisor
        </span>
      </div>
    </header>

    {config.admin && <AdminPanel />}

    {!config.admin && started && (
      <Stage
        videoRef={videoRef}
        showVideo={hasVideo}
        connecting={status === "connecting"}
        dryMode={dryMode}
        status={status}
        personaName={personaName}
        messages={messages}
        micMuted={micMuted}
        outputMuted={outputMuted}
        canListen={!dryMode}
        onToggleMic={toggleMic}
        onToggleOutput={toggleOutput}
        showTextInput={showTextInput}
        onToggleTextInput={toggleTextInput}
        onSendText={handleSendText}
        textOnlyMode={textOnlyMode}
        onToggleTextOnlyMode={toggleTextOnlyMode}
      />
    )}

    {!config.admin && !started && <Landing note={landingNote} error={scriptError} onStart={() => void start()} />}
    {closing && <ClosingScreen />}
    {config.debug && started && (
      <SceneJumpList scenes={scenes} playedOrder={playedOrder} onJump={(i) => void engineRef.current?.playScene(i, textOnlyModeRef.current)} />
    )}
  </>
);
}
