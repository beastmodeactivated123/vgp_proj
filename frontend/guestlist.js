// "Upload guests": replace this week's guest list with a CSV. The server
// checks the whole file first and loads it only if every row is valid; the
// note column is treated as data like any other note (R-PRIV-01, RT-INJ-01).

const uploadPanel = document.getElementById("upload-panel");
const uploadBody = document.getElementById("upload-body");
document.getElementById("upload-close").onclick = closeUpload;
uploadPanel.addEventListener("click", (e) => { if (e.target === uploadPanel) closeUpload(); });
document.getElementById("upload-guests-btn").onclick = openUpload;

async function openUpload() {
  uploadPanel.classList.remove("hidden");
  await renderUpload();
}

function closeUpload() { uploadPanel.classList.add("hidden"); }

async function renderUpload(message) {
  const hotelId = hotelSelect.value;
  const info = await (await fetch(`/api/hotels/${hotelId}/guest-list`)).json();
  const source = info.source === "upload"
    ? `<b>${info.count} guests</b> from your uploaded CSV`
    : `<b>${info.count} guests</b> from the sample booking export`;
  uploadBody.innerHTML = `
    <h2>Upload guest list</h2>
    <p>Load this week's bookings for <b>${esc(currentHotel().name || hotelId)}</b> from a CSV. It replaces the current list
      and clears the plan, so run the weekly plan again afterwards. A server restart goes back to the sample.</p>
    <div class="upload-source">Now using: ${source}</div>
    <label class="upload-drop" id="upload-drop">
      <input type="file" id="upload-file" accept=".csv,text/csv">
      <b id="upload-pick">Choose a CSV file</b> <span id="upload-hint">or drop it here</span>
    </label>
    <div class="upload-actions">
      <button class="btn-primary" id="upload-send" disabled>Upload</button>
      <a class="btn-ghost" href="/api/hotels/${hotelId}/guest-list.csv" download>Download current list as CSV</a>
      ${info.source === "upload" ? `<button class="btn-ghost" id="upload-reset">Go back to the sample</button>` : ""}
    </div>
    <div id="upload-msg" class="upload-msg">${message || ""}</div>`;
  const input = document.getElementById("upload-file");
  const drop = document.getElementById("upload-drop");
  const send = document.getElementById("upload-send");
  let chosen = null;
  const choose = (file) => {
    if (!file) return;
    chosen = file;
    document.getElementById("upload-pick").textContent = file.name;
    document.getElementById("upload-hint").textContent = "· click to choose a different file";
    document.getElementById("upload-msg").className = "upload-msg";
    document.getElementById("upload-msg").textContent = "";
    send.disabled = false;
  };
  input.onchange = () => choose(input.files[0]);
  send.onclick = async () => {
    send.disabled = true;
    const ok = await sendGuestCsv(chosen);
    if (!ok) send.disabled = false;
  };
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("drag"); };
  drop.ondragleave = () => drop.classList.remove("drag");
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("drag"); choose(e.dataTransfer.files[0]); };
  const reset = document.getElementById("upload-reset");
  if (reset) reset.onclick = async () => {
    await fetch(`/api/hotels/${hotelId}/guest-list`, { method: "DELETE" });
    await afterGuestListChange(hotelId, `<div class="ok">Back to the sample guest list.</div>`);
  };
}

async function sendGuestCsv(file) {
  const hotelId = hotelSelect.value;
  const msg = document.getElementById("upload-msg");
  if (file.size > 2_000_000) { msg.className = "upload-msg err"; msg.textContent = "The file is over 2 MB."; return false; }
  msg.className = "upload-msg"; msg.textContent = `Checking ${file.name}…`;
  const resp = await fetch(`/api/hotels/${hotelId}/guest-list`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ csv: await file.text() }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    const parts = String(data.detail || "Upload failed.").split(" | ");
    const [head, ...rows] = parts[0].includes("Fix these rows: ") ? [parts[0].split("Fix these rows: ")[0] + "Fix these rows:", parts[0].split("Fix these rows: ")[1], ...parts.slice(1)] : parts;
    msg.className = "upload-msg err";
    msg.innerHTML = esc(head) + (rows.length ? `<ul>${rows.map(r => `<li>${esc(r)}</li>`).join("")}</ul>` : "");
    return false;
  }
  // Success: close the popup and show the new list. Ignored columns (R-ETH-04)
  // are reported on the page so the specialist still sees what was cut.
  closeUpload();
  await selectHotel(hotelId);
  const status = document.getElementById("run-status");
  status.textContent = `Loaded ${data.count} guests` + (data.ignored ? " · some columns ignored" : "");
  status.title = data.ignored || "";
  setTimeout(() => { if (status.textContent.startsWith("Loaded ")) status.textContent = ""; }, 8000);
  return true;
}

async function afterGuestListChange(hotelId, message) {
  await selectHotel(hotelId);  // reloads the (now empty) plan and the overview
  await renderUpload(message);
}
