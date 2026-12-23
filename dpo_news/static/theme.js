// Chargé avant le style pour éviter un flash de couleur. Noir par défaut.
let choix = null;
try { choix = localStorage.getItem("theme"); } catch {}
document.documentElement.dataset.theme = choix || "sombre";
