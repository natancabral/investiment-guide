const { contextBridge, ipcRenderer } = require("electron");

// a tela de logs só lê os logs e abre a pasta deles
contextBridge.exposeInMainWorld("logs", {
  files: () => ipcRenderer.invoke("logs:files"),
  read: (arg) => ipcRenderer.invoke("logs:read", arg),
  openFolder: () => ipcRenderer.invoke("logs:folder"),
});
