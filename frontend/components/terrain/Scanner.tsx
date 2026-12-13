"use client";
import { useEffect, useRef, useState } from "react";

/** Lecture du code-barres d'un kit par la caméra (BarcodeDetector) ; saisie manuelle si le téléphone ne le permet pas. */
export function Scanner({ onCode, onClose }: { onCode: (code: string) => void; onClose: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [supported, setSupported] = useState<boolean | null>(null);
  const [manual, setManual] = useState("");
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let stream: MediaStream | null = null;
    let stop = false;
    const Detector = (globalThis as any).BarcodeDetector;
    if (!Detector || !navigator.mediaDevices?.getUserMedia) {
      setSupported(false);
      return;
    }
    setSupported(true);
    (async () => {
      try {
        const detector = new Detector({ formats: ["code_128", "ean_13", "qr_code", "data_matrix", "code_39"] });
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
        if (!video.current) return;
        video.current.srcObject = stream;
        await video.current.play();
        while (!stop) {
          const codes = await detector.detect(video.current).catch(() => []);
          if (codes.length) {
            navigator.vibrate?.(80);
            onCode(String(codes[0].rawValue).trim());
            return;
          }
          await new Promise((r) => setTimeout(r, 250));
        }
      } catch {
        setErr("Caméra indisponible : saisissez le code imprimé sous le code-barres.");
        setSupported(false);
      }
    })();
    return () => {
      stop = true;
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [onCode]);

  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-black/90 p-4">
      <div className="flex items-center justify-between">
        <span className="kicker">Scanner le kit</span>
        <button className="btn-ghost px-3 py-1.5" onClick={onClose}>Fermer</button>
      </div>
      {supported && (
        <div className="relative mx-auto mt-6 aspect-[3/4] w-full max-w-sm overflow-hidden rounded-3xl border border-neon/40 shadow-glow">
          <video ref={video} className="h-full w-full object-cover" playsInline muted />
          <div className="pointer-events-none absolute inset-x-8 top-1/2 h-0.5 -translate-y-1/2 bg-neon shadow-glow animate-pulse" />
        </div>
      )}
      <div className="mx-auto mt-6 w-full max-w-sm space-y-2">
        {err && <div className="text-sm text-amber-200">{err}</div>}
        {supported === false && !err && <div className="text-sm text-ink-400">La lecture par caméra n'est pas disponible sur ce navigateur : saisissez le code.</div>}
        <input aria-label="Code du kit" className="input text-lg" inputMode="text" autoCapitalize="characters" placeholder="Code du kit, ex. KIT-W-0001"
          value={manual} onChange={(e) => setManual(e.target.value)} />
        <button className="btn w-full py-3" disabled={!manual.trim()} onClick={() => onCode(manual.trim())}>Valider le code</button>
      </div>
    </div>
  );
}
