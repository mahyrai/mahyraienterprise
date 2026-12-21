const ICONS = {
  light: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>',
  dark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>',
};

export function initTheme() {
  const btn = document.getElementById("themeToggle");
  const logo = document.querySelector("header .logo");
  const apply = (theme) => {
    const dark = theme === "dark";
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    if (btn) btn.innerHTML = dark ? ICONS.dark : ICONS.light;
    if (logo) {
      logo.src = dark
        ? "/static/assets/mahyrAI-icon-mono-white.png"
        : "/static/assets/logo-mark.png";
    }
    localStorage.setItem("mahyrai-theme", dark ? "dark" : "light");
  };
  apply(localStorage.getItem("mahyrai-theme") || "light");
  if (btn) {
    btn.onclick = () => {
      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      apply(isDark ? "light" : "dark");
    };
  }
}
