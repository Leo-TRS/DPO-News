// Chargé avant le style pour éviter un flash de couleur.
let choix = null;
try { choix = localStorage.getItem("theme"); } catch {}
document.documentElement.dataset.theme = choix || (matchMedia("(prefers-color-scheme: light)").matches ? "clair" : "sombre");
