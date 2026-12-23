// Chargé avant le style pour éviter un flash de couleur. Sombre par défaut.
let choix = null;
try { choix = localStorage.getItem("theme"); } catch {}
document.documentElement.dataset.theme = choix || "sombre";
