const { contextBridge, ipcRenderer } = require("electron");

// a splash só precisa abrir a configuração: nada das outras funções do preload.js
contextBridge.exposeInMainWorld("splash", {
  openSetup: () => ipcRenderer.invoke("splash:setup"),
});
