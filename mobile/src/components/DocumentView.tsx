import { useState } from "react";
import { ActivityIndicator, Linking, StyleSheet, View } from "react-native";
import { WebView } from "react-native-webview";

import { colors } from "@/lib/theme";
import { ErrorBox } from "./ui";

/**
 * Shows the agent's draft using the backend's own renderer (Markdown + KaTeX maths,
 * sanitised with DOMPurify), so the phone and the web UI always render the same way.
 * Links to other sites open in the phone's browser instead of inside the app.
 */
export function DocumentView({ url, serverUrl }: { url: string; serverUrl: string }) {
  const [error, setError] = useState<string | null>(null);

  if (error) return <ErrorBox message={`Couldn't load the draft: ${error}`} />;

  return (
    <WebView
      source={{ uri: url }}
      style={styles.web}
      originWhitelist={["*"]}
      startInLoadingState
      renderLoading={() => (
        <View style={styles.loading}>
          <ActivityIndicator color={colors.accent} />
        </View>
      )}
      setSupportMultipleWindows={false}
      onShouldStartLoadWithRequest={(req) => {
        if (req.url.startsWith(serverUrl) || req.url === "about:blank") return true;
        Linking.openURL(req.url).catch(() => {});
        return false;
      }}
      onOpenWindow={(e) => {
        Linking.openURL(e.nativeEvent.targetUrl).catch(() => {});
      }}
      onError={(e) => setError(e.nativeEvent.description || "network error")}
      onHttpError={(e) => setError(`HTTP ${e.nativeEvent.statusCode}`)}
    />
  );
}

const styles = StyleSheet.create({
  web: { flex: 1, backgroundColor: "#fff" },
  loading: { ...StyleSheet.absoluteFill, alignItems: "center", justifyContent: "center", backgroundColor: "#fff" },
});
