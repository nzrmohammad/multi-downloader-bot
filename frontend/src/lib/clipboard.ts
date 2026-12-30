import { hapticNotify } from "./telegram";

/** Safe clipboard copy helper that never throws in restricted WebViews. */
export async function copyToClipboard(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

/** Copies text, triggers success haptic, and shows toast feedback. */
export async function copyWithToast(
  text: string,
  onNotify: (msg: string, isError?: boolean) => void,
  message: string,
  errorMessage?: string,
): Promise<boolean> {
  const ok = await copyToClipboard(text);
  if (ok) {
    hapticNotify("success");
    onNotify(message);
  } else {
    hapticNotify("error");
    const fallbackErr = document.documentElement.lang === "en" ? "Copy failed" : "کپی انجام نشد";
    onNotify(errorMessage || fallbackErr, true);
  }
  return ok;
}
