import { $, api } from "./common.js";
import { bindEditor, openEditor } from "./editor.js";
import { bindSetup, openSetup } from "./setup.js";

/** The one place that decides what is visible: the editor only exists for a confirmed connection. */
function show(connection) {
  const connected = connection.stage === "connected";
  $("setup").hidden = connected;
  $("editor").hidden = !connected;
  $("disconnect").hidden = connection.stage === "disconnected";
  $("link").className = connected ? "ok" : "";
  $("link").textContent = connected
    ? `Connected: ${[connection.name, connection.server].filter(Boolean).join(" · ")}` : "Not connected";
  if (connected) openEditor(connection);
  else openSetup(connection);
}

bindSetup(show);
bindEditor();
$("disconnect").addEventListener("click", async () => show(await api("/api/disconnect", {})));
document.addEventListener("poster:disconnected", () => show({ stage: "disconnected" }));
api("/api/state").then(show, (err) => {
  show({ stage: "disconnected" });
  $("setup-status").textContent = err.message;
});
