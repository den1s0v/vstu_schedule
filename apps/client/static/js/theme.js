(function () {
  const storageKey = "schedule.theme";
  const modes = ["auto", "light", "dark"];
  const resources = Array.from(
    document.querySelectorAll('meta[name="theme-color"], #dark-theme'),
    (element) => ({ element, systemMedia: element.media }),
  );
  let mode = "auto";

  function applyTheme(value) {
    mode = modes.includes(value) ? value : "auto";
    for (const { element, systemMedia } of resources) {
      if (mode === "auto") {
        element.media = systemMedia;
      } else {
        element.media = systemMedia === `(prefers-color-scheme: ${mode})` ? "all" : "not all";
      }
    }
  }

  // Apply the saved choice before the page is painted.
  try {
    applyTheme(localStorage.getItem(storageKey));
  } catch {
    // The browser can block storage even when the page is usable.
  }

  document.addEventListener("DOMContentLoaded", () => {
    const button = document.querySelector(".theme-toggle");
    const icons = button.querySelectorAll("[data-theme-icon]");

    function updateButton() {
      button.title = button.dataset[mode];
      button.setAttribute("aria-label", button.title);
      for (const icon of icons) {
        icon.hidden = icon.dataset.themeIcon !== mode;
      }
    }

    updateButton();
    button.hidden = false;
    button.addEventListener("click", () => {
      applyTheme(modes[(modes.indexOf(mode) + 1) % modes.length]);
      updateButton();
      try {
        localStorage.setItem(storageKey, mode);
      } catch {
        // Keep the selected mode for this page.
      }
    });

    window.addEventListener("storage", (event) => {
      if (event.key === storageKey || event.key === null) {
        applyTheme(event.newValue);
        updateButton();
      }
    });
  });
})();
