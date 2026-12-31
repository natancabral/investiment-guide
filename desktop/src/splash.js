// a fase atual chega do processo principal; o relógio mostra que a abertura segue andando
const started = Date.now();
document.getElementById("setup").onclick = () => window.splash.openSetup();
document.getElementById("logs").onclick = () => window.splash.openLogs();
window.splash.onPhase((text) => { document.getElementById("phase").textContent = text; });
setInterval(() => {
  const s = Math.round((Date.now() - started) / 1000);
  document.getElementById("elapsed").textContent = s < 60 ? `${s}s` : `${Math.floor(s / 60)} min ${s % 60}s`;
}, 1000);
