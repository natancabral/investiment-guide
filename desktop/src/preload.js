const { contextBridge, ipcRenderer } = require("electron");

const call = (channel) => (arg) => ipcRenderer.invoke(channel, arg);

contextBridge.exposeInMainWorld("invest", {
  state: call("state"), fix: call("fix"), install: call("install"), saveKeys: call("keys"), check: call("check"),
  mailList: call("mail:list"), mailGmail: call("mail:gmail"), mailOutlook: call("mail:outlook"),
  mailRemove: call("mail:remove"), open: call("open"),
  onLog: (fn) => ipcRenderer.on("log", (_, line) => fn(line)),
});
