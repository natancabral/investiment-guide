const { contextBridge, ipcRenderer } = require("electron");

const call = (channel) => (arg) => ipcRenderer.invoke(channel, arg);

contextBridge.exposeInMainWorld("invest", {
  state: call("state"), install: call("install"), saveKeys: call("keys"), check: call("check"),
  mailList: call("mail:list"), mailGmail: call("mail:gmail"), mailOutlook: call("mail:outlook"),
  mailRemove: call("mail:remove"), open: call("open"), auto: call("auto"), openLogs: call("logs:open"),
  onLog: (fn) => ipcRenderer.on("log", (_, line) => fn(line)),
  onProgress: (fn) => ipcRenderer.on("progress", (_, msg) => fn(msg)),
});
