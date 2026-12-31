const { contextBridge, ipcRenderer } = require("electron");

// a splash só abre a configuração e os logs, e recebe a fase atual da abertura: nada das outras funções do preload.js
contextBridge.exposeInMainWorld("splash", {
  openSetup: () => ipcRenderer.invoke("splash:setup"),
  openLogs: () => ipcRenderer.invoke("splash:logs"),
  onPhase: (fn) => ipcRenderer.on("splash:phase", (_, text) => fn(String(text))),
});
