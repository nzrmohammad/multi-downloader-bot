const appUrlInput = document.getElementById("appUrl");
const sendBtn = document.getElementById("sendBtn");
const statusEl = document.getElementById("status");
const titleEl = document.getElementById("titleEl");
const labelEl = document.getElementById("labelEl");

const isFa = (navigator.language || "").toLowerCase().startsWith("fa");
const copy = isFa
  ? {
      dir: "rtl",
      lang: "fa",
      title: "Vexla — ارسال سریع لینک",
      label: "آدرس وب‌اپ Vexla شما",
      button: "ارسال لینک این تب",
      errInvalidUrl: "آدرس معتبر وب‌اپ را وارد کنید.",
      errHttps: "آدرس وب‌اپ باید HTTPS باشد (یا localhost).",
      errTab: "این تب لینک HTTP/HTTPS قابل ارسال ندارد.",
    }
  : {
      dir: "ltr",
      lang: "en",
      title: "Vexla — Quick Send",
      label: "Your Vexla Web App URL",
      button: "Send Current Tab URL",
      errInvalidUrl: "Enter a valid web app URL.",
      errHttps: "Web app URL must use HTTPS (or localhost).",
      errTab: "This tab has no shareable HTTP/HTTPS URL.",
    };

document.documentElement.lang = copy.lang;
document.documentElement.dir = copy.dir;
titleEl.textContent = copy.title;
labelEl.textContent = copy.label;
sendBtn.textContent = copy.button;

function showError(message) {
  statusEl.className = "err";
  statusEl.textContent = message;
}

chrome.storage.sync.get(["vexlaUrl"], (res) => {
  if (res.vexlaUrl) appUrlInput.value = res.vexlaUrl;
});

sendBtn.addEventListener("click", async () => {
  statusEl.className = "";
  statusEl.textContent = "";
  const base = (appUrlInput.value || "").trim().replace(/\/+$/, "");
  let parsedBase;
  try {
    parsedBase = new URL(base);
  } catch {
    showError(copy.errInvalidUrl);
    return;
  }
  const isLocal = parsedBase.hostname === "localhost" || parsedBase.hostname === "127.0.0.1";
  if (parsedBase.protocol !== "https:" && !(parsedBase.protocol === "http:" && isLocal)) {
    showError(copy.errHttps);
    return;
  }
  const baseNormalized = parsedBase.origin + parsedBase.pathname.replace(/\/+$/, "");
  await chrome.storage.sync.set({ vexlaUrl: baseNormalized });
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (!tab || !tab.url || (!tab.url.startsWith("http://") && !tab.url.startsWith("https://"))) {
    showError(copy.errTab);
    return;
  }
  const target = `${baseNormalized}/?share_url=${encodeURIComponent(tab.url)}`;
  chrome.tabs.create({ url: target });
  window.close();
});
