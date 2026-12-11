import { createElement } from "react";

/** Web preview: same embed page in an iframe (react-native-webview has no web support). */
export function DocumentView({ url }: { url: string; serverUrl: string }) {
  return createElement("iframe", {
    src: url,
    title: "Draft",
    style: { flex: 1, width: "100%", height: "100%", border: "none", background: "#fff" },
  });
}
