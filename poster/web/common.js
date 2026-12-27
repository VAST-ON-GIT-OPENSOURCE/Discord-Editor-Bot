const SESSION = document.querySelector('meta[name="poster-session"]').content;
const NOT_CONNECTED = 409;

export const $ = (id) => document.getElementById(id);

export async function api(path, body) {
  let response;
  try {
    response = await fetch(path, {
      method: body ? "POST" : "GET",
      headers: { "X-Poster-Session": SESSION, "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("The tool does not answer. Is its window still open?");
  }
  const data = await response.json().catch(() => ({}));
  if (response.status === NOT_CONNECTED) document.dispatchEvent(new Event("poster:disconnected"));
  if (!response.ok) throw new Error(data.error || `Error ${response.status}`);
  return data;
}

export function showStatus(id, kind, text) {
  $(id).className = `status ${kind}`;
  $(id).textContent = text;
}
