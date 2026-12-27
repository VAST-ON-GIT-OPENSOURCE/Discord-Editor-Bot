import { $, api, showStatus } from "./common.js";

const LABELS = { bot: "Bot token", webhook: "Webhook URL" };

export function bindSetup(show) {
  const method = () => document.querySelector('input[name="method"]:checked').value;
  document.querySelectorAll('input[name="method"]').forEach((radio) => radio.addEventListener("change", () => {
    $("secret-label").textContent = LABELS[method()];
    $("secret").value = "";
    $("help-bot").hidden = method() !== "bot";
    $("help-webhook").hidden = method() !== "webhook";
    showStatus("setup-status", "", "");
  }));
  $("connect-form").addEventListener("submit", (event) => {
    event.preventDefault();
    const secret = $("secret").value;
    $("secret").value = "";
    run("setup-status", $("connect"), "Checking with Discord …", async () => show(await api("/api/connect", { method: method(), secret })));
  });
  $("server-form").addEventListener("submit", (event) => {
    event.preventDefault();
    run("server-status", event.submitter, "Opening the server …", async () => show(await api("/api/server", { id: $("server").value })));
  });
  $("recheck").addEventListener("click", () => {
    run("server-status", $("recheck"), "Checking …", async () => show(await api("/api/state")));
  });
}

export function openSetup(connection) {
  const choosing = connection.stage === "choose-server";
  $("connect-form").hidden = choosing;
  $("server-form").hidden = !choosing;
  if (!choosing) return;
  const { servers } = connection;
  $("server-title").textContent = `Logged in as ${connection.name}`;
  $("server-pick").hidden = !servers.length;
  $("server-invite").hidden = servers.length > 0;
  $("server").replaceChildren(...servers.map((server) => new Option(server.name, server.id)));
  $("invite").href = connection.invite;
}

async function run(statusId, button, text, action) {
  button.disabled = true;
  showStatus(statusId, "busy", text);
  try {
    await action();
    showStatus(statusId, "", "");
  } catch (err) {
    showStatus(statusId, "bad", err.message);
  } finally {
    button.disabled = false;
  }
}
