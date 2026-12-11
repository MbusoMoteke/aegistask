import { router } from "expo-router";
import { useState } from "react";
import { KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";

import { Button, Section } from "@/components/ui";
import { createApi } from "@/lib/api";
import { defaultServerUrl, useSettings } from "@/lib/settings";
import { colors, radius, space } from "@/lib/theme";

type Check = { state: "idle" } | { state: "busy" } | { state: "ok" } | { state: "fail"; message: string };

export default function SettingsScreen() {
  const { settings } = useSettings();
  // Re-mount the form whenever the saved settings change (e.g. after "Reset").
  return <SettingsForm key={`${settings.serverUrl}|${settings.userId}`} />;
}

function SettingsForm() {
  const { settings, save, reset } = useSettings();
  const [serverUrl, setServerUrl] = useState(settings.serverUrl);
  const [userId, setUserId] = useState(settings.userId);
  const [check, setCheck] = useState<Check>({ state: "idle" });

  const test = async () => {
    setCheck({ state: "busy" });
    try {
      await createApi({ serverUrl, userId }).health();
      setCheck({ state: "ok" });
    } catch (e) {
      setCheck({ state: "fail", message: (e as Error).message });
    }
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <ScrollView contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">
        <Section title="Server">
          <Text style={styles.label}>Backend address</Text>
          <TextInput
            value={serverUrl}
            onChangeText={(t) => {
              setServerUrl(t);
              setCheck({ state: "idle" });
            }}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
            style={styles.input}
            placeholder="http://192.168.1.20:8000"
            placeholderTextColor={colors.muted}
          />
          <Text style={styles.hint}>Detected automatically: {defaultServerUrl()}</Text>

          <Text style={[styles.label, { marginTop: space(4) }]}>User ID</Text>
          <TextInput value={userId} onChangeText={setUserId} autoCapitalize="none" autoCorrect={false} style={styles.input} />
          <Text style={styles.hint}>Dev placeholder until real sign-in is added. Use dev-user to see the same tasks as the web page.</Text>

          {check.state === "ok" ? <Text style={[styles.result, { color: colors.ok }]}>✓ Connected</Text> : null}
          {check.state === "fail" ? <Text style={[styles.result, { color: colors.bad }]}>{check.message}</Text> : null}

          <View style={styles.row}>
            <Button kind="secondary" label="Test connection" busy={check.state === "busy"} onPress={test} style={{ flex: 1 }} />
            <Button
              label="Save"
              style={{ flex: 1 }}
              onPress={async () => {
                await save({ serverUrl, userId });
                router.back();
              }}
            />
          </View>
          <Button kind="secondary" label="Reset to detected address" onPress={reset} style={{ marginTop: space(2) }} />
        </Section>

        <Section title="If it won't connect">
          {[
            "Start the backend with: uvicorn app.main:app --host 0.0.0.0 --reload",
            "Your phone and computer must be on the same Wi-Fi network.",
            "Use your computer's Wi-Fi IP address (run ipconfig on Windows), not localhost.",
            "Allow Python through Windows Defender Firewall on private networks.",
            "Check it from your phone's browser first: open http://<your-ip>:8000/health",
          ].map((t, i) => (
            <Text key={i} style={[styles.help, i > 0 && { marginTop: space(2) }]}>
              {i + 1}. {t}
            </Text>
          ))}
        </Section>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  body: { padding: space(4), gap: space(3) },
  label: { fontSize: 14, fontWeight: "600", color: colors.ink, marginBottom: space(1.5) },
  input: {
    backgroundColor: colors.panel,
    borderColor: colors.line,
    borderWidth: 1,
    borderRadius: radius - 2,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 15,
    color: colors.ink,
  },
  hint: { fontSize: 12, color: colors.muted, marginTop: space(1.5), lineHeight: 17 },
  result: { fontSize: 14, marginTop: space(4), lineHeight: 20 },
  row: { flexDirection: "row", gap: space(2), marginTop: space(4) },
  help: { fontSize: 14, color: colors.ink, lineHeight: 20 },
});
