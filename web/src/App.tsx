import { useEffect, useState } from "react";
import { getHealth } from "./api";

type ApiState = "checking" | "up" | "down";

export function App() {
  const [api, setApi] = useState<ApiState>("checking");

  useEffect(() => {
    getHealth()
      .then(() => setApi("up"))
      .catch(() => setApi("down"));
  }, []);

  return (
    <main style={{ maxWidth: 720, margin: "40px auto", padding: "0 16px", fontFamily: "system-ui" }}>
      <p role="note" style={{ background: "#fbf0dc", padding: "8px 12px", borderRadius: 6 }}>
        Research prototype for a master thesis — not a finished product. Images are processed in
        memory and never stored.
      </p>
      <h1>Privacy Post-Check</h1>
      <p>
        API status: <strong data-testid="api-status">{api}</strong>
      </p>
    </main>
  );
}
