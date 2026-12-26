(function () {
  try {
    var theme = localStorage.getItem("theme");
    if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
  } catch (error) {
    /* Speicher gesperrt: dann gilt die Einstellung des Geräts. */
  }
})();
