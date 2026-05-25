const els = {
  video: document.getElementById("video"),
  canvas: document.getElementById("canvas"),
  deviceSelect: document.getElementById("deviceSelect"),
  btnRefreshDevices: document.getElementById("btnRefreshDevices"),
  imageFile: document.getElementById("imageFile"),
  videoFile: document.getElementById("videoFile"),
  videoEveryN: document.getElementById("videoEveryN"),
  videoMaxSeconds: document.getElementById("videoMaxSeconds"),
  btnRecognizeImage: document.getElementById("btnRecognizeImage"),
  btnRecognizeVideo: document.getElementById("btnRecognizeVideo"),
  btnStart: document.getElementById("btnStart"),
  btnStop: document.getElementById("btnStop"),
  btnSnap: document.getElementById("btnSnap"),
  btnAuto: document.getElementById("btnAuto"),
  intervalMs: document.getElementById("intervalMs"),
  status: document.getElementById("status"),
  latency: document.getElementById("latency"),
  result: document.getElementById("result"),
};

let stream = null;
let autoTimer = null;
let inflight = false;

function setStatus(text) {
  els.status.textContent = text;
}

function setLatency(text) {
  els.latency.textContent = text;
}

function setResult(obj) {
  els.result.textContent = typeof obj === "string" ? obj : JSON.stringify(obj, null, 2);
}

function enableControls(on) {
  els.btnStop.disabled = !on;
  els.btnSnap.disabled = !on;
  els.btnAuto.disabled = !on;
  els.btnStart.disabled = on;
}

function formatMediaError(e) {
  const name = e && e.name ? e.name : "Error";
  if (name === "NotAllowedError" || name === "PermissionDeniedError") {
    return "没有摄像头权限：请在浏览器地址栏/系统隐私设置中允许摄像头访问后重试";
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError") {
    return "未找到可用摄像头：请确认设备存在且未被其它程序占用";
  }
  if (name === "NotReadableError" || name === "TrackStartError") {
    return "摄像头无法打开：可能被占用或系统权限限制";
  }
  if (name === "OverconstrainedError") {
    return "摄像头约束条件不满足：将自动尝试使用默认摄像头";
  }
  if (name === "InsecureContext") {
    return "页面不在安全环境：请使用 https 或在本机通过 http://127.0.0.1 访问";
  }
  return String(e);
}

function setDeviceOptions(devices) {
  const cur = els.deviceSelect.value;
  els.deviceSelect.innerHTML = "";
  const optAuto = document.createElement("option");
  optAuto.value = "";
  optAuto.textContent = "自动选择";
  els.deviceSelect.appendChild(optAuto);

  devices.forEach((d, idx) => {
    const opt = document.createElement("option");
    opt.value = d.deviceId;
    const tail = d.deviceId ? d.deviceId.slice(-4) : "";
    const fallback = tail ? `未授权摄像头 ${idx + 1} (${tail})` : `未授权摄像头 ${idx + 1}`;
    opt.textContent = d.label ? d.label : fallback;
    els.deviceSelect.appendChild(opt);
  });

  if (cur && Array.from(els.deviceSelect.options).some((o) => o.value === cur)) {
    els.deviceSelect.value = cur;
  } else {
    els.deviceSelect.value = "";
  }
}

async function refreshDevices() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) {
    setResult("当前浏览器不支持 enumerateDevices / getUserMedia");
    return;
  }
  const list = await navigator.mediaDevices.enumerateDevices();
  const videos = list.filter((d) => d.kind === "videoinput");
  setDeviceOptions(videos);
  if (!videos.length) {
    setStatus("未发现摄像头设备");
  }
}

async function startCamera() {
  if (stream) return;
  if (!window.isSecureContext && location.hostname !== "127.0.0.1" && location.hostname !== "localhost") {
    const err = new Error("InsecureContext");
    err.name = "InsecureContext";
    throw err;
  }

  const selected = els.deviceSelect.value;
  if (selected) {
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { deviceId: { exact: selected } },
        audio: false,
      });
      els.video.srcObject = stream;
      await els.video.play();
      enableControls(true);
      setStatus("摄像头已打开");
      await refreshDevices();
      return;
    } catch (e) {
      const name = e && e.name ? e.name : "";
      if (name !== "NotFoundError" && name !== "DevicesNotFoundError" && name !== "OverconstrainedError") {
        throw e;
      }
    }
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: "environment" },
      audio: false,
    });
  } catch (e) {
    const name = e && e.name ? e.name : "";
    if (name === "NotFoundError" || name === "DevicesNotFoundError" || name === "OverconstrainedError") {
      stream = await navigator.mediaDevices.getUserMedia({
        video: true,
        audio: false,
      });
    } else {
      throw e;
    }
  }
  els.video.srcObject = stream;
  await els.video.play();
  enableControls(true);
  setStatus("摄像头已打开");
  await refreshDevices();
}

