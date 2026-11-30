// The desktop shell (pywebview) loads the interface with ?shell=desktop and exposes one native
// function, a folder picker. In a browser neither exists and the interface works the same.

const SHELL = "d3argus.shell";

interface Bridge {
  choose_folder: () => Promise<string | null>;
}

declare global {
  interface Window {
    pywebview?: { api?: Partial<Bridge> };
  }
}

export function bootstrapShell(): void {
  if (new URLSearchParams(window.location.search).get("shell") === "desktop") {
    sessionStorage.setItem(SHELL, "desktop");
  }
  if (isDesktop()) document.documentElement.dataset.shell = "desktop";
}

export function isDesktop(): boolean {
  return sessionStorage.getItem(SHELL) === "desktop";
}

/** The native folder picker, or null in a browser (or before the bridge is ready). */
export async function chooseFolder(): Promise<string | null> {
  const pick = window.pywebview?.api?.choose_folder;
  if (!pick) return null;
  const chosen = await pick();
  return typeof chosen === "string" && chosen ? chosen : null;
}

export function canChooseFolder(): boolean {
  return Boolean(window.pywebview?.api?.choose_folder);
}
