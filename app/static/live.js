// The only script. It does three small jobs:
// 1. [data-live] boxes: fetch their HTML again every few seconds. The server already escaped it.
// 2. [data-send] forms: send without leaving the page, then refresh the boxes.
// 3. [data-auto-submit] forms: submit when a filter changes.

const boxes = [...document.querySelectorAll("[data-live]")];

async function refresh(box) {
  if (box.busy) return;            // the last request is still running
  box.busy = true;
  try {
    const response = await fetch(box.dataset.live);
    if (response.status === 401) location.href = "/console/login";  // logged out
    if (!response.ok) return;
    const html = await response.text();
    if (html === box.lastHtml) return;  // nothing new: keep the scroll position and open tooltips
    const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 120;
    const first = box.lastHtml === undefined;
    box.lastHtml = html;
    box.innerHTML = html;
    if ("stickToBottom" in box.dataset && (nearBottom || first)) box.scrollTop = box.scrollHeight;
  } catch {
    // No network right now. The next round tries again.
  } finally {
    box.busy = false;
  }
}

for (const box of boxes) {
  refresh(box);
  setInterval(() => { if (!document.hidden) refresh(box); }, box.dataset.seconds * 1000);
}

// Listen on the document, because the forms inside live boxes are replaced again and again.
document.addEventListener("submit", async (event) => {
  const form = event.target;
  if (!form.matches("[data-send]")) return;
  event.preventDefault();
  const button = form.querySelector("button");
  const input = form.querySelector("input");
  const note = document.querySelector(".form-message");
  const body = new FormData(form);
  button.disabled = true;
  if (input) input.value = "";
  note.textContent = "Sending…";
  setTimeout(() => boxes.forEach(refresh), 400);  // shows the message while the answer is on its way
  try {
    const response = await fetch(form.action, { method: "POST", body });
    const answer = await response.json();
    const failed = typeof answer.detail === "string" ? answer.detail : "Could not send. Please try again.";
    note.textContent = response.ok ? answer.message : failed;
    if (!response.ok && input && !input.value) input.value = body.get("text");  // give the text back
  } catch {
    note.textContent = "No connection. Check the chat before you send again.";
    if (input && !input.value) input.value = body.get("text");
  }
  button.disabled = false;
  if (input) input.focus();
  boxes.forEach(refresh);
});

for (const form of document.querySelectorAll("[data-auto-submit]")) {
  form.addEventListener("change", () => form.submit());
}