function stopCamera() {
  stopAuto();
  if (!stream) return;
  for (const t of stream.getTracks()) t.stop();
  stream = null;
  els.video.srcObject = null;
  enableControls(false);
  setStatus("摄像头已关闭");
}

function stopAuto() {
  if (autoTimer) {
    clearInterval(autoTimer);
    autoTimer = null;
  }
  els.btnAuto.textContent = "开始自动识别";
}

function captureBlob() {
  const w = els.video.videoWidth || 640;
  const h = els.video.videoHeight || 480;
  els.canvas.width = w;
  els.canvas.height = h;
  const ctx = els.canvas.getContext("2d");
  ctx.drawImage(els.video, 0, 0, w, h);
  return new Promise((resolve) => els.canvas.toBlob(resolve, "image/jpeg", 0.9));
}

async function recognizeByUpload(endpoint, fieldName, file, extra) {
  if (!file) {
    setStatus("请选择文件");
    return;
  }
  if (inflight) return;
  inflight = true;
  try {
    setStatus("上传识别中...");
    setLatency("-");
    const form = new FormData();
    form.append(fieldName, file, file.name || "file");
    if (extra) {
      Object.keys(extra).forEach((k) => form.append(k, String(extra[k])));
    }
    const resp = await fetch(endpoint, { method: "POST", body: form });
    const data = await resp.json().catch(() => null);
    if (!resp.ok) {
      setStatus("识别失败");
      setResult(data || { error: "request failed" });
      return;
    }
    if (data && typeof data.time_ms === "number") {
      setLatency(`${data.time_ms} ms`);
    } else if (data && data.meta && typeof data.meta.time_ms === "number") {
      setLatency(`${data.meta.time_ms} ms`);
    }
    if (data && data.results) {
      setResult(data);
      setStatus(data.results.length ? "识别成功" : "未识别到车牌");
    } else {
      setResult(data || {});
      setStatus("识别完成");
    }
  } finally {
    inflight = false;
  }
}

async function recognizeOnce() {
  if (!stream) return;
  if (inflight) return;
  inflight = true;
  try {
    setStatus("识别中...");
    const blob = await captureBlob();
    if (!blob) {
      setStatus("抓帧失败");
      return;
    }
    const form = new FormData();
    form.append("image", blob, "frame.jpg");
    const resp = await fetch("/api/recognize", { method: "POST", body: form });
    const data = await resp.json().catch(() => null);
    if (!resp.ok) {
      setStatus("识别失败");
      setResult(data || { error: "request failed" });
      return;
    }
    setLatency(`${data.time_ms} ms`);
    setResult(data.results);
    setStatus(data.results && data.results.length ? "识别成功" : "未识别到车牌");
  } finally {
    inflight = false;
  }
}

function startAuto() {
  const ms = Math.max(200, Number(els.intervalMs.value || 800));
  stopAuto();
  els.btnAuto.textContent = "停止自动识别";
  autoTimer = setInterval(() => recognizeOnce(), ms);
}

els.btnStart.addEventListener("click", () =>
  startCamera().catch((e) => {
    setStatus("摄像头打开失败");
    setResult(formatMediaError(e));
  }),
);
els.btnStop.addEventListener("click", () => stopCamera());
els.btnSnap.addEventListener("click", () => recognizeOnce());
els.btnRefreshDevices.addEventListener("click", () =>
  refreshDevices().catch((e) => {
    setStatus("设备刷新失败");
    setResult(String(e));
  }),
);
els.btnRecognizeImage.addEventListener("click", () =>
  recognizeByUpload("/api/recognize", "image", els.imageFile.files[0], null),
);
els.btnRecognizeVideo.addEventListener("click", () => {
  const everyN = Math.max(1, Number(els.videoEveryN.value || 5));
  const maxSeconds = Math.max(0, Number(els.videoMaxSeconds.value || 0));
  return recognizeByUpload("/api/recognize_video", "video", els.videoFile.files[0], {
    every_n: everyN,
    max_seconds: maxSeconds,
  });
});
els.btnAuto.addEventListener("click", () => {
  if (!stream) return;
  if (autoTimer) stopAuto();
  else startAuto();
});

setStatus("未启动");
enableControls(false);
refreshDevices().catch(() => {});
